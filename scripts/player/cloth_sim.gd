class_name ClothSim
extends SkeletonModifier3D
## Position based cloth for the scarf, sash and tabard tails.
##
## Each cloth bone "<Piece>.<row>.<col>" is one particle. Method (see docs/CLOTH.md):
## - small steps: several substeps with ONE constraint pass each (Macklin et al., "Small Steps in Physics Simulation")
## - long range attachments: no particle may be further from its pinned edge than the cloth is long (Kim et al. 2012)
## - body capsules are interpolated through the substeps, so a fast limb cannot jump over the cloth
## - only a part of the character's motion reaches the cloth (velocity scale), and teleports reset it

const SUBSTEPS := 8
const MAX_DT := 1.0 / 30.0
const GRAVITY := Vector3(0, -9.81, 0)
## Particles keep this distance from the body capsules (cloth thickness + skin).
const MARGIN := 0.012

## Fraction of the character's translation that the cloth feels as wind and inertia.
@export_range(0.0, 1.0) var velocity_scale := 0.6
## The cloth never feels more than this speed (m/s).
@export var max_felt_speed := 9.0
## Aerodynamic drag along the cloth normal and along the surface (1/s per m/s).
@export var drag_normal := 1.15
@export var drag_tangent := 0.10
@export var damping := 0.6
@export var friction := 0.25
@export var teleport_distance := 1.2

# bone A, bone B, radius, extension beyond B
const CAPSULES := [
	["Hips", "Chest", 0.135, 0.0], ["Chest", "Neck", 0.130, -0.02], ["Neck", "Head", 0.075, 0.0], ["Head", "", 0.115, 0.12],
	["UpperLeg.L", "LowerLeg.L", 0.090, 0.0], ["UpperLeg.R", "LowerLeg.R", 0.090, 0.0],
	["LowerLeg.L", "Foot.L", 0.068, 0.0], ["LowerLeg.R", "Foot.R", 0.068, 0.0],
	["UpperArm.L", "LowerArm.L", 0.062, 0.0], ["UpperArm.R", "LowerArm.R", 0.062, 0.0],
	["Sheath.L", "", 0.030, 0.95],
	["LowerArm.L", "Hand.L", 0.052, 0.0], ["LowerArm.R", "Hand.R", 0.052, 0.0],
]

var ready_ok := false
var _n := 0
var _bone := PackedInt32Array()
var _parent := PackedInt32Array()
var _rest_local := PackedVector3Array()   # rest position in the parent bone's space
var _rest_to_bone: Array[Basis] = []      # frame basis -> bone basis
var _pinned := PackedByteArray()
var _up := PackedInt32Array()
var _down := PackedInt32Array()
var _left := PackedInt32Array()
var _right := PackedInt32Array()
var _tether := PackedFloat32Array()
var _link := PackedFloat32Array()
var _tether_to := PackedInt32Array()
var _c_a := PackedInt32Array()
var _c_b := PackedInt32Array()
var _c_len := PackedFloat32Array()
var _c_k := PackedFloat32Array()
var _pos := PackedVector3Array()
var _prev := PackedVector3Array()
var _normal := PackedVector3Array()
var _pin_old := PackedVector3Array()
var _cap_bones: Array = []
var _cap_a0 := PackedVector3Array()
var _cap_b0 := PackedVector3Array()
var _cap_a1 := PackedVector3Array()
var _cap_b1 := PackedVector3Array()
var _cap_r := PackedFloat32Array()
var _last_origin := Vector3.INF
var _pair_cap := PackedInt32Array()
var _pair_i := PackedInt32Array()
var _time := 0.0
var _reset_next := true
var floor_y := -INF


func reset() -> void:
	_reset_next = true


static func find_bone(sk: Skeleton3D, bone_name: String) -> int:
	var i := sk.find_bone(bone_name)
	if i < 0:
		i = sk.find_bone(bone_name.replace(".", "_"))
	return i


