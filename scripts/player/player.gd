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

enum St { GROUND, AIR, SLIDE, ROLL, WALLRUN, HANG, CLIMB, VAULT, BAIL, GETUP, SWING, FINISH, BOXSLIDE, WALLUP }
const STATE_NAMES: Array[StringName] = [&"ground", &"air", &"slide", &"roll", &"wallrun", &"hang", &"climb", &"vault", &"bail", &"getup", &"swing", &"finish", &"boxslide", &"wallup"]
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
## Turn rate on the ground (rad/s) when walking and at full sprint; in between it falls off evenly.
@export var turn_walk := 15.0
@export var turn_sprint := 6.5
## How much speed a hard turn costs (fraction of the lateral load).
@export var turn_bleed := 0.10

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
@export var twist_rate := 9.5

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
var blade_clip: StringName = &"combo_1"
## The attack chain, always in this order. from/to = part of the clip in which the blade cuts, next = earliest follow-up.
const STRIKES := {
	&"draw_back": {"dur": 0.34, "from": 0.45, "to": 0.85, "next": 0.80, "dmg": 1.0},
	&"combo_1": {"dur": 0.42, "from": 0.26, "to": 0.58, "next": 0.62, "dmg": 1.0},
	&"combo_2": {"dur": 0.44, "from": 0.25, "to": 0.62, "next": 0.64, "dmg": 1.05},
	&"combo_3": {"dur": 0.42, "from": 0.25, "to": 0.60, "next": 0.62, "dmg": 1.05},
	&"combo_4": {"dur": 0.58, "from": 0.24, "to": 0.68, "next": 0.84, "dmg": 1.3},
	&"combo_5": {"dur": 0.42, "from": 0.25, "to": 0.60, "next": 0.62, "dmg": 1.0},
	&"combo_6": {"dur": 0.68, "from": 0.26, "to": 0.50, "next": 0.74, "dmg": 1.7},
	&"run_combo_1": {"dur": 0.38, "from": 0.25, "to": 0.60, "next": 0.62, "dmg": 1.0},
	&"run_combo_2": {"dur": 0.38, "from": 0.25, "to": 0.60, "next": 0.62, "dmg": 1.05},
	&"run_combo_3": {"dur": 0.56, "from": 0.22, "to": 0.68, "next": 0.82, "dmg": 1.4},
	&"flip_front_slash": {"dur": 0.50, "from": 0.25, "to": 0.70, "next": 1.0, "dmg": 1.3, "name": "Cleaver flip"},
	&"flip_back_slash": {"dur": 0.50, "from": 0.25, "to": 0.70, "next": 1.0, "dmg": 1.25, "name": "Back flip cut"},
	&"flip_side_slash": {"dur": 0.50, "from": 0.25, "to": 0.70, "next": 1.0, "dmg": 1.25, "name": "Windmill"},
	&"cork_slash": {"dur": 0.50, "from": 0.10, "to": 0.90, "next": 1.0, "dmg": 1.35, "name": "Cork slash"},
	&"dive_slash": {"dur": 0.44, "from": 0.25, "to": 0.62, "next": 0.64, "dmg": 1.1, "name": "Lunge cut"},
	&"walljump_slash": {"dur": 0.44, "from": 0.22, "to": 0.62, "next": 0.70, "dmg": 1.2, "name": "Wall-kick slash"},
	&"vault_slash": {"dur": 0.38, "from": 0.25, "to": 0.65, "next": 0.80, "dmg": 1.15, "name": "Vault slash"},
	&"box_slide_slash": {"dur": 0.40, "from": 0.25, "to": 0.62, "next": 0.80, "dmg": 1.1, "name": "Box slide slash"},
	&"slide_slash": {"dur": 0.40, "from": 0.25, "to": 0.62, "next": 0.80, "dmg": 1.1, "name": "Slide slash"},
	&"wallrun_slash": {"dur": 0.40, "from": 0.25, "to": 0.62, "next": 0.80, "dmg": 1.15, "name": "Wall-run slash"},
	&"wallrun_slash_right": {"dur": 0.40, "from": 0.25, "to": 0.62, "next": 0.80, "dmg": 1.15, "name": "Wall-run slash"},
	&"bar_slash": {"dur": 0.42, "from": 0.25, "to": 0.65, "next": 0.85, "dmg": 1.2, "name": "Bar slash"},
	&"roll_slash": {"dur": 0.44, "from": 0.25, "to": 0.62, "next": 0.75, "dmg": 1.15, "name": "Roll slash"},
	&"fakie_slash": {"dur": 0.40, "from": 0.25, "to": 0.62, "next": 0.75, "dmg": 1.0, "name": "Switch cut"},
	&"combo_air_1": {"dur": 0.42, "from": 0.20, "to": 0.65, "next": 0.60, "dmg": 1.0},
	&"combo_air_2": {"dur": 0.42, "from": 0.20, "to": 0.65, "next": 0.60, "dmg": 1.0},
}
const RUN_CHAIN: Array[StringName] = [&"run_combo_1", &"run_combo_2", &"run_combo_3"]
var run_index := 0
var _air_used := {}
var _since_wall := 9.0
var strike: Dictionary = STRIKES[&"combo_1"]
var _blade_queued := false
## Putting the sword back behind the shoulder: length of the move and the moment the hand lets go.
const RETURN_DUR := 0.42
const RETURN_RELEASE := 0.27
var _return_t := -1.0
var _last_tip := Vector3.INF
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
		St.CLIMB: _st_scripted(dt)
		St.VAULT: _st_vault(dt)
		St.BOXSLIDE: _st_boxslide(dt)
		St.WALLUP: _st_wallup(dt)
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
	airborne = state == St.AIR or state == St.WALLRUN or state == St.SWING or state == St.WALLUP
	flip_window = clampf(1.0 - (_since_takeoff - 0.12) / 0.4, 0.0, 1.0) if (state == St.AIR and not flip_active) else 0.0
	_since_wall = 0.0 if state == St.WALLRUN or state == St.WALLUP else _since_wall + dt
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
	_over_time = maxf(_over_time - dt, 0.0)
	_hands_press = maxf(_hands_press - dt, 0.0)
	if Input.is_action_just_pressed(&"hands"):
		_hands_press = 0.3
	if Input.is_action_just_pressed(&"jump"):
		_jump_buf = jump_buffer
		_over_want = &"vault_kong"
		_over_time = OVER_BUFFER
	elif Input.is_action_just_pressed(&"twist_left") or Input.is_action_just_pressed(&"twist_right"):
		_over_want = &"vault_spin"
		_over_time = OVER_BUFFER
		_over_side = 1.0 if Input.is_action_just_pressed(&"twist_left") else -1.0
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
		support_y = _vault_floor if state == St.VAULT or (state == St.BOXSLIDE and state_time < 0.6) else global_position.y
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
	if fakie > 0.0:
		_st_fakie(dt)
		return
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
			var r := clampf(ang, -18.0 * dt, 18.0 * dt)
			heading = heading.rotated(Vector3.UP, r).normalized()
			if absf(ang) < deg_to_rad(100.0):
				speed += max_accel * (1.0 - speed / maxf(v_target, 0.1)) * dt
			else:
				speed = move_toward(speed, 0.0, brake_decel * dt)
		else:
			var w_max := lerpf(turn_walk, turn_sprint, clampf((speed - 1.5) / (sprint_speed - 1.5), 0.0, 1.0))
			# the last few degrees ease out, so the run does not snap onto the new line
			var step := clampf(ang * minf(20.0 * dt, 1.0), -w_max * dt, w_max * dt)
			heading = heading.rotated(Vector3.UP, step).normalized()
			# a turn costs speed by its angle: about 15 % for 90 degrees
			speed *= 1.0 - absf(step) * turn_bleed
			if absf(ang) > deg_to_rad(120.0):
				# planted cut / braking against the run
				speed = move_toward(speed, 0.0, brake_decel * dt)
				skidding = speed > 3.0
			elif speed < v_target:
				speed += max_accel * (1.0 - speed / maxf(v_target, 0.1)) * dt
			else:
				speed = move_toward(speed, v_target, coast_decel * dt)
	else:
		speed = move_toward(speed, 0.0, stop_decel * dt)
		if _rise_hold > 0.0:
			_rise_hold -= dt
			speed = minf(speed, sqrt(2.0 * 12.0 * maxf(_top_ahead(3.0) - 0.1, 0.0)) if speed > 0.3 else speed)
	# slope: gravity along the running direction
	if is_on_floor():
		var n := get_floor_normal()
		if n.y < 0.999:
			var g_along := (Vector3.DOWN * gravity).slide(n).dot(heading)
			if speed > 0.2 or g_along > 2.0:
				# downhill he gets a little faster than on the flat, but not without limit
				var limit := top * 1.12 if g_along > 0.0 else 99.0
				if speed < limit:
					speed = minf(speed + g_along * 0.8 * dt, limit)
	speed = clampf(speed, 0.0, 14.0)

	# --- actions ---
	if _try_step_up():
		pass
	if hands_held and speed > 1.8 and _try_vault():
		return
	if _hands_press > 0.0 and hands_held and speed < 2.0 and is_on_floor() and _stand_hands():
		_hands_press = 0.0
		return
	if not hands_held and _try_wallup():
		return
	if _slide_buf > 0.0 and is_on_floor():
		_slide_buf = 0.0
		if speed >= 3.5:
			_enter_slide()
		else:
			_enter_roll(false)
		return
	if _jump_buf > 0.0 and (is_on_floor() or _coyote > 0.0):
		if not _over_soon():
			_do_jump()
			return
		_jump_buf = 0.0      # a moment early: the jump becomes the Kong at the obstacle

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
	var back := fakie > 0.0
	velocity = heading * speed * (-0.97 if back else 0.97) + Vector3(0, jump_speed, 0)
	_enter_air(true)
	air_switch = back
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
	_low_exit = _cap_h < 1.7
	_last_wall_normal = Vector3.ZERO
	fakie = 0.0
	air_switch = false
	_air_used.clear()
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
			# only lift him: the way forward is covered by the normal movement. Moving him here as well made him
			# up to three times as fast on anything uneven, like the tiles of the roof.
			var rise := t2.origin.y + col.get_travel().y - global_position.y
			if rise > 0.004:
				global_position.y += rise + 0.002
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
	if _head_impact(dt):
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
	if _twist_lock:
		# the button that started a spin vault does not go on twisting him afterwards
		_twist_lock = absf(tw) > 0.1
		tw = 0.0
	if Input.is_action_pressed(&"twist_mod"):
		tw += Input.get_axis(&"move_left", &"move_right")
	tw = clampf(tw, -1.0, 1.0)
	if absf(tw) > 0.1:
		twist_vel = move_toward(twist_vel, -tw * twist_rate * (1.0 + 0.45 * tuck), 80.0 * dt)
	else:
		twist_vel = move_toward(twist_vel, 0.0, 30.0 * dt)
		# let go near a half turn: the spin settles on it, so he lands straight
		if absf(twist_vel) < 3.5 and absf(twist_angle) > 0.2:
			var half := roundf(twist_angle / PI) * PI
			if absf(half - twist_angle) < 0.75:
				twist_angle = lerpf(twist_angle, half, 1.0 - exp(-9.0 * dt))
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
				_over_want = &"vault_flip"
				_over_time = OVER_BUFFER
				if hands_held and speed > 1.8 and _try_vault() or _over_soon():
					return
				_do_jump()
				_start_flip(1.0)
		St.VAULT:
			_over_want = &"vault_flip"
			_over_time = OVER_BUFFER
		St.WALLUP:
			_wallup_off(true)
		St.SLIDE:
			_exit_slide_to_air()
			_start_flip(0.85)
		St.BOXSLIDE:
			if _can_stand():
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
	_sfx(&"whoosh_flip")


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
	# a low ledge is caught with a foot, no button needed
	if _try_air_step(move_dir, hs):
		return true
	# ledge grab / pop-up with the hands
	if hands_held and _grab_lock <= 0.0 and velocity.y < 3.6 and _flip_upright():
		var led := _probe_ledge(move_dir, 0.62, 2.45)
		if led.is_empty() and hs < 2.0:
			led = _probe_ledge(heading, 0.62, 2.45)
		if not led.is_empty():
			var h: float = led.height
			if (h < HIGH_MAX and hs >= HIGH_SPEED or h >= 1.25 and h < 1.4 and hs >= 3.5) and velocity.y > -4.5:
				# a wall he is fast enough for: over it or onto it, no hanging
				var keep_heading := heading
				heading = move_dir
				speed = hs
				if _try_vault():
					return true
				heading = keep_heading
			if h >= 1.25 and h <= 2.3:
				if h + _feet_clearance() < HANG_DROP + 0.08:
					# too low to hang from: pull straight up
					_end_flip()
					_start_climb(led, true)
					return true
				if velocity.y < -7.5:
					_grab_lock = 0.6
					trick_event.emit("Missed grab - too fast", Q_SKETCHY)
				else:
					_enter_hang(led)
					return true
			elif h >= 0.33 and h < 1.25:
				# fast enough: flow straight over it instead of stopping on top
				if hs >= 3.5:
					var was_heading := heading
					heading = move_dir
					speed = hs
					if _try_vault():
						return true
					heading = was_heading
				if h > AIR_STEP_MAX:
					_end_flip()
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
	if hands_held and _wallrun_lock <= 0.0 and hs >= 4.0 and velocity.y > -4.5 and _flip_upright() and _air_time > 0.08:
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
			# legs still pulled up over an edge: there has to be room for them along the wall
			if not _fits(global_position + n2 * 0.03, 1.76):
				continue
			_end_flip()
			_enter_wallrun(n2, tang)
			return true
	return false


