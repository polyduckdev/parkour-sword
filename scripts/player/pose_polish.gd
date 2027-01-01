class_name PosePolish
extends SkeletonModifier3D
## Animation quality without input lag (see docs/ANIMATION.md).
## 1. Inertialization (D. Bollo, Gears of War 4): a new clip is shown at once; only the remaining pose difference and
##    its velocity are faded out. The old clip is not blended in, so the reaction starts on the very next frame.
## 2. Foot lock: the ball of a planted foot stays where it touched the ground while the heel rolls up over it, solved with
##    two-bone IK, so feet do not slide; no part of the sole sinks into the ground while clips blend.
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
		_legs.append({"up": ClothSim.find_bone(sk, "UpperLeg." + s), "low": ClothSim.find_bone(sk, "LowerLeg." + s), "foot": ClothSim.find_bone(sk, "Foot." + s), "toe": ClothSim.find_bone(sk, "Toes." + s), "locked": false, "pos": Vector3.ZERO, "w": 0.0, "err": Vector3.ZERO, "fwd": 0.0})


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
	_hold_height(sk, dt)
	_secondary(sk, dt)
	_feet(sk, dt)
	_step_foot(sk, dt)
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


## The hips never jump up or down in the world: what the movement itself does not explain (a capsule that changes its
## height, a reference point that moves from the floor onto an obstacle, a clip with lower hips) is caught up at HIP_RATE.
const HIP_RATE := 2.25         # m/s on top of the vertical velocity
var hip_y := 0.0               # shown hip height in the world
var hip_lag := 0.0             # shown minus wanted
var _hip_have := false
var _hip_chase := false
var _hip_v := 0.0
var _root_y := 0.0
var _vy_last := 0.0
var _mount_from := 0.0
var _mount_was := 1.0


func _hold_height(sk: Skeleton3D, dt: float) -> void:
	var s := player.state
	var xf := sk.get_global_transform_interpolated()
	var want := (xf * sk.get_bone_global_pose(_hips).origin).y
	var root := xf.origin.y
	# vertical movement that the velocity explains
	var vy := player.velocity.y if player.airborne or s == Player.St.VAULT else clampf(player.get_real_velocity().y, -player.hspeed, player.hspeed)
	var moved := clampf((root - _root_y) / dt, minf(vy, _vy_last) - 0.3, maxf(vy, _vy_last) + 0.3)
	if player.mount_k < 1.0 or s == Player.St.VAULT and player.move_kind == &"vault":
		moved = 0.0
	_root_y = root
	_vy_last = vy
	# onto an obstacle: one even arc from where the hips were to where they slide
	if player.mount_k < 1.0:
		if _mount_was >= 1.0:
			_mount_from = hip_y if _hip_have else want
		# up first, then in: the knees have to clear the edge
		var k := minf(player.mount_k * 1.3, 1.0)
		want = lerpf(_mount_from, player.mount_top + want - root, k) + 0.06 * sin(PI * k)
	_mount_was = player.mount_k
	var free := player.flip_active or player.drop_move != &"" or not s in [Player.St.GROUND, Player.St.AIR, Player.St.SLIDE, Player.St.BOXSLIDE, Player.St.VAULT, Player.St.WALLUP]
	if free or not _hip_have or absf(want - hip_y) > 1.6:
		_hip_have = true
		_hip_chase = false
		_hip_v = 0.0
		hip_y = want
		hip_lag = 0.0
		return
	var base := hip_y + moved * dt
	var rate := HIP_RATE + (player.velocity.y * 1.1 if player.mount_k < 1.0 else 0.0)
	var err := want - base
	if not _hip_chase and absf(err) > rate * dt:
		_hip_chase = true
		_hip_v = signf(err) * rate * 0.5
	if _hip_chase:
		_hip_v = move_toward(_hip_v, clampf(err * 20.0, -rate, rate), 50.0 * dt)
		hip_y = base + _hip_v * dt
		if absf(want - hip_y) < 0.005:
			_hip_chase = false
	else:
		hip_y = want
	hip_lag = hip_y - want
	if absf(hip_y - (xf * sk.get_bone_global_pose(_hips).origin).y) > 0.0005:
		var d := xf.basis.inverse() * Vector3(0, hip_y - (xf * sk.get_bone_global_pose(_hips).origin).y, 0)
		sk.set_bone_pose_position(_hips, sk.get_bone_pose_position(_hips) + d)


