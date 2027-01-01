class_name Ragdoll
extends SkeletonModifier3D
## Short physical ragdoll for hits with the head or the shoulders, and the way back onto the feet.
##
## 15 rigid bodies (pelvis, chest, head, arms, hands, legs, feet) solved with position based dynamics in small substeps
## (Müller et al., "Detailed Rigid Body Simulation with Extended Position Based Dynamics"):
## - every body keeps its rotation relative to the T-pose, so joint limits are the same for every model with these bones
## - a joint limit is a box in rotation-vector space around the middle of the joint's range
## - muscles pull softly towards a protective pose (arms to the head, knees bent) and get weaker with time
## - contact spheres collide with planes that the physics space returns once per tick
## - only rotations are written to the bones, so no bone can ever change its length
## The simulation runs in physics ticks and is shown interpolated, like everything else in the game.

enum Mode { OFF, SIM, GETUP }

const SUBSTEPS := 4
## Finer steps while the impact runs through the body.
const SUBSTEPS_IMPACT := 8
const IMPACT_TIME := 0.24
## Shortest time simulated at once (s).
const MIN_STEP := 0.005
const GRAVITY := Vector3(0, -9.81, 0)
## Coulomb friction of clothes and skin on the floor.
const FRICTION := 0.62
const LIN_DAMP := 0.15
const ANG_DAMP := 1.2
## Protective muscle tension: speed towards the pose (1/s), fastest joint turn (rad/s) and grip per tick, at the start and limp.
const MUSCLE_RATE := 7.0
const MUSCLE_MAX := 9.0
const MUSCLE_GAIN := Vector2(0.34, 0.10)
const MUSCLE_FADE := 0.55
## Overlaps that exist before a contact starts are pushed out with this speed only (m/s).
const PUSH_OUT := 1.5
const PULL_OUT := 4.0
const REBOUND := 0.12
const MAX_SPEED := 18.0
const MAX_SPIN := 22.0
## At rest below this speed (m/s).
const REST_SPEED := 0.38
## The simulation runs on for this time (s) while the way back to the feet is blended in.
const SETTLE := 0.2

# bone, parent body, mass, inertia radius
const BODIES := [
	["Hips", -1, 13.0, 0.13], ["Chest", 0, 22.0, 0.17], ["Head", 1, 5.5, 0.12],
	["UpperArm.L", 1, 2.4, 0.11], ["LowerArm.L", 3, 1.6, 0.10], ["Hand.L", 4, 1.2, 0.08],
	["UpperArm.R", 1, 2.4, 0.11], ["LowerArm.R", 6, 1.6, 0.10], ["Hand.R", 7, 1.2, 0.08],
	["UpperLeg.L", 0, 8.5, 0.15], ["LowerLeg.L", 9, 3.8, 0.14], ["Foot.L", 10, 2.0, 0.09],
	["UpperLeg.R", 0, 8.5, 0.15], ["LowerLeg.R", 12, 3.8, 0.14], ["Foot.R", 13, 2.0, 0.09],
]
# joint of the left side: middle of the range, half range, muscle target; rotation vectors in degrees relative to the
# T-pose (+X = bend forwards for spine and knee, -Y = arm and elbow forwards, +Z = limb outwards / up)
const JOINTS := {
	"Chest": [Vector3(15, 0, 0), Vector3(35, 28, 20), Vector3(26, 0, 0)],
	"Head": [Vector3(-3, 0, 0), Vector3(38, 50, 24), Vector3(24, 0, 0)],
	"UpperArm": [Vector3(0, -35, -8), Vector3(55, 70, 72), Vector3(-10, -72, 6)],
	"LowerArm": [Vector3(0, -73, 0), Vector3(40, 70, 6), Vector3(0, -95, 0)],
	"Hand": [Vector3(0, 0, 0), Vector3(18, 22, 55), Vector3(0, 0, -12)],
	"UpperLeg": [Vector3(-48, 10, 8), Vector3(66, 34, 26), Vector3(-46, 8, 7)],
	"LowerLeg": [Vector3(73, 0, 0), Vector3(71, 7, 4), Vector3(62, 0, 0)],
	"Foot": [Vector3(12, 0, 0), Vector3(36, 16, 14), Vector3(24, 0, 0)],
}
# contact spheres: body, bone whose rest position is the base, offset for the left side, radius
const SPHERES := [
	["Hips", "UpperLeg.L", Vector3(0.0, 0.02, -0.015), 0.098], ["Hips", "UpperLeg.R", Vector3(0.0, 0.02, -0.015), 0.098],
	["Chest", "Chest", Vector3(0, -0.06, 0), 0.118], ["Chest", "Chest", Vector3(0, 0.09, 0), 0.128],
	["Chest", "UpperArm.L", Vector3(-0.005, 0.0, 0), 0.078], ["Chest", "UpperArm.R", Vector3(-0.005, 0.0, 0), 0.078],
	["Head", "Head", Vector3(0, 0.115, 0.01), 0.118],
	["UpperArm.L", "LowerArm.L", Vector3.ZERO, 0.052], ["UpperArm.R", "LowerArm.R", Vector3.ZERO, 0.052],
	["LowerArm.L", "Hand.L", Vector3.ZERO, 0.040], ["LowerArm.R", "Hand.R", Vector3.ZERO, 0.040],
	["Hand.L", "Hand.L", Vector3(0.095, 0, 0), 0.036], ["Hand.R", "Hand.R", Vector3(0.095, 0, 0), 0.036],
	["UpperLeg.L", "UpperLeg.L", Vector3(0, -0.24, 0), 0.080], ["UpperLeg.R", "UpperLeg.R", Vector3(0, -0.24, 0), 0.080],
	["UpperLeg.L", "LowerLeg.L", Vector3.ZERO, 0.066], ["UpperLeg.R", "LowerLeg.R", Vector3.ZERO, 0.066],
	["LowerLeg.L", "LowerLeg.L", Vector3(0, -0.22, 0), 0.058], ["LowerLeg.R", "LowerLeg.R", Vector3(0, -0.22, 0), 0.058],
	["Foot.L", "Foot.L", Vector3(0, -0.035, -0.03), 0.056], ["Foot.R", "Foot.R", Vector3(0, -0.035, -0.03), 0.056],
	["Foot.L", "Toes.L", Vector3(0, 0.012, 0.03), 0.034], ["Foot.R", "Toes.R", Vector3(0, 0.012, 0.03), 0.034],
]
# sphere pairs that may not overlap (indices into SPHERES)
const PAIRS := [
	6, 11, 6, 12, 3, 11, 3, 12, 2, 11, 2, 12, 0, 11, 1, 12, 3, 9, 3, 10, 2, 9, 2, 10, 2, 7, 2, 8, 6, 9, 6, 10,
	15, 16, 17, 18, 19, 20, 21, 22, 19, 18, 20, 17, 11, 12, 9, 10, 3, 15, 3, 16, 6, 15, 6, 16, 15, 18, 16, 17, 21, 20, 19, 22,
]
const HEAD_SPHERES := [6, 4, 5]

