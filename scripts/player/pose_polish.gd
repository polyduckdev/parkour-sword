class_name PosePolish
extends SkeletonModifier3D
## Animation quality without input lag (see docs/ANIMATION.md).
## 1. Inertialization (D. Bollo, Gears of War 4): a new clip is shown at once; only the remaining pose difference and
##    its velocity are faded out. The old clip is not blended in, so the reaction starts on the very next frame.
## 2. Foot lock: a planted foot stays where it touched the ground, solved with two-bone IK, so feet do not slide.
## 3. Secondary motion: head and chest follow the body's acceleration with a damped spring.

const HALF_LIFE := 0.055
## Feet further than this from their locked point are released (m).
const LOCK_BREAK := 0.24

var player: Player
var _bones := PackedInt32Array()
var _last: Array[Quaternion] = []
var _last2: Array[Quaternion] = []
var _off: Array[Vector3] = []      # remaining rotation offset (rotation vector)
var _off_v: Array[Vector3] = []
var _hips := -1
var _hip_last := Vector3.ZERO
var _hip_off := Vector3.ZERO
var _hip_off_v := Vector3.ZERO
var _last_dt := 1.0 / 60.0
var _trigger := false
var _have := 0
var _legs: Array = []
var _lag := Vector3.ZERO
var _lag_v := Vector3.ZERO
var _prev_vel := Vector3.ZERO
var _chest := -1
var _head := -1
var _sheath := -1
var _arms: Array = []
var _sheath_dir := Vector3.ZERO


func setup(p: Player) -> void:
	player = p
	var sk := get_skeleton()
	for b in sk.get_bone_count():
		var n := sk.get_bone_name(b).replace("_", ".")
		if n.split(".").size() == 3 or n.begins_with("Weapon") or n.begins_with("Sheath") or n.begins_with("Phone") or n == "Root":
			continue
		_bones.append(b)
		_last.append(Quaternion.IDENTITY)
		_last2.append(Quaternion.IDENTITY)
		_off.append(Vector3.ZERO)
		_off_v.append(Vector3.ZERO)
	_hips = ClothSim.find_bone(sk, "Hips")
	_chest = ClothSim.find_bone(sk, "Chest")
	_head = ClothSim.find_bone(sk, "Head")
	_sheath = ClothSim.find_bone(sk, "Sheath.L")
	for s: String in ["L", "R"]:
		_arms.append({"up": ClothSim.find_bone(sk, "UpperArm." + s), "low": ClothSim.find_bone(sk, "LowerArm." + s), "foot": ClothSim.find_bone(sk, "Hand." + s), "side": 1.0 if s == "L" else -1.0, "w": 0.0})
		_legs.append({"up": ClothSim.find_bone(sk, "UpperLeg." + s), "low": ClothSim.find_bone(sk, "LowerLeg." + s), "foot": ClothSim.find_bone(sk, "Foot." + s), "locked": false, "pos": Vector3.ZERO, "w": 0.0, "err": Vector3.ZERO, "fwd": 0.0})


## Call when a different clip starts.
func transition() -> void:
	_trigger = true


func reset() -> void:
	_have = 0
	_trigger = false
	for i in _off.size():
		_off[i] = Vector3.ZERO
		_off_v[i] = Vector3.ZERO
	_hip_off = Vector3.ZERO
	_hip_off_v = Vector3.ZERO
	for l: Dictionary in _legs:
		l.locked = false
		l.w = 0.0


static func _to_vec(q: Quaternion) -> Vector3:
	if q.w < 0.0:
		q = -q
	var s := Vector3(q.x, q.y, q.z)
	var l := s.length()
	return s * 2.0 if l < 0.0001 else s / l * (2.0 * atan2(l, q.w))


static func _to_quat(v: Vector3) -> Quaternion:
	var a := v.length()
	return Quaternion.IDENTITY if a < 0.00001 else Quaternion(v / a, a)


func _process_modification_with_delta(dt: float) -> void:
	var sk := get_skeleton()
	if sk == null or player == null or dt <= 0.0:
		return
	_inertialize(sk, dt)
	_secondary(sk, dt)
	_feet(sk, dt)
	_hands(sk, dt)
	_scabbard(sk, dt)


