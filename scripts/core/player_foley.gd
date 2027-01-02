class_name PlayerFoley
extends Node
## Listens to the player's body and adds the sounds nobody calls by hand: skids, scuffs, the air around flips, twists and
## blades, cloth, the swing on a bar, limbs hitting the ground in a fall, standing up, the phone, the ground under the feet.
## Child of the autoload Sfx. It only reads the player and never changes him, so movement code stays free of audio code.

## Sounds that exist per ground ("footstep" -> "footstep_wood"); without an own version a step of that ground is mixed in.
const ON_FEET: Array[StringName] = [&"footstep", &"footstep_walk", &"footstep_sprint", &"jump", &"land_soft", &"land_stick", &"land_hard", &"step_up", &"stumble"]
const ON_HANDS: Array[StringName] = [&"vault_slap", &"grab"]
## Skyscraper level: what the collision shapes are made of (names from tools/rooftop_layout.py, lower case).
const ROOF_SOLID: Array[String] = ["core", "parapet", "bridge", "ramp", "beamstep"]
const ROOF_WOOD: Array[String] = ["deck", "pallet", "crate", "plank", "bench", "table", "chair", "garden", "sofa"]
const ROOF_METAL: Array[String] = ["duct", "hvac", "vent", "tray", "solar", "mast", "dish", "skip", "catwalk", "stair", "rail", "beam",
		"gondola", "crane", "flue", "_cab", "_tank", "shedroof", "ledge", "fence", "pole", "_door", "_ac"]
## Plant rooms: louvred steel walls under an ordinary roof.
const ROOF_LOUVER: Array[String] = ["liftplant", "drophouse", "climb_200", "cornerplatform", "plantg", "plantj"]
## Roofs with loose stones and the paved paths on them: x, z, width, depth in metres (TOWERS in tools/rooftop_layout.py).
const GRAVEL: Array[Rect2] = [Rect2(-14, -38, 32, 23), Rect2(-42, -12, 22, 22), Rect2(-20, 19, 8, 5), Rect2(-20, 28.5, 8, 4.5),
		Rect2(-11.6, 29.2, 15, 3.4), Rect2(3.6, 28.4, 14, 1)]
const PAVED: Array[Rect2] = [Rect2(-11.5, -24.7, 29.1, 3.4), Rect2(-13.6, -35, 31.2, 4), Rect2(-4, -21.3, 8, 6),
		Rect2(-34, -12, 10, 21.7), Rect2(-24, -5, 3.7, 8), Rect2(-41.6, -7.5, 7.6, 5)]
## Seconds the swing sound starts ahead of the cut, so that its loudest moment meets the blade.
const SWING_LEAD := 0.05

var sfx: Node
var p: Player

var _state: StringName = &""
var _state_t := 0.0
var _flip_way := 0.0
var _twist_way := 0.0
var _was_flip := false
var _swing_sign := 0.0
var _shimmy_way := 0.0
var _kick_t := -1.0
var _heading := Vector3.ZERO
var _skid_wait := 0.0
var _scuff_wait := 0.0
var _was_fakie := false
var _blade_t := -1.0
var _blade_cut := true
var _blade_clang := true
var _return_t := -1.0
var _phone := 0
var _lid := -1.0
var _speed := 0.0
var _thuds := 0
var _own_thuds := true
var _todo: Array = []               # [seconds left, sound, dB, pitch]
var _last_surface: StringName = &"concrete"
var _surface_ms := -1000
var _roof := false                  # he is in the skyscraper level
var _gust := 0.0
var _slide_base: StringName = &"slide_loop"
var _slide_wait := 0.0
var _touching := {}                 # ragdoll: contact spheres that touched something last time
var _limb_v := PackedVector3Array()
var _limb_wait := 0.0


func _process(delta: float) -> void:
	if p == null or not is_instance_valid(p) or not p.is_inside_tree():
		p = get_tree().get_first_node_in_group(&"player") as Player
		if p == null:
			sfx.call(&"loop_stop", &"ambience")
			sfx.call(&"loop_stop", &"ambience_wind")
			return
		_state = p.state_name
		_phone = p.phone_state
		_heading = p.heading
		_roof = _in_rooftops()
		sfx.call(&"loop_start", &"city_loop" if _roof else &"ambience_loop", &"ambience")
		if _roof:
			sfx.call(&"loop_start", &"roof_wind_loop", &"ambience_wind")
		else:
			sfx.call(&"loop_stop", &"ambience_wind")
	var dt := delta * Engine.time_scale if Engine.time_scale > 1.0 else delta
	for i in range(_todo.size() - 1, -1, -1):
		_todo[i][0] -= dt
		if _todo[i][0] <= 0.0:
			var t: Array = _todo[i]
			_todo.remove_at(i)
			_play(t[1], t[2], t[3])
	_phone_sounds()
	if get_tree().paused:
		return
	_state_t += dt
	if p.state_name != _state:
		_enter(p.state_name, _state)
		_state = p.state_name
		_state_t = 0.0
	_air(dt)
	_ground(dt)
	_blade()
	_fall(dt)
	_speed = p.hspeed
	if _roof:
		# wind high above the street: comes and goes in slow gusts
		_gust += dt
		var g := 0.5 + 0.28 * sin(_gust * 0.41) + 0.22 * sin(_gust * 0.97 + 1.3)
		sfx.call(&"loop_set", &"ambience_wind", lerpf(-7.0, 2.0, g), lerpf(0.94, 1.05, g))


