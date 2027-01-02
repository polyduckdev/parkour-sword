class_name CameraRig
extends Node3D
## Third-person orbit camera (see docs/ARCHITECTURE.md, "CameraRig").
##
## The rig is top-level with physics interpolation OFF and is moved in _process, reading the
## player through get_global_transform_interpolated(), so it is smooth at any refresh rate.
##
## Contract API:  get_flat_basis(), shake(), kick_fov(), lock_target, recenter(),
##                focus_on(), focus_release()   (phone menu close-up)
## Extras (compatible additions):  lock_target_changed signal, find_lock_candidate(),
##   get_camera(), get_camera_distance(), get_player_fade(), snap_behind_player(),
##   lock_on_fallback export (see _update_lock_on_fallback).

signal lock_target_changed(target: Node3D)

@export_group("Framing")
## Orbit pivot above the player's feet.
@export var pivot_height: float = 1.5
## Sideways camera offset (right shoulder).
@export var shoulder_offset: float = 0.35
## Pitch the camera rests at / returns to (negative = looking down).
@export_range(-60.0, 30.0) var default_pitch_deg: float = -12.0
@export_range(-89.0, 0.0) var pitch_min_deg: float = -72.0
@export_range(0.0, 89.0) var pitch_max_deg: float = 58.0
## Lower limit of the boom length (zoom); walls may still push the camera closer.
@export var min_distance: float = 0.6
## Used when the Settings autoload is missing.
@export var fallback_distance: float = 3.6
@export var fallback_fov: float = 75.0

@export_group("Follow")
## Horizontal follow tightness (1/s). Higher = stiffer.
@export var follow_rate_horizontal: float = 24.0
## Vertical follow time on the ground (s) - slower than horizontal on purpose.
@export var follow_time_ground: float = 0.2
## Vertical follow time once the player leaves the air dead-band (s).
@export var follow_time_air: float = 0.14
## While airborne the camera height does not move as long as the player stays inside this band.
@export var air_band_up: float = 1.0
@export var air_band_down: float = 0.5
## Max extra vertical lag outside the band (keeps long falls in frame).
@export var air_max_lag: float = 0.4
## A jump of the player position larger than this in one frame is treated as a teleport.
@export var teleport_distance: float = 8.0

@export_group("Look")
@export var look_exponent: float = 1.8
## How quickly the stick speed builds up / stops (1/s).
@export var look_accel_rate: float = 14.0
@export var look_decel_rate: float = 26.0
## Extra yaw speed when the stick is held at the edge (fraction), reached after turbo_ramp_time.
@export var turbo_boost: float = 0.55
@export var turbo_ramp_time: float = 0.55

@export_group("Auto follow")
@export var auto_follow_delay: float = 1.2
@export var auto_follow_min_speed: float = 2.0
@export_range(0.0, 360.0) var auto_follow_max_deg_per_sec: float = 60.0
@export var auto_follow_gain: float = 1.4
@export var auto_follow_ease_time: float = 0.9

@export_group("Collision")
@export_flags_3d_physics var collision_mask: int = 1
@export var collision_radius: float = 0.2
## How fast the camera eases back out after a wall pushed it in (1/s). Pushing in is instant.
@export var boom_out_rate: float = 3.2
## Camera rises by this much when it is pushed right behind the player's head.
@export var close_lift: float = 0.5

@export_group("FOV")
@export var fov_speed_boost: float = 12.0
@export var fov_speed_full: float = 9.0
@export var fov_smooth_rate: float = 3.0

@export_group("Lock on")
@export var lock_search_distance: float = 18.0
@export var lock_break_distance: float = 26.0
@export var lock_turn_time: float = 0.16
## If nothing else reacts to the `lock_on` action within a few physics ticks (i.e. the player
## script neither sets lock_target nor calls recenter()), the rig handles it itself:
## unlock / lock nearest enemy / recentre. Turn off to make the player the only owner.
@export var lock_on_fallback: bool = true

@export_group("Focus (phone menu)")
## Share of the view height the focused screen fills.
@export_range(0.3, 1.0) var focus_fill: float = 0.85
## Narrow FOV for the close-up: less distortion and the camera stays clear of the near plane.
@export var focus_fov: float = 38.0

@export_group("Mouse")
@export var capture_mouse: bool = true

## Contract: set to an enemy (Node3D) to frame player + target, null = free camera.
var lock_target: Node3D = null:
	set(value):
		_lock_touch_frame = Engine.get_process_frames()
		if value == lock_target:
			return
		lock_target = value
		_recentering = false
		lock_target_changed.emit(value)

## Orbit angles (radians). yaw: 0 looks along -Z, positive turns left. pitch: negative looks down.
var yaw: float = 0.0
var pitch: float = deg_to_rad(-12.0)

var _camera: Camera3D = null
var _player: Node3D = null
var _settings: Node = null

# settings cache
var _mouse_sens: float = 1.0
var _stick_sens: float = 1.0
var _invert_y: bool = false
var _base_fov: float = 75.0
var _distance: float = 3.6
var _auto_follow: bool = true
var _stick_deadzone: float = 0.12

# follow state
var _have_follow: bool = false
var _feet: Vector3 = Vector3.ZERO
var _last_feet: Vector3 = Vector3.ZERO
var _follow: Vector3 = Vector3.ZERO
var _follow_vy: float = 0.0
var _pivot: Vector3 = Vector3.ZERO
var _cam_pos: Vector3 = Vector3(0.0, 2.0, 4.0)

# look state
var _mouse_accum: Vector2 = Vector2.ZERO
var _look_vel: Vector2 = Vector2.ZERO
var _turbo: float = 0.0
var _idle_time: float = 0.0
var _auto_vel: float = 0.0
var _has_look_actions: bool = false

