class_name Player
extends CharacterBody3D
## Physical parkour controller.
##
## Design (see docs/MOVEMENT.md): real units and real gravity. On the ground the character is a runner with a
## heading and a speed (no ice-skating): speed follows the measured sprint curve a = MAC * (1 - v / v_target),
## turning is limited by lateral grip, hard direction changes are a braking "cut". In the air nothing can be
## steered; flips carry angular momentum that is set at take-off and the spin rate follows the tuck
## (moment of inertia). Landings are judged by impact speed, body angle and the landing technique you chose.
## Blade strikes and kicks are overlays that never change the movement state.

signal state_changed(state: StringName)
signal trick_event(text: String, quality: int)
signal landed(impact_speed: float, kind: StringName)
signal hit_landed(target: Node, info: Dictionary)
signal took_damage(amount: float, health: float)
signal respawned()
signal marker_changed(pos: Vector3)
signal phone_opened()
signal phone_closed()

enum St { GROUND, AIR, SLIDE, ROLL, WALLRUN, HANG, CLIMB, VAULT, BAIL, GETUP, SWING, FINISH }
const STATE_NAMES: Array[StringName] = [&"ground", &"air", &"slide", &"roll", &"wallrun", &"hang", &"climb", &"vault", &"bail", &"getup", &"swing", &"finish"]
const Q_INFO := 0
const Q_CLEAN := 1
const Q_SKETCHY := 2
const Q_BAIL := 3

@export_group("Running")
## Top speed with the stick fully pushed, no sprint (m/s).
@export var run_speed := 5.6
## Maximum sprint speed (m/s). Trained sprinters reach 8-9 m/s.
@export var sprint_speed := 9.0
## Maximum acceleration from standstill (m/s^2). Measured sprint profiles give 9-10.6.
@export var max_accel := 10.5
## Deceleration when the stick is released (m/s^2).
@export var stop_decel := 7.0
## Deceleration while braking against the run direction (m/s^2).
@export var brake_decel := 10.5
## Slowing down to a lower target speed (m/s^2).
@export var coast_decel := 3.5
## Lateral grip: maximum sideways acceleration while turning (m/s^2). Turn rate = lat_accel / speed.
@export var lat_accel := 10.5
## How much speed a hard turn costs (fraction of the lateral load).
@export var turn_bleed := 0.16

@export_group("Jumping")
@export var gravity := 9.81
## Vertical take-off speed (m/s). 3.25 lifts the centre of mass 0.54 m.
@export var jump_speed := 3.25
@export var coyote_time := 0.10
@export var jump_buffer := 0.13
## Tiny air steering (m/s^2). Real value is zero; this is only a comfort assist.
@export var air_steer := 1.0

@export_group("Tricks")
## Layout-equivalent spin given by a perfectly timed flip (rad/s).
@export var flip_spin := 3.6
## Spin multipliers = layout inertia / pose inertia (14 kg m^2 layout, 4 kg m^2 tuck).
@export var ratio_open := 1.5
@export var ratio_tuck := 3.5
@export var ratio_kick := 1.25
@export var twist_rate := 5.5

@export_group("Landing")
@export var land_soft := 4.5
@export var land_stumble := 7.8
@export var land_bail := 10.0
@export var roll_clean := 11.0
@export var roll_bail := 13.5
@export var precision_max_impact := 6.5
@export var precision_max_speed := 6.5

@export_group("Health")
@export var max_health := 100.0

# ---- public read-only state (see docs/ARCHITECTURE.md) ----
var health := 100.0
var state_name: StringName = &"ground"
var hspeed := 0.0
var tuck := 0.0
var spin_speed := 0.0
var flip_window := 0.0
var airborne := false
var slowmo := false
var weapon_name: StringName = &"sword"
var last_input_device: StringName = &"kbm"

# ---- movement state ----
var state: St = St.GROUND
var state_time := 0.0
var heading := Vector3(0, 0, -1)
var speed := 0.0
var skidding := false
var wish_dir := Vector3.ZERO
var wish_mag := 0.0
var sprint_in := 0.0
var hands_held := false
var exertion := 0.0

var _jump_buf := 0.0
var _slide_buf := 0.0
var _coyote := 0.0
var _air_time := 0.0
var _since_takeoff := 99.0
var _last_wall_normal := Vector3.ZERO
var _wall_kick_lock := 0.0
var _wallrun_lock := 0.0
var _grab_lock := 0.0
var _land_lock := 0.0
var _slide_stand_blocked := false

# tricks
var flip_active := false
var flip_kind: StringName = &""       # front, back, side_l, side_r
var flip_angle := 0.0                 # radians rotated so far (signed, see flip_axis_local)
var flip_axis_local := Vector3.RIGHT  # rotation axis in the body frame
var flip_L := 0.0                     # layout-equivalent spin (rad/s), conserved while airborne
var twist_angle := 0.0
var twist_vel := 0.0
var kick_out := 0.0                   # >0 while the legs are extended in a flip
var dive_kick := 0.0                  # >0 while dive kicking

# wall run / hang / scripted moves
var wall_normal := Vector3.ZERO
var kick_side := 1                    # wall kick: +1 wall on the left, -1 on the right
var wall_side := 0                    # +1 wall on the left, -1 wall on the right
var _ledge := {}
var _move_from := Vector3.ZERO
var _move_ctrl := Vector3.ZERO
var _move_to := Vector3.ZERO
var _move_time := 0.0
var _move_dur := 0.5
var _move_exit_vel := Vector3.ZERO
var _move_exit_state: St = St.AIR
var move_kind: StringName = &""       # vault, vault_kong, vault_step, vault_onto, climb, climb_fast

# combat overlays
var weapon_drawn := false

# flip phone (menu)
enum Ph { AWAY, WAIT, OUT, HOLD, IN }
var phone_state: Ph = Ph.AWAY
var phone_time := 0.0
var phone_active: bool:
	get: return phone_state != Ph.AWAY
var phone_node: Node3D:
	get: return visual.get(&"phone") if visual != null else null
const PHONE_TIME := 0.9

var blade_time := -1.0                # >=0 while a strike is running
var blade_dur := 0.45
var blade_index := 0
var kick_time := -1.0
var kick_dur := 0.45
var _blade_hit_ids := {}
var _kick_hit_ids := {}
var _sheath_timer := 0.0
var _combo_timer := 0.0
var _blade_prev := Vector3.ZERO

var spawn_transform := Transform3D.IDENTITY
var marker_transform := Transform3D.IDENTITY
var has_marker := false

var _cam: Node = null
var _capsule: CapsuleShape3D
var _shape_node: CollisionShape3D
var _cap_h := 1.8
var _cap_y := 0.9
var _query_shape := CapsuleShape3D.new()
var _sphere := SphereShape3D.new()
var visual: Node3D = null

const CAP_R := 0.30


func _ready() -> void:
	add_to_group(&"player")
	collision_layer = 2
	collision_mask = 1
	floor_snap_length = 0.35
	floor_max_angle = deg_to_rad(46.0)
	floor_constant_speed = true
	floor_stop_on_slope = true
	floor_block_on_wall = true
	max_slides = 5
	safe_margin = 0.002
	_shape_node = get_node_or_null(^"CollisionShape3D")
	if _shape_node == null:
		_shape_node = CollisionShape3D.new()
		_shape_node.name = "CollisionShape3D"
		add_child(_shape_node)
	_capsule = CapsuleShape3D.new()
	_capsule.radius = CAP_R
	_capsule.height = 1.8
	_shape_node.shape = _capsule
	_shape_node.position = Vector3(0, 0.9, 0)
	visual = get_node_or_null(^"Visual")
	health = max_health
	spawn_transform = global_transform
	var f := -global_transform.basis.z
	f.y = 0.0
	if f.length() > 0.01:
		heading = f.normalized()
	global_rotation = Vector3.ZERO
	spawn_transform = Transform3D(Basis.IDENTITY, global_position)
	_spawn_heading = heading
	process_physics_priority = -10

var _spawn_heading := Vector3(0, 0, -1)
var _marker_heading := Vector3(0, 0, -1)


func get_facing_dir() -> Vector3:
	return heading


func get_com_position() -> Vector3:
	return global_position + Vector3(0, 1.0, 0)


func _cam_basis() -> Basis:
	if _cam == null or not is_instance_valid(_cam):
		_cam = get_tree().get_first_node_in_group(&"camera_rig")
	if _cam != null and _cam.has_method(&"get_flat_basis"):
		return _cam.call(&"get_flat_basis")
	return Basis.IDENTITY


func _input(event: InputEvent) -> void:
	if event is InputEventJoypadButton or (event is InputEventJoypadMotion and absf(event.axis_value) > 0.5):
		last_input_device = &"gamepad"
	elif event is InputEventKey or event is InputEventMouseButton or event is InputEventMouseMotion:
		last_input_device = &"kbm"


# --------------------------------------------------------------------------------------------------
# main loop
# --------------------------------------------------------------------------------------------------
func _physics_process(dt: float) -> void:
	_read_input(dt)
	state_time += dt
	match state:
		St.GROUND: _st_ground(dt)
		St.AIR: _st_air(dt)
		St.SLIDE: _st_slide(dt)
		St.ROLL: _st_roll(dt)
		St.WALLRUN: _st_wallrun(dt)
		St.HANG: _st_hang(dt)
		St.CLIMB, St.VAULT: _st_scripted(dt)
		St.BAIL: _st_bail(dt)
		St.GETUP: _st_getup(dt)
		St.SWING: _st_swing(dt)
		St.FINISH: _st_finish(dt)
	if is_on_floor() and state != St.AIR:
		_floor_y = global_position.y
	_update_capsule(dt)
	_update_combat(dt)
	_update_drop_target()
	hspeed = Vector2(velocity.x, velocity.z).length()
	airborne = state == St.AIR or state == St.WALLRUN or state == St.SWING
	flip_window = clampf(1.0 - (_since_takeoff - 0.12) / 0.4, 0.0, 1.0) if (state == St.AIR and not flip_active) else 0.0
	# exertion: rises with sprinting and hard moves, recovers slowly (drives breathing sounds)
	var load := clampf((hspeed - 5.0) / 4.0, 0.0, 1.0)
	exertion = move_toward(exertion, load, dt * (0.12 if load > exertion else 0.06))
	if global_position.y < -30.0:
		respawn()