func _play(sound: StringName, db := 0.0, pitch := 1.0, pos: Variant = null) -> void:
	sfx.call(&"play", sound, pos if pos is Vector3 else p.get_com_position(), db, pitch)


func _later(seconds: float, sound: StringName, db := 0.0, pitch := 1.0) -> void:
	_todo.append([seconds, sound, db, pitch])


# --------------------------------------------------------------------------------------------------- what he does
func _enter(now: StringName, was: StringName) -> void:
	match now:
		&"vault":
			_later(0.16, &"cloth_whip", -3.0)
		&"getup":
			_play(&"get_up")
		&"bail":
			_thuds = 0
			_own_thuds = true
			_touching.clear()
			_limb_v.clear()
			_limb_wait = 0.1       # the first crash is the "bail" sound
		&"swing":
			_swing_sign = 0.0
		&"ground":
			if was == &"boxslide":
				_play(&"get_up", -4.0, 1.15)
	_was_fakie = _was_fakie and now == &"ground"


func _air(dt: float) -> void:
	# a whoosh for every half turn, faster turns are louder and sharper
	if p.flip_active:
		if not _was_flip:
			_flip_way = 0.0
		_flip_way += absf(p.spin_speed) * dt
		if _flip_way >= PI:
			_flip_way -= PI
			var k := clampf((absf(p.spin_speed) - 4.0) / 9.0, 0.0, 1.0)
			_play(&"whoosh_flip", lerpf(-8.0, 1.0, k), lerpf(0.88, 1.14, k))
	_was_flip = p.flip_active
	if _state == &"air" and absf(p.twist_vel) > 3.0:
		if _twist_way <= 0.0:
			_twist_way = PI
		_twist_way += absf(p.twist_vel) * dt
		if _twist_way >= TAU:
			_twist_way = 0.01
			_play(&"whoosh_twist", -3.0 if p.spinning else 0.0, clampf(0.75 + absf(p.twist_vel) * 0.028, 0.85, 1.15))
	else:
		_twist_way = 0.0
	if _state == &"swing":
		var s := signf(p.swing_angle)
		if s != _swing_sign and _swing_sign != 0.0 and absf(p.swing_vel) > 1.2:
			var k := clampf(absf(p.swing_vel) / 6.0, 0.0, 1.0)
			_play(&"bar_swing", lerpf(-9.0, 0.0, k), lerpf(0.94, 1.06, k))
		_swing_sign = s


	if _state == &"hang" and absf(p.shimmy) > 0.05:
		# hand over hand: one sound per grip
		_shimmy_way += absf(p.shimmy) * dt
		if _shimmy_way >= 0.34:
			_shimmy_way = 0.0
			var fast := clampf(absf(p.shimmy) / 1.6, 0.0, 1.0)
			_play(&"shimmy", lerpf(-4.0, 1.0, fast), lerpf(0.97, 1.04, fast))
	else:
		_shimmy_way = 0.2
	if p.kick_time >= 0.0 and (_kick_t < 0.0 or p.kick_time < _kick_t) and _state == &"ground" and p.kick_index > 0:
		# roundhouse and spin kick: the whole body turns with the leg
		_later(0.05, &"cloth_whip", -2.0)
		if p.kick_index == 2:
			_play(&"whoosh_twist", -2.0)
	_kick_t = p.kick_time