# recenter / lock
var _recentering: bool = false
var _recenter_yaw: float = 0.0
var _recenter_vel: float = 0.0
var _recenter_pitch_vel: float = 0.0
var _lock_yaw_vel: float = 0.0
var _lock_pitch_vel: float = 0.0
var _lock_extra: float = 0.0
var _lock_touch_frame: int = -1
var _lock_press_frame: int = 0
var _lock_press_pending: bool = false
var _lock_press_timer: float = 0.0

# boom state
var _dist_smooth: float = 3.6
var _pivot_frac: float = 1.0
var _boom_frac: float = 1.0
var _shoulder_cur: float = 0.35
var _lift_cur: float = 0.0
var _shoulder_blocked: bool = false
var _cam_dist: float = 3.6
var _shape_boom: SphereShape3D = null
var _shape_pivot: SphereShape3D = null
var _query: PhysicsShapeQueryParameters3D = null
var _exclude: Array[RID] = []
var _exclude_timer: float = 0.0

# focus (phone close-up)
var _focus_get: Callable = Callable()
var _focus_size: Vector2 = Vector2(0.045, 0.06)
var _focus_goal: float = 0.0     # 1 = at the screen, 0 = normal orbit camera
var _focus_raw: float = 0.0      # linear progress 0..1
var _focus_time: float = 0.5
var _focus_xf: Transform3D = Transform3D.IDENTITY
var _focus_have_xf: bool = false
var _focus_via: Vector3 = Vector3.INF   # point the flight passes half way, from the player's feet
var _focus_lens: float = 38.0
var _skeleton: Skeleton3D = null
var _normal_fov: float = 75.0

# fov / shake
var _fov_speed: float = 0.0
var _fov_kick: float = 0.0
var _fov_kick_shown: float = 0.0
var _shake_amp: float = 0.0
var _shake_dur: float = 0.0
var _shake_left: float = 0.0
var _shake_clock: float = 0.0


func _ready() -> void:
	add_to_group(&"camera_rig")
	top_level = true
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	process_priority = 100  # after gameplay scripts that run in _process

	_camera = get_node_or_null(^"Camera3D") as Camera3D
	if _camera == null:
		_camera = Camera3D.new()
		_camera.name = &"Camera3D"
		add_child(_camera)
	_camera.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	_camera.near = 0.05
	_camera.make_current()

	_shape_boom = SphereShape3D.new()
	_shape_boom.radius = collision_radius
	_shape_pivot = SphereShape3D.new()
	_shape_pivot.radius = maxf(collision_radius * 0.75, 0.05)
	_query = PhysicsShapeQueryParameters3D.new()
	_query.collide_with_areas = false
	_query.collide_with_bodies = true

	_has_look_actions = (InputMap.has_action(&"look_left") and InputMap.has_action(&"look_right")
			and InputMap.has_action(&"look_up") and InputMap.has_action(&"look_down"))

	pitch = deg_to_rad(default_pitch_deg)
	_settings = UiKit.settings()
	if _settings != null and _settings.has_signal(&"changed"):
		_settings.connect(&"changed", _on_setting_changed)
	_read_settings()
	_dist_smooth = _distance
	_cam_dist = _distance
	_shoulder_cur = shoulder_offset

	if capture_mouse and not get_tree().paused:
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED


func _exit_tree() -> void:
	if capture_mouse and Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _notification(what: int) -> void:
	if not capture_mouse or is_focused():
		return  # while a menu has the camera, the menu owns the mouse
	match what:
		NOTIFICATION_PAUSED:
			Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
			_mouse_accum = Vector2.ZERO
		NOTIFICATION_UNPAUSED:
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
			_mouse_accum = Vector2.ZERO


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseMotion:
		if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
			# screen_relative is not affected by window stretch, so the feel is resolution independent.
			_mouse_accum += (event as InputEventMouseMotion).screen_relative
	elif event is InputEventMouseButton:
		# Clicking into the window re-captures the mouse (e.g. after alt-tab).
		if (capture_mouse and not is_focused() and (event as InputEventMouseButton).pressed
				and Input.mouse_mode != Input.MOUSE_MODE_CAPTURED and not get_tree().paused):
			Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	if lock_on_fallback and InputMap.has_action(&"lock_on") and event.is_action_pressed(&"lock_on"):
		_lock_press_pending = true
		_lock_press_timer = 0.0
		_lock_press_frame = Engine.get_process_frames()


func _process(delta: float) -> void:
	var dt: float = clampf(delta, 0.0, 0.1)
	if dt <= 0.0:
		return
	# Look input must not get sluggish in practice slow motion.
	var real_dt: float = minf(dt / maxf(Engine.time_scale, 0.05), 0.1)

	_find_player()
	_validate_lock_target()
	_update_lock_on_fallback(real_dt)
	_update_follow(dt)
	_update_look(dt, real_dt)
	_update_boom(dt)
	_update_fov(dt)
	_update_focus(real_dt)
	_apply(real_dt)


# ---------------------------------------------------------------------------------------
# Contract API
# ---------------------------------------------------------------------------------------

## Yaw-only basis; its -Z is the camera's forward direction on the ground plane.
## Built from the yaw angle alone, so it is always orthonormal (never degenerate).
func get_flat_basis() -> Basis:
	if not is_finite(yaw):
		yaw = 0.0
	return Basis(Vector3.UP, yaw)


## Camera shake. amount 1.0 = heavy hit (about 2.5 degrees), duration in seconds.
func shake(amount: float, duration: float) -> void:
	if not is_finite(amount) or not is_finite(duration) or amount <= 0.0 or duration <= 0.0:
		return
	var current: float = _shake_strength()
	if amount >= current:
		_shake_amp = minf(amount, 3.0)
		_shake_dur = duration
		_shake_left = duration