var mode: Mode = Mode.OFF
var player: Player
var ready_ok := false
## Seconds since the ragdoll (or the getting up) started.
var time := 0.0
var rest_time := 0.0
var contact_time := 99.0
var _fall := 0.0
var _owed := 0.0
var velocity := Vector3.ZERO
## Filled by get_up(): true when he lies on his back and sits up instead of pushing himself up.
var supine := false
## Chest of the drawn pose in the world (the skeleton itself only keeps the animation pose between frames).
var chest_shown := Transform3D.IDENTITY
var shown := false

var _nb := 0
var _bone := PackedInt32Array()
var _par := PackedInt32Array()
var _com := PackedVector3Array()
var _im := PackedFloat32Array()
var _ii := PackedFloat32Array()
var _ra := PackedVector3Array()
var _rb := PackedVector3Array()
var _wa := PackedFloat32Array()
var _wb := PackedFloat32Array()
var _qc_inv: Array[Quaternion] = []
var _lim := PackedVector3Array()
var _slack := PackedVector3Array()
var _goal_inv: Array[Quaternion] = []
var _sb := PackedInt32Array()
var _sr := PackedVector3Array()
var _srad := PackedFloat32Array()
# state
var _x := PackedVector3Array()
var _q: Array[Quaternion] = []
var _v := PackedVector3Array()
var _w := PackedVector3Array()
var _xs := PackedVector3Array()
var _qs: Array[Quaternion] = []
var _x0 := Vector3.ZERO
var _q0: Array[Quaternion] = []
# contacts of this tick
var _cs := PackedInt32Array()
var _cn := PackedVector3Array()
var _cd := PackedFloat32Array()
var _cdeep := PackedFloat32Array()        # overlap at the start of the tick (<= 0) and how fast it is pushed out
var _cpush := PackedFloat32Array()
var _caught := {}
var _ps := PackedInt32Array()
var _pd := PackedFloat32Array()
var _pl := PackedFloat32Array()
# sounds of the limbs
var _thud_at := 0.0
var _thuds := 0
# bones written: bone, parent entry, rest rotation, body a, body b (b >= 0: half way between a and b)
var _out_bone := PackedInt32Array()
var _out_par := PackedInt32Array()
var _out_rest: Array[Quaternion] = []
var _out_a := PackedInt32Array()
var _out_b := PackedInt32Array()
var _off := PackedVector3Array()
var _legs: Array[Dictionary] = []
var _rigid := PackedInt32Array([-1, -1])      # Weapon.R, Sheath.L
var _turn := PackedVector3Array([Vector3.ZERO, Vector3.ZERO])
var _hips_rest := Vector3.ZERO
# recorded animation pose, skeleton space
var _rec: Array[Quaternion] = []
var _rec_old: Array[Quaternion] = []
var _rec_hips := Vector3.ZERO
var _rec_hips_old := Vector3.ZERO
var _rec_local: Array[Quaternion] = []
var _rec_dt := 0.0
var _rec_n := 0
var _xf := Transform3D.IDENTITY
var _xf_old := Transform3D.IDENTITY
var _xf_n := 0
var _sk_in_pivot := Transform3D.IDENTITY
var _pivot_k := Transform3D.IDENTITY
# getting up
var _clip: Animation
var _clip_track := PackedInt32Array()
var _clip_hips := -1
var _clip_start := 0.0
var _dur := 0.9
var _sit: Array[Quaternion] = []
var _from: Array[Quaternion] = []
var _to: Array[Quaternion] = []
var _shape := SphereShape3D.new()
var _query := PhysicsShapeQueryParameters3D.new()