## Hands and feet can reach for things: no flip, or a flip that has come round and is nearly upright again.
func _flip_upright() -> bool:
	if not flip_active:
		return true
	var turns := absf(flip_angle) / TAU
	return turns > 0.6 and absf(turns - roundf(turns)) < 0.22


func _end_flip() -> void:
	flip_active = false
	flip_angle = 0.0
	spin_speed = 0.0
	twist_angle = 0.0
	twist_vel = 0.0
	tuck = 0.0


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
		_sfx(&"wall_kick")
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
		_sfx(&"bar_catch")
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
	_sfx(&"whoosh_flip")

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
	# he keeps the side he lands on: 180 turns end facing backwards ("switch"), nothing turns him round by itself
	var base := -dir if air_switch else dir
	var new_heading := base if tw_turns % 2 == 0 else -base
	var backwards := ((tw_turns % 2) != 0) != air_switch and hs > 0.3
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
		# the soles are where the capsule ends: only the reference point moves, pose_polish.gd keeps the body in place
		global_position.y += lift
		_cap_y = _cap_h * 0.5
		_shape_node.position.y = _cap_y
	_slide_buf = 0.0
	heading = new_heading
	if backwards and not bail and kind == &"roll":
		keep *= 0.7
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
		_enter_bail(dmg, impact)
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
	if backwards and state == St.GROUND and speed > 0.5:
		fakie = FAKIE_TIME
		if text != "":
			text += " to switch"
	if text != "":
		trick_event.emit(text, quality)
	landed.emit(impact, kind)
	if impact > 4.0:
		rumble(0.2, clampf((impact - 3.0) / 7.0, 0.1, 0.8), 0.15)
	if impact > 3.0:
		_dust(clampf(impact / 7.0, 0.4, 1.3))
	if _cam != null and is_instance_valid(_cam) and _cam.has_method(&"shake") and impact > land_soft:
		_cam.call(&"shake", clampf((impact - land_soft) * 0.03, 0.02, 0.18), 0.25)

var _stumble_time := 0.0
## Seconds left of running backwards after a landing that faces backwards. Flip or Jump go off in that stance.
const FAKIE_TIME := 1.0
var fakie := 0.0
var air_switch := false              # took off while moving backwards


## Backwards on the ground: momentum carries him on, Flip = back flip in the direction he travels.
func _st_fakie(dt: float) -> void:
	skidding = false
	fakie -= dt
	var with := wish_dir.dot(-heading) * wish_mag      # + = stick in the travel direction
	speed = move_toward(speed, 0.0, (3.0 if with > 0.3 else (14.0 if with < -0.3 else 6.0)) * dt)
	if _jump_buf > 0.0 and is_on_floor():
		_do_jump()
		return
	if _slide_buf > 0.0 or speed < 0.8 or fakie <= 0.0:
		fakie = 0.0
		if speed >= 0.8:
			heading = -heading           # quick pivot into the run
		else:
			speed = 0.0
		return
	velocity = -heading * speed
	velocity.y = 0.0 if is_on_floor() else -2.0
	move_and_slide()
	if is_on_wall():
		speed = minf(speed, Vector2(velocity.x, velocity.z).length())
	if is_on_floor():
		_coyote = coyote_time
	else:
		_coyote -= dt
		if _coyote <= 0.0:
			var v := -heading * speed
			_enter_air(false)
			velocity = v
			air_switch = true
var _hit_stop := 0.0
var _wall_miss := 0.0
var _fresh_tuck := false


# --------------------------------------------------------------------------------------------------
# SLIDE / ROLL
# --------------------------------------------------------------------------------------------------
func _enter_slide() -> void:
	_set_state(St.SLIDE)
	_sfx(&"slide_start")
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
	_sfx(&"wall_kick")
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
	shimmy = 0.0
	_corner = {}
	_shimmy_side = 0.0
	velocity = Vector3.ZERO
	var top: Vector3 = led.top
	var target := Vector3(top.x, top.y - HANG_DROP, top.z) + wall_normal * HANG_BACK
	_move_from = global_position
	_move_to = target
	_set_state(St.HANG)
	var from_flip := flip_active
	_end_flip()
	weapon_drawn = false
	trick_event.emit("Flip to cat" if from_flip else "Cat grab", Q_CLEAN if from_flip else Q_INFO)
	_sfx(&"grab")

var _hang_rise := 0.0
var _vault_speed := 0.0
var vault_plant := Vector3.ZERO      # where the hands touch the obstacle


func _st_hang(dt: float) -> void:
	# settle into the hang position
	var k := clampf(state_time / 0.14, 0.0, 1.0)
	var target := _move_to
	if not _corner.is_empty():
		_st_corner(dt)
		return
	if k >= 1.0:
		_update_shimmy(dt)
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
	if wish_mag > 0.5 and _shimmy_side == 0.0 and wish_dir.dot(-wall_normal) > 0.75 and state_time > 0.3:
		_start_climb(_ledge, false)


# --- sideways along the edge ---
const SHIMMY := 1.1             # m/s
const SHIMMY_FAST := 1.8        # with Sprint
const SHIMMY_ACCEL := 7.0
const SHIMMY_END := 0.30        # this much edge has to stay beside him

var shimmy := 0.0               # speed along the edge, + = to his left (read by the visual)
var _shimmy_side := 0.0         # direction the held button stands for, also after a corner
var _shimmy_wish := Vector3.ZERO
var _corner := {}


## The edge of the wall he hangs on, next to a point where his feet could be. Empty when there is none at that height.
func _edge_at(feet: Vector3, n: Vector3) -> Dictionary:
	var y := feet.y + HANG_DROP
	for dy: float in [-0.1, 0.06, -0.26]:
		var from := Vector3(feet.x, y + dy, feet.z) + n * 0.1
		var hit := _ray(from, from - n * (HANG_BACK + 0.45))
		if hit.is_empty() or absf((hit.normal as Vector3).y) > 0.35:
			continue
		var m: Vector3 = hit.normal
		m = Vector3(m.x, 0, m.z).normalized()
		if m.dot(n) < 0.7:
			continue
		var inside: Vector3 = hit.position - m * 0.08
		var top := _ray(Vector3(inside.x, y + 0.32, inside.z), Vector3(inside.x, y - 0.32, inside.z))
		if top.is_empty() or (top.normal as Vector3).y < 0.6:
			continue
		return {"top": Vector3((hit.position as Vector3).x, (top.position as Vector3).y, (hit.position as Vector3).z), "normal": m, "height": HANG_DROP}
	# eaves and round edges
	var led := _probe_ledge_at(feet, -n)
	if not led.is_empty() and absf((led.top as Vector3).y - y) < 0.3 and (led.normal as Vector3).dot(n) > 0.7:
		return led
	return {}


func _hang_feet(led: Dictionary) -> Vector3:
	return led.top - Vector3(0, HANG_DROP, 0) + (led.normal as Vector3) * HANG_BACK


func _update_shimmy(dt: float) -> void:
	var left := wall_normal.cross(Vector3.UP)
	# a button that is held keeps its meaning when he goes around a corner
	if _shimmy_side != 0.0 and (wish_mag < 0.3 or wish_dir.dot(_shimmy_wish) < 0.7):
		_shimmy_side = 0.0
	if _shimmy_side == 0.0 and wish_mag > 0.3 and absf(wish_dir.dot(left)) > 0.6:
		_shimmy_side = signf(wish_dir.dot(left))
		_shimmy_wish = wish_dir
	var want := _shimmy_side * lerpf(SHIMMY, SHIMMY_FAST, sprint_in) * minf(wish_mag * 1.1, 1.0)
	var side := signf(want if want != 0.0 else shimmy)
	if side != 0.0:
		var dir := left * side
		# the edge ends or a wall stands in the way: ease out before it, or go around the corner
		var free := 0.0
		for d: float in [0.04, 0.1, 0.18, 0.28]:
			var p := _move_to + dir * d
			if _edge_at(p + dir * SHIMMY_END, wall_normal).is_empty() or not _fits(p, 1.78):
				break
			free = d
		if free < 0.28:
			if free < 0.05 and want != 0.0 and _find_corner(dir):
				return
			want = clampf(want, -free * 7.0, free * 7.0)
			shimmy = clampf(shimmy, -free * 7.0, free * 7.0)
	shimmy = move_toward(shimmy, want, SHIMMY_ACCEL * dt)
	if absf(shimmy) < 0.01:
		return
	var led := _edge_at(_move_to + left * shimmy * dt, wall_normal)
	if led.is_empty():
		shimmy = 0.0
		return
	var goal := _hang_feet(led)
	if not _fits(goal, 1.78):
		shimmy = 0.0
		return
	# small steps and bends in the edge are followed softly
	_ledge = led
	wall_normal = wall_normal.slerp(led.normal, 1.0 - exp(-14.0 * dt)).normalized()
	heading = -wall_normal
	goal.y = move_toward(_move_to.y, goal.y, 1.6 * dt)
	var along := (goal - _move_to).dot(wall_normal)
	goal += wall_normal * (clampf(along, -1.6 * dt, 1.6 * dt) - along)
	_move_to = goal
	_move_from = goal