func _read_input(dt: float) -> void:
	if phone_state != Ph.AWAY:
		# the phone has the player's attention: no movement input, run out to a stop
		wish_dir = Vector3.ZERO
		wish_mag = 0.0
		sprint_in = 0.0
		hands_held = false
		_jump_buf = 0.0
		_slide_buf = 0.0
		_update_phone(dt)
		return
	var iv := Input.get_vector(&"move_left", &"move_right", &"move_forward", &"move_back", 0.15)
	var b := _cam_basis()
	var w := b * Vector3(iv.x, 0.0, iv.y)
	w.y = 0.0
	wish_mag = minf(iv.length(), 1.0)
	wish_dir = w.normalized() if w.length() > 0.001 else Vector3.ZERO
	if wish_dir == Vector3.ZERO:
		wish_mag = 0.0
	sprint_in = Input.get_action_strength(&"sprint")
	hands_held = Input.is_action_pressed(&"hands")
	_jump_buf = maxf(_jump_buf - dt, 0.0)
	_slide_buf = maxf(_slide_buf - dt, 0.0)
	_wall_kick_lock = maxf(_wall_kick_lock - dt, 0.0)
	_wallrun_lock = maxf(_wallrun_lock - dt, 0.0)
	_grab_lock = maxf(_grab_lock - dt, 0.0)
	_land_lock = maxf(_land_lock - dt, 0.0)
	if Input.is_action_just_pressed(&"jump"):
		_jump_buf = jump_buffer
	if Input.is_action_just_pressed(&"slide"):
		_slide_buf = 0.28
	if Input.is_action_just_pressed(&"respawn"):
		respawn()
	if Input.is_action_just_pressed(&"marker_set"):
		set_marker()
	if Input.is_action_just_pressed(&"marker_go"):
		goto_marker()
	if Input.is_action_just_pressed(&"slowmo"):
		slowmo = not slowmo
		Engine.time_scale = 0.4 if slowmo else 1.0
	if Input.is_action_just_pressed(&"weapon_swap"):
		var all: Array[StringName] = [&"sword", &"knife"]
		if visual != null and visual.has_method(&"available_weapons") and not (visual.call(&"available_weapons") as Array).is_empty():
			all = visual.call(&"available_weapons")
		weapon_name = all[(all.find(weapon_name) + 1) % all.size()]
		trick_event.emit("Weapon: %s" % String(weapon_name).capitalize(), Q_INFO)
	if Input.is_action_just_pressed(&"blade"):
		_start_blade()
	if Input.is_action_just_pressed(&"kick"):
		_start_kick()
	if Input.is_action_just_pressed(&"flip"):
		_flip_pressed()


func set_phone(open: bool) -> void:
	if open:
		if phone_state == Ph.AWAY or phone_state == Ph.IN:
			phone_state = Ph.WAIT
			phone_time = 0.0
	elif phone_state == Ph.WAIT:
		phone_state = Ph.AWAY
		phone_closed.emit()
	elif phone_state == Ph.HOLD or phone_state == Ph.OUT:
		phone_state = Ph.IN
		phone_time = 0.0
		if visual != null:
			visual.call(&"on_event", &"phone_away")


## Game start: the phone is already in the hand with the menu on it.
func set_phone_immediately() -> void:
	phone_state = Ph.HOLD
	phone_time = 0.0
	if visual != null:
		visual.call(&"on_event", &"phone_hold")
	phone_opened.emit.call_deferred()


func _update_phone(dt: float) -> void:
	phone_time += dt
	match phone_state:
		Ph.WAIT:
			# finish what the body is doing first (landing, hanging, getting up)
			if state == St.SWING:
				_bar_release(false)
			elif state == St.HANG:
				_start_climb(_ledge, false)
			elif state == St.GROUND and speed < 0.4:
				weapon_drawn = false
				phone_state = Ph.OUT
				phone_time = 0.0
				if visual != null:
					visual.call(&"on_event", &"phone_out")
		Ph.OUT:
			if phone_time >= PHONE_TIME:
				phone_state = Ph.HOLD
				phone_opened.emit()
		Ph.IN:
			if phone_time >= PHONE_TIME:
				phone_state = Ph.AWAY
				phone_closed.emit()


func get_phone_screen_transform() -> Transform3D:
	if visual != null and visual.has_method(&"get_phone_screen_transform"):
		return visual.call(&"get_phone_screen_transform")
	return Transform3D(Basis(Vector3.UP, atan2(-heading.x, -heading.z)), global_position + Vector3(0, 1.5, 0) + heading * 0.33)


func _set_state(s: St) -> void:
	if s == state:
		return
	if s == St.AIR:
		# height he came from; a vault counts from the ground before it
		support_y = _floor_y if state == St.VAULT else global_position.y
	elif s != St.VAULT:
		drop_move = &""
	state = s
	state_time = 0.0
	state_name = STATE_NAMES[s]
	state_changed.emit(state_name)


func _stick_curve(m: float) -> float:
	# gentle curve: small tilt = walk, full tilt = run
	return clampf(pow(m, 1.35), 0.0, 1.0)


# --------------------------------------------------------------------------------------------------
# GROUND
# --------------------------------------------------------------------------------------------------
func _st_ground(dt: float) -> void:
	skidding = false
	var top := lerpf(run_speed, sprint_speed, sprint_in)
	var v_target := top * _stick_curve(wish_mag)
	_stumble_time = maxf(_stumble_time - dt, 0.0)
	if _stumble_time > 0.0:
		v_target = minf(v_target, 2.2)
	if wish_mag > 0.0:
		var ang := heading.signed_angle_to(wish_dir, Vector3.UP)
		if speed < 1.3:
			# standing or creeping: turn on the spot
			var r := clampf(ang, -11.0 * dt, 11.0 * dt)
			heading = heading.rotated(Vector3.UP, r).normalized()
			if absf(ang) < deg_to_rad(100.0):
				speed += max_accel * (1.0 - speed / maxf(v_target, 0.1)) * dt
			else:
				speed = move_toward(speed, 0.0, brake_decel * dt)
		else:
			var w_max := lat_accel / maxf(speed, 2.2)
			var step := clampf(ang, -w_max * dt, w_max * dt)
			heading = heading.rotated(Vector3.UP, step).normalized()
			var lat := absf(step) / dt * speed
			speed -= lat * turn_bleed * dt
			if absf(ang) > deg_to_rad(70.0):
				# planted cut / braking against the run
				speed = move_toward(speed, 0.0, brake_decel * dt)
				skidding = speed > 3.0
			elif speed < v_target:
				speed += max_accel * (1.0 - speed / maxf(v_target, 0.1)) * dt
			else:
				speed = move_toward(speed, v_target, coast_decel * dt)
	else:
		speed = move_toward(speed, 0.0, stop_decel * dt)
	# slope: gravity along the running direction
	if is_on_floor():
		var n := get_floor_normal()
		if n.y < 0.999:
			var g_along := (Vector3.DOWN * gravity).slide(n).dot(heading)
			if speed > 0.2 or g_along > 2.0:
				speed += g_along * 0.8 * dt
	speed = clampf(speed, 0.0, 14.0)

	# --- actions ---
	if _try_step_up():
		pass
	if hands_held and speed > 1.8 and _try_vault():
		return
	if _slide_buf > 0.0 and is_on_floor():
		_slide_buf = 0.0
		if speed >= 3.5:
			_enter_slide()
		else:
			_enter_roll(false)
		return
	if _jump_buf > 0.0 and (is_on_floor() or _coyote > 0.0):
		_do_jump()
		return

	velocity = heading * speed
	velocity.y = 0.0 if is_on_floor() else velocity.y - gravity * dt
	move_and_slide()
	_after_ground_move(dt)
	if is_on_floor():
		_coyote = coyote_time
	else:
		_coyote -= dt
		if _coyote <= 0.0:
			# ran off an edge
			velocity = heading * speed + Vector3(0, minf(velocity.y, 0.0), 0)
			_enter_air(false)


func _after_ground_move(_dt: float) -> void:
	var hv := Vector3(velocity.x, 0.0, velocity.z)
	var real := hv.length()
	if get_slide_collision_count() > 0 and is_on_wall():
		# ran into something: lose the speed that went into the wall, follow the wall
		if real > 0.6:
			heading = hv.normalized()
		speed = minf(speed, real)
	else:
		speed = minf(speed, real + 0.5) if real < speed - 1.0 else speed


func _do_jump() -> void:
	_jump_buf = 0.0
	_coyote = 0.0
	velocity = heading * speed * 0.97 + Vector3(0, jump_speed, 0)
	_enter_air(true)
	_sfx(&"jump")
	_sfx(&"effort_jump")


func _enter_air(from_jump: bool) -> void:
	_set_state(St.AIR)
	_air_time = 0.0
	_since_takeoff = 0.0
	_fresh_tuck = false
	flip_active = false
	flip_angle = 0.0
	flip_L = 0.0
	twist_angle = 0.0
	twist_vel = 0.0
	kick_out = 0.0
	dive_kick = 0.0
	_last_wall_normal = Vector3.ZERO
	if from_jump and visual != null:
		visual.call(&"on_event", &"jump")


func _try_step_up() -> bool:
	# walk up small steps (kerbs, thresholds) instead of stopping dead
	if speed < 0.5 or not is_on_floor():
		return false
	var motion := heading * maxf(speed * 0.05, 0.08)
	if not test_move(global_transform, motion):
		return false
	var up := Vector3(0, 0.32, 0)
	if test_move(global_transform, up):
		return false
	var t := global_transform.translated(up)
	if test_move(t, motion):
		return false
	var t2 := t.translated(motion)
	var col := KinematicCollision3D.new()
	if test_move(t2, Vector3(0, -0.34, 0), col):
		if col.get_normal().y > 0.7:
			global_position = t2.origin + col.get_travel()
			return true
	return false