func setup(p: Player, pivot: Node3D, clip: Animation) -> void:
	player = p
	var sk := get_skeleton()
	var index := {}
	for i in BODIES.size():
		var d: Array = BODIES[i]
		var b := ClothSim.find_bone(sk, d[0])
		if b < 0:
			push_warning("Ragdoll: bone %s is missing" % d[0])
			return
		index[d[0]] = i
		_bone.append(b)
		_par.append(d[1])
		_im.append(1.0 / float(d[2]))
		_ii.append(1.0 / (float(d[2]) * float(d[3]) * float(d[3])))
	_nb = _bone.size()
	var at := func(bone_name: String) -> Vector3: return sk.get_bone_global_rest(ClothSim.find_bone(sk, bone_name)).origin
	var spine := ClothSim.find_bone(sk, "Spine")
	var neck := ClothSim.find_bone(sk, "Neck")
	_hips_rest = at.call("Hips")
	for i in _nb:
		var n: String = BODIES[i][0]
		var o: Vector3 = at.call(n)
		var side := -1.0 if n.ends_with(".R") else 1.0
		var c := o
		var j := o
		match n.get_slice(".", 0):
			"Chest":
				j = (sk.get_bone_global_rest(spine).origin + o) * 0.5
				c = o + Vector3(0, 0.08, 0)
			"Head":
				j = (sk.get_bone_global_rest(neck).origin + o) * 0.5
				c = o + Vector3(0, 0.10, 0.01)
			"UpperArm": c = (o + at.call(n.replace("Upper", "Lower"))) * 0.5
			"LowerArm": c = o.lerp(at.call(n.replace("LowerArm", "Hand")), 0.5)
			"Hand": c = o + Vector3(0.07 * side, 0, 0)
			"UpperLeg": c = o.lerp(at.call(n.replace("Upper", "Lower")), 0.45)
			"LowerLeg": c = o.lerp(at.call(n.replace("LowerLeg", "Foot")), 0.45)
			"Foot": c = o.lerp(at.call(n.replace("Foot", "Toes")), 0.5)
		_com.append(c)
		var p2 := _par[i]
		_ra.append(j - _com[p2] if p2 >= 0 else Vector3.ZERO)
		_rb.append(j - c)
		var iw := _ii[i] + (_ii[p2] if p2 >= 0 else 0.0)
		_wa.append((_ii[p2] if p2 >= 0 else 0.0) / iw)
		_wb.append(_ii[i] / iw)
		if p2 >= 0:
			var lim: Array = JOINTS[n.get_slice(".", 0)]
			var m := Vector3(1, side, side)
			_qc_inv.append(_exp(deg_to_rad(1.0) * (lim[0] as Vector3) * m).inverse())
			_lim.append((lim[1] as Vector3) * deg_to_rad(1.0))
			_goal_inv.append(_exp(deg_to_rad(1.0) * (lim[2] as Vector3) * m).inverse())
		else:
			_qc_inv.append(Quaternion.IDENTITY)
			_goal_inv.append(Quaternion.IDENTITY)
			_lim.append(Vector3.ZERO)
		_slack.append(Vector3.ZERO)
		_q.append(Quaternion.IDENTITY)
		_q0.append(Quaternion.IDENTITY)
		_qs.append(Quaternion.IDENTITY)
		_rec.append(Quaternion.IDENTITY)
		_rec_old.append(Quaternion.IDENTITY)
	_x.resize(_nb); _v.resize(_nb); _w.resize(_nb); _xs.resize(_nb)
	for s: Array in SPHERES:
		var b: int = index[s[0]]
		var o: Vector3 = s[2]
		if String(s[1]).ends_with(".R"):
			o.x = -o.x
		_sb.append(b)
		_sr.append((at.call(s[1]) as Vector3) + o - _com[b])
		_srad.append(s[3])
	# bones to write, parents first
	var entry := {}
	var add := func(bone_name: String, a: int, b: int) -> void:
		var bi := ClothSim.find_bone(sk, bone_name)
		if bi < 0:
			return
		entry[bi] = _out_bone.size()
		_out_bone.append(bi)
		_out_par.append(entry.get(sk.get_bone_parent(bi), -1))
		_out_rest.append(sk.get_bone_global_rest(bi).basis.get_rotation_quaternion())
		_out_a.append(a)
		_out_b.append(b)
		_off.append(Vector3.ZERO)
		_rec_local.append(Quaternion.IDENTITY)
	add.call("Hips", 0, -1)
	add.call("Spine", 0, 1)
	add.call("Chest", 1, -1)
	add.call("Neck", 1, 2)
	add.call("Head", 2, -1)
	for s: String in ["L", "R"]:
		add.call("Shoulder." + s, 1, -1)
		for n: String in ["UpperArm.", "LowerArm.", "Hand.", "UpperLeg.", "LowerLeg.", "Foot."]:
			add.call(n + s, index[n + s], -1)
		_legs.append({"up": _bone[index["UpperLeg." + s]], "low": _bone[index["LowerLeg." + s]], "foot": _bone[index["Foot." + s]], "up_by": 0.0})
	_rigid[0] = ClothSim.find_bone(sk, "Weapon.R")
	_rigid[1] = ClothSim.find_bone(sk, "Sheath.L")
	_sk_in_pivot = pivot.global_transform.affine_inverse() * sk.global_transform
	_clip = clip
	if _clip != null:
		for i in _out_bone.size():
			var found := -1
			for t in _clip.get_track_count():
				if sk.find_bone(String(_clip.track_get_path(t).get_concatenated_subnames())) == _out_bone[i]:
					if _clip.track_get_type(t) == Animation.TYPE_ROTATION_3D:
						found = t
					elif i == 0 and _clip.track_get_type(t) == Animation.TYPE_POSITION_3D:
						_clip_hips = t
			_clip_track.append(found)
	_build_sit()
	_query.shape = _shape
	_query.collision_mask = 1
	_query.exclude = [player.get_rid()]
	ready_ok = true


func reset() -> void:
	mode = Mode.OFF
	_rec_n = 0
	_xf_n = 0


func is_on() -> bool:
	return mode != Mode.OFF


static func _exp(v: Vector3) -> Quaternion:
	var a := v.length()
	return Quaternion.IDENTITY if a < 0.00001 else Quaternion(v / a, a)


static func _log(q: Quaternion) -> Vector3:
	var s := Vector3(q.x, q.y, q.z)
	var w := q.w
	if w < 0.0:
		s = -s
		w = -w
	var l := s.length()
	return s * 2.0 if l < 0.0001 else s * (2.0 * atan2(l, w) / l)


# --------------------------------------------------------------------------------------------------
# following the animation while he is in the air
# --------------------------------------------------------------------------------------------------
## Body position of this physics tick; together with the recorded pose it gives the true velocity of every bone.
func track() -> void:
	_xf_old = _xf
	_xf = get_skeleton().global_transform
	_xf_n = mini(_xf_n + 1, 2)


func _record(sk: Skeleton3D, dt: float) -> void:
	for i in _nb:
		_rec_old[i] = _rec[i]
	_rec_hips_old = _rec_hips
	var j := 0
	for i in _out_bone.size():
		_rec_local[i] = sk.get_bone_pose_rotation(_out_bone[i])
		if _out_b[i] < 0 and _out_bone[i] == _bone[_out_a[i]]:
			_rec[_out_a[i]] = (sk.get_bone_global_pose(_out_bone[i]).basis.get_rotation_quaternion() * _out_rest[i].inverse()).normalized()
			j += 1
	_rec_hips = sk.get_bone_global_pose(_bone[0]).origin
	_rec_dt = dt
	_rec_n = mini(_rec_n + 1, 2)