func _find_corner(dir: Vector3) -> bool:
	var chest := _move_to + Vector3(0, HANG_DROP - 0.12, 0)
	var n := wall_normal
	var n2 := Vector3.ZERO
	var at := Vector3.ZERO
	var inner := _ray(chest, chest + dir * 0.75)
	if not inner.is_empty():
		n2 = inner.normal
		at = (inner.position as Vector3) + n * 0.05
	else:
		# around the outside: look back at the side face from beyond the edge
		var o := chest + dir * 1.0 - n * (HANG_BACK + SHIMMY_END + 0.03)
		var back := _ray(o, o - dir * 1.2)
		if back.is_empty():
			return false
		n2 = back.normal
		at = back.position
	n2 = Vector3(n2.x, 0, n2.z).normalized()
	if absf(n2.dot(n)) > 0.75:
		return false
	var led := _edge_at(Vector3(at.x, _move_to.y, at.z) + n2 * HANG_BACK, n2)
	if led.is_empty():
		return false
	var to := _hang_feet(led)
	if not _fits(to, 1.78):
		return false
	var ctrl := (_move_to + to) * 0.5
	if inner.is_empty():
		ctrl = to + n * (HANG_BACK + SHIMMY_END + 0.18) + n2 * 0.16
	ctrl.y = (_move_to.y + to.y) * 0.5
	for i in [0.25, 0.5, 0.75]:
		if not _fits(_move_to.lerp(ctrl, i).lerp(ctrl.lerp(to, i), i), 1.78):
			return false
	_corner = {"from": _move_to, "ctrl": ctrl, "to": to, "n1": n, "n2": led.normal, "led": led, "old": _ledge, "t": 0.0,
		"dur": clampf((_move_to.distance_to(ctrl) + ctrl.distance_to(to)) / maxf(absf(_shimmy_side) * lerpf(SHIMMY, SHIMMY_FAST, sprint_in), 0.6), 0.3, 1.1)}
	return true


func _st_corner(dt: float) -> void:
	_corner.t += dt
	var was := global_position
	var k := clampf(_corner.t / _corner.dur, 0.0, 1.0)
	var e := lerpf(k, smoothstep(0.0, 1.0, k), 0.6)
	global_position = (_corner.from as Vector3).lerp(_corner.ctrl, e).lerp((_corner.ctrl as Vector3).lerp(_corner.to, e), e)
	wall_normal = (_corner.n1 as Vector3).slerp(_corner.n2, smoothstep(0.0, 1.0, k)).normalized()
	heading = -wall_normal
	shimmy = _shimmy_side * (global_position - was).length() / dt
	velocity = Vector3.ZERO
	if k >= 1.0:
		_ledge = _corner.led
		_move_to = _corner.to
		_move_from = _move_to
		wall_normal = _corner.n2
		heading = -wall_normal
		_corner = {}
	elif _slide_buf > 0.0:
		_slide_buf = 0.0
		_corner = {}
		_grab_lock = 0.5
		velocity = wall_normal * 0.8
		_enter_air(false)


## Point on the edge for one hand (+1 = left), INF when there is none.
func hang_hand(side: float) -> Vector3:
	var led := {}
	var feet := global_position
	if not _corner.is_empty():
		# the leading hand reaches around first
		var k: float = _corner.t / _corner.dur
		var new: bool = k > (0.3 if side == _shimmy_side else 0.65)
		var n: Vector3 = _corner.n2 if new else _corner.n1
		led = _edge_at((_corner.to if new else _corner.from) + n.cross(Vector3.UP) * (0.2 * side), n)
	else:
		led = _edge_at(feet + wall_normal.cross(Vector3.UP) * (0.24 * side), wall_normal)
	return led.top if not led.is_empty() else Vector3.INF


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
	vault_plant = top - wall_normal * 0.06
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
	_sfx(&"climb")
	_sfx(&"effort_climb")


# --- Over obstacles -------------------------------------------------------------------------------------------
# Every move over an obstacle runs along a planned path with a low capsule that keeps its collision: the path is
# checked before he commits (walls behind, ceilings, beams) and every step is checked again while he moves.
#   vault       on hip and hand onto the top, then BOXSLIDE: real friction, as long as Hands is held
#   vault_step  low obstacles: one foot on top, speed kept (hurdle: thin + fast, no contact)
#   vault_kong  hands first, feet through (Jump)
#   vault_spin  one hand on it, a full turn around himself (Twist)
#   vault_flip  front flip off the hands (Flip)
#   step_up     caught a low ledge in the air with a foot
const LOW_H := 0.9              # capsule height while sliding or tucked
const STEP_H := 1.3             # capsule height while stepping over something low
const LOW_OBSTACLE := 0.72      # up to this height he steps instead of sliding
const AIR_STEP_MAX := 0.75      # ledge above the soles that a foot catches in the air (0.9 with the knee)
const BOX_FRICTION := 2.0       # m/s^2
const BOX_STEER := 0.9          # rad/s
const BOX_BRACE := 16.0         # m/s^2, feet against a wall that comes up
const BOX_BRACE_GAP := 0.5      # the capsule stops this far from it: room for the legs
const MOUNT_RISE := 2.5         # m/s the hips may rise while he gets onto the obstacle

const CURVES: Array[StringName] = [&"vault_kong", &"vault_spin", &"vault_stand", &"vault_drop"]
const OVER_BUFFER := 0.25       # Jump / Twist / Flip this long before or after Hands picks the kind of vault
const HIGH_MAX := 1.75          # walls up to here are vaulted from a sprint...
const HIGH_SPEED := 6.3         # ...from this speed on (m/s)

var _over_want: StringName = &""
var _over_time := 0.0
var _over_side := 1.0
var _twist_lock := false
var vault_turn := 0.0           # turn of the body in a spin vault (rad, visual)
var _ov_far := 0.0              # far end for a Kong over two obstacles
var box_up := false             # standing up from a slide on an object (visual)
var foot_plant := Vector3.ZERO  # where the right foot stands in a step
var foot_plant_on := false
var mount_k := 1.0              # progress of getting onto an obstacle on the hip (visual)
var mount_top := 0.0
var _vault_floor := 0.0
var _low_exit := false
var _fold := 0.0                # the capsule ends this far above the feet (legs pulled up)
var _ov_h := LOW_H
var _ov_from := Vector3.ZERO
var _ov_s := 0.0                # way along the heading
var _ov_edge := 0.0             # way to the near edge
var _ov_depth := 0.0
var _ov_end := 0.0
var _ov_v := 0.0
var _ov_keep := 0.0             # speed he leaves the move with
var _ov_end_v := 99.0
var _ov_top := 0.0
var _ov_vy := 0.0
var _ov_block := 0.0
var _ov_released := false
var _ov_label := ""
var _box_way := 0.0
var _box_named := false


func _low_query(r: float, h: float, bottom: Vector3) -> PhysicsShapeQueryParameters3D:
	_query_shape.radius = r
	_query_shape.height = maxf(h, r * 2.0 + 0.01)
	var q := PhysicsShapeQueryParameters3D.new()
	q.shape = _query_shape
	q.transform = Transform3D(Basis.IDENTITY, bottom + Vector3(0, h * 0.5, 0))
	q.collision_mask = 1
	q.exclude = [get_rid()]
	return q


## Is there room for the capsule with its lower end at `bottom`?
func _fits(bottom: Vector3, h: float) -> bool:
	return get_world_3d().direct_space_state.intersect_shape(_low_query(CAP_R - 0.01, h - 0.02, bottom + Vector3(0, 0.01, 0)), 1).is_empty()


## Lowest free position of the capsule between y_lo and y_hi, INF when there is none.
func _clear_bottom(at: Vector3, y_lo: float, y_hi: float, h: float) -> float:
	var space := get_world_3d().direct_space_state
	var hi := maxf(y_hi, y_lo)
	var q := _low_query(CAP_R - 0.003, h, Vector3(at.x, hi, at.z))
	if not space.intersect_shape(q, 1).is_empty():
		q.transform.origin.y = y_lo + h * 0.5
		return y_lo if space.intersect_shape(q, 1).is_empty() else INF
	if hi - y_lo < 0.001:
		return hi
	q.motion = Vector3(0, y_lo - hi, 0)
	var r := space.cast_motion(q)
	return y_lo if r[0] >= 1.0 else hi + (y_lo - hi) * r[0] + 0.004


## Free way of the low capsule in a direction.
func _free_way(from: Vector3, dir: Vector3, reach: float) -> float:
	var q := _low_query(CAP_R - 0.04, LOW_H - 0.2, from + Vector3(0, 0.14, 0))
	q.motion = dir * reach
	return reach * get_world_3d().direct_space_state.cast_motion(q)[0]


func _vault_y(s: float) -> float:
	match move_kind:
		&"vault_step":
			return lerpf(_ov_from.y, _ov_top, sin(PI * 0.5 * clampf(s / _ov_edge_rise(), 0.0, 1.0)))
		&"step_up":
			return lerpf(_ov_from.y, _ov_top, smoothstep(0.0, 1.0, clampf(_move_time / (_move_dur * 0.78), 0.0, 1.0)))
	return lerpf(_ov_from.y, _ov_top, sin(PI * 0.5 * clampf(s / maxf(_ov_edge - 0.1, 0.25), 0.0, 1.0)))


func _ov_edge_rise() -> float:
	return maxf(_ov_edge + minf(_ov_depth * 0.5, 0.3), 0.3)


func _kong_point(k: float) -> Vector3:
	return _move_from.lerp(_move_ctrl, k).lerp(_move_ctrl.lerp(_move_to, k), k)


## Walks the whole path with the capsule before he commits.
func _path_free() -> bool:
	if move_kind in CURVES:
		for i in range(1, 15):
			var p := _kong_point(float(i) / 14.0)
			if _clear_bottom(p, p.y, maxf(p.y, _ov_top + 0.05), LOW_H) == INF:
				return false
		# and room to come down behind it
		var need := 0.6 if move_kind in [&"vault_kong", &"vault_spin"] else 0.05
		return _free_way(_move_to, heading, 1.2) > need
	var s := 0.0
	while s < _ov_end:
		s = minf(s + 0.1, _ov_end)
		var at := _ov_from + heading * s
		var y := lerpf(_ov_from.y, _ov_top, clampf(s / maxf(_ov_edge, 0.1), 0.0, 1.0))
		if _clear_bottom(at, y, _ov_top + 0.06, _ov_h) == INF:
			return false
	return true