func setup() -> void:
	ready_ok = false
	var sk := get_skeleton()
	if sk == null:
		return
	var grids := {}
	for b in sk.get_bone_count():
		var parts := sk.get_bone_name(b).replace("_", ".").split(".")
		if parts.size() == 3 and parts[1].is_valid_int() and parts[2].is_valid_int():
			if not grids.has(parts[0]):
				grids[parts[0]] = {}
			grids[parts[0]][Vector2i(int(parts[1]), int(parts[2]))] = b
	for piece: String in grids:
		_add_piece(sk, grids[piece])
	_n = _bone.size()
	if _n == 0:
		return
	_pos.resize(_n); _prev.resize(_n); _normal.resize(_n); _pin_old.resize(_n)
	for c: Array in CAPSULES:
		var a := find_bone(sk, c[0])
		var b2 := find_bone(sk, c[1]) if c[1] != "" else -1
		if a >= 0:
			_cap_bones.append([a, b2, c[3]])
			_cap_r.append(c[2])
	var m := _cap_bones.size()
	_cap_a0.resize(m); _cap_b0.resize(m); _cap_a1.resize(m); _cap_b1.resize(m)
	ready_ok = true


func _add_piece(sk: Skeleton3D, g: Dictionary) -> void:
	var rows := 0
	var cols := 0
	for k: Vector2i in g:
		rows = maxi(rows, k.x)
		cols = maxi(cols, k.y)
	var base := _bone.size()
	var idx := func(r: int, c: int) -> int: return base + (r - 1) * cols + (c - 1)
	var rest := PackedVector3Array()
	for r in range(1, rows + 1):
		for c in range(1, cols + 1):
			var b: int = g[Vector2i(r, c)]
			var gr := sk.get_bone_global_rest(b)
			var p := sk.get_bone_parent(b)
			_bone.append(b)
			_parent.append(p)
			_rest_local.append(sk.get_bone_rest(b).origin)
			rest.append(gr.origin)
			_pinned.append(1 if r == 1 else 0)
			_up.append(idx.call(r - 1, c) if r > 1 else -1)
			_down.append(idx.call(r + 1, c) if r < rows else -1)
			_left.append(idx.call(r, c - 1) if c > 1 else -1)
			_right.append(idx.call(r, c + 1) if c < cols else -1)
			_tether_to.append(idx.call(1, c))
	for i in rest.size():
		var gi := base + i
		_rest_to_bone.append(_frame(rest, gi, base).inverse() * sk.get_bone_global_rest(_bone[gi]).basis)
		var col := i % cols
		var length := 0.0
		for r in range(1, i / cols + 1):
			length += rest[r * cols + col].distance_to(rest[(r - 1) * cols + col])
		_tether.append(length * 1.02)
		_link.append(rest[i].distance_to(rest[i - cols]) if i >= cols else 0.0)
	var add := func(a: int, b: int, k: float) -> void:
		_c_a.append(a); _c_b.append(b); _c_k.append(k)
		_c_len.append(rest[a - base].distance_to(rest[b - base]))
	for r in range(1, rows + 1):
		for c in range(1, cols + 1):
			if r < rows: add.call(idx.call(r, c), idx.call(r + 1, c), 1.0)
			if c < cols: add.call(idx.call(r, c), idx.call(r, c + 1), 0.9)
			if r < rows and c < cols:
				# one diagonal per cell, alternating, is enough against shearing
				if (r + c) % 2 == 0: add.call(idx.call(r, c), idx.call(r + 1, c + 1), 0.35)
				else: add.call(idx.call(r, c + 1), idx.call(r + 1, c), 0.35)
			if r + 2 <= rows: add.call(idx.call(r, c), idx.call(r + 2, c), 0.06)
		if cols >= 3: add.call(idx.call(r, 1), idx.call(r, cols), 0.25)


func _frame(p: PackedVector3Array, i: int, base: int) -> Basis:
	# Y = down the cloth, X = across, Z = normal
	var a := _up[i] if _up[i] >= 0 else i
	var b := _down[i] if _down[i] >= 0 else i
	var y := (p[b - base] - p[a - base]).normalized()
	a = _left[i] if _left[i] >= 0 else i
	b = _right[i] if _right[i] >= 0 else i
	var x := p[b - base] - p[a - base]
	x = (x - y * x.dot(y)).normalized()
	if x == Vector3.ZERO or y == Vector3.ZERO:
		return Basis.IDENTITY
	return Basis(x, y, x.cross(y))