## Positions of the bodies for rotations in skeleton space.
func _chain(q: Array[Quaternion], hips: Vector3) -> PackedVector3Array:
	var out := PackedVector3Array()
	out.resize(_nb)
	out[0] = hips + q[0] * (_com[0] - _hips_rest)
	for i in range(1, _nb):
		var p := _par[i]
		out[i] = out[p] + q[p] * _ra[i] - q[i] * _rb[i]
	return out


## Does the head or a shoulder run into something during this tick? Returns {} or {speed, normal, pos}.
func find_impact(dt: float, min_speed: float) -> Dictionary:
	if not ready_ok or mode != Mode.OFF or _rec_n == 0 or _xf_n < 2:
		return {}
	var at := _chain(_rec, _rec_hips)
	var space := player.get_world_3d().direct_space_state
	var best := {}
	for s: int in HEAD_SPHERES:
		var b := _sb[s]
		var p := at[b] + _rec[b] * _sr[s]
		var pos := _xf * p
		var vel := (pos - _xf_old * p) / dt
		var speed := vel.length()
		if speed < min_speed:
			continue
		_shape.radius = _srad[s] + speed * dt
		_query.transform = Transform3D(Basis.IDENTITY, pos)
		var hits := space.collide_shape(_query, 4)
		for k in range(0, hits.size(), 2):
			var n := hits[k + 1] - hits[k]
			if n.length_squared() < 0.0000001:
				continue
			n = n.normalized()
			var into := -vel.dot(n)
			var gap := (pos - hits[k + 1]).dot(n) - _srad[s]
			if into >= min_speed and gap < into * dt and into > float(best.get("speed", 0.0)):
				best = {"speed": into, "normal": n, "pos": hits[k + 1], "head": s == HEAD_SPHERES[0]}
	return best


# --------------------------------------------------------------------------------------------------
# simulation
# --------------------------------------------------------------------------------------------------
## Starts from the pose on screen with the velocity of every limb. Returns false when there is no pose yet.
func begin() -> bool:
	if not ready_ok or _rec_n == 0 or _xf_n < 2 or not _xf.is_finite():
		return false
	var dt := maxf(player.get_physics_process_delta_time(), 0.0005)
	var r := _xf.basis.get_rotation_quaternion()
	var r_old := _xf_old.basis.get_rotation_quaternion()
	var spin := (_log(r * r_old.inverse()) / dt).limit_length(MAX_SPIN)
	var now := _chain(_rec, _rec_hips)
	var before := _chain(_rec_old, _rec_hips_old) if _rec_n > 1 else now
	var fdt := maxf(_rec_dt, 0.001)
	for i in _nb:
		_x[i] = _xf * now[i]
		_q[i] = (r * _rec[i]).normalized()
		_q0[i] = (r_old * _rec[i]).normalized()
		var vl := ((now[i] - before[i]) / fdt).limit_length(4.0)
		_v[i] = ((_x[i] - _xf_old * now[i]) / dt).limit_length(MAX_SPEED) + r * vl
		var wl := (_log(_rec[i] * _rec_old[i].inverse()) / fdt).limit_length(8.0) if _rec_n > 1 else Vector3.ZERO
		_w[i] = (spin + r * wl).limit_length(MAX_SPIN)
	_x0 = _xf_old * now[0]
	# a pose outside the joint limits is led back gently
	for i in range(1, _nb):
		var e := _log(_qc_inv[i] * (_q[_par[i]].inverse() * _q[i]))
		_slack[i] = (e.abs() - _lim[i]).max(Vector3.ZERO)
	# whatever the bodies do not represent (collar bones, uneven spine) fades out
	var loc := _locals(_rec)
	for i in _out_bone.size():
		_off[i] = _log((_rec_local[i] * loc[i].inverse()).normalized())
	_pivot_k = _xf * _sk_in_pivot.affine_inverse()
	_pivot_k.origin -= _x[0]
	_find_caught()
	_fall = 0.0
	_turn.fill(Vector3.ZERO)
	shown = false
	mode = Mode.SIM
	time = 0.0
	rest_time = 0.0
	contact_time = 99.0
	_thud_at = 0.0
	_thuds = 0
	_owed = 0.0
	return true


## Animations may already reach through a wall when the fall starts. Those limbs come back out on the side they went in.
func _find_caught() -> void:
	_caught.clear()
	var space := player.get_world_3d().direct_space_state
	var ray := PhysicsRayQueryParameters3D.create(_x[0], _x[0], 1, [player.get_rid()])
	for s in _sb.size():
		ray.to = sphere_position(s)
		var hit := space.intersect_ray(ray)
		if hit.is_empty() or (hit.normal as Vector3) == Vector3.ZERO:
			continue
		var inside := PhysicsPointQueryParameters3D.new()
		inside.position = ray.to
		inside.exclude = ray.exclude
		inside.collision_mask = 1
		if not space.intersect_point(inside, 1).is_empty():
			_caught[s] = [hit.normal, (hit.position as Vector3).dot(hit.normal) + _srad[s]]