## Momentary FOV change in degrees (positive = wider), springs back by itself.
func kick_fov(amount: float) -> void:
	if is_finite(amount):
		_fov_kick = clampf(_fov_kick + amount, -25.0, 25.0)


## Swings the camera behind the player's facing direction.
func recenter() -> void:
	_lock_touch_frame = Engine.get_process_frames()
	var dir: Vector3 = _player_facing()
	if dir.length_squared() < 0.0001:
		return
	_recenter_yaw = atan2(-dir.x, -dir.z)
	_recenter_vel = 0.0
	_recenter_pitch_vel = 0.0
	_recentering = true


## Flies the camera to a small screen (the phone) until it fills `focus_fill` of the view
## height and keeps tracking it. `get_xform` returns the screen's global Transform3D
## (origin = screen centre, +Z = out of the screen, +Y = up); `size` = screen width / height in
## metres; `time` = flight time in seconds (0 = cut). Look input, auto follow and collision
## avoidance are off while focused. The rig keeps running while the tree is paused.
func focus_on(get_xform: Callable, size: Vector2, time: float) -> void:
	_focus_get = get_xform
	if size.is_finite() and size.x > 0.0001 and size.y > 0.0001:
		_focus_size = size
	_focus_time = maxf(time, 0.0) if is_finite(time) else 0.5
	_focus_goal = 1.0
	if _focus_raw <= 0.0:
		_focus_via = Vector3.INF
	_focus_have_xf = false
	_recentering = false
	_mouse_accum = Vector2.ZERO
	process_mode = Node.PROCESS_MODE_ALWAYS
	if _focus_time <= 0.0:
		_focus_raw = 1.0


## Flies back to the normal camera behind the player.
func focus_release(time: float) -> void:
	_focus_time = maxf(time, 0.0) if is_finite(time) else 0.5
	_focus_goal = 0.0
	_mouse_accum = Vector2.ZERO
	_look_vel = Vector2.ZERO
	_idle_time = 0.0
	if _focus_time <= 0.0:
		_focus_raw = 0.0
		process_mode = Node.PROCESS_MODE_INHERIT


## True while the camera is at, flying to or flying back from a focused screen.
func is_focused() -> bool:
	return _focus_goal > 0.0 or _focus_raw > 0.0


# ---------------------------------------------------------------------------------------
# Extras
# ---------------------------------------------------------------------------------------

func get_camera() -> Camera3D:
	return _camera


## Current distance between orbit pivot and camera (shrinks when a wall pushes the camera in).
func get_camera_distance() -> float:
	return _cam_dist


## 1.0 = camera at a normal distance, 0.0 = camera practically inside the player.
## The player visual can use this to fade out instead of filling the screen.
func get_player_fade() -> float:
	return smoothstep(0.35, 0.95, _cam_dist)


## Instantly places the camera behind the player (used on spawn / teleport).
func snap_behind_player() -> void:
	var dir: Vector3 = _player_facing()
	if dir.length_squared() > 0.0001:
		yaw = atan2(-dir.x, -dir.z)
	pitch = deg_to_rad(default_pitch_deg)
	_recentering = false
	_auto_vel = 0.0
	_look_vel = Vector2.ZERO
	_have_follow = false


## Nearest enemy (group "enemy") that is in range and roughly in front of the camera, or null.
func find_lock_candidate() -> Node3D:
	if not is_inside_tree():
		return null
	var origin: Vector3 = _pivot
	var forward: Vector3 = -get_flat_basis().z
	var best: Node3D = null
	var best_score: float = INF
	for node: Node in get_tree().get_nodes_in_group(&"enemy"):
		var enemy := node as Node3D
		if enemy == null or not enemy.is_inside_tree() or enemy == _player:
			continue
		var to: Vector3 = _aim_point(enemy) - origin
		var dist: float = to.length()
		if dist > lock_search_distance or dist < 0.05:
			continue
		var flat := Vector3(to.x, 0.0, to.z)
		var facing: float = 1.0
		if flat.length_squared() > 0.0001:
			facing = flat.normalized().dot(forward)
		if facing < -0.2 and dist > 4.0:
			continue  # far behind the camera
		# Prefer targets near the centre of the view, then nearer ones.
		var score: float = dist * (1.6 - facing)
		if score < best_score:
			best_score = score
			best = enemy
	return best


# ---------------------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------------------

func _on_setting_changed(_key: StringName) -> void:
	_read_settings()


func _read_settings() -> void:
	_mouse_sens = float(UiKit.setting(&"mouse_sensitivity", 1.0))
	_stick_sens = float(UiKit.setting(&"stick_sensitivity", 1.0))
	_invert_y = bool(UiKit.setting(&"invert_y", false))
	_base_fov = clampf(float(UiKit.setting(&"fov", fallback_fov)), 30.0, 120.0)
	_distance = maxf(float(UiKit.setting(&"camera_distance", fallback_distance)), min_distance)
	_auto_follow = bool(UiKit.setting(&"camera_auto_follow", true))
	_stick_deadzone = clampf(float(UiKit.setting(&"stick_deadzone", 0.12)), 0.0, 0.9)


# ---------------------------------------------------------------------------------------
# Player
# ---------------------------------------------------------------------------------------

func _find_player() -> void:
	if _player != null and is_instance_valid(_player) and _player.is_inside_tree():
		return
	_player = null
	_have_follow = false
	var node: Node = get_tree().get_first_node_in_group(&"player")
	if node is Node3D:
		_player = node as Node3D
		if _player.has_signal(&"respawned") and not _player.is_connected(&"respawned", _on_player_respawned):
			_player.connect(&"respawned", _on_player_respawned)
		snap_behind_player()
	_exclude_timer = 0.0