# --------------------------------------------------------------------------------------------------
# AIR
# --------------------------------------------------------------------------------------------------
func _st_air(dt: float) -> void:
	_air_time += dt
	_since_takeoff += dt
	if drop_move != &"":
		_st_drop(dt)
		return
	velocity.y -= gravity * dt
	if wish_mag > 0.0 and air_steer > 0.0:
		var hv := Vector3(velocity.x, 0.0, velocity.z)
		var cap := maxf(hv.length(), 2.0)
		hv += wish_dir * air_steer * dt
		if hv.length() > cap:
			hv = hv.normalized() * cap
		velocity.x = hv.x
		velocity.z = hv.z

	# --- tuck / flip / twist physics ---
	if sprint_in < 0.1:
		_fresh_tuck = true
	var tuck_target := 0.0
	if flip_active:
		tuck_target = maxf(sprint_in if _fresh_tuck else 0.0, 1.0 if Input.is_action_pressed(&"flip") else 0.0)
	elif _fresh_tuck:
		tuck_target = sprint_in
	tuck = move_toward(tuck, tuck_target, 7.0 * dt)
	kick_out = maxf(kick_out - dt, 0.0)
	dive_kick = maxf(dive_kick - dt, 0.0)
	if flip_active:
		var ratio := lerpf(ratio_open, ratio_tuck, tuck)
		if kick_out > 0.0:
			ratio = ratio_kick
		spin_speed = flip_L * ratio
		# small landing assist: once opened up and nearly upright, the spin is checked like a gymnast spotting the floor
		var turns_now := flip_angle / TAU
		var near := roundf(turns_now)
		if near >= 1.0 and tuck < 0.25 and velocity.y < 0.0:
			var err := (near - turns_now) * 360.0
			if absf(err) < 32.0:
				spin_speed = clampf(deg_to_rad(err) * 7.0, -2.0, spin_speed)
		flip_angle += spin_speed * dt
	else:
		spin_speed = 0.0
	var tw := Input.get_action_strength(&"twist_right") - Input.get_action_strength(&"twist_left")
	if Input.is_action_pressed(&"twist_mod"):
		tw += Input.get_axis(&"move_left", &"move_right")
	tw = clampf(tw, -1.0, 1.0)
	if absf(tw) > 0.1:
		twist_vel = move_toward(twist_vel, -tw * twist_rate * (1.0 + 0.8 * tuck), 34.0 * dt)
	else:
		twist_vel = move_toward(twist_vel, 0.0, 14.0 * dt)
	twist_angle += twist_vel * dt

	# --- bars, walls, ledges ---
	if _try_bar():
		return
	if _check_air_contacts():
		return

	var pre_vy := velocity.y
	var pre_h := Vector3(velocity.x, 0.0, velocity.z)
	move_and_slide()
	if is_on_floor() and _land_lock <= 0.0:
		_land(-pre_vy, pre_h)
	elif is_on_ceiling() and velocity.y > 0.0:
		velocity.y = 0.0


func _flip_pressed() -> void:
	match state:
		St.GROUND:
			if is_on_floor() or _coyote > 0.0:
				_do_jump()
				_start_flip(1.0)
		St.SLIDE:
			_exit_slide_to_air()
			_start_flip(0.85)
		St.AIR:
			if not flip_active:
				var p := lerpf(1.0, 0.5, clampf((_since_takeoff - 0.12) / 0.4, 0.0, 1.0))
				_start_flip(p)
		St.SWING:
			_bar_release(true)
		St.WALLRUN:
			_wall_jump_off(true)
			_start_flip(1.0)
		St.HANG:
			# flip off the wall
			velocity = wall_normal * 2.6 + Vector3(0, 2.9, 0)
			heading = -wall_normal
			_grab_lock = 0.5
			_enter_air(true)
			_start_flip(1.0, &"back")
		_:
			pass


func _start_flip(power: float, force_kind: StringName = &"") -> void:
	var kind := force_kind
	if kind == &"":
		kind = &"back"
		if wish_mag > 0.3:
			var f := wish_dir.dot(heading)
			var right := heading.cross(Vector3.UP)
			var s := wish_dir.dot(right)
			if absf(f) >= absf(s):
				kind = &"front" if f > 0.0 else &"back"
			else:
				kind = &"side_r" if s > 0.0 else &"side_l"
	flip_kind = kind
	flip_active = true
	flip_angle = 0.0
	flip_L = flip_spin * power
	# body frame: +Z forward, +X left (Godot model convention with the model facing +Z)
	match kind:
		&"front": flip_axis_local = Vector3(1, 0, 0)
		&"back": flip_axis_local = Vector3(-1, 0, 0)
		&"side_l": flip_axis_local = Vector3(0, 0, -1)
		&"side_r": flip_axis_local = Vector3(0, 0, 1)
	if power < 0.75:
		trick_event.emit("Late flip (%d%%)" % int(power * 100.0), Q_INFO)
	_sfx(&"whoosh_light")


func _flip_name(rot: int) -> String:
	var base := "Flip"
	match flip_kind:
		&"front": base = "Front flip"
		&"back": base = "Back flip"
		&"side_l": base = "Side flip left"
		&"side_r": base = "Side flip right"
	var pre := ""
	if rot == 2:
		pre = "Double "
	elif rot >= 3:
		pre = "Triple "
	return (pre + base) if pre == "" else (pre + base.to_lower())


## Names used by freerunners for single flips with twist; anything else gets its degrees.
func _twist_flip_name(rot: int, halves: int) -> String:
	const NAMES := {
		"front1": "Barani", "front2": "Front full", "front3": "Rudi", "front4": "Front double full",
		"back1": "Back half", "back2": "Back full", "back3": "Back full and a half", "back4": "Double full",
		"side_l1": "Side half left", "side_l2": "Cork left", "side_r1": "Side half right", "side_r2": "Cork right",
	}
	var key := "%s%d" % [flip_kind, halves]
	if rot == 1 and NAMES.has(key):
		return NAMES[key]
	return "%s %d" % [_flip_name(rot), halves * 180]


func _check_air_contacts() -> bool:
	var hv := Vector3(velocity.x, 0.0, velocity.z)
	var hs := hv.length()
	var move_dir := hv / hs if hs > 0.5 else heading
	# ledge grab / pop-up with the hands
	if hands_held and _grab_lock <= 0.0 and velocity.y < 3.6 and not flip_active:
		var led := _probe_ledge(move_dir, 0.62, 2.45)
		if led.is_empty() and hs < 2.0:
			led = _probe_ledge(heading, 0.62, 2.45)
		if not led.is_empty():
			var h: float = led.height
			if h >= 1.25 and h <= 2.3:
				if h + _feet_clearance() < HANG_DROP + 0.08:
					# too low to hang from: pull straight up
					_start_climb(led, true)
					return true
				if velocity.y < -7.5:
					_grab_lock = 0.6
					trick_event.emit("Missed grab - too fast", Q_SKETCHY)
				else:
					_enter_hang(led)
					return true
			elif h >= 0.25 and h < 1.25:
				# fast enough: flow straight over it instead of stopping on top
				if hs >= 3.5:
					var was_heading := heading
					heading = move_dir
					speed = hs
					if _try_vault():
						return true
					heading = was_heading
				_start_climb(led, true)
				return true
	# wall kick (tic-tac / vertical wall step) on jump
	if _jump_buf > 0.0 and _wall_kick_lock <= 0.0:
		var wl := _probe_wall(move_dir, 0.78)
		if not wl.is_empty():
			var n: Vector3 = wl.normal
			if _last_wall_normal == Vector3.ZERO or n.dot(_last_wall_normal) < 0.8:
				_jump_buf = 0.0
				_wall_kick(n)
				return false
	# wall run with the hands button
	if hands_held and _wallrun_lock <= 0.0 and hs >= 4.0 and velocity.y > -4.5 and not flip_active and _air_time > 0.08:
		var right := move_dir.cross(Vector3.UP)
		for side: float in [1.0, -1.0]:
			var wl2 := _ray(get_com_position(), get_com_position() + (right * side + move_dir * 0.25).normalized() * 1.1)
			if wl2.is_empty():
				continue
			var n2: Vector3 = wl2.normal
			if absf(n2.y) > 0.25:
				continue
			n2 = Vector3(n2.x, 0.0, n2.z).normalized()
			var into := -hv.dot(n2)
			var tang := hv + n2 * into
			if tang.length() < 3.8 or into < -0.5:
				continue
			if absf(atan2(into, tang.length())) > deg_to_rad(52.0):
				continue
			if _feet_clearance() < 0.45:
				continue
			_enter_wallrun(n2, tang)
			return true
	return false


func _wall_kick(n: Vector3) -> void:
	var hv := Vector3(velocity.x, 0.0, velocity.z)
	var into := -hv.dot(n)
	var tang := hv + n * into
	var ang := atan2(maxf(into, 0.0), tang.length())
	_last_wall_normal = n
	kick_side = 1 if n.dot(heading.cross(Vector3.UP)) > 0.0 else -1
	_wall_kick_lock = 0.25
	_since_takeoff = 0.0
	if ang > deg_to_rad(50.0):
		# vertical wall step: the wall adds about 0.7 m of height, best at an intermediate approach speed
		var eff := maxf(exp(-pow((into - 4.0) / 2.8, 2.0)), 0.25)
		var vy := maxf(velocity.y, 0.0)
		velocity.y = sqrt(vy * vy + 2.0 * gravity * 0.75 * eff)
		var keep := tang * 0.4 - n * 0.35
		velocity.x = keep.x
		velocity.z = keep.z
		heading = -n
		trick_event.emit("Wall step", Q_INFO)
		if visual != null:
			visual.call(&"on_event", &"wall_step")
		_sfx(&"wall_step")
	else:
		var out := tang * 0.97 + n * 2.6
		velocity.x = out.x
		velocity.z = out.z
		velocity.y = minf(maxf(velocity.y, 0.0) + 2.4, 3.6)
		if out.length() > 0.5:
			heading = out.normalized()
		trick_event.emit("Tic-tac", Q_INFO)
		if visual != null:
			visual.call(&"on_event", &"wall_jump")
		_sfx(&"wall_step")
	_sfx(&"effort_jump")


# --------------------------------------------------------------------------------------------------
# SWING: a pendulum. The body hangs BAR_L below the bar; speed comes in as angular velocity and goes out again.
# --------------------------------------------------------------------------------------------------
const BAR_L := 1.04        # bar to centre of mass, arms stretched
## How hard the legs can pump (rad/s^2). Only pumping in rhythm builds up a big swing.
@export var swing_pump := 2.8
## Grip limit: faster than this the hands would be torn off, so the catch brakes you down to it (rad/s).
@export var swing_max := 6.0
var bar_point := Vector3.ZERO
var swing_angle := 0.0     # 0 = hanging straight down, + = feet in front
var swing_vel := 0.0
var _bar_len := BAR_L
var _swing_turns := 0.0