## One physics tick.
func step(dt: float) -> void:
	if mode != Mode.SIM:
		return
	time += dt
	_x0 = _x[0]
	for i in _nb:
		_q0[i] = _q[i]
	# during the hit-stop a tick is almost no time: he stands still until a real step has come together.
	# (Corrections divided by such a tiny step would become a launch.)
	_owed += dt
	if _owed < MIN_STEP:
		return
	dt = _owed
	_owed = 0.0
	_find_contacts(dt)
	_muscles(dt)
	# slow motion: fewer substeps of the same length
	var steps := maxi(ceili((SUBSTEPS_IMPACT if time < IMPACT_TIME else SUBSTEPS) * dt * 60.0 - 0.01), 2)
	var h := dt / steps
	var ld := exp(-LIN_DAMP * h)
	var ad := exp(-ANG_DAMP * h)
	for s in steps:
		for i in _nb:
			var v := (_v[i] + GRAVITY * h) * ld
			_xs[i] = _x[i]
			_x[i] += v * h
			var w := _w[i] * (ad * h * 0.5)
			var q := _q[i]
			_qs[i] = q
			_q[i] = (Quaternion(w.x, w.y, w.z, 1.0) * q).normalized()
		_solve_joints()
		_solve_pairs(h * (s + 1))
		_solve_contacts(h * (s + 1))
		for i in _nb:
			_v[i] = (_x[i] - _xs[i]) / h
			var d := _q[i] * _qs[i].inverse()
			_w[i] = Vector3(d.x, d.y, d.z) * ((2.0 if d.w >= 0.0 else -2.0) / h)
	_project_limits()
	var fastest := 0.0
	for i in _nb:
		_v[i] = _v[i].limit_length(MAX_SPEED)
		_w[i] = _w[i].limit_length(MAX_SPIN)
		if not _x[i].is_finite() or not _q[i].is_finite():
			_recover_from_nan()
			return
	for i in 3:
		fastest = maxf(fastest, _v[i].length())
	_damp_rebound(dt)
	velocity = (_v[0] * 13.0 + _v[1] * 22.0) / 35.0
	rest_time = rest_time + dt if fastest < REST_SPEED else 0.0
	contact_time += dt
	for i in range(1, _nb):
		_slack[i] = _slack[i] * exp(-9.0 * dt)


## A body swallows the impact: it may not spring back up with more than a small part of the falling speed.
func _damp_rebound(dt: float) -> void:
	var m := 0.0
	var vy := 0.0
	for i in _nb:
		m += 1.0 / _im[i]
		vy += _v[i].y / _im[i]
	vy /= m
	_fall = maxf(_fall - 12.0 * dt, -vy)
	var most := maxf(0.5, _fall * REBOUND)
	if contact_time < 0.2 and vy > most:
		for i in _nb:
			_v[i].y += most - vy


## What a contact squeezed past a limit in the last substep is never shown: the lighter end of the limb gives way.
func _project_limits() -> void:
	for i in range(1, _nb):
		var p := _par[i]
		var e := _log(_qc_inv[i] * (_q[p].inverse() * _q[i]))
		var m := _lim[i] + _slack[i]
		var c := e.clamp(-m, m)
		if c != e:
			_q[i] = (_q[p] * _qc_inv[i].inverse() * _exp(c if i >= 3 and i != 9 and i != 12 else c.lerp(e, 0.5))).normalized()


func _recover_from_nan() -> void:
	for i in _nb:
		_q[i] = _q0[i] if _q0[i].is_finite() else Quaternion.IDENTITY
		_x[i] = player.global_position + Vector3(0, 0.4, 0)
		_v[i] = Vector3.ZERO
		_w[i] = Vector3.ZERO
	time = 99.0


func _muscles(dt: float) -> void:
	# tense for the impact, then limp
	var tone := lerpf(MUSCLE_GAIN.x, MUSCLE_GAIN.y, clampf(time / MUSCLE_FADE, 0.0, 1.0))
	tone = 1.0 - pow(1.0 - tone, dt * 60.0)
	for i in range(1, _nb):
		var p := _par[i]
		var e := _log(_goal_inv[i] * (_q[p].inverse() * _q[i]))
		var want := _q[i] * (e * -MUSCLE_RATE).limit_length(MUSCLE_MAX)
		var d := (want - (_w[i] - _w[p])) * tone
		_w[i] += d * _wb[i]
		_w[p] -= d * _wa[i]


func _solve_joints() -> void:
	for i in range(1, _nb):
		var p := _par[i]
		var qp := _q[p]
		var qi := _q[i]
		# --- limits ---
		var qr := _qc_inv[i] * (qp.inverse() * qi)
		var e := Vector3(qr.x, qr.y, qr.z)
		var l := e.length()
		if l > 0.0001:
			e *= (2.0 if qr.w >= 0.0 else -2.0) * atan2(l, absf(qr.w)) / l
			var m := _lim[i] + _slack[i]
			var c := e.clamp(-m, m)
			if c != e:
				var d := qi * (c - e)
				var db := d * (_wb[i] * 0.5)
				var da := d * (_wa[i] * -0.5)
				qi = (Quaternion(db.x, db.y, db.z, 1.0) * qi).normalized()
				qp = (Quaternion(da.x, da.y, da.z, 1.0) * qp).normalized()
		# --- the two joint ends meet ---
		var ra := qp * _ra[i]
		var rb := qi * _rb[i]
		var gap := _x[i] + rb - _x[p] - ra
		var dist := gap.length()
		if dist > 0.000001:
			var n := gap / dist
			var ka := ra.cross(n)
			var kb := rb.cross(n)
			var ima := _im[p]
			var imb := _im[i]
			var iia := _ii[p]
			var iib := _ii[i]
			var j := dist / (ima + imb + ka.length_squared() * iia + kb.length_squared() * iib)
			_x[p] += n * (j * ima)
			_x[i] -= n * (j * imb)
			ka *= j * iia * 0.5
			kb *= j * iib * -0.5
			qp = (Quaternion(ka.x, ka.y, ka.z, 1.0) * qp).normalized()
			qi = (Quaternion(kb.x, kb.y, kb.z, 1.0) * qi).normalized()
		_q[p] = qp
		_q[i] = qi