func _on_player_respawned() -> void:
	snap_behind_player()


func _player_facing() -> Vector3:
	if _player != null and is_instance_valid(_player):
		if _player.has_method(&"get_facing_dir"):
			var v: Variant = _player.call(&"get_facing_dir")
			if v is Vector3:
				var d: Vector3 = v
				d.y = 0.0
				if d.is_finite() and d.length_squared() > 0.0001:
					return d.normalized()
		var f: Vector3 = -_player.global_transform.basis.z
		f.y = 0.0
		if f.is_finite() and f.length_squared() > 0.0001:
			return f.normalized()
	return -get_flat_basis().z


func _player_velocity() -> Vector3:
	var v: Vector3 = UiKit.prop(_player, &"velocity", Vector3.ZERO)
	return v if v.is_finite() else Vector3.ZERO


# ---------------------------------------------------------------------------------------
# Follow point
# ---------------------------------------------------------------------------------------

func _update_follow(dt: float) -> void:
	if _player == null:
		return
	var xf: Transform3D = _player.get_global_transform_interpolated()
	var feet: Vector3 = xf.origin
	if not feet.is_finite():
		return
	if _have_follow and feet.distance_to(_last_feet) > teleport_distance:
		_have_follow = false  # teleport (marker / respawn): do not sweep across the map
	_feet = feet
	_last_feet = feet
	if not _have_follow:
		_have_follow = true
		_follow = feet
		_follow_vy = 0.0
		_pivot_frac = 1.0
		_boom_frac = 1.0
		return

	# Horizontal: tight exponential follow.
	var k: float = 1.0 - exp(-follow_rate_horizontal * dt)
	_follow.x = lerpf(_follow.x, feet.x, k)
	_follow.z = lerpf(_follow.z, feet.z, k)

	# Vertical: critically damped; while airborne only outside a dead-band, so a jump does not
	# bob the view. On landing the ground branch catches up smoothly.
	var airborne: bool = UiKit.prop(_player, &"airborne", false)
	var diff: float = feet.y - _follow.y
	if airborne:
		var over: float = diff - clampf(diff, -air_band_down, air_band_up)
		var goal: float = _follow.y + over
		# Shorter time at high vertical speed so the lag stays below air_max_lag on long falls.
		var vy: float = absf(_player_velocity().y)
		var time: float = clampf(air_max_lag / maxf(vy, 0.01), 0.008, follow_time_air)
		_follow.y = _damp_y(_follow.y, goal, time, dt)
		# Hard bound: by now the spring moves at (almost) the player's speed, so this is seamless.
		var lo: float = feet.y - air_band_up - air_max_lag
		var hi: float = feet.y + air_band_down + air_max_lag
		if _follow.y < lo or _follow.y > hi:
			_follow.y = clampf(_follow.y, lo, hi)
			_follow_vy = _player_velocity().y
	else:
		# Getting onto an obstacle lifts the feet point faster than the body: follow that more softly.
		var over_it: bool = StringName(UiKit.prop(_player, &"state_name", &"")) in [&"vault", &"boxslide"]
		_follow.y = _damp_y(_follow.y, feet.y, follow_time_ground * (1.6 if over_it else 1.0), dt)
	if not is_finite(_follow.y):
		_follow.y = feet.y
		_follow_vy = 0.0


## Critically damped spring (Game Programming Gems 4, "smooth damp"); state in _follow_vy.
func _damp_y(current: float, target: float, smooth_time: float, dt: float) -> float:
	var omega: float = 2.0 / maxf(smooth_time, 0.0001)
	var x: float = omega * dt
	var e: float = 1.0 / (1.0 + x + 0.48 * x * x + 0.235 * x * x * x)
	var change: float = current - target
	var temp: float = (_follow_vy + omega * change) * dt
	_follow_vy = (_follow_vy - omega * temp) * e
	return target + (change + temp) * e


## Same spring for angles; returns [new_angle, new_velocity].
func _damp_angle(current: float, target: float, velocity: float, smooth_time: float, dt: float) -> Vector2:
	var omega: float = 2.0 / maxf(smooth_time, 0.0001)
	var x: float = omega * dt
	var e: float = 1.0 / (1.0 + x + 0.48 * x * x + 0.235 * x * x * x)
	var change: float = -angle_difference(current, target)  # current - target, shortest way
	var temp: float = (velocity + omega * change) * dt
	var new_vel: float = (velocity - omega * temp) * e
	var new_angle: float = (current - change) + (change + temp) * e
	return Vector2(new_angle, new_vel)


# ---------------------------------------------------------------------------------------
# Orbit angles
# ---------------------------------------------------------------------------------------