## The foot that carries a step stands on the real edge.
func _step_foot(sk: Skeleton3D, dt: float) -> void:
	if player.state == Player.St.VAULT and player.mount_k < 1.0 and player.move_kind == &"vault":
		# the legs go over the edge, not through it
		var x := sk.get_global_transform_interpolated()
		for l: Dictionary in _legs:
			var f := sk.get_bone_global_pose(l.foot)
			var w := x * f.origin
			var past := (w - player._ov_from).dot(player.heading) - player._ov_edge
			var need := player.mount_top + 0.1 - w.y
			if past > -0.25 and need > 0.0:
				_two_bone(sk, l, x.affine_inverse() * (w + Vector3(0, need * smoothstep(-0.25, 0.0, past), 0)), f.basis)
	_plant_w = move_toward(_plant_w, 1.0 if player.foot_plant_on else 0.0, dt * 14.0)
	if _plant_w <= 0.001 or not player.foot_plant.is_finite():
		return
	var l: Dictionary = _legs[1]
	var xf := sk.get_global_transform_interpolated()
	var foot := sk.get_bone_global_pose(l.foot)
	var side := Vector3.UP.cross(player.heading) * -0.07
	var goal := player.foot_plant + side + Vector3(0, sk.get_bone_global_rest(l.foot).origin.y, 0)
	_two_bone(sk, l, foot.origin.lerp(xf.affine_inverse() * goal, smoothstep(0.0, 1.0, _plant_w)), foot.basis)

var _plant_w := 0.0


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


var _flat := 0.0


func _feet(sk: Skeleton3D, dt: float) -> void:
	var on := (player.state == Player.St.GROUND or player.box_up) and player.is_on_floor() and player._stumble_time <= 0.0
	var xf := sk.get_global_transform_interpolated()
	var inv := xf.affine_inverse()
	var ground := player.global_position.y
	# the body leans from the ankles: the feet do not take part in the lean, so they stay flat and above the ground
	_flat = move_toward(_flat, 1.0 if on else 0.0, dt * 12.0)
	var vis := (player.visual as Node3D).get_global_transform_interpolated()
	var vb := vis.basis.orthonormalized()
	var lean: Vector2 = player.visual.get(&"_lean") * _flat
	var up_q := Basis((Quaternion(Vector3.RIGHT, lean.x) * Quaternion(Vector3.BACK, -lean.y)).inverse())
	var unlean := Transform3D(vb * up_q * vb.inverse(), Vector3.ZERO)
	unlean.origin = vis.origin - unlean.basis * vis.origin
	# only slow steps are lifted: in a run the swinging foot has enough room
	var step_k := 1.0 - smoothstep(2.5, 4.0, player.hspeed)
	for l: Dictionary in _legs:
		var foot := sk.get_bone_global_pose(l.foot)
		var ball := unlean * (xf * sk.get_bone_global_pose(l.toe).origin)
		var wp := unlean * (xf * foot.origin)
		foot.basis = inv.basis * unlean.basis * xf.basis * foot.basis
		var rest := sk.get_bone_global_rest(l.foot)
		# how deep heel and ball of the sole are in the ground (negative = in it)
		var turn := xf.basis.orthonormalized() * foot.basis.orthonormalized() * rest.basis.orthonormalized().inverse()
		var heel_h := wp.y + (turn * Vector3(0, -rest.origin.y, -0.05)).y - ground
		var ball_h := ball.y - sk.get_bone_global_rest(l.toe).origin.y - ground
		# stance: low, and moving backwards under the body at about running speed (a swinging foot moves forwards)
		var local := (ball - player.global_position).dot(player.heading)
		var back: float = (float(l.fwd) - local) / dt
		l.fwd = local
		var planted: bool = on and minf(ball_h, heel_h) < 0.025 and ball_h < 0.09 and back > player.hspeed * 0.45 - 0.15
		# a foot that changes its place over the ground makes a small step instead of skating
		var slip := Vector2(ball.x - float(l.get("bx", ball.x)), ball.z - float(l.get("bz", ball.z))).length() / dt
		l.bx = ball.x
		l.bz = ball.z
		var lift_to := clampf((slip - 0.25) * 0.03, 0.0, 0.05) * step_k * (1.0 - smoothstep(0.02, 0.07, ball_h)) if on and not planted else 0.0
		l.lift = lerpf(float(l.get("lift", 0.0)), lift_to, 1.0 - exp(-22.0 * dt))
		if planted and not l.locked:
			l.locked = true
			l.pos = ball + (l.err as Vector3)
		if l.locked and (not planted or Vector2(ball.x - l.pos.x, ball.z - l.pos.z).length() > LOCK_BREAK):
			l.locked = false
		# push-off: let go before the leg is stretched straight, otherwise the knee snaps when it bends again
		if l.locked:
			var hip := xf * sk.get_bone_global_pose(l.up).origin
			if hip.distance_to(wp + Vector3(l.pos.x - ball.x, 0, l.pos.z - ball.z)) > (rest.origin.distance_to(sk.get_bone_global_rest(l.low).origin) + sk.get_bone_global_rest(l.low).origin.distance_to(sk.get_bone_global_rest(l.up).origin)) * 0.985:
				l.locked = false
		# the correction itself is smoothed, so locking and releasing never pops
		var want: Vector3 = (l.pos - ball) if l.locked else Vector3.ZERO
		want.y = 0.0
		l.err = want if l.locked else (l.err as Vector3) * exp(-16.0 * dt)
		# the legs bend instead of sinking into the ground
		var up := -minf(heel_h, ball_h)
		l.rise = up if on and up > 0.0 else float(l.get("rise", 0.0)) * exp(-20.0 * dt)
		if (l.err as Vector3).length_squared() > 0.000004 or float(l.rise) + float(l.lift) > 0.002 or lean.length_squared() > 0.000004:
			_two_bone(sk, l, inv * (wp + l.err + Vector3(0, float(l.rise) + float(l.lift), 0)), foot.basis, 0.03)