## since: time since the start of the tick. Old overlaps open with a constant speed; opened in one substep they would
## turn into a launch speed many times as high.
func _solve_contacts(since: float) -> void:
	for k in _cs.size():
		var s := _cs[k]
		var b := _sb[s]
		var r := _q[b] * _sr[s]
		var n := _cn[k]
		var gap := (_x[b] + r).dot(n) - _cd[k] - minf(_cdeep[k] + _cpush[k] * since, 0.0)
		if gap >= 0.0:
			continue
		contact_time = 0.0
		r -= n * _srad[s]
		var im := _im[b]
		var ii := _ii[b]
		var rn := r.cross(n)
		var push := -gap
		var imp := n * (push / (im + rn.length_squared() * ii))
		# friction: undo the sliding of the contact point as far as the normal force allows
		var old := _xs[b] + _qs[b] * (_q[b].inverse() * r)
		var slide := _x[b] + r - old
		slide -= n * slide.dot(n)
		var sl := slide.length()
		if sl > 0.000001:
			var t := slide / sl
			var rt := r.cross(t)
			imp -= t * (minf(sl, FRICTION * push) / (im + rt.length_squared() * ii))
		_x[b] += imp * im
		var w := r.cross(imp) * (ii * 0.5)
		_q[b] = (Quaternion(w.x, w.y, w.z, 1.0) * _q[b]).normalized()


func _solve_pairs(since: float) -> void:
	for k in _pd.size():
		var s := _ps[k * 2]
		var t := _ps[k * 2 + 1]
		var a := _sb[s]
		var b := _sb[t]
		var ra := _q[a] * _sr[s]
		var rb := _q[b] * _sr[t]
		var d := _x[b] + rb - _x[a] - ra
		var l := d.length()
		var need := minf(_pd[k], _pl[k] + PUSH_OUT * since)
		if l >= need or l < 0.0001:
			continue
		var n := d / l
		var ka := ra.cross(n)
		var kb := rb.cross(n)
		var j := (need - l) / (_im[a] + _im[b] + ka.length_squared() * _ii[a] + kb.length_squared() * _ii[b])
		_x[a] -= n * (j * _im[a])
		_x[b] += n * (j * _im[b])
		ka *= j * _ii[a] * -0.5
		kb *= j * _ii[b] * 0.5
		_q[a] = (Quaternion(ka.x, ka.y, ka.z, 1.0) * _q[a]).normalized()
		_q[b] = (Quaternion(kb.x, kb.y, kb.z, 1.0) * _q[b]).normalized()


## Planes around every contact sphere, valid for this tick.
func _find_contacts(dt: float) -> void:
	_cs.clear()
	_cn.clear()
	_cd.clear()
	_ps.clear()
	_pd.clear()
	_pl.clear()
	_cdeep.clear()
	_cpush.clear()
	var at := PackedVector3Array()
	at.resize(_sb.size())
	for s in _sb.size():
		var b := _sb[s]
		at[s] = _x[b] + _q[b] * _sr[s]
	for k in range(0, PAIRS.size(), 2):
		var a: int = PAIRS[k]
		var b: int = PAIRS[k + 1]
		var need := _srad[a] + _srad[b]
		var l := at[a].distance_to(at[b])
		if l < need + 0.16:
			_ps.append(a)
			_ps.append(b)
			_pd.append(need)
			_pl.append(l)
	var space := player.get_world_3d().direct_space_state
	_query.transform = Transform3D(Basis.IDENTITY, _x[0].lerp(_x[1], 0.3))
	_shape.radius = 1.2 + _v[0].length() * dt
	if space.intersect_shape(_query, 1).is_empty():
		return
	for s in _sb.size():
		var b := _sb[s]
		if _caught.has(s):
			var side: Array = _caught[s]
			var off := at[s].dot(side[0]) - float(side[1])
			if off < -0.01 and time < 0.4:
				_cs.append(s)
				_cn.append(side[0])
				_cd.append(float(side[1]))
				_cdeep.append(off)
				_cpush.append(PULL_OUT)
				continue
			_caught.erase(s)
		var vel := _v[b] + _w[b].cross(at[s] - _x[b])
		_shape.radius = _srad[s] + 0.02 + vel.length() * dt * 1.3
		_query.transform = Transform3D(Basis.IDENTITY, at[s])
		var hits := space.collide_shape(_query, 4)
		for k in range(0, hits.size(), 2):
			var n := hits[k + 1] - hits[k]
			var l := n.length()
			if l < 0.0001:
				continue
			n /= l
			var d := hits[k + 1].dot(n) + _srad[s]
			var gap := at[s].dot(n) - d
			_cs.append(s)
			_cn.append(n)
			_cd.append(d)
			_cdeep.append(minf(gap, 0.0))
			_cpush.append(PUSH_OUT)
			var into := -vel.dot(n)
			if into > 1.2 and gap < into * dt and gap > -0.02:
				_thud(hits[k + 1], into)


## Arms, legs and hips that follow the first crash are heard as well (the crash itself is the sound "bail").
func _thud(pos: Vector3, speed: float) -> void:
	if time < 0.12 or time < _thud_at or _thuds >= 4:
		return
	_thud_at = time + 0.11
	_thuds += 1
	var sfx := get_node_or_null(^"/root/Sfx")
	var foley: Object = sfx.get(&"foley") if sfx != null else null
	if foley != null and foley.has_method(&"limb_hit"):
		foley.call(&"limb_hit", pos, speed)


# --------------------------------------------------------------------------------------------------
# results
# --------------------------------------------------------------------------------------------------
func hips_position() -> Vector3:
	return _x[0] + _q[0] * (_hips_rest - _com[0])


func sphere_position(s: int) -> Vector3:
	return _x[_sb[s]] + _q[_sb[s]] * _sr[s]


## How he lies: dir = flat direction he will face when he stands up.
func lying() -> Dictionary:
	var up := (_x[1] - _x[0]).normalized()
	var front := (_q[0] * Vector3.BACK + _q[1] * Vector3.BACK).normalized()
	var on_back := front.y > -0.12
	var dir := -up if on_back else up
	if absf(up.y) > 0.75:
		on_back = true
		dir = front
	var thigh := (_x[9] + _x[12] - _x[0] * 2.0).normalized()
	if thigh.dot(up) > 0.15 and thigh.y > -0.45:
		# folded up in a sitting position: the legs are already in front of him
		on_back = true
		dir = thigh
	dir.y = 0.0
	if dir.length() < 0.05:
		dir = player.heading
	return {"supine": on_back, "dir": dir.normalized()}