func _update_look(dt: float, real_dt: float) -> void:
	var locked: bool = lock_target != null
	var pitch_sign: float = -1.0 if _invert_y else 1.0
	_idle_time += real_dt

	# --- mouse (accumulated in _unhandled_input while captured) ---
	var focused: bool = is_focused()
	var mouse: Vector2 = _mouse_accum
	_mouse_accum = Vector2.ZERO
	if focused:
		mouse = Vector2.ZERO
		_idle_time = 0.0
		_auto_vel = 0.0
	if mouse.length_squared() > 0.0:
		_idle_time = 0.0
		_auto_vel = 0.0
		if not locked:
			_recentering = false
			var rad: float = 0.0025 * _mouse_sens
			yaw -= mouse.x * rad
			pitch -= mouse.y * rad * pitch_sign

	# --- right stick: radial deadzone -> response curve -> acceleration ramp ---
	var target := Vector2.ZERO
	if _has_look_actions and not focused:
		var raw := Vector2(
				Input.get_action_raw_strength(&"look_right") - Input.get_action_raw_strength(&"look_left"),
				Input.get_action_raw_strength(&"look_down") - Input.get_action_raw_strength(&"look_up"))
		var mag: float = raw.length()
		if mag > _stick_deadzone and mag > 0.0001:
			var m: float = minf((mag - _stick_deadzone) / maxf(1.0 - _stick_deadzone, 0.01), 1.0)
			var curved: float = pow(m, look_exponent)
			if m > 0.93:
				_turbo = minf(_turbo + real_dt / maxf(turbo_ramp_time, 0.01), 1.0)
			else:
				_turbo = maxf(_turbo - real_dt * 4.0, 0.0)
			target = raw / mag * curved
			target.x *= 3.3 * _stick_sens * (1.0 + turbo_boost * _turbo)
			target.y *= 2.1 * _stick_sens
			_idle_time = 0.0
			_auto_vel = 0.0
			_recentering = _recentering and locked
		else:
			_turbo = 0.0
	var rate: float = look_accel_rate if target.length_squared() >= _look_vel.length_squared() else look_decel_rate
	_look_vel = _look_vel.lerp(target, 1.0 - exp(-rate * real_dt))
	if _look_vel.length_squared() < 0.000001:
		_look_vel = Vector2.ZERO
	if not locked:
		yaw -= _look_vel.x * real_dt
		pitch -= _look_vel.y * real_dt * pitch_sign

	var rest_pitch: float = deg_to_rad(default_pitch_deg)
	var pmin: float = deg_to_rad(pitch_min_deg)
	var pmax: float = deg_to_rad(pitch_max_deg)

	if locked:
		_auto_vel = 0.0
		_update_lock_framing(real_dt, rest_pitch, pmin, pmax)
	else:
		_lock_extra = lerpf(_lock_extra, 0.0, 1.0 - exp(-4.0 * dt))
		_lock_yaw_vel = 0.0
		_lock_pitch_vel = 0.0
		if _recentering:
			_auto_vel = 0.0
			var ry: Vector2 = _damp_angle(yaw, _recenter_yaw, _recenter_vel, 0.14, real_dt)
			yaw = ry.x
			_recenter_vel = ry.y
			var rp: Vector2 = _damp_angle(pitch, rest_pitch, _recenter_pitch_vel, 0.18, real_dt)
			pitch = rp.x
			_recenter_pitch_vel = rp.y
			if absf(angle_difference(yaw, _recenter_yaw)) < 0.004 and absf(_recenter_vel) < 0.02:
				_recentering = false
		else:
			_update_auto_follow(dt, rest_pitch)

	if not is_finite(yaw):
		yaw = 0.0
	if not is_finite(pitch):
		pitch = rest_pitch
	yaw = wrapf(yaw, -PI, PI)
	pitch = clampf(pitch, pmin, pmax)


func _update_auto_follow(dt: float, rest_pitch: float) -> void:
	var want_vel: float = 0.0
	var strength: float = 0.0
	if _auto_follow and _player != null and _idle_time > auto_follow_delay:
		var v: Vector3 = _player_velocity()
		var hs: float = Vector2(v.x, v.z).length()
		if hs > auto_follow_min_speed:
			var want_yaw: float = atan2(-v.x, -v.z)
			var diff: float = angle_difference(yaw, want_yaw)
			var ease_in: float = smoothstep(0.0, auto_follow_ease_time, _idle_time - auto_follow_delay)
			var speed_f: float = smoothstep(auto_follow_min_speed, auto_follow_min_speed + 2.5, hs)
			# Running towards the camera must not whip it around.
			var away_f: float = 1.0 - smoothstep(deg_to_rad(115.0), deg_to_rad(165.0), absf(diff))
			strength = ease_in * speed_f * away_f
			var max_rate: float = deg_to_rad(auto_follow_max_deg_per_sec)
			want_vel = clampf(diff * auto_follow_gain, -max_rate, max_rate) * strength
	_auto_vel = lerpf(_auto_vel, want_vel, 1.0 - exp(-(5.0 if want_vel != 0.0 else 9.0) * dt))
	if absf(_auto_vel) < 0.00001:
		_auto_vel = 0.0
	yaw += _auto_vel * dt
	if strength > 0.0:
		var pdiff: float = rest_pitch - pitch
		var prate: float = deg_to_rad(28.0)
		pitch += clampf(pdiff * 1.2, -prate, prate) * strength * dt


func _update_lock_framing(real_dt: float, rest_pitch: float, pmin: float, pmax: float) -> void:
	var to: Vector3 = _aim_point(lock_target) - _pivot
	var flat_dist: float = Vector2(to.x, to.z).length()
	if flat_dist > 0.5:
		var want_yaw: float = atan2(-to.x, -to.z)
		var ry: Vector2 = _damp_angle(yaw, want_yaw, _lock_yaw_vel, lock_turn_time, real_dt)
		yaw = ry.x
		_lock_yaw_vel = ry.y
		var want_pitch: float = clampf(rest_pitch + atan2(to.y, flat_dist) * 0.65, pmin, pmax)
		var rp: Vector2 = _damp_angle(pitch, want_pitch, _lock_pitch_vel, lock_turn_time * 1.3, real_dt)
		pitch = rp.x
		_lock_pitch_vel = rp.y
	# Pull back a little so both stay in frame when they are far apart.
	var extra: float = clampf((flat_dist - 3.0) * 0.14, 0.0, 1.6)
	_lock_extra = lerpf(_lock_extra, extra, 1.0 - exp(-3.0 * real_dt))


func _validate_lock_target() -> void:
	if lock_target == null:
		return
	if not is_instance_valid(lock_target) or not lock_target.is_inside_tree():
		lock_target = null
		return
	if _have_follow and _aim_point(lock_target).distance_to(_pivot) > lock_break_distance:
		lock_target = null