func _ground(dt: float) -> void:
	_skid_wait -= dt
	_scuff_wait -= dt
	if _state == &"slide" or _state == &"boxslide":
		# rubbing gets louder and brighter with the speed and dies away with it
		_slide_wait -= dt
		if _slide_wait <= 0.0 and sfx.call(&"loop_is_playing", &"player_slide"):
			_slide_wait = 0.12
			sfx.call(&"loop_start", _slide_base, &"player_slide")       # changes only when the ground does
		var k := clampf(p.speed / 9.0, 0.0, 1.1)
		sfx.call(&"loop_set", &"player_slide", linear_to_db(maxf(k, 0.02)) * 0.8 + 1.0, lerpf(0.78, 1.12, k))
	elif _state == &"ground":
		if p.skidding and _skid_wait <= 0.0:
			_skid_wait = 0.42
			_play(&"skid", lerpf(-7.0, 0.0, clampf(p.speed / 8.0, 0.0, 1.0)), 1.0, p.global_position)
		var turn := absf(_heading.signed_angle_to(p.heading, Vector3.UP)) / maxf(dt, 0.001) if _heading.length() > 0.5 else 0.0
		if turn > 4.0 and turn < 60.0 and p.speed > 4.5 and _scuff_wait <= 0.0 and not p.skidding:
			_scuff_wait = 0.5
			_play(&"scuff", lerpf(-6.0, 0.0, clampf((p.speed - 4.5) / 4.0, 0.0, 1.0)), 1.0, p.global_position)
		var fakie := p.fakie > 0.0
		if fakie != _was_fakie:
			_play(&"scuff", -2.0, 1.0, p.global_position)
			_was_fakie = fakie
		if _speed - p.hspeed > 3.0 and _speed > 4.0 and p.is_on_wall():
			_play(&"body_thud", -6.0)          # ran into a wall
	_heading = p.heading


func _blade() -> void:
	if p.blade_time >= 0.0:
		if _blade_t < 0.0 or p.blade_time < _blade_t:
			_blade_cut = false
			_blade_clang = false
		var from := float(p.strike.from) * p.blade_dur
		var to := float(p.strike.to) * p.blade_dur
		if not _blade_cut and p.blade_time >= from - SWING_LEAD:
			_blade_cut = true
			# the shorter the cut, the faster the blade, the higher the air
			var fast := clampf(pow(0.16 / maxf(to - from, 0.05), 0.35), 0.82, 1.14) * (1.12 if p.weapon_name == &"knife" else 1.0)
			_play(&"swing_heavy" if float(p.strike.dmg) > 1.25 else &"swing_light", -3.0 if p.weapon_name == &"knife" else 0.0, fast)
		if not _blade_clang and p.blade_time >= from and p.blade_time <= to:
			_blade_on_world()
	_blade_t = p.blade_time
	var back: float = p.get(&"_return_t")
	if back >= 0.0 and _return_t < 0.0:
		_play(&"sword_return")
	_return_t = back


## The edge scrapes a wall, a crate or a bar: once per strike.
func _blade_on_world() -> void:
	if p.visual == null or not p.visual.has_method(&"get_blade_tip"):
		return
	var tip: Variant = p.visual.call(&"get_blade_tip")
	if not tip is Vector3:
		return
	var hit := _ray(p.get_com_position() + Vector3(0, 0.25, 0), tip)
	if hit.is_empty() or (hit.collider as Node).is_in_group(&"enemy") or (hit.normal as Vector3).y > 0.7:
		return
	_blade_clang = true
	var s := ground_at(hit)
	_play(StringName("blade_" + String(s)) if s == &"wood" or s == &"metal" else &"blade_stone", 0.0, 1.0, hit.position)


func _fall(dt: float) -> void:
	if _state != &"bail":
		return
	_ragdoll_thuds(dt)
	if not _own_thuds:
		return
	# after the first crash: a leg or an arm follows, as long as he still moves
	var at: Array[float] = [0.34, 0.60]
	if _thuds < at.size() and _state_t >= at[_thuds]:
		_play(&"body_thud", lerpf(-12.0, -4.0, clampf(p.speed / 6.0, 0.0, 1.0)) - 3.0 * _thuds)
		_thuds += 1


## The physical fall: every limb that newly meets the ground or a wall, as loud as it was fast.
func _ragdoll_thuds(dt: float) -> void:
	var rd := p.visual.get(&"ragdoll") as Ragdoll if p.visual != null else null
	if rd == null or rd.mode != Ragdoll.Mode.SIM:
		return
	_own_thuds = false
	_limb_wait -= dt
	var now := {}
	var hardest := 0.0
	var at := Vector3.ZERO
	for i in rd._cs.size():
		var s := rd._cs[i]
		now[s] = true
		var b := rd._sb[s]
		if _touching.has(s) or b >= _limb_v.size():
			continue
		var hit := -_limb_v[b].dot(rd._cn[i])
		if hit > hardest:
			hardest = hit
			at = rd.sphere_position(s)
	_touching = now
	_limb_v = rd._v.duplicate()
	if _limb_wait <= 0.0 and hardest > 0.8:
		_limb_wait = 0.07
		limb_hit(at, hardest)


## For a ragdoll: call it when a limb hits something; replaces the two built-in thuds of this fall.
func limb_hit(pos: Vector3, impact_speed: float) -> void:
	_own_thuds = false
	if impact_speed > 0.8:
		_play(&"body_thud", lerpf(-14.0, 0.0, clampf(impact_speed / 7.0, 0.0, 1.0)), 1.0, pos)