## Point on the floor under him where he will stand.
func stand_point(info: Dictionary) -> Vector3:
	return hips_position() + (info.dir as Vector3) * (0.62 if info.supine else -0.11)


func get_up(on_back: bool, dur: float) -> void:
	supine = on_back
	for l: Dictionary in _legs:
		l.up_by = 0.0
	_dur = dur
	time = 0.0
	_from.clear()
	_to.clear()
	mode = Mode.GETUP


## The model node moves with the pelvis without turning, so the cloth feels exactly the motion of the body.
func pivot_transform(base: Transform3D, dt: float) -> Transform3D:
	var t := base.affine_inverse() * Transform3D(_pivot_k.basis, _pivot_k.origin + _x[0])
	if mode == Mode.GETUP:
		if time > 0.0:
			_settle(dt)
		time += dt
		var k := smoothstep(0.0, 1.0, time / (_dur * 0.6))
		t = Transform3D(Basis(t.basis.get_rotation_quaternion().slerp(Quaternion.IDENTITY, k)), t.origin * (1.0 - k))
	return t


## Limbs that are still on their way finish the movement under the blend instead of freezing in the air.
func _settle(dt: float) -> void:
	if time < SETTLE:
		var t := time
		mode = Mode.SIM
		step(dt)
		mode = Mode.GETUP
		time = t
	else:
		_x0 = _x[0]
		for i in _nb:
			_q0[i] = _q[i]


## Local bone rotations for body rotations in any common space (entry 0 stays in that space).
func _locals(q: Array[Quaternion]) -> Array[Quaternion]:
	var glob: Array[Quaternion] = []
	var out: Array[Quaternion] = []
	for i in _out_bone.size():
		var r := q[_out_a[i]]
		if _out_b[i] >= 0:
			r = r.slerp(q[_out_b[i]], 0.5)
		r = (r * _out_rest[i]).normalized()
		glob.append(r)
		out.append((glob[_out_par[i]].inverse() * r).normalized() if _out_par[i] >= 0 else r)
	return out


func _process_modification_with_delta(dt: float) -> void:
	if not ready_ok or dt <= 0.0:
		return
	var sk := get_skeleton()
	if mode == Mode.OFF:
		if player.state == Player.St.AIR:
			_record(sk, dt)
		else:
			_rec_n = 0
		return
	var f := clampf(Engine.get_physics_interpolation_fraction(), 0.0, 1.0)
	var q: Array[Quaternion] = []
	for i in _nb:
		q.append(_q0[i].slerp(_q[i], f))
	var loc := _locals(q)
	var age := time if mode == Mode.SIM else 99.0
	if age < 0.6:
		var left := exp(-age / 0.09)
		for i in _out_bone.size():
			loc[i] = (_exp(_off[i] * left) * loc[i]).normalized()
	var hips := _x0.lerp(_x[0], f) + q[0] * (_hips_rest - _com[0])
	var xf := sk.get_global_transform_interpolated()
	if mode == Mode.GETUP:
		hips = _blend_get_up(sk, loc, hips)
	var root := (xf * sk.get_bone_global_pose(sk.get_bone_parent(_out_bone[0]))).affine_inverse() if sk.get_bone_parent(_out_bone[0]) >= 0 else xf.affine_inverse()
	loc[0] = (root.basis.get_rotation_quaternion() * loc[0]).normalized()
	for i in _out_bone.size():
		sk.set_bone_pose_rotation(_out_bone[i], loc[i])
	sk.set_bone_pose_position(_out_bone[0], root * hips)
	chest_shown = xf * sk.get_bone_global_pose(_bone[1])
	shown = true
	if mode == Mode.GETUP:
		_lift_feet(sk, xf, hips.y)
	if player.weapon_drawn:
		_lay_flat(sk, xf, 0, float(PlayerVisual.WEAPONS[player.weapon_name][1]), dt)
	_lay_flat(sk, xf, 1, 0.97, dt)


# --------------------------------------------------------------------------------------------------
# getting up
# --------------------------------------------------------------------------------------------------
## On the back: sit up with one hand behind, pull the feet in, then the last part of the clip (deep squat to standing).
const CLIP_SQUAT := 0.60
const SIT_HIPS := Vector3(0, 0.135, -0.62)

func _build_sit() -> void:
	var d := func(axis: Vector3, deg: float) -> Quaternion: return Quaternion(axis, deg_to_rad(deg))
	var b: Array[Quaternion] = []
	b.resize(_nb)
	b[0] = d.call(Vector3.RIGHT, -28.0)
	b[1] = b[0] * d.call(Vector3.RIGHT, 38.0)
	b[2] = b[1] * d.call(Vector3.RIGHT, 8.0)
	b[3] = b[1] * d.call(Vector3.RIGHT, 38.0) * d.call(Vector3.BACK, -66.0)     # left hand on the floor behind him
	b[4] = b[3] * d.call(Vector3.UP, -14.0)
	b[5] = b[4] * d.call(Vector3.BACK, 45.0)
	b[6] = b[1] * d.call(Vector3.RIGHT, -42.0) * d.call(Vector3.BACK, 72.0)     # right arm swings forward
	b[7] = b[6] * d.call(Vector3.UP, 50.0)
	b[8] = b[7]
	for k: int in [9, 12]:
		var side := 1.0 if k == 9 else -1.0
		b[k] = d.call(Vector3.BACK, 7.0 * side) * d.call(Vector3.RIGHT, -136.0)
		b[k + 1] = b[k] * d.call(Vector3.RIGHT, 96.0)
		b[k + 2] = d.call(Vector3.UP, 8.0 * side) * d.call(Vector3.RIGHT, -3.0)
	_sit = _locals(b)