func _process_modification_with_delta(delta: float) -> void:
	var sk := get_skeleton()
	if sk == null or delta <= 0.0:
		return
	if not ready_ok:
		if _n == 0 and _bone.is_empty():
			setup()
		if not ready_ok:
			return
	var xf := sk.get_global_transform_interpolated() if sk.is_inside_tree() else Transform3D.IDENTITY
	if not xf.is_finite():
		return
	var dt := minf(delta, MAX_DT)
	_time += dt
	# pinned edge and body capsules for this frame
	var targets := PackedVector3Array()
	targets.resize(_n)
	for i in _n:
		targets[i] = xf * (sk.get_bone_global_pose(_parent[i]) * _rest_local[i]) if _pinned[i] else Vector3.ZERO
	for c in _cap_bones.size():
		var cb: Array = _cap_bones[c]
		var ga := sk.get_bone_global_pose(cb[0])
		var a := ga.origin
		var b := a + ga.basis.y.normalized() * float(cb[2])
		if cb[1] >= 0:
			b = sk.get_bone_global_pose(cb[1]).origin
			b += (b - a).normalized() * float(cb[2])
		_cap_a1[c] = xf * a
		_cap_b1[c] = xf * b
	var moved := xf.origin - _last_origin if _last_origin.is_finite() else Vector3.ZERO
	if _reset_next or not _last_origin.is_finite() or moved.length() > teleport_distance:
		_hard_reset(sk, xf)
		moved = Vector3.ZERO
	_last_origin = xf.origin
	# velocity scale: carry the cloth along with the part of the motion it should not feel
	var vel := moved / dt
	var felt := (vel * velocity_scale).limit_length(max_felt_speed)
	var carry := moved - felt * dt
	for i in _n:
		_pos[i] += carry
		_prev[i] += carry
		if _pinned[i]:
			_pin_old[i] = _pos[i]
	for c in _cap_bones.size():
		_cap_a0[c] += carry
		_cap_b0[c] += carry

	_build_pairs()
	var h := dt / SUBSTEPS
	var damp := exp(-damping * h)
	_update_normals()
	for s in range(1, SUBSTEPS + 1):
		var f := float(s) / SUBSTEPS
		var gust := Vector3(sin(_time * 1.7), 0.0, cos(_time * 1.1)) * 0.35
		for i in _n:
			if _pinned[i]:
				_prev[i] = _pos[i]
				_pos[i] = _pin_old[i].lerp(targets[i], f)
				continue
			var v := (_pos[i] - _prev[i]) / h * damp
			# flow relative to the air; normal drag is what makes the cloth flutter and billow
			var rel := gust - v
			var nn := _normal[i]
			var rn := nn * rel.dot(nn)
			var acc := GRAVITY + rn * minf(drag_normal * rn.length(), 0.5 / h) + (rel - rn) * minf(drag_tangent * rel.length(), 0.5 / h)
			_prev[i] = _pos[i]
			_pos[i] += (v + acc * h) * h
		_solve_constraints()
		_collide(f)
	# final clean-up for the visible pose: length first, then body
	for k in 2:
		_solve_constraints()
		_build_pairs()
		_collide(1.0)
	# hard limit from the seam downwards: no link is ever visibly longer than 15 % over its length
	for i in _n:
		var u := _up[i]
		if u >= 0 and _pinned[i] == 0:
			var link := _pos[i] - _pos[u]
			var most := _link[i] * 1.15
			if link.length_squared() > most * most:
				_pos[i] = _pos[u] + link.normalized() * most
	_build_pairs()
	_collide(1.0)
	for i in _n:
		var u := _up[i]
		if u >= 0 and _pinned[i] == 0:
			var link := _pos[i] - _pos[u]
			if link.length() > _link[i] * 1.45:
				_pos[i] = _pos[u] + link.normalized() * _link[i] * 1.45
	for c in _cap_bones.size():
		_cap_a0[c] = _cap_a1[c]
		_cap_b0[c] = _cap_b1[c]
	_write_pose(sk, xf)


func _update_normals() -> void:
	for i in _n:
		var a := _up[i] if _up[i] >= 0 else i
		var b := _down[i] if _down[i] >= 0 else i
		var l := _left[i] if _left[i] >= 0 else i
		var r := _right[i] if _right[i] >= 0 else i
		_normal[i] = (_pos[r] - _pos[l]).cross(_pos[b] - _pos[a]).normalized()


func _solve_constraints() -> void:
	for k in _c_a.size():
		var a := _c_a[k]
		var b := _c_b[k]
		var wa := 0.0 if _pinned[a] else 1.0
		var wb := 0.0 if _pinned[b] else 1.0
		var w := wa + wb
		if w == 0.0:
			continue
		var d := _pos[b] - _pos[a]
		var len := d.length()
		if len < 0.00001:
			continue
		var corr := d * ((len - _c_len[k]) / (len * w) * _c_k[k])
		_pos[a] += corr * wa
		_pos[b] -= corr * wb
	for i in _n:
		if _pinned[i]:
			continue
		var root := _pos[_tether_to[i]]
		var d := _pos[i] - root
		if d.length_squared() > _tether[i] * _tether[i]:
			_pos[i] = root + d.normalized() * _tether[i]