## The pocket and the catch of the lid. Keys and the clack of the lid at its stop are played by the menu.
func _phone_sounds() -> void:
	var lid: Variant = p.visual.get(&"_lid_open") if p.visual != null else null
	if lid is float:
		if (_lid <= 0.0 and lid > 0.0 and lid < 0.9) or (_lid >= 1.0 and lid < 1.0 and lid > 0.1):
			_play(&"phone_hinge")
		_lid = lid
	var now: int = p.phone_state
	if now == _phone:
		return
	if now == Player.Ph.OUT:
		_play(&"phone_pocket")
	elif now == Player.Ph.IN:
		_later(Player.PHONE_TIME * 0.42, &"phone_pocket", -2.0)
	_phone = now


# ------------------------------------------------------------------------------------------------ what he stands on
func _ray(from: Vector3, to: Vector3) -> Dictionary:
	var world := p.get_world_3d()
	if world == null or from.is_equal_approx(to):
		return {}
	var q := PhysicsRayQueryParameters3D.create(from, to, 1, [p.get_rid()])
	return world.direct_space_state.intersect_ray(q)


func _in_rooftops() -> bool:
	var n: Node = p
	while n != null:
		if n.scene_file_path.ends_with("rooftops.tscn"):
			return true
		n = n.get_parent()
	return false


static func _any(s: String, parts: Array[String]) -> bool:
	return parts.any(func(part: String) -> bool: return s.contains(part))


## What a ray has hit. The houses of the skyscraper level are one body with many named shapes.
func ground_at(hit: Dictionary) -> StringName:
	var body := hit.collider as CollisionObject3D
	if not _roof or body == null or body.has_meta(&"surface") or body.is_in_group(&"swing_bar") or body.is_in_group(&"enemy"):
		return ground_of(hit.collider)
	var s := String(body.name).to_lower()
	if s.begins_with("body_"):
		var shape := body.shape_owner_get_owner(body.shape_find_owner(hit.shape)) as Node
		s = String(shape.name).to_lower() if shape != null else ""
	var flat := (hit.normal as Vector3).y > 0.5
	if s == "body":
		if flat:
			var at := Vector2(hit.position.x, hit.position.z)
			var inside := func(r: Rect2) -> bool: return r.has_point(at)
			if GRAVEL.any(inside) and not PAVED.any(inside):
				return &"gravel"
		return &"concrete"
	if _any(s, ROOF_LOUVER):
		return &"concrete" if flat else &"metal"
	if _any(s, ROOF_WOOD):
		return &"wood"
	if _any(s, ROOF_SOLID) or not _any(s, ROOF_METAL):
		return &"concrete"
	return &"metal"


## The slide loop for the ground he lies on.
func slide_on(sound: StringName) -> StringName:
	_slide_base = sound
	if p == null or not is_instance_valid(p) or not p.is_inside_tree():
		return sound
	var ground := surface(&"slide", p.global_position)
	return StringName("slide_%s_loop" % ground) if ground == &"metal" or ground == &"gravel" else sound


## "wood", "metal" or "concrete" from the object that was touched. A node can also carry the metadata "surface".
static func ground_of(obj: Object) -> StringName:
	var n := obj as Node
	while n != null:
		if n.has_meta(&"surface"):
			return StringName(String(n.get_meta(&"surface")))
		if n.is_in_group(&"swing_bar"):
			return &"metal"
		var s := String(n.name).to_lower()
		if s.contains("fireplace") or s.contains("chimney"):
			return &"concrete"
		if s.contains("crate") or s.contains("house") or s.contains("dummy") or s.contains("barrel"):
			return &"wood"
		n = n.get_parent()
	return &"concrete"


func surface(sound: StringName, pos: Vector3) -> StringName:
	if p == null or not is_instance_valid(p) or not p.is_inside_tree():
		return &"concrete"
	if ON_HANDS.has(sound):
		var c := p.get_com_position()
		for reach: float in [0.45, 0.8, 1.2]:
			var a := c + p.heading * reach + Vector3(0, 1.5, 0)
			var hit := _ray(a, a - Vector3(0, 2.2, 0))
			if not hit.is_empty():
				return ground_at(hit)
		return &"concrete"
	var now := Time.get_ticks_msec()
	if now - _surface_ms > 60:
		_surface_ms = now
		var under := _ray(pos + Vector3(0, 0.5, 0), pos - Vector3(0, 0.8, 0))
		_last_surface = ground_at(under) if not under.is_empty() else &"concrete"
	return _last_surface


func on_wall() -> bool:
	return _state == &"wallrun" or _state == &"wallup"