func _try_bar() -> bool:
	if not hands_held or _grab_lock > 0.0:
		return false
	# after a flip the bar can be caught again once the body is nearly upright
	var turns := flip_angle / TAU
	if flip_active and (turns < 0.6 or absf(turns - roundf(turns)) > 0.17):
		return false
	var com := get_com_position()
	for b: Node in get_tree().get_nodes_in_group(&"swing_bar"):
		var bar := b as SwingBar
		if bar == null or bar.global_position.distance_squared_to(global_position) > 25.0:
			continue
		var pt := bar.closest(com)
		var off := com - pt
		if off.y > -0.45 or off.y < -1.5:
			continue
		var ax := bar.axis()
		var flat := off - ax * off.dot(ax)
		if absf(off.dot(ax)) > 0.35 or flat.length() > 1.42:
			continue
		var hv := Vector3(velocity.x, 0.0, velocity.z)
		var dir := ax.cross(Vector3.UP).normalized()
		if dir.dot(hv if hv.length() > 0.6 else heading) < 0.0:
			dir = -dir
		# reach a little ahead, but do not grab a bar that is already behind
		if flat.dot(dir) > 0.55:
			continue
		var regrab := flip_active
		heading = dir
		bar_point = pt
		_bar_len = flat.length()
		swing_angle = atan2(flat.dot(dir), -flat.y)
		var tangent := dir * cos(swing_angle) + Vector3.UP * sin(swing_angle)
		swing_vel = clampf(velocity.dot(tangent) / BAR_L, -swing_max, swing_max)
		_swing_turns = 0.0
		flip_active = false
		flip_angle = 0.0
		twist_angle = 0.0
		twist_vel = 0.0
		tuck = 0.0
		spin_speed = 0.0
		speed = 0.0
		weapon_drawn = false
		_last_wall_normal = Vector3.ZERO
		_set_state(St.SWING)
		trick_event.emit("Flip to bar" if regrab else "Bar catch", Q_CLEAN if regrab else Q_INFO)
		_sfx(&"grab")
		return true
	return false


func _st_swing(dt: float) -> void:
	var along := wish_dir.dot(heading) * wish_mag
	swing_vel += (-gravity / BAR_L * sin(swing_angle) + along * swing_pump - swing_vel * (0.10 if wish_mag > 0.1 else 0.3)) * dt
	swing_vel = clampf(swing_vel, -7.5, 7.5)
	_bar_len = move_toward(_bar_len, BAR_L, 2.5 * dt)
	var next := swing_angle + swing_vel * dt
	var com := bar_point + (heading * sin(next) - Vector3.UP * cos(next)) * _bar_len
	var hit := move_and_collide(com - Vector3.UP - global_position)
	var tangent := heading * cos(next) + Vector3.UP * sin(next)
	velocity = tangent * swing_vel * BAR_L
	if hit != null:
		swing_vel *= -0.25
		if global_position.distance_to(com - Vector3.UP) > 0.45:
			_bar_release(false)
			return
	else:
		swing_angle = next
		_swing_turns += swing_vel * dt
		if absf(_swing_turns) > TAU:
			_swing_turns = 0.0
			trick_event.emit("Giant", Q_CLEAN)
	if _jump_buf > 0.0:
		_jump_buf = 0.0
		_bar_release(false)
	elif _slide_buf > 0.0:
		_slide_buf = 0.0
		_bar_release(false)
		velocity *= 0.5


func _bar_release(with_flip: bool) -> void:
	var ang := wrapf(swing_angle, -PI, PI)
	if swing_vel < 0.0:
		# letting go on the way back: half turn, so he always flies forwards
		heading = -heading
		ang = -ang
		swing_vel = -swing_vel
	var tangent := heading * cos(ang) + Vector3.UP * sin(ang)
	velocity = tangent * swing_vel * BAR_L * 1.05 + Vector3(0, 0.5, 0)
	var power := clampf(0.55 + swing_vel * 0.09, 0.6, 1.1)
	_grab_lock = 0.32
	_enter_air(false)
	_air_time = 0.1
	release_angle = ang
	if with_flip:
		# the swing already turns the body backwards: the flip starts at that angle
		_start_flip(power, &"back")
		flip_angle = ang
		trick_event.emit("Flyaway", Q_INFO)
	elif swing_vel > 2.5:
		trick_event.emit("Lache", Q_CLEAN)
	_sfx(&"whoosh_light")

var release_angle := 0.0


# --------------------------------------------------------------------------------------------------
# LANDING
# --------------------------------------------------------------------------------------------------
func _land(impact: float, pre_h: Vector3) -> void:
	var hs := pre_h.length()
	var dir := pre_h / hs if hs > 0.3 else heading
	var kind: StringName = &"normal"
	var quality := Q_INFO
	var text := ""
	var had_flip := flip_active
	var rot := 0
	var upright_err := 0.0
	var tw_turns := 0
	var facing_err := 0.0
	# --- body orientation ---
	if had_flip:
		var turns := flip_angle / TAU
		rot = int(round(turns))
		upright_err = absf(turns - float(rot)) * 360.0
	if absf(twist_angle) > 0.2:
		var half := twist_angle / PI
		tw_turns = int(round(half))
		facing_err = absf(half - float(tw_turns)) * 180.0
	# apply the twist to the facing
	var new_heading := dir.rotated(Vector3.UP, twist_angle) if absf(twist_angle) > 0.2 else dir
	var backwards := (tw_turns % 2) != 0
	var bail := false
	var stumble := false
	if had_flip:
		if rot == 0 or upright_err >= 75.0:
			bail = true
		elif upright_err >= 35.0:
			stumble = true
		if spin_speed > 9.0 and upright_err > 20.0:
			stumble = true
	if facing_err > 55.0:
		stumble = true

	# --- technique vs impact ---
	var want_roll := _slide_buf > 0.0 or Input.is_action_pressed(&"slide")
	var want_precision := hands_held and wish_mag < 0.3 and not want_roll
	var keep := 1.0
	if bail:
		pass
	elif want_roll:
		kind = &"roll"
		if impact > roll_bail:
			bail = true
		elif impact > roll_clean:
			stumble = true
		keep = 0.92
	elif want_precision:
		kind = &"precision"
		if impact > land_bail:
			bail = true
		elif impact > precision_max_impact or hs > precision_max_speed:
			stumble = true
		keep = 0.0
	else:
		if impact > land_bail:
			bail = true
		elif impact > land_stumble:
			stumble = true
		elif impact > land_soft:
			kind = &"heavy"
			keep = lerpf(0.75, 0.4, (impact - land_soft) / (land_stumble - land_soft))

	var lift := _cap_y - _cap_h * 0.5
	if lift > 0.02:
		global_position.y += lift
		_cap_h = 1.8
		_cap_y = 0.9
		_capsule.height = 1.8
		_shape_node.position.y = 0.9
	_slide_buf = 0.0
	heading = new_heading
	if backwards and not bail:
		# landed facing backwards: turn around, lose speed
		keep *= 0.45
		heading = dir
	flip_active = false
	spin_speed = 0.0
	tuck = 0.0
	velocity.y = 0.0
	_coyote = coyote_time

	# --- trick name ---
	if had_flip and rot >= 1:
		text = _flip_name(rot)
		if tw_turns != 0:
			text = _twist_flip_name(rot, absi(tw_turns))
	elif tw_turns != 0:
		text = "%d spin" % (absi(tw_turns) * 180)

	if bail:
		var dmg := maxf(impact - 6.0, 0.0) * 7.0 + (12.0 if had_flip else 0.0)
		speed = hs * 0.6
		heading = dir
		_enter_bail(dmg)
		trick_event.emit((text + " - bail") if text != "" else "Bail", Q_BAIL)
		landed.emit(impact, &"bail")
		rumble(0.8, 1.0, 0.35)
		return
	if stumble:
		speed = hs * 0.4
		_set_state(St.GROUND)
		_stumble_time = 0.6
		if visual != null:
			visual.call(&"on_event", &"stumble")
		_sfx(&"stumble")
		trick_event.emit((text + " - sketchy") if text != "" else "Sketchy landing", Q_SKETCHY)
		landed.emit(impact, &"stumble")
		return

	quality = Q_CLEAN if upright_err < 20.0 and facing_err < 25.0 else Q_SKETCHY
	match kind:
		&"roll":
			speed = maxf(hs * keep, 2.6)
			_enter_roll(true)
			if text == "" and impact > land_soft:
				text = "Roll"
			elif text != "":
				text += " to roll"
		&"precision":
			speed = 0.0
			_set_state(St.GROUND)
			if visual != null:
				visual.call(&"on_event", &"land_precision")
			_sfx(&"land_stick")
			if text == "" and (impact > 3.0 or hs > 2.5):
				text = "Precision"
			elif text != "":
				text += " to precision"
		&"heavy":
			speed = hs * keep
			_set_state(St.GROUND)
			if visual != null:
				visual.call(&"on_event", &"land")
			_sfx(&"land_hard")
			_sfx(&"effort_land")
		_:
			speed = hs
			_set_state(St.GROUND)
			if visual != null:
				visual.call(&"on_event", &"land_light" if impact < 3.0 else &"land")
			_sfx(&"land_soft")
	if text != "":
		trick_event.emit(text, quality)
		if had_flip or tw_turns != 0:
			_sfx(&"trick_clean" if quality == Q_CLEAN else &"trick_sketchy")
	landed.emit(impact, kind)
	if impact > 4.0:
		rumble(0.2, clampf((impact - 3.0) / 7.0, 0.1, 0.8), 0.15)
	if impact > 3.0:
		_dust(clampf(impact / 7.0, 0.4, 1.3))
	if _cam != null and is_instance_valid(_cam) and _cam.has_method(&"shake") and impact > land_soft:
		_cam.call(&"shake", clampf((impact - land_soft) * 0.03, 0.02, 0.18), 0.25)

var _stumble_time := 0.0
var _hit_stop := 0.0
var _wall_miss := 0.0
var _fresh_tuck := false


# --------------------------------------------------------------------------------------------------
# SLIDE / ROLL
# --------------------------------------------------------------------------------------------------
func _enter_slide() -> void:
	_set_state(St.SLIDE)
	_sfx_loop(&"slide_loop", true)
	_dust(0.9)
	if visual != null:
		visual.call(&"on_event", &"slide")