func _try_vault() -> bool:
	var high := speed >= HIGH_SPEED
	var reach := 0.55 + 0.11 * speed
	var led := _probe_ledge(heading, reach, 1.95 if high else 1.6, LOW_H)
	if led.is_empty():
		return false
	var h: float = led.height
	if h < 0.33 or h > (HIGH_MAX if high else 1.4):
		return false
	var face := heading.dot(-(led.normal as Vector3))
	if face < 0.74:
		return false
	_plan(led, face)
	var was_kind := move_kind
	var want := _over_want if _over_time > 0.0 else &""
	# another button picks the trick
	match want:
		&"vault_kong", &"vault_spin":
			if speed >= (4.5 if want == &"vault_kong" else 3.5) and _begin_kong(want):
				return true
		&"vault_flip":
			if speed >= 3.5 and _begin_flip_vault():
				return true
	# low: one running step
	if h < LOW_OBSTACLE and want == &"":
		move_kind = &"vault_step"
		_ov_h = STEP_H
		_ov_v = maxf(speed, 2.4)
		_ov_keep = _ov_v
		_ov_end = _ov_edge + minf(_ov_depth, 0.35)
		if _path_free():
			_begin_over()
			return true
	# on hip and hand over the top
	move_kind = &"vault"
	_ov_h = LOW_H
	_ov_keep = maxf(speed * (0.97 if h <= 1.4 else 0.82), 2.6)
	_ov_end = _ov_edge + 0.2
	if not _path_free():
		move_kind = was_kind
		return false
	_ov_v = minf(_ov_keep, _ov_end * MOUNT_RISE / maxf(h - 0.65, 0.05))
	_begin_over()
	return true


## Hands is held and the obstacle comes within reach in the next moment: the other button waits for it.
func _over_soon() -> bool:
	if not hands_held or speed < 3.5:
		return false
	var led := _probe_ledge(heading, 0.55 + (0.11 + OVER_BUFFER * 0.8) * speed, 1.95, LOW_H)
	return not led.is_empty() and float(led.height) >= 0.33 and float(led.height) <= (HIGH_MAX if speed >= HIGH_SPEED else 1.4) and heading.dot(-(led.normal as Vector3)) >= 0.74


## Measures the obstacle along the running direction.
func _plan(led: Dictionary, face: float) -> void:
	var top: Vector3 = led.top
	_ov_from = global_position
	_ov_top = top.y
	_ov_edge = maxf((global_position - top).dot(led.normal) / face, 0.05)
	var edge := _ov_from + heading * _ov_edge
	_ov_depth = 3.0
	for i in range(1, 21):
		var p := edge + heading * (0.15 * float(i))
		if _ray(Vector3(p.x, _ov_top + 0.5, p.z), Vector3(p.x, _ov_top - 0.3, p.z)).is_empty():
			_ov_depth = 0.15 * float(i) - 0.07
			break
	# the far end of a second obstacle behind a gap he can dive over
	_ov_far = _ov_depth
	var hole := 0.0
	for i in range(1, 25):
		var d := _ov_depth + 0.15 * float(i)
		if d > 3.5 or _ov_depth > 2.4:
			break
		var p := edge + heading * d
		if _ray(Vector3(p.x, _ov_top + 0.5, p.z), Vector3(p.x, _ov_top - 0.4, p.z)).is_empty():
			hole += 0.15
			if hole > 1.5:
				break
		else:
			hole = 0.0
			_ov_far = d + 0.08
	vault_plant = Vector3(edge.x, _ov_top, edge.z) + heading * clampf(_ov_depth * 0.4, 0.08, 0.3)
	# a wall behind the obstacle: arrive only as fast as the legs can brake
	_ov_end_v = _brace_speed(_free_way(Vector3(edge.x, _ov_top + 0.02, edge.z) + heading * 0.2, heading, 2.6), 2.6)


func _brace_speed(free: float, reach: float) -> float:
	return 99.0 if free >= reach - 0.01 else sqrt(2.0 * BOX_BRACE * maxf(free - BOX_BRACE_GAP, 0.0))


func _begin_over() -> void:
	_fold = 0.0
	if state == St.AIR:
		# pulled-up legs: the soles are where the capsule ends
		_ov_from.y += maxf(_cap_y - _cap_h * 0.5, 0.0)
		global_position.y = _ov_from.y
	else:
		_vault_floor = _ov_from.y if state != St.BOXSLIDE else _vault_floor
	if state == St.AIR:
		_vault_floor = minf(support_y, _ov_from.y)
	if state == St.BOXSLIDE:
		_sfx_loop(&"slide_loop", false)
	_jump_buf = 0.0
	_over_time = 0.0
	_ov_s = 0.0
	_ov_vy = 0.0
	_ov_block = 0.0
	_ov_released = false
	_move_time = 0.0
	_vault_speed = speed
	flip_active = false
	twist_angle = 0.0
	tuck = 0.0
	mount_top = _ov_top
	mount_k = 1.0
	foot_plant_on = false
	box_up = false
	var rise := _ov_top - _ov_from.y
	var label := ""
	match move_kind:
		&"vault":
			mount_k = 0.0
			_move_dur = _ov_end / maxf(_ov_v, 0.5)
			if _ov_depth <= 1.3:
				label = "Speed vault" if _vault_speed >= 3.5 else "Step vault"
			if rise > 1.4:
				label = "High vault"
			_box_named = _ov_depth <= 1.3 or rise > 1.4
			_box_way = 0.0
			_sfx(&"vault_slap")
		&"vault_flip":
			mount_k = 0.0
			_move_dur = _ov_end / maxf(_ov_v, 0.5)
			label = "Flip vault"
			_sfx(&"vault_slap")
		&"vault_step":
			var hurdle := _ov_depth <= 0.5 and _ov_v >= 7.0
			foot_plant = _ov_from + heading * _ov_edge_rise()
			foot_plant.y = _ov_top
			if hurdle:
				foot_plant = Vector3.INF
				_ov_top += 0.1
			var t_plant := _ov_edge_rise() / _ov_v
			_move_dur = t_plant / 0.47
			if _ov_depth <= 1.3:
				_move_dur = _ov_leave() / _ov_v + (0.5 + sqrt(0.25 + 19.6 * rise)) / 9.81
			label = "Hurdle" if hurdle else "Step vault"
			_sfx(&"jump")
		&"step_up":
			_move_dur = clampf(0.17 + 0.26 * rise, 0.18, 0.36)
			foot_plant = _ov_from + heading * (_ov_edge + 0.1)
			foot_plant.y = _ov_top
			_sfx(&"step_up")
			if rise > 0.25:
				label = "Step up"
	if move_kind == &"vault":
		weapon_drawn = false
	_set_state(St.VAULT)
	if visual != null:
		visual.call(&"on_event", move_kind)
	_ov_label = ""
	if move_kind == &"vault":
		_ov_label = label      # named once it is certain that no other button follows
	elif label != "":
		trick_event.emit(label, Q_CLEAN if label != "Step up" else Q_INFO)


func _ov_leave() -> float:
	return maxf(_ov_edge_rise() + 0.2, _ov_edge + _ov_depth - 0.35)


## Hands first, feet through (Kong), or one hand and a full turn (spin): a planned curve, the tucked legs clear the obstacle.
func _begin_kong(kind: StringName) -> bool:
	if _ov_depth > 2.4:
		return false
	var was := move_kind
	var edge := _ov_from + heading * _ov_edge
	var mid_vault := state == St.VAULT
	var h := _ov_top - (_vault_floor if mid_vault else _ov_from.y)
	var v := _vault_speed if mid_vault else speed
	var kong := kind == &"vault_kong"
	var ok := false
	for far: float in ([_ov_far, _ov_depth] if kong and v >= 5.5 else [_ov_depth]):
		_move_from = global_position + Vector3(0, maxf(_cap_y - _cap_h * 0.5, 0.0) if state == St.AIR else 0.0, 0)
		_move_ctrl = edge + heading * (far * 0.5)
		_move_ctrl.y = _ov_top + (0.95 if kong else 0.75)
		_move_to = edge + heading * (far + 0.5)
		_move_to.y = _ov_top - minf(h * 0.35, 0.35)
		move_kind = kind
		if _path_free():
			ok = true
			break
	if not ok:
		move_kind = was
		return false
	var dist := _move_from.distance_to(_move_ctrl) + _move_ctrl.distance_to(_move_to)
	_move_dur = clampf(dist / maxf(v, 5.0), 0.34, 0.75)
	if not mid_vault:
		_vault_floor = minf(support_y, _move_from.y) if state == St.AIR else _ov_from.y
	if state == St.BOXSLIDE:
		_sfx_loop(&"slide_loop", false)
	_vault_speed = v
	_fold = 0.0
	_ov_h = LOW_H
	_ov_block = 0.0
	_jump_buf = 0.0
	_over_time = 0.0
	_move_time = 0.0
	mount_k = 1.0
	foot_plant_on = false
	box_up = false
	flip_active = false
	twist_angle = 0.0
	tuck = 0.0
	weapon_drawn = false
	vault_turn = 0.0
	_twist_lock = not kong
	_set_state(St.VAULT)
	if visual != null:
		visual.call(&"on_event", kind)
	trick_event.emit("Kong vault" if kong else "360 vault", Q_CLEAN)
	_sfx(&"vault_slap")
	return true


## Front flip off the hands: up to the edge like every vault, then real flight with a real flip.
func _begin_flip_vault() -> bool:
	if _ov_end_v < 90.0 and _ov_end_v < 5.5:
		return false      # a wall right behind it
	var was := move_kind
	move_kind = &"vault_flip"
	_ov_h = LOW_H
	_ov_end = _ov_edge + 0.05
	var over := _ov_from + heading * (_ov_edge + 0.3)
	if not _path_free() or not _fits(Vector3(over.x, _ov_top + 0.05, over.z), 1.8):
		move_kind = was
		return false
	_ov_keep = maxf((_vault_speed if state == St.VAULT else speed) * 0.92, 3.0)
	_ov_v = minf(_ov_keep, _ov_end * MOUNT_RISE / maxf(_ov_top - _ov_from.y - 0.65, 0.05))
	_begin_over()
	return true