func _aim_point(target: Node3D) -> Vector3:
	if target == null or not is_instance_valid(target):
		return _pivot
	if target.has_method(&"get_aim_point"):
		var v: Variant = target.call(&"get_aim_point")
		if v is Vector3 and (v as Vector3).is_finite():
			return v
	var p: Vector3 = target.global_position
	return p + Vector3.UP if p.is_finite() else _pivot


## See the lock_on_fallback export. The player normally owns the lock_on action; the rig only
## steps in when nobody touched lock_target / recenter() shortly after the press.
func _update_lock_on_fallback(real_dt: float) -> void:
	if not _lock_press_pending:
		return
	if _lock_touch_frame >= _lock_press_frame:
		_lock_press_pending = false  # the player (or someone else) handled the press
		return
	_lock_press_timer += real_dt
	if _lock_press_timer < 0.06:
		return
	_lock_press_pending = false
	if lock_target != null:
		lock_target = null
		return
	var candidate: Node3D = find_lock_candidate()
	if candidate != null:
		lock_target = candidate
	else:
		recenter()


# ---------------------------------------------------------------------------------------
# Boom (collision)
# ---------------------------------------------------------------------------------------

func _update_boom(dt: float) -> void:
	if not _have_follow:
		return
	_dist_smooth = lerpf(_dist_smooth, maxf(_distance + _lock_extra, min_distance), 1.0 - exp(-6.0 * dt))
	var orbit: Basis = Basis.from_euler(Vector3(pitch, yaw, 0.0))

	_exclude_timer -= dt
	if _exclude_timer <= 0.0:
		_exclude_timer = 0.5
		_rebuild_exclude()

	var world: World3D = get_world_3d()
	var space: PhysicsDirectSpaceState3D = world.direct_space_state if world != null else null

	# 1) Pivot: sweep from a point that is certainly inside the player capsule up to the
	#    (smoothed, slightly lagging) pivot, so the pivot can never sit inside a ledge or a
	#    low ceiling (slide under a beam, climb onto a box).
	var anchor: Vector3 = _feet + Vector3(0.0, 0.6, 0.0)
	var pivot_goal: Vector3 = _follow + Vector3(0.0, pivot_height, 0.0)
	var pf: float = _cast(space, anchor, pivot_goal, _shape_pivot)
	_pivot_frac = _ease_out_limit(_pivot_frac, pf, 6.0, dt)
	_pivot = anchor.lerp(pivot_goal, _pivot_frac)

	# 2) Probe straight back and over the shoulder WITHOUT lift / current shoulder state. The
	#    shoulder side and the lift are decided from these probes only, so the boom result can
	#    never feed back into them (no pumping in corners).
	var back: Vector3 = orbit * Vector3(0.0, 0.0, _dist_smooth)
	var side_full: Vector3 = orbit * Vector3(shoulder_offset, 0.0, 0.0)
	var f_mid: float = _cast(space, _pivot, _pivot + back, _shape_boom)
	var f_side: float = _cast(space, _pivot, _pivot + back + side_full, _shape_boom)
	if _shoulder_blocked:
		_shoulder_blocked = f_side < f_mid - 0.01
	else:
		_shoulder_blocked = f_side < f_mid - 0.08
	_shoulder_cur = lerpf(_shoulder_cur, 0.0 if _shoulder_blocked else shoulder_offset, 1.0 - exp(-5.0 * dt))
	# When squeezed right behind the head, rise above it.
	var lift_goal: float = close_lift * (1.0 - smoothstep(0.7, 1.9, f_mid * _dist_smooth))
	_lift_cur = lerpf(_lift_cur, lift_goal, 1.0 - exp(-7.0 * dt))

	# 3) Boom: snap in instantly, ease out slowly.
	var offset: Vector3 = back + orbit * Vector3(_shoulder_cur, 0.0, 0.0) + Vector3(0.0, _lift_cur, 0.0)
	var f: float = _cast(space, _pivot, _pivot + offset, _shape_boom)
	_boom_frac = _ease_out_limit(_boom_frac, f, boom_out_rate, dt)
	_cam_pos = _pivot + offset * _boom_frac
	_cam_dist = _dist_smooth * _boom_frac


## Follows `limit` instantly when it shrinks, eases towards it when it grows; never above it.
func _ease_out_limit(current: float, limit: float, rate: float, dt: float) -> float:
	if limit <= current:
		return limit
	return minf(lerpf(current, limit, 1.0 - exp(-rate * dt)) + 0.0005, limit)


## Sphere sweep; returns the safe fraction (0..1) of the way from `from` to `to`.
func _cast(space: PhysicsDirectSpaceState3D, from: Vector3, to: Vector3, shape: SphereShape3D) -> float:
	if space == null:
		return 1.0
	var motion: Vector3 = to - from
	var length: float = motion.length()
	if length < 0.0001 or not motion.is_finite() or not from.is_finite():
		return 1.0
	_query.shape = shape
	_query.transform = Transform3D(Basis.IDENTITY, from)
	_query.motion = motion
	_query.collision_mask = collision_mask
	_query.exclude = _exclude
	var result: PackedFloat32Array = space.cast_motion(_query)
	if result.size() < 2:
		return 1.0
	var safe: float = result[0]
	if safe >= 1.0:
		return 1.0
	# Keep a small gap to the surface.
	return clampf(safe - 0.03 / length, 0.0, 1.0)


func _rebuild_exclude() -> void:
	_exclude.clear()
	if _player is CollisionObject3D:
		_exclude.append((_player as CollisionObject3D).get_rid())
	# Enemy blocking bodies live on layer 1 too; they should not shove the camera around.
	if is_inside_tree():
		for node: Node in get_tree().get_nodes_in_group(&"enemy"):
			_collect_bodies(node, 0)


