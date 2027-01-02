extends Node3D
## The secrets of the skyscraper level. What they are and how to find them: docs/EASTER_EGGS.md (spoilers).
## Each one costs nothing until the player is near: one distance check per tick.

const SAVE := "user://secrets.cfg"
const S := "res://assets/secrets/"
const GIG_MIC := Vector3(-16.0, 5.5, 23.3)
const GIG_TIME := 42.0
const CAT_FROM := Vector3(-15.2, 0.5, -11.83)
const CAT_TO := Vector3(-4.9, 0.5, -11.83)
const SKIP := Vector3(-12.3, -1.0, -36.55)
const JIB_TIP := Vector3(49.0, 5.45, 11.15)
const BOOMBOX := Vector3(-21.6, 1.9, 33.4)

var _p: Player
var _combo: ComboMeter
var _found := {}

var _gig: AudioStreamPlayer3D
var _gig_wait := 0.0
var _gig_left := 0.0
var _gig_rest := 0.0
var _gig_light: OmniLight3D

var _beat: AudioStreamPlayer3D
var _kicked := false

var _cat: Node3D
var _cat_t := -1.0
var _cat_runs := 0
var _cat_away := true

var _can: Node3D
var _hatch: Node3D
var _jib_wait := 0.0
var _party := 0.0
var _bulbs: Array[OmniLight3D] = []


func _ready() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(SAVE) == OK:
		for k: String in cfg.get_section_keys("found") if cfg.has_section("found") else []:
			_found[StringName(k)] = true
	_cat = get_node_or_null(^"Cat")
	_hatch = get_node_or_null(^"Hatch")
	if _cat != null:
		_cat.visible = false
	var can_root := get_node_or_null(^"../Props/Gallery_Can")
	if can_root != null:
		_can = can_root.find_child("can", true, false) as Node3D
	if _found.has(&"gallery"):
		_open_hatch(true)
		_show_trophy()
	_beat = _player3d("beat", BOOMBOX, -6.0, 14.0, true)
	_beat.play()
	_gig = _player3d("gig", Vector3(-16.0, 6.6, 20.6), 3.0, 60.0, true)
	_gig_light = OmniLight3D.new()
	_gig_light.position = Vector3(-16.0, 8.4, 22.0)
	_gig_light.light_color = Color(1.0, 0.78, 0.5)
	_gig_light.omni_range = 8.0
	_gig_light.light_energy = 0.0
	_gig_light.visible = false
	add_child(_gig_light)
	for n: Node in get_node(^"../Lights").get_children():
		if n is OmniLight3D and String(n.name).begins_with("CrewWarm"):
			_bulbs.append(n)


func _physics_process(dt: float) -> void:
	if _p == null:
		_p = get_tree().get_first_node_in_group(&"player") as Player
		_combo = get_node_or_null(^"../Combo") as ComboMeter
		return
	var at := _p.global_position
	_do_gig(at, dt)
	_do_boombox(at)
	_do_cat(at, dt)
	_do_skip(at)
	_do_jib(at, dt)
	_do_gallery(at, dt)


# --------------------------------------------------------------------------------------------------
func _do_gig(at: Vector3, dt: float) -> void:
	_gig_rest = maxf(_gig_rest - dt, 0.0)
	if _gig_left > 0.0:
		_gig_left -= dt
		_gig_light.light_energy = 2.2 + 0.8 * sin(_gig_left * 12.36)
		if _gig_left <= 0.0:
			_gig.stop()
			_gig_light.visible = false
			_gig_rest = 20.0
			_one_shot("plug", GIG_MIC, 2.0)
			if at.distance_to(GIG_MIC) < 9.0:
				_reward(&"gig", "Forty-two minutes", 4200)
			else:
				_say("The neighbours have complained")
		return
	var there := at.distance_to(GIG_MIC) < 1.3 and _p.hspeed < 0.6
	_gig_wait = _gig_wait + dt if there and _gig_rest <= 0.0 else 0.0
	if _gig_wait > 1.0:
		_gig_wait = 0.0
		_gig_left = GIG_TIME
		_gig_light.visible = true
		_gig.play()