func _st_vault(dt: float) -> void:
	_move_time += dt
	var was := global_position
	if move_kind in CURVES:
		var p := _kong_point(clampf(_move_time / _move_dur, 0.0, 1.0))
		var b := _clear_bottom(p, p.y, maxf(p.y, _ov_top + 0.05), LOW_H)
		if b == INF:
			_vault_blocked(dt)
			return
		_fold = b - p.y
		global_position = p
		velocity = (p - was) / dt
		if move_kind == &"vault_spin":
			vault_turn = _over_side * TAU * smoothstep(0.0, 1.0, clampf(_move_time / _move_dur, 0.0, 1.0))
		if _move_time >= _move_dur and (move_kind == &"vault_stand" or move_kind == &"vault_drop"):
			_vault_to_air(_move_exit_vel)
			return
		if _move_time >= _move_dur:
			vault_turn = 0.0
			_vault_to_air(heading * _vault_speed + Vector3(0, 1.5 if move_kind == &"vault_kong" else 0.5, 0))
		return
	if move_kind == &"vault" and _over_time > 0.0 and _move_time < _move_dur * 0.5 and _vault_speed >= 3.5:
		# the other button came a moment after Hands
		if _over_want == &"vault_flip":
			var left := {"s": _ov_from, "e": _ov_edge}
			_ov_edge = maxf(_ov_edge - _ov_s, 0.05)
			_ov_from = global_position
			if _begin_flip_vault():
				return
			_ov_from = left.s
			_ov_edge = left.e
			_ov_h = LOW_H
			_ov_end = _ov_edge + 0.2
		elif _begin_kong(_over_want):
			return
		_over_time = 0.0
	if _ov_label != "" and _move_time >= _move_dur * 0.5:
		trick_event.emit(_ov_label, Q_CLEAN)
		_ov_label = ""
	_ov_released = _ov_released or not hands_held
	# brake for a wall behind it
	var v := _ov_v
	if move_kind == &"vault" and _ov_end_v < 90.0:
		v = maxf(minf(v, sqrt(_ov_end_v * _ov_end_v + 2.0 * BOX_BRACE * maxf(_ov_end - _ov_s, 0.0))), 0.8)
	var s := _ov_s + v * dt
	var at := _ov_from + heading * s
	var y := _vault_y(s)
	var falling := move_kind == &"vault_step" and _ov_depth <= 1.3 and s > _ov_leave()
	if falling:
		_ov_vy = (0.5 if _ov_vy == 0.0 else _ov_vy) - gravity * dt
		y = was.y + _ov_vy * dt
	var low := _clear_bottom(at, y, maxf(y, _ov_top + 0.06), _ov_h)
	if low == INF or low - maxf(was.y + _fold, y) > 0.6 and _ov_s > _ov_edge:
		_vault_blocked(dt)
		return
	_ov_block = 0.0
	_ov_s = s
	_fold = maxf(low - y, 0.0)
	if move_kind == &"vault" or move_kind == &"vault_flip":
		# lies on the surface: nothing hangs below the capsule
		y = low
		_fold = 0.0
		mount_k = clampf(s / _ov_end, 0.0, 1.0)
	global_position = Vector3(at.x, y, at.z)
	velocity = heading * v
	velocity.y = (y - was.y) / dt if mount_k >= 1.0 and move_kind != &"vault" and move_kind != &"vault_flip" else 0.0
	if mount_k < 1.0 and _ov_top - _ov_from.y > 1.25:
		velocity.y = (_ov_top - _ov_from.y - 0.65) / _move_dur      # high: a real jump onto the hands
	match move_kind:
		&"vault":
			if s >= _ov_end:
				mount_k = 1.0
				speed = minf(_ov_keep, _ov_end_v)
				move_kind = &""
				_enter_boxslide()
		&"vault_flip":
			if s >= _ov_end:
				_vault_to_air(heading * _ov_keep + Vector3(0, 2.9, 0))
				_since_takeoff = 0.0
				_start_flip(1.2, &"front")      # the hands push as well
				_sfx(&"effort_jump")
		&"vault_step":
			var k := _move_time / _move_dur
			foot_plant_on = foot_plant.is_finite() and k > 0.28 and absf(s - _ov_edge_rise()) < 0.45
			if falling:
				var g := _ray(Vector3(at.x, y + _fold + 0.3, at.z), Vector3(at.x, y - 0.05, at.z))
				if not g.is_empty() and (g.normal as Vector3).y > 0.69:
					global_position.y += _fold
					_fold = 0.0
					_vault_to_ground()
				elif _ov_vy < -4.3:
					_vault_to_air(velocity)
			elif _ov_depth > 1.3 and s >= _ov_edge_rise() + 0.1:
				_vault_to_ground()
		&"step_up":
			foot_plant_on = s < _ov_edge + 0.5
			if _move_time >= _move_dur * 0.78 and _fold < 0.02 and s >= _ov_edge + 0.02:
				_vault_to_ground()
			elif _move_time > _move_dur + 0.5:
				_vault_to_air(velocity)


## Something is in the way that was not there before: wait a moment for it, then come down where he is.
func _vault_blocked(dt: float) -> void:
	_ov_block += dt
	vault_turn = 0.0
	velocity = Vector3.ZERO
	if _ov_block < 0.1:
		return
	_vault_to_air(Vector3.ZERO)


func _vault_to_ground() -> void:
	speed = _ov_keep
	foot_plant_on = false
	move_kind = &""
	velocity = heading * speed
	_coyote = coyote_time
	apply_floor_snap()
	_set_state(St.GROUND)


func _vault_to_air(vel: Vector3) -> void:
	velocity = vel
	speed = Vector2(vel.x, vel.z).length()
	foot_plant_on = false
	mount_k = 1.0
	move_kind = &""
	_cap_h = _ov_h
	_cap_y = _fold + _ov_h * 0.5
	_enter_air(false)
	_air_time = 0.1


## Legs stretch down again as soon as there is room below.
func _unfold(dt: float) -> float:
	if _fold <= 0.0:
		return 0.0
	var next := maxf(_fold - 5.0 * dt, 0.0)
	if _fits(global_position + Vector3(0, next, 0), 0.7):
		_fold = next
	return _fold


# --- Hands from standing ------------------------------------------------------------------------------------------
# A fresh press while standing or walking slowly finds the move that fits the place in front of him.
const DROP_HANG := 2.02         # a drop at least this deep has room to hang with stretched arms
const DROP_HOP := 0.55

var _hands_press := 0.0
var _lower_led := {}
var _lower_head := Vector3.ZERO


func _stand_hands() -> bool:
	var dir := wish_dir if wish_mag > 0.3 else heading
	var led := _probe_ledge(dir, 0.6, 2.85, 1.5)
	if led.is_empty():
		led = _probe_ledge(dir, 0.6, 1.9, LOW_H)
	if not led.is_empty():
		var n: Vector3 = led.normal
		if dir.dot(-n) < 0.6:
			return false
		var h: float = led.height
		if h < 0.33:
			return false
		heading = -n
		if h > 1.75:
			# jump for the edge; in the air the hands catch it
			var gap := (global_position - (led.top as Vector3)).dot(n)
			if h > 2.8:
				return false
			speed = 0.0
			_do_jump()
			velocity = -n * clampf((gap - HANG_BACK) / 0.25, 0.0, 1.6) + Vector3(0, jump_speed, 0)
			_grab_lock = 0.14
			return true
		speed = maxf(speed, 2.0)
		_plan(led, 1.0)
		if h < LOW_OBSTACLE:
			if _try_vault():
				return true
		elif h <= 1.25 and _ov_depth <= 1.1:
			# one hand on it, the legs swing over
			var edge := _ov_from + heading * _ov_edge
			if _begin_curve(&"vault_stand", edge + heading * (_ov_depth * 0.5) + Vector3(0, _ov_top + 0.6 - edge.y, 0),
					edge + heading * (_ov_depth + 0.45) + Vector3(0, _ov_top - minf(h * 0.45, 0.45) - edge.y, 0), 0.72, heading * 2.4):
				trick_event.emit("Step vault", Q_INFO)
				return true
		if not _probe_ledge(heading, 0.65, 1.9, 1.5).is_empty():
			_start_climb(led, false)
			trick_event.emit("Climb up", Q_INFO)
			return true
		if _try_vault():
			return true
		speed = 0.0
		return false
	return _try_edge(dir)


## A drop in front of him: lower himself into the hang, or hop down with one hand on the edge.
func _try_edge(dir: Vector3) -> bool:
	var y := global_position.y
	var out := -1.0
	for i in range(1, 13):
		var p := global_position + dir * (0.05 * float(i) + 0.05)
		if _ray(Vector3(p.x, y + 0.4, p.z), Vector3(p.x, y - DROP_HOP, p.z)).is_empty():
			out = 0.05 * float(i) + 0.05
			break
	if out < 0.0 or _free_way(global_position, dir, out + 0.7) < out + 0.65:
		return false
	var lip := global_position + dir * out
	var face := _ray(Vector3(lip.x, y - 0.12, lip.z) + dir * 0.4, Vector3(lip.x, y - 0.12, lip.z) - dir * 0.6)
	if face.is_empty() or absf((face.normal as Vector3).y) > 0.3:
		return false
	var n: Vector3 = face.normal
	n = Vector3(n.x, 0, n.z).normalized()
	if n.dot(dir) < 0.5:
		return false
	var edge: Vector3 = face.position
	edge.y = y
	var deep := edge + n * 0.45
	var ground := _ray(deep + Vector3(0, 0.3, 0), deep - Vector3(0, 30.0, 0))
	var drop := 30.0 if ground.is_empty() else y - (ground.position as Vector3).y
	if drop >= DROP_HANG and _fits(edge + n * HANG_BACK - Vector3(0, HANG_DROP, 0), 1.8):
		_lower_led = {"top": edge, "normal": n, "height": 0.0}
		_lower_head = heading
		_move_from = global_position
		_move_ctrl = edge - n * 0.42
		_move_to = edge + n * HANG_BACK - Vector3(0, HANG_DROP, 0)
		_move_time = 0.0
		_move_dur = 0.34
		wall_normal = n
		vault_plant = edge - n * 0.06
		move_kind = &"turn"
		weapon_drawn = false
		speed = 0.0
		velocity = Vector3.ZERO
		_set_state(St.CLIMB)
		return true
	_ov_from = global_position
	_ov_top = y
	heading = n
	vault_plant = edge - n * 0.1
	var gap := (edge - global_position).dot(n)
	if _begin_curve(&"vault_drop", global_position + n * gap + Vector3(0, 0.22, 0), global_position + n * (gap + 0.55) - Vector3(0, 0.45, 0), 0.5, n * 1.9 - Vector3(0, 1.6, 0)):
		trick_event.emit("Drop vault", Q_INFO)
		return true
	return false


## Turn his back to the drop, then the climb in reverse: down over the edge until he hangs on it.
func _st_lower(dt: float) -> void:
	_move_time += dt
	var was := global_position
	var k := clampf(_move_time / _move_dur, 0.0, 1.0)
	if move_kind == &"turn":
		var e := smoothstep(0.0, 1.0, k)
		global_position = _move_from.lerp(_move_ctrl, e)
		var a := _lower_head.signed_angle_to(-wall_normal, Vector3.UP)
		heading = _lower_head.rotated(Vector3.UP, a * e).normalized()
		if k >= 1.0:
			move_kind = &"lower"
			_move_time = 0.0
			_move_dur = 0.72
			_move_from = global_position
			_move_ctrl = _lower_led.top + wall_normal * (HANG_BACK + 0.05) + Vector3(0, 0.1, 0)
			if visual != null:
				visual.call(&"on_event", &"lower")
			_sfx(&"grab")
	else:
		var e := k * k * (3.0 - 2.0 * k)
		global_position = _move_from.lerp(_move_ctrl, e).lerp(_move_ctrl.lerp(_move_to, e), e)
		if k >= 1.0:
			move_kind = &""
			velocity = Vector3.ZERO
			_enter_hang(_lower_led)
			return
	velocity = (global_position - was) / dt


## A short curve at walking speed with the same checks as the Kong.
func _begin_curve(kind: StringName, ctrl: Vector3, to: Vector3, dur: float, exit: Vector3) -> bool:
	var was := move_kind
	_move_from = global_position
	_move_ctrl = ctrl
	_move_to = to
	move_kind = kind
	if not _path_free():
		move_kind = was
		return false
	_move_dur = dur
	_move_exit_vel = exit
	_vault_floor = global_position.y
	_vault_speed = Vector2(exit.x, exit.z).length()
	_fold = 0.0
	_ov_h = LOW_H
	_ov_block = 0.0
	_over_time = 0.0
	_move_time = 0.0
	mount_k = 1.0
	foot_plant_on = false
	box_up = false
	weapon_drawn = false
	_set_state(St.VAULT)
	if visual != null:
		visual.call(&"on_event", kind)
	_sfx(&"vault_slap")
	return true