func _collect_bodies(node: Node, depth: int) -> void:
	if node is CollisionObject3D:
		_exclude.append((node as CollisionObject3D).get_rid())
	if depth >= 3:
		return
	for child: Node in node.get_children():
		_collect_bodies(child, depth + 1)


# ---------------------------------------------------------------------------------------
# FOV, shake, final transform
# ---------------------------------------------------------------------------------------

func _update_fov(dt: float) -> void:
	var hs: float = 0.0
	if _player != null:
		var v: Vector3 = _player_velocity()
		hs = float(UiKit.prop(_player, &"hspeed", Vector2(v.x, v.z).length()))
		if not is_finite(hs):
			hs = 0.0
	var boost: float = fov_speed_boost * clampf(hs / maxf(fov_speed_full, 0.01), 0.0, 1.0)
	_fov_speed = lerpf(_fov_speed, boost, 1.0 - exp(-fov_smooth_rate * dt))
	_fov_kick = lerpf(_fov_kick, 0.0, 1.0 - exp(-5.0 * dt))
	_fov_kick_shown = lerpf(_fov_kick_shown, _fov_kick, 1.0 - exp(-22.0 * dt))
	_normal_fov = clampf(_base_fov + _fov_speed + _fov_kick_shown, 20.0, 140.0)


func _update_focus(real_dt: float) -> void:
	if _focus_raw != _focus_goal:
		if _focus_time <= 0.0:
			_focus_raw = _focus_goal
		else:
			_focus_raw = move_toward(_focus_raw, _focus_goal, real_dt / _focus_time)
		if _focus_raw <= 0.0 and _focus_goal <= 0.0:
			process_mode = Node.PROCESS_MODE_INHERIT
	if _focus_raw <= 0.0:
		return
	if _focus_get.is_valid() and (_focus_goal > 0.0 or not _focus_have_xf):
		var v: Variant = _focus_get.call()
		if v is Transform3D and (v as Transform3D).is_finite():
			var xf: Transform3D = v
			if absf(xf.basis.determinant()) > 0.000001:
				_focus_xf = Transform3D(xf.basis.orthonormalized(), xf.origin)
				_focus_have_xf = true


func _shake_strength() -> float:
	if _shake_left <= 0.0 or _shake_dur <= 0.0:
		return 0.0
	var t: float = _shake_left / _shake_dur
	return _shake_amp * t * t


func _apply(real_dt: float) -> void:
	if not _cam_pos.is_finite() or not _pivot.is_finite():
		return
	var orbit: Basis = Basis.from_euler(Vector3(pitch, yaw, 0.0))
	var pos: Vector3 = _cam_pos
	var fov: float = _normal_fov
	var near: float = 0.05

	var s: float = _shake_strength() * (1.0 - _focus_raw)
	if _shake_left > 0.0:
		_shake_left -= real_dt
		_shake_clock += real_dt
		var c: float = _shake_clock
		# Mostly rotational (a positional shake could poke the near plane through a wall).
		var rot := Vector3(
				sin(c * 37.0) + 0.6 * sin(c * 71.3 + 1.3),
				sin(c * 43.7 + 2.1) + 0.6 * sin(c * 83.1 + 0.4),
				sin(c * 29.3 + 4.0) + 0.6 * sin(c * 61.7 + 2.7)) * (deg_to_rad(1.6) * s)
		rot.z *= 0.6
		orbit = orbit * Basis.from_euler(rot)
		var wobble := Vector3(sin(c * 51.0 + 0.7), sin(c * 47.0 + 3.3), 0.0) * minf(0.04 * s, 0.06)
		pos += orbit * wobble

	orbit = orbit.orthonormalized()
	if _focus_raw > 0.0 and _focus_have_xf:
		# Close-up pose: straight in front of the screen, far enough that it fills focus_fill.
		var w: float = _focus_raw * _focus_raw * (3.0 - 2.0 * _focus_raw)  # smoothstep
		var aspect: float = 16.0 / 9.0
		var vp: Viewport = get_viewport()
		if vp != null:
			var vs: Vector2 = vp.get_visible_rect().size
			if vs.y > 1.0:
				aspect = maxf(vs.x / vs.y, 0.1)
		var body: Array = _body_capsules()
		var dist: float = 0.1
		# the narrow lens looks best; a wider one comes closer if something is in front of the screen
		for lens: float in [focus_fov, 50.0, 64.0]:
			_focus_lens = lens
			dist = _focus_distance(lens, aspect)
			if _free_line(_focus_xf.origin + _focus_xf.basis.z * dist, _focus_xf.origin + _focus_xf.basis.z * 0.02, body, 0.02):
				break
		var f_pos: Vector3 = _focus_xf.origin + _focus_xf.basis.z * dist
		var feet: Vector3 = _player.global_position if _player != null else _pivot - Vector3(0.0, 1.5, 0.0)
		var best: Vector3 = _flight_via(pos, f_pos, feet, body)
		if not _focus_via.is_finite():
			_focus_via = best - feet
		else:
			_focus_via = _focus_via.lerp(best - feet, 1.0 - exp(-14.0 * real_dt))
		pos = _flight(pos, feet + _focus_via, f_pos, w)
		# he keeps the phone in view on the way; at the end this is exactly the view straight at the screen
		var up: Vector3 = orbit.y.lerp(_focus_xf.basis.y, w)
		var aim: Vector3 = _focus_xf.origin - pos
		if aim.length() > 0.01 and aim.normalized().cross(up).length() > 0.01:
			var at_phone := Basis.looking_at(aim, up)
			orbit = Basis(orbit.get_rotation_quaternion().slerp(at_phone.get_rotation_quaternion(), smoothstep(0.0, 0.5, w)))
		else:
			orbit = Basis(orbit.get_rotation_quaternion().slerp(_focus_xf.basis.get_rotation_quaternion(), w))
		fov = lerpf(fov, _focus_lens, w)
		near = lerpf(near, clampf(dist * 0.25, 0.005, 0.05), w)

	global_transform = Transform3D(Basis(Vector3.UP, yaw), _pivot)
	if _camera != null:
		_camera.fov = clampf(fov, 1.0, 179.0)
		_camera.near = near
		_camera.global_transform = Transform3D(orbit, pos)