func _do_boombox(at: Vector3) -> void:
	var hit := _p.kick_time >= 0.0 or _p.blade_time >= 0.0
	if hit and not _kicked and at.distance_to(BOOMBOX) < 1.9:
		_beat.stream_paused = not _beat.stream_paused
		_one_shot("plug", BOOMBOX, -8.0)
	_kicked = hit


func _do_cat(at: Vector3, dt: float) -> void:
	if _cat == null:
		return
	var mid := (CAT_FROM + CAT_TO) * 0.5
	var d := at.distance_to(mid)
	if d > 17.0:
		_cat_away = true
	if _cat_t < 0.0:
		if d < 10.5 and _cat_away and absf(at.y) < 1.5:
			_cat_away = false
			_cat_t = 0.0
			_cat_runs += 1
			_cat.visible = true
			_one_shot("meow", CAT_FROM, -4.0)
		return
	_cat_t += dt
	# always exactly the same walk: 2.6 s, a stop, a look back, on, over the edge
	var x := 0.0
	var moving := true
	if _cat_t < 2.6: x = _cat_t / 2.6 * 0.5
	elif _cat_t < 3.6: x = 0.5; moving = false
	elif _cat_t < 6.2: x = 0.5 + (_cat_t - 3.6) / 2.6 * 0.5
	else: x = 1.0
	var pos := CAT_FROM.lerp(CAT_TO, x)
	var jump := clampf((_cat_t - 6.2) / 0.55, 0.0, 1.0)
	pos += Vector3(0.0, sin(jump * PI) * 0.35 - jump * jump * 1.1, -0.9 * jump)
	_cat.global_position = pos
	_cat.rotation.y = PI * 0.5 + jump * 1.4
	var step := x * (CAT_TO - CAT_FROM).length() * 11.0
	for leg: Array in [["leg_fl", 0.0], ["leg_br", 0.5], ["leg_fr", PI], ["leg_bl", PI + 0.5]]:
		var n := _cat.find_child(leg[0], true, false) as Node3D
		if n != null:
			n.rotation.x = sin(step + leg[1]) * 0.5 if moving else 0.0
	var head := _cat.find_child("head", true, false) as Node3D
	if head != null:
		head.rotation.y = lerp_angle(head.rotation.y, 0.0 if moving else -1.3, dt * 8.0)
	var tail := _cat.find_child("tail", true, false) as Node3D
	if tail != null:
		tail.rotation.z = sin(_cat_t * 3.0) * 0.3
	if _cat_t > 6.8:
		_cat_t = -1.0
		_cat.visible = false
		if _cat_runs == 2:
			_one_shot("glitch", mid, 0.0)
			_swap_posters()
			_reward(&"cat", "Same cat", 2000)


## Something in the level has changed - only somebody who looks closely notices.
func _swap_posters() -> void:
	var a := get_node_or_null(^"../Paint/A_Poster") as MeshInstance3D
	var b := get_node_or_null(^"../Paint/D_Poster2") as MeshInstance3D
	if a != null and b != null:
		var m := a.get_surface_override_material(0)
		a.set_surface_override_material(0, b.get_surface_override_material(0))
		b.set_surface_override_material(0, m)


func _do_skip(at: Vector3) -> void:
	var o := at - SKIP
	if _p.state != Player.St.AIR or _p.velocity.y > -5.0 or absf(o.x) > 1.2 or absf(o.z) > 1.0 or o.y < 0.75 or o.y > 1.9:
		return
	var v := _p.velocity.y
	_p.velocity = Vector3(0.0, -2.2, 0.0)
	_one_shot("box_land", SKIP + Vector3.UP, 2.0)
	_one_shot("flap", SKIP + Vector3.UP * 2.0, -4.0)
	_burst(SKIP + Vector3.UP, Color(0.78, 0.60, 0.40), 26, 3.2)
	if v < -8.0:
		_reward(&"skip", "Leap of cardboard", 1500)


func _do_jib(at: Vector3, dt: float) -> void:
	_jib_wait = _jib_wait + dt if at.distance_to(JIB_TIP) < 0.9 and _p.is_on_floor() else 0.0
	if _jib_wait > 1.2 and _jib_wait - dt <= 1.2:
		_reward(&"jib", "Nothing up here", 1000)