# --- sprint up a wall -------------------------------------------------------------------------------------------
# The run-up speed is turned upwards by the first step; from then on it is a throw against gravity, the feet only keep
# him at the wall. Feet rise by (WALLUP_TURN * v)^2 / 2g: 1.6 m at 9 m/s, 0.7 m at 6 m/s.
const WALLUP_MIN := 6.0         # m/s towards the wall
const WALLUP_TURN := 0.625
const WALLUP_LOW := 1.9         # lower walls are for the hands
const WALLUP_GAP := 0.40        # body axis to wall while he runs up


func _try_wallup() -> bool:
	if speed < WALLUP_MIN or sprint_in < 0.3 or wish_mag < 0.5 or not is_on_floor() or _wallrun_lock > 0.0:
		return false
	var reach := WALLUP_GAP + 0.05 + speed * 0.035
	var n := Vector3.ZERO
	for y: float in [0.35, 1.0, WALLUP_LOW]:
		var a := global_position + Vector3(0, y, 0)
		var hit := _ray(a, a + heading * (reach + 0.1))
		if hit.is_empty() or absf((hit.normal as Vector3).y) > 0.15:
			return false
		n = hit.normal
	n = Vector3(n.x, 0, n.z).normalized()
	if heading.dot(-n) < cos(deg_to_rad(36.0)) or wish_dir.dot(-n) < 0.6:
		return false
	# no ceiling right above
	if not _fits(global_position + Vector3(0, 0.5, 0), 1.8):
		return false
	var into := speed * heading.dot(-n)
	var tang := heading * speed + n * into
	wall_normal = n
	heading = -n
	velocity = tang * 0.35 - n * into * 0.5 + Vector3(0, into * WALLUP_TURN, 0)
	speed = 0.0
	_last_wall_normal = Vector3.ZERO
	_set_state(St.WALLUP)
	trick_event.emit("Wall sprint", Q_CLEAN)
	_sfx(&"wall_step")
	_sfx(&"effort_jump")
	return true


func _st_wallup(dt: float) -> void:
	velocity.y -= gravity * dt
	# over the edge as soon as a knee gets onto it
	_air_time += dt
	if velocity.y > -1.0 and _try_air_step(heading, 3.6):
		return
	var led := _probe_ledge(heading, 0.6, 2.45)
	if not led.is_empty():
		var h: float = led.height
		if hands_held and h >= 1.25 and h <= 2.3 and h + _feet_clearance() >= HANG_DROP + 0.08:
			_enter_hang(led)
			return
		if h <= 1.45 and velocity.y < 1.2 and velocity.y > -1.0:
			# the last bit with the hands
			_start_climb(led, true)
			return
	if _jump_buf > 0.0:
		_jump_buf = 0.0
		_wallup_off(false)
		return
	var hit := _ray(get_com_position(), get_com_position() + heading * 1.4)
	if hit.is_empty():
		hit = _ray(global_position + Vector3(0, 0.1, 0), global_position + Vector3(0, 0.1, 0) + heading * 1.4)
	var lost := hit.is_empty()
	var gap := 0.5 if lost else (get_com_position() - (hit.position as Vector3)).dot(wall_normal)
	var side := velocity.slide(wall_normal)
	side.y = 0.0
	side *= exp(-3.0 * dt)
	var v := side - wall_normal * clampf((gap - WALLUP_GAP) * 14.0, -2.0, 7.0)
	velocity.x = v.x
	velocity.z = v.z
	move_and_slide()
	if is_on_floor() and state_time > 0.1:
		velocity.y = 0.0
		_set_state(St.GROUND)
		return
	if is_on_ceiling():
		velocity.y = minf(velocity.y, 0.0)
	if lost or velocity.y < -0.8 or _slide_buf > 0.0:
		# no speed left: he drops off, still facing the wall
		_wallrun_lock = 0.35
		var vy := velocity.y
		_enter_air(false)
		velocity = wall_normal * 0.7 + Vector3(0, vy, 0)
		_air_time = 0.2


func _wallup_off(flip: bool) -> void:
	var up := maxf(velocity.y, 0.0) * 0.45
	_grab_lock = 0.35
	_wall_kick_lock = 0.25
	_wallrun_lock = 0.35
	if flip:
		velocity = wall_normal * 2.7 + Vector3(0, 3.0 + up, 0)
		heading = -wall_normal
		_enter_air(true)
		_start_flip(1.0, &"back")
		trick_event.emit("Wall flip", Q_INFO)
	else:
		velocity = wall_normal * 3.4 + Vector3(0, 2.7 + up, 0)
		heading = wall_normal
		_enter_air(true)
		trick_event.emit("Wall kick-off", Q_INFO)
	_last_wall_normal = wall_normal
	_sfx(&"wall_kick")
	_sfx(&"effort_jump")


# --- sliding on an object, as long as Hands is held ---
func _enter_boxslide() -> void:
	_coyote = coyote_time
	box_up = false
	_fold = 0.0
	_set_state(St.BOXSLIDE)
	apply_floor_snap()
	_sfx_loop(&"slide_box_loop", true)


func _leave_boxslide() -> void:
	_sfx_loop(&"slide_loop", false)


# Letting go: he looks ahead where he will be once he stands. Still on the top: he gets up there (braking a little if it
# is close). Otherwise he stays down and leaves over the edge, like in every slide-over.
const RISE_TIME := 0.36
const RISE_RUN := 2.5           # from this speed he comes up straight into the run
const RISE_BRAKE := 7.0         # m/s^2 he may brake to stay on top
const RISE_STOP := 9.0          # m/s^2 to come to a stand when no direction is held
const RISE_MARGIN := 0.25       # the body ends at least this far from the edge

var _up_t := 0.0
var _up_decel := 0.0


## Length of the surface in front of him, seen along the heading.
func _top_ahead(reach: float) -> float:
	var y := global_position.y
	var miss := 0
	var i := 1
	while 0.1 * i <= reach:
		var p := global_position + heading * (0.1 * i)
		var g := _ray(Vector3(p.x, y + 0.35, p.z), Vector3(p.x, y - 0.3, p.z))
		if g.is_empty():
			miss += 1
			if miss > 2:
				return 0.1 * (i - 3)
		else:
			miss = 0
			y = (g.position as Vector3).y
		i += 1
	return reach - 0.1 * miss


func _rise_plan() -> bool:
	_up_decel = BOX_FRICTION
	if is_on_floor():
		_up_decel -= (Vector3.DOWN * gravity).slide(get_floor_normal()).dot(heading)
	var way := speed * RISE_TIME
	var room := _top_ahead(maxf(way, speed * speed / (2.0 * RISE_STOP)) + 0.6) - RISE_MARGIN
	if speed < 0.4:
		return true
	if room <= 0.0:
		return false
	if wish_mag < 0.3:
		# no direction held: he wants to stay there
		var need := speed * speed / (2.0 * room)
		if need <= RISE_STOP:
			_up_decel = maxf(_up_decel, need)
			return true
		# too fast to stop on it, but there is time to get up: brakes as hard as the soles can
		_up_decel = RISE_BRAKE
	if way - 0.5 * _up_decel * RISE_TIME * RISE_TIME > room:
		_up_decel = 2.0 * (way - room) / (RISE_TIME * RISE_TIME)
	return _up_decel <= RISE_BRAKE


## Returns false when he has to go back down (no head room).
func _box_rise(dt: float) -> bool:
	_up_t += dt
	if _jump_buf > 0.0:
		box_up = false
		_do_jump()
		return true
	speed = clampf(speed - _up_decel * dt, 0.0, 14.0)
	velocity = heading * speed
	velocity.y = 0.0 if is_on_floor() else velocity.y - gravity * dt
	move_and_slide()
	_after_ground_move(dt)
	if not is_on_floor():
		_coyote -= dt
		if _coyote <= 0.0:
			box_up = false
			_enter_air(false)
			return true
	else:
		_coyote = coyote_time
	if _up_t >= RISE_TIME:
		if not _can_stand():
			box_up = false
			return false
		box_up = false
		_rise_hold = 0.6 if wish_mag < 0.3 else 0.0
		_set_state(St.GROUND)
	return true

var _rise_hold := 0.0           # just got up without a direction held: he stops before the edge


func _st_boxslide(dt: float) -> void:
	_ov_released = _ov_released or not hands_held
	# the next obstacle on top of this one
	if hands_held and speed > 1.8 and _try_vault():
		return
	var stand := _can_stand()
	_slide_stand_blocked = not stand
	if box_up:
		if _box_rise(dt):
			return
	elif (_ov_released or not hands_held) and stand and _rise_plan():
		box_up = true
		_up_t = 0.0
		_leave_boxslide()
		if not _box_named:
			trick_event.emit("Vault up", Q_CLEAN)
			_box_named = true
		if visual != null:
			visual.call(&"on_event", &"box_up" if speed < RISE_RUN else &"box_up_run")
		_box_rise(dt)
		return
	if _jump_buf > 0.0 and stand:
		_exit_slide_to_air()
		return
	if _slide_buf > 0.0 and speed > 1.5:
		_slide_buf = 0.0
		_enter_slide()
		return
	var decel := BOX_FRICTION
	if is_on_floor():
		decel -= (Vector3.DOWN * gravity).slide(get_floor_normal()).dot(heading)
	speed = clampf(speed - decel * dt, 0.0, 14.0)
	if not hands_held and not stand:
		# nothing to stand up into: crawl on until there is
		speed = maxf(speed, 1.2)
	# a wall comes up: the feet brake against it, unless he can go over it
	var ahead := 0.7 + speed * speed / (2.0 * BOX_BRACE) + speed * 0.05
	var free := _free_way(global_position, heading, ahead)
	if free < ahead - 0.01 and speed > 0.0:
		var led := _probe_ledge(heading, ahead, 1.6, LOW_H) if hands_held and speed > 1.9 else {}
		if led.is_empty() or float(led.height) > 1.4 or float(led.height) < 0.33 or heading.dot(-(led.normal as Vector3)) < 0.74:
			speed = minf(speed, _brace_speed(free, ahead))
	if wish_mag > 0.0:
		var ang := heading.signed_angle_to(wish_dir, Vector3.UP)
		var rate := BOX_STEER if speed > 1.5 else 2.5
		heading = heading.rotated(Vector3.UP, clampf(ang, -rate * dt, rate * dt)).normalized()
	velocity = heading * speed
	velocity.y = 0.0 if is_on_floor() else velocity.y - gravity * dt
	var was := global_position
	move_and_slide()
	_after_ground_move(dt)
	_slide_sweep()
	_box_way += was.distance_to(global_position)
	if not _box_named and _box_way > 1.3:
		_box_named = true
		trick_event.emit("Box slide", Q_CLEAN)
	if is_on_floor():
		_coyote = coyote_time
		return
	# a gap shorter than his body: the legs already lie on the other side
	var over := _ray(global_position + heading * 0.75 + Vector3(0, 0.3, 0), global_position + heading * 0.75 + Vector3(0, -0.12, 0))
	if not over.is_empty() and speed > 2.0 and absf((over.position as Vector3).y - was.y) < 0.1:
		global_position = Vector3(was.x, was.y, was.z) + heading * speed * dt
		if not _fits(global_position, LOW_H):
			global_position = was
		_coyote = coyote_time
		return
	_leave_boxslide()
	velocity = heading * speed + Vector3(0, minf(velocity.y, 0.0), 0)
	# the legs swing down over the edge: the feet are lower now, the hips stay where they are
	var drop := minf(0.55 * clampf((speed - 1.0) / 2.0, 0.0, 1.0), _feet_clearance() - 0.05)
	if drop > 0.1:
		_fold = drop
		global_position.y -= drop
		_cap_y = drop + _cap_h * 0.5
	_enter_air(false)
	_air_time = 0.1