func _st_slide(dt: float) -> void:
	# kinetic friction, mu about 0.45, plus gravity along the slope
	var decel := 0.45 * gravity
	if is_on_floor():
		var n := get_floor_normal()
		decel -= (Vector3.DOWN * gravity).slide(n).dot(heading)
	speed = maxf(speed - decel * dt, 0.0)
	if wish_mag > 0.0:
		var ang := heading.signed_angle_to(wish_dir, Vector3.UP)
		heading = heading.rotated(Vector3.UP, clampf(ang, -0.7 * dt, 0.7 * dt)).normalized()
	velocity = heading * speed
	velocity.y = 0.0 if is_on_floor() else velocity.y - gravity * dt
	move_and_slide()
	_after_ground_move(dt)
	_slide_sweep()
	if not is_on_floor():
		_coyote -= dt
		if _coyote <= 0.0:
			_sfx_loop(&"slide_loop", false)
			velocity = heading * speed + Vector3(0, minf(velocity.y, 0.0), 0)
			_enter_air(false)
			return
	else:
		_coyote = coyote_time
	if _jump_buf > 0.0 and _can_stand():
		_exit_slide_to_air()
		return
	var held := Input.is_action_pressed(&"slide")
	_slide_stand_blocked = not _can_stand()
	if _slide_stand_blocked:
		speed = maxf(speed, 1.2)  # keep crawling under the obstacle
	elif (not held and state_time > 0.25) or speed < 1.2:
		_sfx_loop(&"slide_loop", false)
		_set_state(St.GROUND)


func _exit_slide_to_air() -> void:
	_sfx_loop(&"slide_loop", false)
	_do_jump()


func _enter_roll(from_landing: bool) -> void:
	_set_state(St.ROLL)
	if not from_landing:
		speed = maxf(speed, 3.0)
	if visual != null:
		visual.call(&"on_event", &"roll")
	_sfx(&"roll")
	_dust(0.8)


func _st_roll(dt: float) -> void:
	var dur := 0.6
	if state_time > dur * 0.6:
		speed = move_toward(speed, minf(speed, run_speed), 2.0 * dt)
	velocity = heading * speed
	velocity.y = 0.0 if is_on_floor() else velocity.y - gravity * dt
	move_and_slide()
	_after_ground_move(dt)
	if state_time >= dur:
		if _can_stand():
			_set_state(St.GROUND)
		else:
			_enter_slide()


func _can_stand() -> bool:
	_query_shape.radius = CAP_R - 0.02
	_query_shape.height = 1.74
	var p := PhysicsShapeQueryParameters3D.new()
	p.shape = _query_shape
	p.transform = Transform3D(Basis.IDENTITY, global_position + Vector3(0, 0.93, 0))
	p.collision_mask = 1
	p.exclude = [get_rid()]
	return get_world_3d().direct_space_state.intersect_shape(p, 1).is_empty()


func _slide_sweep() -> void:
	if speed < 2.5:
		return
	for e in _enemies_in_sphere(global_position + heading * 0.7 + Vector3(0, 0.35, 0), 0.5):
		if _kick_hit_ids.has(e.get_instance_id()):
			continue
		_kick_hit_ids[e.get_instance_id()] = true
		_deal_hit(e, 8.0 + speed * 2.0, heading, &"slide", global_position + heading * 0.8 + Vector3(0, 0.3, 0))
		trick_event.emit("Slide sweep", Q_CLEAN)
		speed *= 0.7
	if state_time < 0.05:
		_kick_hit_ids.clear()


# --------------------------------------------------------------------------------------------------
# WALL RUN
# --------------------------------------------------------------------------------------------------
func _enter_wallrun(n: Vector3, tang: Vector3) -> void:
	wall_normal = n
	var tdir := tang.normalized()
	heading = tdir
	speed = tang.length()
	wall_side = 1 if n.dot(tdir.cross(Vector3.UP)) > 0.0 else -1
	velocity = tdir * speed + Vector3(0, clampf(velocity.y, -1.0, 2.5) + 1.2, 0)
	_wall_miss = 0.0
	_set_state(St.WALLRUN)
	_last_wall_normal = n
	trick_event.emit("Wall run", Q_INFO)
	_sfx(&"wall_step")


func _st_wallrun(dt: float) -> void:
	var t_max := 1.15
	# the feet can only hold the wall for a few steps: support fades, gravity takes over
	var g_factor := lerpf(0.12, 1.0, pow(clampf(state_time / t_max, 0.0, 1.0), 2.0))
	velocity.y -= gravity * g_factor * dt
	speed = maxf(speed - 1.2 * dt, 0.0)
	var probe := _ray(get_com_position(), get_com_position() - wall_normal * 1.2)
	var miss := probe.is_empty() or absf((probe.normal as Vector3).y) > 0.3
	_wall_miss = _wall_miss + dt if miss else 0.0
	var lost := _wall_miss > 0.12
	if not miss:
		var n: Vector3 = probe.normal
		n = Vector3(n.x, 0.0, n.z).normalized()
		wall_normal = n
		heading = (heading - n * heading.dot(n)).normalized()
	# the feet pull the body to the wall until it is at stepping distance
	var gap := 0.5
	if not miss:
		gap = get_com_position().distance_to(probe.position)
	var v := heading * speed - wall_normal * clampf((gap - 0.46) * 9.0, -1.0, 4.0)
	velocity.x = v.x
	velocity.z = v.z
	if _jump_buf > 0.0:
		_jump_buf = 0.0
		_wall_jump_off(false)
		return
	move_and_slide()
	if is_on_floor():
		velocity.y = 0.0
		_set_state(St.GROUND)
		return
	if lost or not hands_held or state_time > t_max or speed < 2.5 or _slide_buf > 0.0:
		_wallrun_lock = 0.35
		velocity = heading * speed + wall_normal * 0.6 + Vector3(0, velocity.y, 0)
		_set_state(St.AIR)
		_air_time = 0.2
		_since_takeoff = 0.0
		flip_active = false
		twist_angle = 0.0
		twist_vel = 0.0


func _wall_jump_off(_for_flip: bool) -> void:
	_wallrun_lock = 0.4
	_wall_kick_lock = 0.2
	var out := heading * speed + wall_normal * 3.0
	velocity = out + Vector3(0, maxf(velocity.y, 0.0) * 0.5 + 2.8, 0)
	heading = Vector3(out.x, 0, out.z).normalized()
	_enter_air(true)
	_last_wall_normal = wall_normal
	_sfx(&"wall_step")
	_sfx(&"effort_jump")


# --------------------------------------------------------------------------------------------------
# HANG / CLIMB / VAULT (scripted hand moves)
# --------------------------------------------------------------------------------------------------
const HANG_DROP := 1.95   # hands are this far above the feet in the hang pose
const HANG_BACK := 0.36   # body axis distance from the wall face while hanging

func _enter_hang(led: Dictionary) -> void:
	_ledge = led
	wall_normal = led.normal
	heading = -wall_normal
	speed = 0.0
	_hang_rise = clampf(velocity.y, 0.0, 3.6)
	velocity = Vector3.ZERO
	var top: Vector3 = led.top
	var target := Vector3(top.x, top.y - HANG_DROP, top.z) + wall_normal * HANG_BACK
	_move_from = global_position
	_move_to = target
	_set_state(St.HANG)
	flip_active = false
	twist_angle = 0.0
	tuck = 0.0
	weapon_drawn = false
	trick_event.emit("Cat grab", Q_INFO)
	_sfx(&"grab")

var _hang_rise := 0.0
var _vault_speed := 0.0
var vault_plant := Vector3.ZERO      # where the hands touch the obstacle


func _st_hang(dt: float) -> void:
	# settle into the hang position
	var k := clampf(state_time / 0.14, 0.0, 1.0)
	var target := _move_to
	# shimmy along the ledge
	if k >= 1.0 and wish_mag > 0.3:
		var tdir := wall_normal.cross(Vector3.UP)
		var side := wish_dir.dot(tdir)
		if absf(side) > 0.5:
			var step := tdir * signf(side) * 1.1 * dt
			var led := _probe_ledge_at(_move_to + step + Vector3(0, 0.0, 0), -wall_normal)
			if not led.is_empty() and absf((led.top as Vector3).y - (_ledge.top as Vector3).y) < 0.15:
				_ledge = led
				var top: Vector3 = led.top
				_move_to = Vector3(top.x, top.y - HANG_DROP, top.z) + wall_normal * HANG_BACK
				target = _move_to
	global_position = _move_from.lerp(target, ease(k, 0.5)) if k < 1.0 else target
	if k >= 1.0:
		_move_from = target
	velocity = Vector3.ZERO
	reset_physics_interpolation_if_far()
	if _slide_buf > 0.0:
		_slide_buf = 0.0
		_grab_lock = 0.5
		velocity = wall_normal * 0.8
		_enter_air(false)
		return
	var away := wish_mag > 0.4 and wish_dir.dot(wall_normal) > 0.5
	if _jump_buf > 0.0:
		_jump_buf = 0.0
		if away:
			_grab_lock = 0.5
			velocity = wall_normal * 3.2 + Vector3(0, 2.8, 0)
			heading = wall_normal
			_enter_air(true)
			_last_wall_normal = wall_normal
			trick_event.emit("Wall kick-off", Q_INFO)
		else:
			_start_climb(_ledge, _hang_rise > 1.2 and state_time < 0.25)
		return
	if wish_mag > 0.5 and wish_dir.dot(-wall_normal) > 0.75 and state_time > 0.3:
		_start_climb(_ledge, false)


func reset_physics_interpolation_if_far() -> void:
	pass


func _start_climb(led: Dictionary, fast: bool) -> void:
	_ledge = led
	wall_normal = led.normal
	heading = -wall_normal
	var top: Vector3 = led.top
	_move_from = global_position
	_move_to = Vector3(top.x, top.y + 0.02, top.z) - wall_normal * 0.42
	var land := _ray(_move_to + Vector3(0, 1.0, 0), _move_to + Vector3(0, -0.3, 0))
	if not land.is_empty() and (land.normal as Vector3).y > 0.7:
		_move_to.y = (land.position as Vector3).y + 0.02
	_move_ctrl = Vector3(global_position.x, top.y + 0.1, global_position.z) + wall_normal * 0.05
	_move_time = 0.0
	var rise := maxf(top.y - global_position.y, 0.0)
	_move_dur = (0.32 + rise * 0.1) if fast else (0.45 + rise * 0.18)
	move_kind = &"climb_fast" if fast else &"climb"
	_move_exit_state = St.GROUND
	_move_exit_vel = -wall_normal * (2.5 if fast else 1.2)
	velocity = Vector3.ZERO
	speed = 0.0
	weapon_drawn = false
	_set_state(St.CLIMB)
	if visual != null:
		visual.call(&"on_event", &"mantle")
	if fast:
		trick_event.emit("Pop-up", Q_CLEAN)
	_sfx(&"effort_climb")