func _two_bone(sk: Skeleton3D, l: Dictionary, target: Vector3, foot_basis: Basis, soft := 0.0) -> void:
	var up := sk.get_bone_global_pose(l.up)
	var low := sk.get_bone_global_pose(l.low)
	var a := up.origin
	var k := low.origin
	var f := sk.get_bone_global_pose(l.foot).origin
	var l1 := a.distance_to(k)
	var l2 := k.distance_to(f)
	var d := a.distance_to(target)
	if soft > 0.0 and d > l1 + l2 - soft:
		d = l1 + l2 - soft * exp(-(d - (l1 + l2 - soft)) / soft)     # eases into the full stretch
	d = clampf(d, absf(l1 - l2) + 0.01, l1 + l2 - 0.004)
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
		var k := player._move_time / player._move_dur
		if player.state == Player.St.VAULT and (player.move_kind in [&"vault_kong", &"vault_flip"] or player.move_kind == &"vault_spin" and a.side > 0.0):
			want = 1.0 if (k > 0.14 and k < 0.52) or (player.move_kind == &"vault_flip" and k > 0.3) else 0.0
		elif player.state == Player.St.VAULT and a.side > 0.0 and player.move_kind in [&"vault_stand", &"vault_drop"]:
			want = 1.0 if k > 0.1 and k < 0.5 else 0.0
		elif player.state == Player.St.CLIMB and player.move_kind != &"turn":
			# both hands on the edge: until he is up, or from the moment he goes down
			want = 1.0 if (k < 0.55 if player.move_kind != &"lower" else k > 0.35) else 0.0
		# the supporting hand goes onto the edge first and then trails on the surface beside the hip
		var support: bool = a.side > 0.0 and ((player.state == Player.St.VAULT and player.move_kind == &"vault" and k > 0.3) or player.state == Player.St.BOXSLIDE)
		if support:
			want = 1.0
		var on_bar := player.state == Player.St.SWING
		if on_bar:
			want = 1.0
		if player.state == Player.St.HANG and player.state_time > 0.14:
			_hang_grip(sk, a, xf, inv, dt)
			a.w = 0.0
			continue
		a.erase("edge")
		a.w = move_toward(a.w, want, dt * (20.0 if on_bar else 9.0))
		if a.w <= 0.001:
			continue
		var hand := sk.get_bone_global_pose(a.foot)
		var left := Vector3.UP.cross(player.heading)
		var target := player.vault_plant + left * (0.24 * float(a.side)) + Vector3(0, 0.055, 0)
		if support or (a.side > 0.0 and bool(a.get("trail", false)) and player.state != Player.St.VAULT):
			a.trail = true
			var body := xf.origin
			var behind := maxf((player.vault_plant - body).dot(player.heading), -0.22)
			target = body + player.heading * behind + left * 0.34
			target.y = (player.vault_plant.y if player.state == Player.St.VAULT else body.y) + 0.055
			if player.state == Player.St.BOXSLIDE:
				var g := player._ray(target + Vector3(0, 0.3, 0), target - Vector3(0, 0.25, 0))
				if not g.is_empty():
					target.y = (g.position as Vector3).y + 0.055
			else:
				target.y = player.mount_top + 0.055 if player.state == Player.St.VAULT else target.y
				if player.state != Player.St.VAULT:
					target = xf * hand.origin
		else:
			a.trail = false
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


## Hanging: the clip's hand is moved by the difference between the edge it was made for and the real one.
func _hang_grip(sk: Skeleton3D, a: Dictionary, xf: Transform3D, inv: Transform3D, dt: float) -> void:
	var side := float(a.side)
	var hand := sk.get_bone_global_pose(a.foot)
	var left := Vector3.UP.cross(player.heading)
	var made_for := player.global_position + player.heading * Player.HANG_BACK + Vector3(0, Player.HANG_DROP, 0) + left * (0.24 * side)
	var edge := player.hang_hand(side)
	var off := (edge - made_for) if edge.is_finite() else Vector3.ZERO
	a.edge = (a.get("edge", Vector3.ZERO) as Vector3).lerp(off, 1.0 - exp(-18.0 * dt))
	if (a.edge as Vector3).length() > 0.003:
		_two_bone(sk, a, inv * (xf * hand.origin + a.edge), hand.basis)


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