## In the air, a ledge up to knee height above the soles: a foot catches it and pushes him up, speed kept.
func _try_air_step(move_dir: Vector3, hs: float) -> bool:
	if flip_active or dive_kick > 0.0 or _grab_lock > 0.0:
		return false
	var dir := move_dir
	if hs < 1.0:
		if wish_mag < 0.3:
			return false
		dir = wish_dir
	elif wish_mag > 0.3 and wish_dir.dot(move_dir) < -0.3:
		return false      # he wants away from it
	var feet := global_position + Vector3(0, maxf(_cap_y - _cap_h * 0.5, 0.0), 0)
	var v := maxf(hs, 1.0)
	var reach := CAP_R + 0.08 + v * 0.045
	var hit := {}
	for y: float in [0.04, 0.14, 0.3, 0.5, 0.7, 0.88]:
		var a := feet + Vector3(0, y, 0)
		hit = _ray(a, a + dir * (reach + 0.2))
		if not hit.is_empty() and absf((hit.normal as Vector3).y) < 0.3:
			break
		hit = {}
	if hit.is_empty():
		return false
	var n: Vector3 = hit.normal
	n = Vector3(n.x, 0, n.z).normalized()
	var face := dir.dot(-n)
	if face < 0.6:
		return false
	var wp: Vector3 = hit.position
	# height of the soles when the body gets there
	var gap := maxf((feet - wp).dot(n) - CAP_R, 0.0)
	var t := gap / (v * face)
	if t > 0.05:
		return false
	var inside := wp - n * 0.08
	var down := _ray(Vector3(inside.x, feet.y + 1.05, inside.z), Vector3(inside.x, feet.y - 0.02, inside.z))
	if down.is_empty() or (down.normal as Vector3).y < 0.7:
		return false
	var top: Vector3 = down.position
	var h := top.y - feet.y
	var h_then := h - (velocity.y * t - 0.5 * gravity * t * t)
	if h < 0.02 or h_then < 0.02 or h > (AIR_STEP_MAX if hands_held else 0.9):
		return false
	# nothing to catch when he lands on the floor in front of it first and it is only a kerb
	var was_heading := heading
	var was_kind := move_kind
	var was_speed := speed
	heading = dir
	speed = hs
	_ov_from = feet
	_plan({"top": Vector3(wp.x, top.y, wp.z), "normal": n, "height": h}, face)
	_ov_from = feet
	move_kind = &"step_up"
	_ov_h = STEP_H
	_ov_v = maxf(hs * 0.95, 1.6)
	_ov_keep = _ov_v
	_ov_end = _ov_edge + 0.1
	if not _path_free():
		_ov_h = LOW_H
		if not _path_free():
			heading = was_heading
			speed = was_speed
			move_kind = was_kind
			return false
	_ov_from = global_position
	_begin_over()
	return true


func _st_scripted(dt: float) -> void:
	if move_kind == &"turn" or move_kind == &"lower":
		_st_lower(dt)
		return
	_move_time += dt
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
			_shape_node.disabled = false      # off while he climbs
			apply_floor_snap()      # the path ends 2 cm above the top: without it he counts as falling for a moment
			_set_state(St.GROUND)


# --------------------------------------------------------------------------------------------------
# BAIL / GET UP
# --------------------------------------------------------------------------------------------------
var _getup_dur := 0.9
var _getup_shift := Vector3.ZERO


func _ragdoll() -> Ragdoll:
	return visual.get(&"ragdoll") if visual != null else null


## Head or shoulder first into the floor, a wall or an obstacle: the body, not the animation, decides what happens next.
func _head_impact(dt: float) -> bool:
	var rd := _ragdoll()
	# an upright body is protected by the capsule
	if rd == null or (visual.get(&"pivot") as Node3D).basis.y.y > 0.8:
		return false
	var hit := rd.find_impact(dt, 2.5)
	if hit.is_empty():
		return false
	var into := maxf(-velocity.dot(hit.normal), 0.0)
	var turns := int(round(flip_angle / TAU))
	var text := _flip_name(turns) if flip_active and turns >= 1 else ""
	speed = 0.0
	_enter_bail(maxf(into - 6.0, 0.0) * 7.0 + 12.0, hit.speed)
	trick_event.emit((text + " - bail") if text != "" else "Bail", Q_BAIL)
	landed.emit(hit.speed, &"bail")
	rumble(0.8, 1.0, 0.35)
	return true


func _start_ragdoll(impact: float) -> bool:
	var rd := _ragdoll()
	if rd == null or not rd.begin():
		return false
	flip_active = false
	spin_speed = 0.0
	twist_vel = 0.0
	tuck = 0.0
	blade_time = -1.0
	kick_time = -1.0
	# the capsule becomes a ball around the hips
	_cap_h = CAP_R * 2.0 + 0.02
	_cap_y = clampf(rd.hips_position().y - global_position.y, _cap_h * 0.5, 1.5)
	var force := clampf(impact / 10.0, 0.25, 1.0)
	_hit_stop = 0.03 + 0.05 * force
	_sfx(&"bail")
	_dust(0.5 + force * 0.8)
	if _cam != null and is_instance_valid(_cam) and _cam.has_method(&"shake"):
		_cam.call(&"shake", 0.12 + 0.28 * force, 0.3 + 0.15 * force)
	_st_ragdoll(get_physics_process_delta_time())
	return true


func _st_ragdoll(dt: float) -> void:
	var rd := _ragdoll()
	rd.step(dt)
	_sheath_timer = maxf(_sheath_timer, 1.0)
	# capsule and camera stay with the hips
	_cap_y = minf(move_toward(_cap_y, _cap_h * 0.5, 3.0 * dt), maxf(rd.hips_position().y - global_position.y, _cap_h * 0.5))
	velocity = ((rd.hips_position() - Vector3(0, _cap_y, 0) - global_position) / dt).limit_length(25.0)
	move_and_slide()
	velocity = rd.velocity
	var t := rd.time
	var down := rd.contact_time < 0.1
	var early := t > 0.35 and down and (_jump_buf > 0.0 or _slide_buf > 0.0)
	if early or (t > 0.6 and rd.rest_time > 0.1) or (t > 1.15 and down and velocity.length() < 3.0) or t > 6.0:
		_jump_buf = 0.0
		_slide_buf = 0.0
		_ragdoll_get_up(early)


func _ragdoll_get_up(fast: bool) -> void:
	var rd := _ragdoll()
	var info := rd.lying()
	global_position.y += _cap_y - _cap_h * 0.5
	_cap_y = _cap_h * 0.5
	heading = info.dir
	speed = 0.0
	_getup_shift = rd.stand_point(info) - global_position
	_getup_shift.y = 0.0
	# do not step over an edge while getting up
	if _ray(global_position + _getup_shift + Vector3(0, 0.3, 0), global_position + _getup_shift - Vector3(0, 0.5, 0)).is_empty():
		_getup_shift = Vector3.ZERO
	_getup_dur = (0.85 if info.supine else 0.8) * (0.78 if fast else 1.0)
	rd.get_up(info.supine, _getup_dur)
	_set_state(St.GETUP)
	visual.call(&"on_event", &"get_up")


func _enter_bail(dmg: float, impact := 6.0) -> void:
	if _start_ragdoll(impact):
		_set_state(St.BAIL)
		if dmg > 0.0:
			apply_damage(dmg)
		return
	_getup_dur = 0.9
	_getup_shift = Vector3.ZERO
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
	var rd := _ragdoll()
	if rd != null and rd.is_on():
		_st_ragdoll(dt)
		return
	speed = maxf(speed - 7.0 * dt, 0.0)
	velocity = heading * speed
	velocity.y = 0.0 if is_on_floor() else velocity.y - gravity * dt
	move_and_slide()
	if state_time > 0.95 and speed < 0.3:
		_set_state(St.GETUP)
		if visual != null:
			visual.call(&"on_event", &"get_up")


func _st_getup(dt: float) -> void:
	var step := _getup_shift * minf(dt / 0.3, 1.0) if state_time < 0.3 else Vector3.ZERO
	velocity = Vector3(step.x / dt, 0.0 if is_on_floor() else velocity.y - gravity * dt, step.z / dt)
	move_and_slide()
	# the last step of getting up is already a step in the direction he wants to go
	if state_time > _getup_dur or (state_time > _getup_dur * 0.85 and wish_mag > 0.3):
		if _can_stand():
			_set_state(St.GROUND)
		else:
			_enter_slide()


# --------------------------------------------------------------------------------------------------
# capsule shape follows the pose (tuck lifts the feet, slide/roll lower the head)
# --------------------------------------------------------------------------------------------------
func _update_capsule(dt: float) -> void:
	if state == St.BAIL and _ragdoll() != null and _ragdoll().is_on():
		_capsule.height = _cap_h
		_shape_node.position.y = _cap_y
		_shape_node.disabled = false
		return
	var h := 1.8
	var y := 0.9
	match state:
		St.SLIDE: h = 0.9; y = 0.45
		St.BOXSLIDE:
			h = 1.8 if box_up else LOW_H
			y = h * 0.5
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
			lift = maxf(lift, _unfold(dt))
			h = 1.8 - lift * 1.3
			y = h * 0.5 + lift
			if _low_exit:
				# coming out of a low pose: stretch only as far as there is room
				if not _fits(global_position + Vector3(0, y - h * 0.5, 0), h):
					h = _cap_h; y = _cap_y
				elif lift <= 0.0:
					_low_exit = false
	if state == St.GETUP:
		h = lerpf(0.9, 1.8, clampf(state_time / 0.7, 0.0, 1.0)); y = h * 0.5
	if h > _cap_h and (state == St.GROUND or state == St.GETUP or state == St.BOXSLIDE) and not _can_stand():
		h = _cap_h; y = _cap_y
	if state == St.VAULT:
		_cap_h = _ov_h
		_cap_y = _fold + _ov_h * 0.5
	elif state == St.AIR:
		_cap_h = h
		_cap_y = y
	else:
		_cap_h = move_toward(_cap_h, h, 6.0 * dt)
		_cap_y = _cap_h * 0.5
	_capsule.height = maxf(_cap_h, CAP_R * 2.0 + 0.01)
	_shape_node.position.y = _cap_y
	_shape_node.disabled = state == St.CLIMB


# --------------------------------------------------------------------------------------------------
# COMBAT overlays: they never change the movement state
# --------------------------------------------------------------------------------------------------
func _start_blade() -> void:
	if state == St.FINISH or drop_move != &"" or _start_drop(&"stab"):
		return
	if state == St.HANG or state == St.CLIMB or state == St.BAIL or state == St.GETUP:
		return
	# a press during a strike is remembered and continues the chain at the earliest good moment
	if blade_time >= 0.0 and blade_time < blade_dur * float(strike.next):
		_blade_queued = true
		return
	_blade_queued = false
	# on his feet he pulls it over the shoulder; in the middle of a trick the sword comes to his hand
	var draw := not weapon_drawn and draws_from_back() and state == St.GROUND and fakie <= 0.0
	if draw:
		strike = STRIKES[&"draw_back"]
		blade_clip = &"draw_back"
		blade_index = -1                # the draw is an extra cut in front: the chain itself starts with strike 1
	else:
		var c := _pick_strike()
		if c == &"":
			return                       # this trick has had its attack
		blade_clip = c
		strike = STRIKES[c]
	blade_dur = float(strike.dur) * (0.82 if weapon_name == &"knife" else 1.0)
	blade_time = 0.0
	weapon_drawn = true
	_sheath_timer = 2.6
	_combo_timer = blade_dur + 0.9
	_blade_hit_ids.clear()
	_last_tip = Vector3.INF
	if visual != null:
		visual.call(&"on_blade", blade_clip, blade_dur)
	if draw:
		_sfx(&"sword_draw")      # the swing itself: PlayerFoley, in time with the cut