func _try_vault() -> bool:
	var reach := 0.55 + 0.11 * speed
	var led := _probe_ledge(heading, reach, 1.6)
	if led.is_empty():
		return false
	var h: float = led.height
	if h < 0.42 or h > 1.4:
		return false
	var n: Vector3 = led.normal
	if heading.dot(-n) < 0.8:
		return false
	var top: Vector3 = led.top
	var fwd := -n
	# how deep is the obstacle?
	var depth := 3.0
	for i in range(1, 10):
		var p := top + fwd * (0.3 * float(i))
		var hit := _ray(Vector3(p.x, top.y + 0.5, p.z), Vector3(p.x, top.y - 0.4, p.z))
		if hit.is_empty():
			depth = 0.3 * float(i) - 0.15
			break
	var want_kong := _jump_buf > 0.0 and speed >= 5.0 and depth <= 2.4
	var kind: StringName
	var exit_speed := speed
	var dur := 0.5
	var over := true
	if want_kong:
		kind = &"vault_kong"
		exit_speed = speed
	elif depth <= 1.3 and speed >= 3.5:
		kind = &"vault"
		exit_speed = speed * 0.95
	elif depth <= 1.3:
		kind = &"vault_step"
		exit_speed = 2.0
	else:
		kind = &"vault_onto"
		over = false
		exit_speed = speed * 0.85
	_jump_buf = 0.0
	_move_from = global_position
	if over:
		var far := top + fwd * (depth + 0.45)
		_move_to = Vector3(far.x, top.y - minf(h * 0.45, 0.45), far.z)
		var mid := top + fwd * (depth * 0.5)
		_move_ctrl = Vector3(mid.x, top.y + (0.85 if kind == &"vault_kong" else 0.70), mid.z)
		_move_exit_state = St.AIR
		_move_exit_vel = fwd * exit_speed + Vector3(0, 0.6 if kind == &"vault_kong" else 0.0, 0)
	else:
		var on := top + fwd * 0.5
		_move_to = Vector3(on.x, top.y + 0.02, on.z)
		_move_ctrl = Vector3(top.x, top.y + 0.35, top.z) + n * 0.1
		_move_exit_state = St.GROUND
		_move_exit_vel = fwd * exit_speed
	var dist := _move_from.distance_to(_move_ctrl) + _move_ctrl.distance_to(_move_to)
	match kind:
		&"vault_kong": dur = clampf(dist / maxf(speed, 5.0), 0.34, 0.62)
		&"vault": dur = clampf(dist / maxf(speed, 3.5), 0.38, 0.7)
		&"vault_step": dur = 0.7
		_: dur = clampf(dist / maxf(speed, 3.0), 0.34, 0.6)
	_move_dur = dur
	_vault_speed = speed
	vault_plant = top + fwd * clampf(depth * 0.4, 0.08, 0.3)
	_move_time = 0.0
	move_kind = kind
	heading = fwd
	weapon_drawn = false
	_set_state(St.VAULT)
	if visual != null:
		visual.call(&"on_event", kind)
	var label := "Kong vault" if kind == &"vault_kong" else ("Speed vault" if kind == &"vault" else ("Step vault" if kind == &"vault_step" else "Vault up"))
	trick_event.emit(label, Q_CLEAN if kind != &"vault_step" else Q_INFO)
	_sfx(&"vault_slap")
	return true


func _st_scripted(dt: float) -> void:
	_move_time += dt
	if state == St.VAULT and move_kind == &"vault" and _jump_buf > 0.0 and _move_time < _move_dur * 0.45 and _vault_speed >= 5.0:
		_jump_buf = 0.0
		move_kind = &"vault_kong"
		_move_ctrl.y += 0.2
		_move_exit_vel = heading * _vault_speed + Vector3(0, 0.6, 0)
		if visual != null:
			visual.call(&"on_event", &"vault_kong")
		trick_event.emit("Kong vault", Q_CLEAN)
	var k := clampf(_move_time / _move_dur, 0.0, 1.0)
	var e := k
	if state == St.CLIMB:
		e = k * k * (3.0 - 2.0 * k)
	var a := _move_from.lerp(_move_ctrl, e)
	var b := _move_ctrl.lerp(_move_to, e)
	var p := a.lerp(b, e)
	velocity = (p - global_position) / maxf(dt, 0.0001)
	global_position = p
	if k >= 1.0:
		var hv := Vector3(_move_exit_vel.x, 0, _move_exit_vel.z)
		speed = hv.length()
		if speed > 0.3:
			heading = hv.normalized()
		velocity = _move_exit_vel
		move_kind = &""
		if _move_exit_state == St.AIR:
			_enter_air(false)
			_air_time = 0.1
		else:
			_coyote = coyote_time
			_set_state(St.GROUND)


# --------------------------------------------------------------------------------------------------
# BAIL / GET UP
# --------------------------------------------------------------------------------------------------
func _enter_bail(dmg: float) -> void:
	_set_state(St.BAIL)
	weapon_drawn = false
	if dmg > 0.0:
		apply_damage(dmg)
	if visual != null:
		visual.call(&"on_event", &"bail")
	_sfx(&"bail")
	if _cam != null and is_instance_valid(_cam) and _cam.has_method(&"shake"):
		_cam.call(&"shake", 0.2, 0.35)


func _st_bail(dt: float) -> void:
	speed = maxf(speed - 7.0 * dt, 0.0)
	velocity = heading * speed
	velocity.y = 0.0 if is_on_floor() else velocity.y - gravity * dt
	move_and_slide()
	if state_time > 0.95 and speed < 0.3:
		_set_state(St.GETUP)
		if visual != null:
			visual.call(&"on_event", &"get_up")


func _st_getup(dt: float) -> void:
	velocity = Vector3(0, 0.0 if is_on_floor() else velocity.y - gravity * dt, 0)
	move_and_slide()
	if state_time > 0.9:
		_set_state(St.GROUND)


# --------------------------------------------------------------------------------------------------
# capsule shape follows the pose (tuck lifts the feet, slide/roll lower the head)
# --------------------------------------------------------------------------------------------------
func _update_capsule(dt: float) -> void:
	var h := 1.8
	var y := 0.9
	match state:
		St.SLIDE: h = 0.9; y = 0.45
		St.SWING: h = 1.0; y = 1.0
		St.ROLL: h = 1.0; y = 0.5
		St.BAIL: h = 0.9; y = 0.45
		St.AIR:
			var t := tuck if (flip_active or tuck > 0.0) else 0.0
			# legs pulled up clear obstacles, but extend again for the ground below
			var lift := 0.575 * t
			var clear := _feet_clearance()
			if velocity.y < 0.0 and clear >= -0.05:
				lift = minf(lift, maxf(clear - 0.15, 0.0))
			h = 1.8 - lift * 1.3
			y = h * 0.5 + lift
	if state == St.GETUP:
		h = lerpf(0.9, 1.8, clampf(state_time / 0.7, 0.0, 1.0)); y = h * 0.5
	if h > _cap_h and (state == St.GROUND or state == St.GETUP) and not _can_stand():
		h = _cap_h; y = _cap_y
	if state == St.AIR:
		_cap_h = h
		_cap_y = y
	else:
		_cap_h = move_toward(_cap_h, h, 6.0 * dt)
		_cap_y = _cap_h * 0.5
	_capsule.height = maxf(_cap_h, CAP_R * 2.0 + 0.01)
	_shape_node.position.y = _cap_y
	_shape_node.disabled = state == St.CLIMB or state == St.VAULT


# --------------------------------------------------------------------------------------------------
# COMBAT overlays: they never change the movement state
# --------------------------------------------------------------------------------------------------
func _start_blade() -> void:
	if state == St.FINISH or drop_move != &"" or _start_drop(&"stab"):
		return
	if state == St.HANG or state == St.CLIMB or state == St.BAIL or state == St.GETUP:
		return
	if blade_time >= 0.0 and blade_time < blade_dur * 0.5:
		return
	if _combo_timer > 0.0:
		blade_index = (blade_index + 1) % 3
	else:
		blade_index = 0
	var base := [0.45, 0.45, 0.6][blade_index] as float
	blade_dur = base * (0.78 if weapon_name == &"knife" else 1.0)
	blade_time = 0.0
	weapon_drawn = true
	_sheath_timer = 2.6
	_combo_timer = blade_dur + 0.45
	_blade_hit_ids.clear()
	if visual != null:
		visual.call(&"on_blade", blade_index, blade_dur, state == St.AIR)
	_sfx(&"whoosh_heavy" if blade_index == 2 else &"whoosh_light")


func _start_kick() -> void:
	if state == St.FINISH or drop_move != &"" or _start_drop(&"axe" if flip_active else &"stomp"):
		return
	if state == St.HANG or state == St.CLIMB or state == St.VAULT or state == St.BAIL or state == St.GETUP or state == St.ROLL:
		return
	if kick_time >= 0.0 and kick_time < kick_dur * 0.7:
		return
	_kick_hit_ids.clear()
	if state == St.AIR:
		kick_time = 0.0
		if flip_active:
			kick_out = 0.38
			kick_dur = 0.38
		else:
			dive_kick = 0.7
			kick_dur = 0.7
	elif state == St.SWING:
		kick_time = 0.0
		kick_dur = 0.5
	elif state == St.SLIDE:
		kick_time = 0.0
		kick_dur = 0.35
	else:
		kick_time = 0.0
		kick_dur = 0.45
		speed *= 0.92
		if visual != null:
			visual.call(&"on_event", &"kick_front")
	_sfx(&"whoosh_light")