func _do_gallery(at: Vector3, dt: float) -> void:
	if _party > 0.0:
		_party -= dt
		for i in _bulbs.size():
			_bulbs[i].light_color = Color.from_hsv(fposmod(_party * 0.35 + i * 0.3, 1.0), 0.65, 1.0) if _party > 0.0 else Color(1.0, 0.72, 0.42)
	if _can == null or not _can.visible:
		return
	_can.rotate_y(dt * 0.8)
	if at.distance_to(_can.global_position) < 1.25:
		_can.visible = false
		_one_shot("spray", at, 0.0)
		var colors: Array[Color] = [Color(1.0, 0.72, 0.15), Color(0.95, 0.15, 0.35), Color(0.05, 0.75, 0.75)]
		for c: Color in colors:
			_burst(_can.global_position, c, 40, 4.5)
		_open_hatch(false)
		_party = 60.0
		_reward(&"gallery", "All city", 10000)
		_show_trophy()


# --------------------------------------------------------------------------------------------------
## The way out opens, from then on it stays open as a short cut.
func _open_hatch(at_once: bool) -> void:
	if _hatch == null:
		return
	if at_once:
		_hatch.rotation.x = -1.95
		return
	var t := create_tween()
	t.set_trans(Tween.TRANS_BACK).set_ease(Tween.EASE_OUT)
	t.tween_property(_hatch, ^"rotation:x", -1.95, 0.9)


## Whoever found the gallery sees its can on the bench at the start from then on.
func _show_trophy() -> void:
	if _can == null or has_node(^"Trophy"):
		return
	var c := _can.duplicate() as Node3D
	c.name = "Trophy"
	c.visible = true
	add_child(c)
	c.global_transform = Transform3D(Basis.IDENTITY.scaled(Vector3.ONE * 0.7), Vector3(-8.1, 0.46, 12.6))


func _reward(id: StringName, text: String, worth: int) -> void:
	if not _found.has(id):
		_found[id] = true
		var cfg := ConfigFile.new()
		for k: StringName in _found:
			cfg.set_value("found", k, true)
		cfg.save(SAVE)
	if _combo != null:
		_combo.points += worth
		_combo.names.append(text)
		_combo._left = ComboMeter.WINDOW
		_combo._show = 1.0
		_combo._refresh()
	else:
		_say(text)


func _say(text: String) -> void:
	_p.trick_event.emit(text, Player.Q_INFO)


func _player3d(sound: String, pos: Vector3, db: float, reach: float, loop: bool) -> AudioStreamPlayer3D:
	var a := AudioStreamPlayer3D.new()
	var st := load(S + sound + ".wav") as AudioStreamWAV
	if loop and st != null:
		st.loop_mode = AudioStreamWAV.LOOP_FORWARD
		st.loop_end = int(st.get_length() * st.mix_rate)
	a.stream = st
	a.volume_db = db
	a.unit_size = 5.0
	a.max_distance = reach
	a.position = pos
	add_child(a)
	return a


func _one_shot(sound: String, pos: Vector3, db: float) -> void:
	var a := _player3d(sound, pos, db, 50.0, false)
	a.finished.connect(a.queue_free)
	a.play()


func _burst(pos: Vector3, color: Color, amount: int, speed: float) -> void:
	var c := CPUParticles3D.new()
	c.one_shot = true
	c.explosiveness = 0.95
	c.amount = amount
	c.lifetime = 1.6
	c.direction = Vector3.UP
	c.spread = 70.0
	c.initial_velocity_min = speed * 0.4
	c.initial_velocity_max = speed
	c.angular_velocity_max = 400.0
	c.scale_amount_min = 0.5
	c.scale_amount_max = 1.4
	var q := QuadMesh.new()
	q.size = Vector2(0.07, 0.05)
	var m := StandardMaterial3D.new()
	m.albedo_color = color
	m.cull_mode = BaseMaterial3D.CULL_DISABLED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	q.material = m
	c.mesh = q
	c.position = pos
	add_child(c)
	c.emitting = true
	c.finished.connect(c.queue_free)