## Blade and scabbard lie on the floor instead of reaching into it.
func _lay_flat(sk: Skeleton3D, xf: Transform3D, which: int, length: float, dt: float) -> void:
	var bone := _rigid[which]
	if bone < 0:
		return
	var g := sk.get_bone_global_pose(bone)
	var basis := xf.basis.orthonormalized()
	var at := xf * g.origin
	var dir := (basis * g.basis.y).normalized()
	var ray := PhysicsRayQueryParameters3D.create(at, at + dir * length, 1, [player.get_rid()])
	var hit := player.get_world_3d().direct_space_state.intersect_ray(ray)
	var turn := Vector3.ZERO
	if not hit.is_empty() and (hit.normal as Vector3) != Vector3.ZERO:
		var n: Vector3 = hit.normal
		var flat := dir - n * dir.dot(n)
		if flat.length() < 0.1:
			flat = basis * g.basis.z - n * (basis * g.basis.z).dot(n)
		var down := clampf(((at - (hit.position as Vector3)).dot(n) - 0.02) / length, 0.0, 0.95)
		turn = _log(Quaternion(dir, (flat.normalized() * sqrt(1.0 - down * down) - n * down).normalized()))
	# quick into the turn, slowly out of it
	_turn[which] = _turn[which].lerp(turn, 1.0 - exp(-(40.0 if turn != Vector3.ZERO else 9.0) * dt))
	if _turn[which].length_squared() > 0.0001:
		g.basis = Basis((basis.get_rotation_quaternion().inverse() * _exp(_turn[which]) * basis.get_rotation_quaternion()).normalized()) * g.basis
		sk.set_bone_global_pose(bone, g)


## Stairs and kerbs: a foot never goes through a step while he gets up.
func _lift_feet(sk: Skeleton3D, xf: Transform3D, top: float) -> void:
	var space := player.get_world_3d().direct_space_state
	for l: Dictionary in _legs:
		var foot := sk.get_bone_global_pose(l.foot)
		var at := xf * foot.origin
		var ray := PhysicsRayQueryParameters3D.create(Vector3(at.x, maxf(top, at.y) + 0.15, at.z), at, 1, [player.get_rid()])
		var hit := space.intersect_ray(ray)
		var up := 0.0
		if not hit.is_empty() and (hit.normal as Vector3).y > 0.7:
			up = minf((hit.position as Vector3).y + 0.06 - at.y, 0.45)
		l.up_by = move_toward(l.up_by, maxf(up, 0.0), get_process_delta_time() * 2.5)
		if l.up_by > 0.005:
			player.visual.polish._two_bone(sk, l, xf.affine_inverse() * (at + Vector3(0, l.up_by, 0)), foot.basis)


func _blend_get_up(sk: Skeleton3D, loc: Array[Quaternion], hips: Vector3) -> Vector3:
	# where the model stands in the normal pose
	var base := player.visual.get_global_transform_interpolated() * _sk_in_pivot
	var br := base.basis.get_rotation_quaternion()
	var rp := sk.get_bone_parent(_out_bone[0])
	var rg := sk.get_bone_global_pose(rp) if rp >= 0 else Transform3D.IDENTITY
	var k := clampf(time / _dur, 0.0, 1.0)
	var raw: Array[Quaternion] = []
	for i in _out_bone.size():
		raw.append(sk.get_bone_pose_rotation(_out_bone[i]))
	var raw_hips := rg * sk.get_bone_pose_position(_out_bone[0])
	var goal: Array[Quaternion] = raw.duplicate()
	goal[0] = rg.basis.get_rotation_quaternion() * raw[0]
	var goal_hips := raw_hips
	var w := smoothstep(0.0, minf(0.34 / _dur, 0.55), k)
	if supine and _clip != null:
		# sitting -> squat -> standing
		var a := smoothstep(0.34, 0.66, k)
		var tc := lerpf(CLIP_SQUAT, 1.0, clampf((k - 0.56) / 0.44, 0.0, 1.0)) * _clip.length
		var to_raw := smoothstep(0.7, 0.95, k)
		for i in _out_bone.size():
			var c := raw[i]
			if _clip_track[i] >= 0:
				c = _clip.rotation_track_interpolate(_clip_track[i], tc)
			if i == 0:
				c = rg.basis.get_rotation_quaternion() * c
			goal[i] = _sit[i].slerp(c, a).slerp(goal[i], to_raw)
		var ch := rg * (_clip.position_track_interpolate(_clip_hips, tc) if _clip_hips >= 0 else raw_hips)
		var arc := SIT_HIPS.lerp(ch, a)
		goal_hips = arc.lerp(raw_hips, to_raw)
		w = smoothstep(0.0, 0.42, k)
	goal[0] = br * goal[0]
	# both ends move: every joint stays on the way round it started with, otherwise an arm half a turn away would flip over
	var first := _from.is_empty()
	if first:
		_from.resize(_out_bone.size())
		_to.resize(_out_bone.size())
	for i in _out_bone.size():
		var a := loc[i].normalized()
		var b := goal[i].normalized()
		if not first and a.dot(_from[i]) < 0.0:
			a = -a
		if b.dot(a if first or time < 0.06 else _to[i]) < 0.0:        # the clip itself is still fading in at the start
			b = -b
		_from[i] = a
		_to[i] = b
		loc[i] = a.slerpni(b, w).normalized()
	return hips.lerp(base * goal_hips, w)


# --------------------------------------------------------------------------------------------------
# for the tests
# --------------------------------------------------------------------------------------------------
## Largest joint limit violation (rad), joint gap (m) and depth of a contact sphere in a plane of this tick (m).
func get_quality() -> Dictionary:
	var over := 0.0
	var gap := 0.0
	var worst := ""
	var open := ""
	for i in range(1, _nb):
		var p := _par[i]
		var e := _log(_qc_inv[i] * (_q[p].inverse() * _q[i]))
		var o := (e.abs() - _lim[i] - _slack[i]).max(Vector3.ZERO).length()
		if o > over:
			over = o
			worst = BODIES[i][0]
		var g := (_x[i] + _q[i] * _rb[i]).distance_to(_x[p] + _q[p] * _ra[i])
		if g > gap:
			gap = g
			open = BODIES[i][0]
	return {"limit": over, "limit_joint": worst, "gap": gap, "gap_joint": open}