func _update_combat(dt: float) -> void:
	_combo_timer = maxf(_combo_timer - dt, 0.0)
	if weapon_drawn:
		_sheath_timer -= dt
		if _sheath_timer <= 0.0 and blade_time < 0.0:
			weapon_drawn = false
	var relv := velocity.length()
	# --- blade ---
	if blade_time >= 0.0:
		blade_time += dt
		var k := blade_time / blade_dur
		if k >= 0.28 and k <= 0.62:
			var reach := 0.6 if weapon_name == &"knife" else 1.0
			var tip := _blade_tip(reach)
			var base := get_com_position() + Vector3(0, 0.25, 0)
			for e in _enemies_on_segment(base, tip, 0.35):
				if _blade_hit_ids.has(e.get_instance_id()):
					continue
				_blade_hit_ids[e.get_instance_id()] = true
				var dmg := (11.0 if weapon_name == &"knife" else 18.0) * (1.0 + relv / 8.0)
				if blade_index == 2:
					dmg *= 1.4
				if flip_active:
					dmg *= 1.0 + minf(absf(spin_speed) / 10.0, 1.0)
				var d: Vector3 = (e as Node3D).global_position - global_position
				d.y = 0.0
				_deal_hit(e, dmg, d.normalized() if d.length() > 0.01 else heading, &"blade", tip)
				if flip_active:
					trick_event.emit("Flip slash", Q_CLEAN)
				elif state == St.WALLRUN:
					trick_event.emit("Wall-run slash", Q_CLEAN)
				elif state == St.SLIDE:
					trick_event.emit("Slide slash", Q_CLEAN)
				elif state == St.AIR:
					trick_event.emit("Air slash", Q_CLEAN)
		if k >= 1.0:
			blade_time = -1.0
	# --- kick ---
	if kick_time >= 0.0:
		kick_time += dt
		var kk := kick_time / kick_dur
		var active := false
		var foot := Vector3.ZERO
		var dmg_k := 0.0
		var label := ""
		if state == St.AIR and kick_out > 0.0:
			active = true
			foot = _feet_world()
			dmg_k = 10.0 + absf(spin_speed) * 2.2 + relv * 1.5
			label = "Flip kick"
		elif state == St.AIR and dive_kick > 0.0:
			active = true
			var vdir := velocity.normalized() if relv > 1.0 else heading
			foot = get_com_position() + vdir * 0.85 + Vector3(0, -0.35, 0)
			dmg_k = 10.0 + relv * 2.5
			label = "Dive kick"
		elif state == St.SWING:
			active = true
			foot = bar_point + (get_com_position() - bar_point).normalized() * 1.9
			dmg_k = 12.0 + absf(swing_vel) * 6.0
			label = "Bar kick"
		elif state == St.SLIDE:
			active = kk < 0.8
			foot = global_position + heading * 0.9 + Vector3(0, 0.35, 0)
			dmg_k = 12.0 + speed * 2.4
			label = "Slide kick"
		elif state == St.GROUND or state == St.WALLRUN:
			active = kk >= 0.33 and kk <= 0.6
			foot = global_position + heading * 0.85 + Vector3(0, 1.0, 0)
			dmg_k = 12.0 + speed * 2.0
			label = "Running kick" if speed > 3.0 else "Kick"
		if active:
			for e in _enemies_in_sphere(foot, 0.5):
				if _kick_hit_ids.has(e.get_instance_id()):
					continue
				_kick_hit_ids[e.get_instance_id()] = true
				var d2: Vector3 = (e as Node3D).global_position - global_position
				d2.y = 0.0
				_deal_hit(e, dmg_k, d2.normalized() if d2.length() > 0.01 else heading, &"kick", foot)
				trick_event.emit(label, Q_CLEAN)
				if state == St.AIR and dive_kick > 0.0:
					# kick off the target
					velocity.y = 2.6
					velocity.x *= 0.45
					velocity.z *= 0.45
					dive_kick = 0.0
					_since_takeoff = 0.0
		if kk >= 1.0:
			kick_time = -1.0


# --------------------------------------------------------------------------------------------------
# DROP ATTACKS: only from above. What counts is the height he jumped or fell from, not how high he jumps:
# a jump from the ground next to an enemy never qualifies, however well it is timed.
# --------------------------------------------------------------------------------------------------
const DROP_MIN := 0.9        # support must be this much above the enemy's feet (m)
const ENEMY_H := 1.8
## The enemy that Blade / Kick would hit from above right now (null = none); the marker shows it.
var drop_target: Node3D = null
var drop_move: StringName = &""      # stab, stomp, axe
var drop_done := false
var support_y := 0.0
var stomp_chain := 0
var _floor_y := 0.0
var _drop_time := 0.0
var _drop_hit_in := -1.0
var _spring_in := -1.0
var _finish_dur := 0.6


func _fall_time(h: float) -> float:
	# time until the feet are h metres lower
	var disc := velocity.y * velocity.y + 2.0 * gravity * h
	return -1.0 if disc < 0.0 else (velocity.y + sqrt(disc)) / gravity


func _update_drop_target() -> void:
	if drop_move != &"":
		return
	drop_target = null
	if state != St.AIR:
		if state != St.VAULT:
			stomp_chain = 0
		return
	var best := 1.7
	for n: Node in get_tree().get_nodes_in_group(&"enemy"):
		var e := n as Node3D
		if e == null or e.get(&"broken") == true:
			continue
		var base := e.global_position.y
		if support_y < base + DROP_MIN or global_position.y < base + 1.1:
			continue
		var t := _fall_time(global_position.y - base - 1.0)
		if t < 0.06 or t > 1.6:
			continue
		var land := global_position + Vector3(velocity.x, 0, velocity.z) * t
		var off := Vector2(e.global_position.x - land.x, e.global_position.z - land.z).length()
		# the correction in flight stays small: about 3 m/s at most
		var see := _ray(get_com_position(), e.global_position + Vector3(0, 1.6, 0))
		if off > minf(best, 0.5 + 3.0 * t) or (not see.is_empty() and _enemy_of(see.collider) != e):
			continue
		best = off
		drop_target = e


func _start_drop(kind: StringName) -> bool:
	if state != St.AIR:
		return false
	_update_drop_target()
	if drop_target == null:
		return false
	drop_move = kind
	drop_done = false
	_drop_time = 0.0
	_drop_hit_in = -1.0
	_spring_in = -1.0
	dive_kick = 0.0
	kick_out = 0.0
	kick_time = -1.0
	blade_time = -1.0
	tuck = 0.0
	if kind == &"stab":
		weapon_drawn = true
		_sheath_timer = 2.6
	_sfx(&"whoosh_heavy")
	return true


func _st_drop(dt: float) -> void:
	_drop_time += dt
	if _spring_in >= 0.0:
		_spring_in -= dt
		if _spring_in < 0.0:
			_stomp_launch()
		return
	velocity.y -= gravity * dt
	# whatever is left of a flip or twist is turned on to upright
	if flip_active:
		var goal := ceilf(flip_angle / TAU - 0.12) * TAU
		flip_angle = move_toward(flip_angle, goal, maxf(absf(spin_speed), 11.0) * dt)
		if is_equal_approx(flip_angle, goal):
			flip_active = false
			flip_angle = 0.0
			spin_speed = 0.0
	twist_vel = 0.0
	twist_angle = lerp_angle(twist_angle, 0.0, 1.0 - exp(-12.0 * dt))
	if absf(twist_angle) < 0.02:
		twist_angle = 0.0
	if not drop_done and (drop_target == null or not is_instance_valid(drop_target)):
		drop_move = &""
		return
	var hit_h := ENEMY_H + 0.08 if drop_move == &"stomp" else (1.35 if drop_move == &"stab" else 1.15)
	if not drop_done:
		var base := drop_target.global_position.y
		var to := drop_target.global_position - global_position
		to.y = 0.0
		var dir := to.normalized() if to.length() > 0.25 else heading
		heading = heading.slerp(dir, 1.0 - exp(-14.0 * dt)).normalized() if heading.dot(dir) > -0.95 else dir
		var spot := to if drop_move == &"stomp" else to - dir * 0.82
		var t := maxf(_fall_time(global_position.y - base - hit_h), 0.05)
		var want := (spot / t).limit_length(7.5)
		var hv := Vector3(velocity.x, 0, velocity.z).move_toward(want, 38.0 * dt)
		velocity.x = hv.x
		velocity.z = hv.z
		if velocity.y < 0.0 and global_position.y <= base + hit_h:
			if to.length() < (0.75 if drop_move == &"stomp" else 1.5):
				drop_done = true
				_drop_hit_in = 0.0 if drop_move == &"stomp" else (0.1 if drop_move == &"stab" else 0.07)
				if visual != null:
					visual.call(&"on_event", StringName("drop_%s_hit" % drop_move))
			else:
				drop_move = &""        # missed: an ordinary fall again
				return
	elif _drop_hit_in < 0.0:
		velocity.x = move_toward(velocity.x, 0.0, 30.0 * dt)
		velocity.z = move_toward(velocity.z, 0.0, 30.0 * dt)
	if _drop_hit_in >= 0.0:
		_drop_hit_in -= dt
		if _drop_hit_in <= 0.0:
			_drop_hit_in = -1.0
			_drop_impact()
			if _spring_in >= 0.0:
				return
	var pre_vy := velocity.y
	var pre_h := Vector3(velocity.x, 0.0, velocity.z)
	move_and_slide()
	if is_on_floor():
		if drop_done:
			flip_active = false
			flip_angle = 0.0
			twist_angle = 0.0
			speed = 0.0
			velocity = Vector3.ZERO
			_finish_dur = 0.62 if drop_move == &"stab" else 0.5
			_sfx(&"land_heavy")
			_set_state(St.FINISH)
		else:
			drop_move = &""
			_land(-pre_vy, pre_h)


func _drop_impact() -> void:
	if drop_target == null or not is_instance_valid(drop_target):
		return
	var fall := maxf(-velocity.y, 0.0)
	var e := drop_target
	var at := e.global_position + Vector3(0, ENEMY_H if drop_move == &"stomp" else 1.25, 0)
	match drop_move:
		&"stab":
			_deal_hit(e, 45.0 + fall * 9.0, heading, &"blade", at)
			trick_event.emit("Silent drop" if weapon_name == &"knife" else "Death from above", Q_CLEAN)
			velocity.y *= 0.5
		&"axe":
			_deal_hit(e, 35.0 + fall * 7.0, heading, &"kick", at)
			trick_event.emit("Heel drop", Q_CLEAN)
			velocity.y *= 0.6
		&"stomp":
			stomp_chain += 1
			_deal_hit(e, 20.0 + fall * 4.0, heading, &"kick", at)
			trick_event.emit("Head stomp" if stomp_chain == 1 else "Stomp chain", Q_CLEAN)
			# the legs give first, then push: the jump follows in _stomp_launch
			velocity = Vector3.ZERO
			global_position.y = e.global_position.y + ENEMY_H + 0.02
			flip_active = false
			flip_angle = 0.0
			twist_angle = 0.0
			_spring_in = 0.15


func _stomp_launch() -> void:
	# spring off: height from the legs (more with Jump), direction from the stick
	var out := wish_dir * 3.6 * wish_mag if wish_mag > 0.1 else heading * 1.6
	velocity = out + Vector3(0, 6.3 if _jump_buf > 0.0 else 5.0, 0)
	_jump_buf = 0.0
	if wish_mag > 0.1:
		heading = wish_dir
	support_y = global_position.y
	_air_time = 0.0
	_since_takeoff = 0.0
	_fresh_tuck = false
	_land_lock = 0.1
	_spring_in = -1.0
	drop_move = &""
	_sfx(&"jump")