func _inertialize(sk: Skeleton3D, dt: float) -> void:
	var start := _trigger and _have >= 2
	_trigger = false
	# critically damped decay of offset and velocity
	var y := 1.3862944 / HALF_LIFE
	var e := exp(-y * dt)
	for i in _bones.size():
		var q := sk.get_bone_pose_rotation(_bones[i]).normalized()
		if start:
			_off[i] = _to_vec(_last[i] * q.inverse())
			_off_v[i] = (_to_vec(_last[i] * _last2[i].inverse()) / _last_dt).limit_length(12.0)
		var j := _off_v[i] + _off[i] * y
		_off[i] = e * (_off[i] + j * dt)
		_off_v[i] = e * (_off_v[i] - j * y * dt)
		var out := (_to_quat(_off[i]) * q).normalized()
		sk.set_bone_pose_rotation(_bones[i], out)
		_last2[i] = _last[i]
		_last[i] = out
	var hp := sk.get_bone_pose_position(_hips)
	if start:
		_hip_off = (_hip_last - hp).limit_length(0.7)
		_hip_off_v = Vector3.ZERO
	var jh := _hip_off_v + _hip_off * y
	_hip_off = e * (_hip_off + jh * dt)
	_hip_off_v = e * (_hip_off_v - jh * y * dt)
	_hip_last = hp + _hip_off
	sk.set_bone_pose_position(_hips, _hip_last)
	_last_dt = dt
	_have = mini(_have + 1, 2)


func _secondary(sk: Skeleton3D, dt: float) -> void:
	# the upper body lags a little behind changes of speed, then swings back
	var acc := (player.velocity - _prev_vel) / dt
	_prev_vel = player.velocity
	var target := (sk.global_basis.orthonormalized().inverse() * acc).limit_length(30.0) * 0.0035
	_lag_v += ((target - _lag) * 190.0 - _lag_v * 17.0) * minf(dt, 0.033)
	_lag += _lag_v * minf(dt, 0.033)
	var v := Vector3(-_lag.z - _lag.y * 0.6, 0.0, _lag.x).limit_length(0.16)
	sk.set_bone_pose_rotation(_chest, sk.get_bone_pose_rotation(_chest) * _to_quat(v * 0.6))
	sk.set_bone_pose_rotation(_head, sk.get_bone_pose_rotation(_head) * _to_quat(v * -0.5))


func _feet(sk: Skeleton3D, dt: float) -> void:
	var on := player.state == Player.St.GROUND and player.is_on_floor() and player._stumble_time <= 0.0
	var xf := sk.get_global_transform_interpolated()
	var inv := xf.affine_inverse()
	var ground := player.global_position.y
	for l: Dictionary in _legs:
		var foot := sk.get_bone_global_pose(l.foot)
		var wp := xf * foot.origin
		var rest_h := sk.get_bone_global_rest(l.foot).origin.y
		# stance: low, and moving backwards under the body at about running speed (a swinging foot moves forwards)
		var local := (wp - player.global_position).dot(player.heading)
		var back: float = (float(l.fwd) - local) / dt
		l.fwd = local
		var planted: bool = on and wp.y - ground < rest_h + 0.05 and back > player.hspeed * 0.45 - 0.15
		if planted and not l.locked:
			l.locked = true
			l.pos = wp + (l.err as Vector3)
		if l.locked and (not planted or wp.distance_to(l.pos) > LOCK_BREAK):
			l.locked = false
		# the correction itself is smoothed, so locking and releasing never pops
		var want: Vector3 = (l.pos - wp) if l.locked else Vector3.ZERO
		want.y = 0.0
		l.err = want if l.locked else (l.err as Vector3) * exp(-16.0 * dt)
		if (l.err as Vector3).length_squared() > 0.000004:
			_two_bone(sk, l, inv * (wp + l.err), foot.basis)


func _two_bone(sk: Skeleton3D, l: Dictionary, target: Vector3, foot_basis: Basis) -> void:
	var up := sk.get_bone_global_pose(l.up)
	var low := sk.get_bone_global_pose(l.low)
	var a := up.origin
	var k := low.origin
	var f := sk.get_bone_global_pose(l.foot).origin
	var l1 := a.distance_to(k)
	var l2 := k.distance_to(f)
	var d := clampf(a.distance_to(target), absf(l1 - l2) + 0.01, l1 + l2 - 0.004)
	var dir := (target - a).normalized()
	var pole := (k - a) - dir * (k - a).dot(dir)
	if pole.length_squared() < 0.000001:
		pole = Vector3(0, 0, 1)
	pole = pole.normalized()
	var x := (l1 * l1 - l2 * l2 + d * d) / (2.0 * d)
	var knee := a + dir * x + pole * sqrt(maxf(l1 * l1 - x * x, 0.0))
	up.basis = Basis(Quaternion((k - a).normalized(), (knee - a).normalized())) * up.basis
	sk.set_bone_global_pose(l.up, up)
	low = sk.get_bone_global_pose(l.low)
	var shin := (sk.get_bone_global_pose(l.foot).origin - low.origin).normalized()
	low.basis = Basis(Quaternion(shin, (a + dir * d - low.origin).normalized())) * low.basis
	sk.set_bone_global_pose(l.low, low)
	sk.set_bone_global_pose(l.foot, Transform3D(foot_basis, sk.get_bone_global_pose(l.foot).origin))