# ---------------------------------------------------------------------------------------
# Flight to the phone
# ---------------------------------------------------------------------------------------

## The normal view behind the player, also while the camera is at the phone: {transform, fov}.
func get_normal_view() -> Dictionary:
	return {"transform": Transform3D(Basis.from_euler(Vector3(pitch, yaw, 0.0)), _cam_pos), "fov": clampf(_normal_fov, 1.0, 179.0)}


## Distance at which the focused screen fills `focus_fill` of the view.
func _focus_distance(lens: float, aspect: float) -> float:
	var half_tan: float = tan(deg_to_rad(lens) * 0.5)
	var fill: float = clampf(focus_fill, 0.1, 1.0)
	return maxf(_focus_size.y * 0.5 / (half_tan * fill), _focus_size.x * 0.5 / (half_tan * aspect * fill))


## Curve from `a` to `b` that passes `via` half way.
static func _flight(a: Vector3, via: Vector3, b: Vector3, w: float) -> Vector3:
	var c: Vector3 = via * 2.0 - (a + b) * 0.5
	return a.lerp(c, w).lerp(c.lerp(b, w), w)


## Where the flight passes the body: from above over the left shoulder (the phone is in the left hand)
## if that way is free, otherwise the first free one of the other ways. Works on the real bones, so it
## fits every character model.
func _flight_via(from: Vector3, to: Vector3, feet: Vector3, body: Array) -> Vector3:
	var face: Vector3 = _player_facing()
	var left: Vector3 = Vector3.UP.cross(face)
	var best: Vector3 = Vector3.INF
	var best_room: float = -INF
	var space: PhysicsDirectSpaceState3D = get_world_3d().direct_space_state if is_inside_tree() else null
	var ways: PackedVector3Array = []
	for o: Vector3 in [Vector3(0.38, 1.95, 0.0), Vector3(0.55, 2.0, 0.05), Vector3(0.6, 1.75, 0.1), Vector3(0.8, 1.6, 0.2),
			Vector3(0.0, 2.35, 0.1), Vector3(-0.5, 2.0, 0.05), Vector3(-0.8, 1.6, 0.2), Vector3(0.5, 1.75, 0.8), Vector3(0.0, 1.9, 1.1)]:
		ways.append(feet + left * o.x + Vector3.UP * o.y + face * o.z)
	ways.append((from + to) * 0.5 + Vector3.UP * 0.35)  # he looks at the camera: nearly straight
	for via: Vector3 in ways:
		if space != null and _shape_pivot != null and _cast(space, _pivot, via, _shape_pivot) < 0.999:
			continue  # a wall or a low ceiling
		var room: float = INF
		for i: int in range(1, 20):
			var p: Vector3 = _flight(from, via, to, i / 20.0)
			room = minf(room, _room(p, body))
			if i >= 13 and not _free_line(p, to, body, 0.0):
				room = minf(room, 0.0)
		if room >= 0.07:
			return via
		if room > best_room:
			best_room = room
			best = via
	return best if best.is_finite() else ways[0]


## Head, neck, trunk and arms as [point, point, radius].
func _body_capsules() -> Array:
	if _skeleton == null or not is_instance_valid(_skeleton) or not _skeleton.is_inside_tree():
		_skeleton = null
		if _player != null:
			for n: Node in _player.find_children("*", "Skeleton3D", true, false):
				if not n.is_queued_for_deletion():
					_skeleton = n as Skeleton3D
	if _skeleton == null:
		return []
	var out: Array = []
	for c: Array in [["Head", "", 0.17], ["Neck", "Head", 0.10], ["Spine", "Neck", 0.17], ["UpperArm.L", "LowerArm.L", 0.07], ["UpperArm.R", "LowerArm.R", 0.07], ["LowerArm.R", "Hand.R", 0.06]]:
		var a: int = _bone(c[0])
		var b: int = _bone(c[1]) if c[1] != "" else a
		if a < 0 or b < 0:
			continue
		var xa: Transform3D = _skeleton.global_transform * _skeleton.get_bone_global_pose(a)
		var pb: Vector3 = (_skeleton.global_transform * _skeleton.get_bone_global_pose(b)).origin
		if c[1] == "":
			pb = xa.origin + xa.basis.y.normalized() * 0.12  # the bone starts at the neck, the skull is above it
		out.append([xa.origin, pb, c[2]])
	return out


func _bone(bone: String) -> int:
	var i: int = _skeleton.find_bone(bone)
	return i if i >= 0 else _skeleton.find_bone(bone.replace(".", "_"))


## Distance of a point to the nearest part of the body, negative = inside.
static func _room(p: Vector3, body: Array) -> float:
	var d: float = INF
	for c: Array in body:
		d = minf(d, Geometry3D.get_closest_point_to_segment(p, c[0], c[1]).distance_to(p) - float(c[2]))
	return d


static func _free_line(a: Vector3, b: Vector3, body: Array, margin: float) -> bool:
	for c: Array in body:
		var q: PackedVector3Array = Geometry3D.get_closest_points_between_segments(a, b, c[0], c[1])
		if q[0].distance_to(q[1]) < float(c[2]) + margin:
			return false
	return true