## Only particles that can reach a capsule during this frame are tested against it.
func _build_pairs() -> void:
	_pair_cap.clear()
	_pair_i.clear()
	for c in _cap_bones.size():
		var a := _cap_a1[c]
		var ab := _cap_b1[c] - a
		var inv := 1.0 / maxf(ab.length_squared(), 0.000001)
		var reach := _cap_r[c] + MARGIN + 0.10 + maxf(_cap_a0[c].distance_to(a), _cap_b0[c].distance_to(_cap_b1[c]))
		reach *= reach
		for i in _n:
			if _pinned[i] == 0:
				var d := _pos[i] - a
				if (d - ab * clampf(d.dot(ab) * inv, 0.0, 1.0)).length_squared() < reach:
					_pair_cap.append(c)
					_pair_i.append(i)


func _collide(f: float) -> void:
	if is_finite(floor_y):
		for i in _n:
			if not _pinned[i] and _pos[i].y < floor_y + 0.01:
				_pos[i].y = floor_y + 0.01
				_prev[i] = _prev[i].lerp(_pos[i], 0.5)
	var last := -1
	var a := Vector3.ZERO
	var ab := Vector3.ZERO
	var inv := 0.0
	var rad := 0.0
	for k in _pair_i.size():
		var c := _pair_cap[k]
		if c != last:
			last = c
			a = _cap_a0[c].lerp(_cap_a1[c], f)
			ab = _cap_b0[c].lerp(_cap_b1[c], f) - a
			inv = 1.0 / maxf(ab.length_squared(), 0.000001)
			rad = _cap_r[c] + MARGIN
		var i := _pair_i[k]
		var q := a + ab * clampf((_pos[i] - a).dot(ab) * inv, 0.0, 1.0)
		var d := _pos[i] - q
		var l2 := d.length_squared()
		if l2 >= rad * rad or l2 < 0.0000001:
			continue
		var n := d / sqrt(l2)
		# an overstretched link means the neighbours left the limb on opposite sides: bring them back to the same one
		var u := _up[i]
		if u >= 0 and _pos[i].distance_to(_pos[u]) > _link[i] * 1.22:
			var qu := a + ab * clampf((_pos[u] - a).dot(ab) * inv, 0.0, 1.0)
			var nu := _pos[u] - qu
			nu = (nu - ab * (nu.dot(ab) * inv)).normalized()
			if n.dot(nu) < 0.0:
				n = (n + nu * 1.6).normalized()
		_pos[i] = q + n * rad
		# friction: lose part of the sliding motion along the body
		var mv := _pos[i] - _prev[i]
		_prev[i] += (mv - n * mv.dot(n)) * friction


func _hard_reset(sk: Skeleton3D, xf: Transform3D) -> void:
	for i in _n:
		_pos[i] = xf * (sk.get_bone_global_pose(_parent[i]) * _rest_local[i])
		_prev[i] = _pos[i]
		_pin_old[i] = _pos[i]
	for c in _cap_bones.size():
		_cap_a0[c] = _cap_a1[c]
		_cap_b0[c] = _cap_b1[c]
	_reset_next = false


func _write_pose(sk: Skeleton3D, xf: Transform3D) -> void:
	for i in _n:
		if not _pos[i].is_finite():
			_reset_next = true
			return
	var inv := xf.affine_inverse()
	var local := PackedVector3Array()
	local.resize(_n)
	for i in _n:
		local[i] = inv * _pos[i]
	for i in _n:
		var basis := (_frame(local, i, 0) * _rest_to_bone[i]).orthonormalized()
		sk.set_bone_global_pose(_bone[i], Transform3D(basis, local[i]))


## Largest stretch ratio and deepest body penetration (m); used by the tests.
func get_quality() -> Dictionary:
	var stretch := 0.0
	for k in _c_a.size():
		if _c_k[k] >= 1.0:
			stretch = maxf(stretch, _pos[_c_a[k]].distance_to(_pos[_c_b[k]]) / _c_len[k])
	var pen := 0.0
	for c in _cap_bones.size():
		for i in _n:
			if not _pinned[i]:
				var q := Geometry3D.get_closest_point_to_segment(_pos[i], _cap_a1[c], _cap_b1[c])
				pen = maxf(pen, _cap_r[c] - _pos[i].distance_to(q))
	return {"stretch": stretch, "penetration": pen, "particles": _n}