## Every move has its own attack; only on his feet he works through a chain.
func _pick_strike() -> StringName:
	match state:
		St.AIR:
			var c := &"dive_slash"
			if flip_active:
				c = &"flip_back_slash"
				if absf(twist_vel) > 4.0:
					c = &"cork_slash"
				elif flip_kind == &"front":
					c = &"flip_front_slash"
				elif flip_kind != &"back":
					c = &"flip_side_slash"
			elif _since_wall < 0.45:
				c = &"walljump_slash"
			# once per trick; in a plain jump two returning cuts may follow
			if not _air_used.has(c):
				_air_used[c] = true
				return c
			if flip_active:
				return &""
			return &"combo_air_2" if blade_clip == &"combo_air_1" else &"combo_air_1"
		St.VAULT: return &"vault_slash"
		St.SLIDE: return &"slide_slash"
		St.BOXSLIDE: return &"box_slide_slash"
		St.WALLRUN: return &"wallrun_slash" if wall_side > 0 else &"wallrun_slash_right"
		St.SWING: return &"bar_slash"
		St.ROLL: return &"roll_slash"
	if fakie > 0.0:
		return &"fakie_slash"
	if speed > 3.2:
		run_index = (run_index + 1) % 3 if _combo_timer > 0.0 and blade_clip in RUN_CHAIN else 0
		return RUN_CHAIN[run_index]
	blade_index = (blade_index + 1) % 6 if _combo_timer > 0.0 else 0
	return StringName("combo_%d" % (blade_index + 1))


## True when the sword floats behind his back and has to be pulled from there.
func draws_from_back() -> bool:
	return int(setting(&"sword_carry", 0)) == 0


## Reads a user setting without naming the autoload, so this script also compiles in tools and tests.
func setting(key: StringName, fallback: Variant) -> Variant:
	var s := get_node_or_null(^"/root/Settings")
	return s.get(key) if s != null and key in s else fallback


# --------------------------------------------------------------------------------------------------
# SPIN (twist buttons): the sword is stretched outwards and cuts everything around him
# --------------------------------------------------------------------------------------------------
const SPIN_TIME := 0.46
## Turn of the body during a spin on the ground (radians, visual only).
var spin_turn := 0.0
var spinning := false                # sword is stretched out, in the air or on the ground
var _spin_t := -1.0
var _spin_dir := 1.0
var _spin_hits := {}


func _update_spin(dt: float, relv: float) -> void:
	var tw := Input.get_action_strength(&"twist_right") - Input.get_action_strength(&"twist_left")
	if phone_state != Ph.AWAY:
		tw = 0.0
	# on the ground: one full turn per press, held = keeps turning
	# a fresh press only, so a twist still held at touchdown never turns him on the ground
	var fresh := Input.is_action_just_pressed(&"twist_left") or Input.is_action_just_pressed(&"twist_right")
	if _spin_t < 0.0 and state == St.GROUND and fresh and absf(tw) > 0.4 and not skidding and blade_time < 0.0:
		_spin_t = 0.0
		_spin_dir = -signf(tw)
		_spin_hits.clear()
		_sfx(&"swing_spin")
	if _spin_t >= 0.0:
		_spin_t += dt
		var k := clampf(_spin_t / SPIN_TIME, 0.0, 1.0)
		# quick start, soft end; linear while the button stays down
		spin_turn = _spin_dir * TAU * (k if absf(tw) > 0.4 else 1.0 - pow(1.0 - k, 1.6))
		if k >= 1.0 or state != St.GROUND:
			_spin_t = -1.0
			spin_turn = 0.0
	var fast := state == St.AIR and absf(twist_vel) > 4.0 and drop_move == &"" and dive_kick <= 0.0
	var on := fast or _spin_t >= 0.0
	if on and not spinning:
		_spin_hits.clear()
		if fast:
			_sfx(&"swing_spin")
	spinning = on
	if not on:
		return
	weapon_drawn = true
	_sheath_timer = 1.6
	for id: int in _spin_hits.keys():
		_spin_hits[id] -= dt
		if _spin_hits[id] <= 0.0:
			_spin_hits.erase(id)
	var tip := _blade_tip(0.6 if weapon_name == &"knife" else 1.0)
	for e in _enemies_on_segment(get_com_position() + Vector3(0, 0.25, 0), tip, 0.35):
		var id := e.get_instance_id()
		if _spin_hits.has(id):
			continue
		_spin_hits[id] = 0.3
		var d: Vector3 = (e as Node3D).global_position - global_position
		d.y = 0.0
		_deal_hit(e, (11.0 if weapon_name == &"knife" else 20.0) * (1.0 + relv / 9.0), d.normalized() if d.length() > 0.01 else heading, &"blade", tip)
		trick_event.emit("Spin slash" if state == St.GROUND else "Twist slash", Q_CLEAN)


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
	elif state == St.SLIDE or state == St.BOXSLIDE:
		kick_time = 0.0
		kick_dur = 0.35
	else:
		# front kick, roundhouse, spinning kick: always in this order while he keeps kicking
		kick_index = (kick_index + 1) % KICKS.size() if _kick_chain > 0.0 else 0
		kick_time = 0.0
		kick_dur = KICKS[kick_index].dur
		_kick_chain = kick_dur + 0.7
		speed *= 0.92
		if visual != null:
			visual.call(&"on_event", KICKS[kick_index].clip)
	_sfx(&"kick_whoosh")


const KICKS: Array[Dictionary] = [
	{"clip": &"kick_front", "dur": 0.45, "from": 0.33, "to": 0.60, "dmg": 1.0, "name": "Kick"},
	{"clip": &"kick_round", "dur": 0.48, "from": 0.34, "to": 0.58, "dmg": 1.15, "name": "Roundhouse"},
	{"clip": &"kick_spin", "dur": 0.55, "from": 0.40, "to": 0.64, "dmg": 1.45, "name": "Spin kick"},
]
var kick_index := 0
var _kick_chain := 0.0


func _update_combat(dt: float) -> void:
	_kick_chain = maxf(_kick_chain - dt, 0.0)
	_combo_timer = maxf(_combo_timer - dt, 0.0)
	if weapon_drawn:
		_sheath_timer -= dt
		if _sheath_timer <= 0.0 and blade_time < 0.0 and kick_time < 0.0:
			if _return_t < 0.0 and draws_from_back() and state == St.GROUND and visual != null:
				_return_t = RETURN_RELEASE
				visual.call(&"on_blade", &"return_back", RETURN_DUR)
			elif _return_t < 0.0:
				weapon_drawn = false
	if _return_t >= 0.0:
		_return_t -= dt
		if _sheath_timer > 0.0 or state != St.GROUND:
			_return_t = -1.0
		elif _return_t < 0.0:
			weapon_drawn = false
	var relv := velocity.length()
	# --- blade ---
	if blade_time >= 0.0:
		blade_time += dt
		var k := blade_time / blade_dur
		if k >= float(strike.from) and k <= float(strike.to):
			var reach := 0.6 if weapon_name == &"knife" else 1.0
			var tip := _blade_tip(reach)
			var base := get_com_position() + Vector3(0, 0.25, 0)
			# the blade moves up to half a metre per step: check the middle of its path as well
			var hit := _enemies_on_segment(base, tip, 0.35)
			if _last_tip.is_finite() and _last_tip.distance_to(tip) > 0.3:
				for e2 in _enemies_on_segment(base, _last_tip.lerp(tip, 0.5), 0.35):
					if not hit.has(e2):
						hit.append(e2)
			_last_tip = tip
			for e in hit:
				if _blade_hit_ids.has(e.get_instance_id()):
					continue
				_blade_hit_ids[e.get_instance_id()] = true
				var dmg := (11.0 if weapon_name == &"knife" else 18.0) * (1.0 + relv / 8.0)
				dmg *= float(strike.dmg)
				if flip_active:
					dmg *= 1.0 + minf(absf(spin_speed) / 10.0, 1.0)
				var d: Vector3 = (e as Node3D).global_position - global_position
				d.y = 0.0
				_deal_hit(e, dmg, d.normalized() if d.length() > 0.01 else heading, &"blade", tip)
				if strike.has("name"):
					trick_event.emit(String(strike.name), Q_CLEAN)
				elif flip_active:
					trick_event.emit("Flip slash", Q_CLEAN)
				elif state == St.WALLRUN:
					trick_event.emit("Wall-run slash", Q_CLEAN)
				elif state == St.SLIDE or state == St.BOXSLIDE:
					trick_event.emit("Slide slash", Q_CLEAN)
				elif state == St.AIR:
					trick_event.emit("Air slash", Q_CLEAN)
				elif blade_index == 5:
					trick_event.emit("Full chain", Q_CLEAN)
		if k >= 1.0:
			blade_time = -1.0
		if _blade_queued and k >= float(strike.next):
			_start_blade()
	_update_spin(dt, relv)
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
		elif state == St.SLIDE or state == St.BOXSLIDE:
			active = kk < 0.8
			foot = global_position + heading * 0.9 + Vector3(0, 0.35, 0)
			dmg_k = 12.0 + speed * 2.4
			label = "Slide kick"
		elif state == St.GROUND or state == St.WALLRUN:
			var kd := KICKS[kick_index]
			active = kk >= float(kd.from) and kk <= float(kd.to)
			foot = global_position + heading * 0.85 + Vector3(0, 1.0, 0)
			dmg_k = (12.0 + speed * 2.0) * float(kd.dmg)
			label = "Running kick" if speed > 3.0 and kick_index == 0 else String(kd.name)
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
	_sfx(&"swing_heavy" if kind == &"stab" else &"whoosh_flip")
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
			_sfx(&"drop_impact")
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
	if drop_move != &"" and drop_done:
		_sfx(&"plunge_hit" if drop_move == &"stab" else &"stomp_hit", pos)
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


func _probe_ledge(dir: Vector3, reach: float, max_h: float, room := 1.5) -> Dictionary:
	return _probe_ledge_from(global_position, dir, reach, max_h, room)


func _probe_ledge_at(feet: Vector3, dir: Vector3) -> Dictionary:
	return _probe_ledge_from(feet, dir, 0.75, 2.45)


func _probe_ledge_from(feet: Vector3, dir: Vector3, reach: float, max_h: float, room := 1.5) -> Dictionary:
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
	_query_shape.height = room
	var p := PhysicsShapeQueryParameters3D.new()
	p.shape = _query_shape
	p.transform = Transform3D(Basis.IDENTITY, Vector3(tp.x, tp.y + 0.1 + room * 0.5 + _rise(down.normal, n) * 0.56, tp.z) - n * 0.3)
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