## Hands land on the real obstacle in a vault, whatever its height.
func _hands(sk: Skeleton3D, dt: float) -> void:
	var xf := sk.get_global_transform_interpolated()
	var inv := xf.affine_inverse()
	for a: Dictionary in _arms:
		var want := 0.0
		if player.state == Player.St.VAULT and player.move_kind != &"vault_onto" and (a.side > 0.0 or player.move_kind == &"vault_kong"):
			var k := player._move_time / player._move_dur
			want = 1.0 if k > 0.14 and k < 0.52 else 0.0
		var on_bar := player.state == Player.St.SWING
		if on_bar:
			want = 1.0
		a.w = move_toward(a.w, want, dt * (20.0 if on_bar else 9.0))
		if a.w <= 0.001:
			continue
		var hand := sk.get_bone_global_pose(a.foot)
		var left := Vector3.UP.cross(player.heading)
		var target := player.vault_plant + left * (0.24 * float(a.side)) + Vector3(0, 0.055, 0)
		var grip := hand.basis
		if on_bar:
			# the closed hand is modelled around a grip: lay that grip onto the bar, palms forward, thumbs inwards
			var side := float(a.side)
			var bar := inv * (player.bar_point + left * (0.22 * side))
			var k_w := (inv.basis * left * -side).normalized()
			var d_w := bar - sk.get_bone_global_pose(a.up).origin
			d_w = (d_w - k_w * d_w.dot(k_w)).normalized()
			var n_w := d_w.cross(k_w) * side
			var d_r := Vector3(side, 0, 0)
			var n_r := Vector3(0, -1, 0)
			var turn := Basis(d_w, n_w, k_w) * Basis(d_r, n_r, Vector3(0, 0, 1)).inverse()
			grip = hand.basis.orthonormalized().slerp((turn * sk.get_bone_global_rest(a.foot).basis).orthonormalized(), smoothstep(0.0, 1.0, a.w))
			target = xf * (bar - d_w * 0.055 - n_w * 0.015)
		elif a.get("bar", false):
			target = xf * hand.origin      # let go: no pull back to an old obstacle
		var goal := inv * target
		# never further than the arm reaches, so the shoulder is not torn
		var w: float = smoothstep(0.0, 1.0, a.w)
		a.bar = on_bar or (bool(a.get("bar", false)) and player.state != Player.St.VAULT)
		_two_bone(sk, a, hand.origin.lerp(goal, w), grip)


## The scabbard hangs loosely: it swings with the body's acceleration and lifts before its tip touches the ground.
func _scabbard(sk: Skeleton3D, dt: float) -> void:
	if _sheath < 0:
		return
	var g := sk.get_bone_global_pose(_sheath)
	var dir := g.basis.y.normalized()
	var want := (dir + Vector3(_lag.x, 0.0, _lag.z) * -2.5).normalized()
	var xf := sk.get_global_transform_interpolated()
	if player.is_on_floor():
		var head := xf * g.origin
		var room := head.y - player.global_position.y - 0.07
		var w := xf.basis.orthonormalized() * want
		# blade length below the socket is about 0.97 m
		var lowest := -clampf(room / 0.97, -0.2, 1.0)
		if w.y < lowest:
			var flat := Vector3(w.x, 0.0, w.z)
			if flat.length() < 0.15:
				flat = xf.basis.z * -1.0
			w = flat.normalized() * sqrt(maxf(1.0 - lowest * lowest, 0.0)) + Vector3(0, lowest, 0)
			want = (xf.basis.orthonormalized().inverse() * w).normalized()
	_sheath_dir = want if _sheath_dir == Vector3.ZERO else _sheath_dir.slerp(want, 1.0 - exp(-26.0 * dt)).normalized()
	if dir.dot(_sheath_dir) < 0.9999 and dir.dot(_sheath_dir) > -0.99:
		g.basis = Basis(Quaternion(dir, _sheath_dir)) * g.basis
		sk.set_bone_global_pose(_sheath, g)