func _st_finish(dt: float) -> void:
	velocity = Vector3(0, 0.0 if is_on_floor() else velocity.y - gravity * dt, 0)
	move_and_slide()
	# the follow-through can be left early with a move, so it never feels stuck
	if state_time > _finish_dur or (state_time > 0.28 and (wish_mag > 0.3 or _jump_buf > 0.0 or _slide_buf > 0.0)):
		_set_state(St.GROUND)


func _blade_tip(reach: float) -> Vector3:
	# sweep the strike in front of the body; the visual refines this with the real blade bone when available
	if visual != null and visual.has_method(&"get_blade_tip"):
		var t: Variant = visual.call(&"get_blade_tip")
		if t is Vector3:
			return t
	return get_com_position() + heading * (0.55 + reach) + Vector3(0, 0.2, 0)


func _feet_world() -> Vector3:
	if visual != null and visual.has_method(&"get_feet_point"):
		var t: Variant = visual.call(&"get_feet_point")
		if t is Vector3:
			return t
	return global_position


func _deal_hit(target: Node, dmg: float, dir: Vector3, kind: StringName, pos: Vector3) -> void:
	var info := {"damage": dmg, "dir": dir, "kind": kind, "pos": pos, "attacker": self}
	if target.has_method(&"take_hit"):
		target.call(&"take_hit", info)
	hit_landed.emit(target, info)
	rumble(0.35, clampf(dmg / 60.0, 0.25, 0.9), 0.12)
	_hit_stop = clampf(0.03 + dmg * 0.0006, 0.03, 0.07)
	_sfx(&"blade_hit" if kind == &"blade" else &"kick_hit", pos)
	if _cam != null and is_instance_valid(_cam) and _cam.has_method(&"shake"):
		_cam.call(&"shake", clampf(dmg * 0.002, 0.03, 0.12), 0.15)


func rumble(weak: float, strong: float, time: float) -> void:
	if last_input_device == &"gamepad":
		for d in Input.get_connected_joypads():
			Input.start_joy_vibration(d, weak, strong, time)


## Very short freeze on impact: gives hits weight without touching the controls.
func _process(dt: float) -> void:
	var base := 0.4 if slowmo else 1.0
	if _hit_stop > 0.0:
		_hit_stop -= dt / maxf(Engine.time_scale, 0.01)
		Engine.time_scale = base * 0.06
	elif Engine.time_scale != base and phone_state == Ph.AWAY:
		Engine.time_scale = base


func _enemy_of(obj: Object) -> Node:
	var n := obj as Node
	while n != null:
		if n.is_in_group(&"enemy"):
			return n
		n = n.get_parent()
	return null


func _enemies_in_sphere(pos: Vector3, radius: float) -> Array[Node]:
	var out: Array[Node] = []
	_sphere.radius = radius
	var p := PhysicsShapeQueryParameters3D.new()
	p.shape = _sphere
	p.transform = Transform3D(Basis.IDENTITY, pos)
	p.collision_mask = 4
	p.collide_with_areas = true
	p.collide_with_bodies = true
	for r in get_world_3d().direct_space_state.intersect_shape(p, 8):
		var e := _enemy_of(r.collider)
		if e != null and not out.has(e):
			out.append(e)
	return out


func _enemies_on_segment(a: Vector3, b: Vector3, radius: float) -> Array[Node]:
	var out: Array[Node] = []
	for i in 4:
		for e in _enemies_in_sphere(a.lerp(b, (float(i) + 0.5) / 4.0), radius):
			if not out.has(e):
				out.append(e)
	return out


# --------------------------------------------------------------------------------------------------
# probes
# --------------------------------------------------------------------------------------------------
func _ray(from: Vector3, to: Vector3, mask: int = 1) -> Dictionary:
	var q := PhysicsRayQueryParameters3D.create(from, to, mask)
	q.exclude = [get_rid()]
	return get_world_3d().direct_space_state.intersect_ray(q)


func _feet_clearance() -> float:
	var hit := _ray(global_position + Vector3(0, 0.3, 0), global_position + Vector3(0, -3.0, 0))
	return 99.0 if hit.is_empty() else global_position.y - (hit.position as Vector3).y


func _probe_wall(dir: Vector3, reach: float) -> Dictionary:
	# nearest roughly vertical surface around the body, preferring the movement direction
	var best := {}
	var best_d := 99.0
	var com := get_com_position()
	var right := dir.cross(Vector3.UP)
	for d: Vector3 in [dir, (dir + right).normalized(), (dir - right).normalized(), right, -right]:
		for hgt: float in [0.0, -0.55]:
			var from := com + Vector3(0, hgt, 0)
			var hit := _ray(from, from + d * reach)
			if hit.is_empty():
				continue
			var n: Vector3 = hit.normal
			if absf(n.y) > 0.3:
				continue
			var dist := from.distance_to(hit.position)
			if dist < best_d:
				best_d = dist
				best = {"normal": Vector3(n.x, 0.0, n.z).normalized(), "position": hit.position}
	return best


## Height gained per metre when walking onto a slanted top, away from the edge.
func _rise(floor_n: Vector3, edge_n: Vector3) -> float:
	return maxf(floor_n.dot(edge_n) / maxf(floor_n.y, 0.1), 0.0)


func _probe_ledge(dir: Vector3, reach: float, max_h: float) -> Dictionary:
	return _probe_ledge_from(global_position, dir, reach, max_h)


func _probe_ledge_at(feet: Vector3, dir: Vector3) -> Dictionary:
	return _probe_ledge_from(feet, dir, 0.75, 2.45)


func _probe_ledge_from(feet: Vector3, dir: Vector3, reach: float, max_h: float) -> Dictionary:
	if dir.length() < 0.01:
		return {}
	var wall := {}
	for hgt: float in [0.3, 0.75, 1.2, 1.65, 2.1]:
		if hgt > max_h:
			break
		var from := feet + Vector3(0, hgt, 0)
		var hit := _ray(from, from + dir * (reach + CAP_R))
		if hit.is_empty():
			continue
		if absf((hit.normal as Vector3).y) > 0.3:
			continue
		wall = hit
		break
	if wall.is_empty():
		# thin or slanted edges (eaves, beams) have no upright face: look for a surface from above
		for d: float in [0.45, 0.65, 0.85]:
			if d > reach + CAP_R:
				break
			var a := feet + dir * d
			var hit := _ray(Vector3(a.x, feet.y + max_h + 0.15, a.z), Vector3(a.x, feet.y + 0.25, a.z))
			if not hit.is_empty() and (hit.normal as Vector3).y > 0.7:
				wall = {"normal": -dir, "position": hit.position - dir * 0.1}
				break
	if wall.is_empty():
		return {}
	var n: Vector3 = wall.normal
	n = Vector3(n.x, 0.0, n.z).normalized()
	var wp: Vector3 = wall.position
	var inside := wp - n * 0.14
	var top_from := Vector3(inside.x, feet.y + max_h + 0.15, inside.z)
	# the space above the player up to the probe height must be free (no ceiling between)
	if not _ray(feet + Vector3(0, 1.0, 0), Vector3(feet.x, top_from.y, feet.z)).is_empty():
		return {}
	var down := _ray(top_from, Vector3(inside.x, feet.y + 0.2, inside.z))
	if down.is_empty():
		return {}
	if (down.normal as Vector3).y < 0.7:
		return {}
	var tp: Vector3 = down.position
	# must not start inside geometry: verify free space just above the top surface
	if not _ray(tp + Vector3(0, 0.05, 0), tp + Vector3(0, 0.05, 0) + n * 0.5).is_empty() and false:
		return {}
	# room to stand on top?
	_query_shape.radius = CAP_R - 0.04
	_query_shape.height = 1.5
	var p := PhysicsShapeQueryParameters3D.new()
	p.shape = _query_shape
	p.transform = Transform3D(Basis.IDENTITY, Vector3(tp.x, tp.y + 0.85 + _rise(down.normal, n) * 0.56, tp.z) - n * 0.3)
	p.collision_mask = 1
	p.exclude = [get_rid()]
	if not get_world_3d().direct_space_state.intersect_shape(p, 1).is_empty():
		return {}
	var edge := Vector3(wp.x, tp.y, wp.z)
	return {"top": edge, "normal": n, "height": tp.y - feet.y}


# --------------------------------------------------------------------------------------------------
# health, respawn, marker
# --------------------------------------------------------------------------------------------------
func apply_damage(amount: float) -> void:
	health = maxf(health - amount, 0.0)
	took_damage.emit(amount, health)
	if health <= 0.0:
		respawn.call_deferred()


func respawn() -> void:
	_teleport(spawn_transform.origin, _spawn_heading)
	health = max_health
	respawned.emit()


func set_marker() -> void:
	if state != St.GROUND:
		return
	marker_transform = Transform3D(Basis.IDENTITY, global_position)
	_marker_heading = heading
	has_marker = true
	marker_changed.emit(global_position)
	trick_event.emit("Marker set", Q_INFO)


func goto_marker() -> void:
	if has_marker:
		_teleport(marker_transform.origin, _marker_heading)
	else:
		respawn()


func _teleport(pos: Vector3, dir: Vector3) -> void:
	global_position = pos
	heading = dir
	velocity = Vector3.ZERO
	speed = 0.0
	flip_active = false
	twist_angle = 0.0
	tuck = 0.0
	blade_time = -1.0
	kick_time = -1.0
	_sfx_loop(&"slide_loop", false)
	_coyote = coyote_time
	_set_state(St.GROUND)
	reset_physics_interpolation()
	if visual != null:
		visual.call(&"on_event", &"teleport")


func _dust(strength: float) -> void:
	if is_inside_tree():
		DustPuff.spawn(get_parent(), global_position, strength, heading * minf(speed, 4.0) * 0.3)


func _sfx(sound: StringName, pos: Variant = null) -> void:
	var s := get_node_or_null(^"/root/Sfx")
	if s != null and s.has_method(&"play"):
		s.call(&"play", sound, pos if pos != null else global_position)


func _sfx_loop(sound: StringName, on: bool) -> void:
	var s := get_node_or_null(^"/root/Sfx")
	if s == null:
		return
	if on and s.has_method(&"loop_start"):
		s.call(&"loop_start", sound, &"player_slide")
	elif not on and s.has_method(&"loop_stop"):
		s.call(&"loop_stop", &"player_slide")
