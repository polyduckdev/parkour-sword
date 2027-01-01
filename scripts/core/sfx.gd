extends Node
## Autoload "Sfx": every sound effect of the game. See docs/SOUND_DESIGN.md.
##
##   Sfx.play(&"grab", position)                 one-shot; positional when a Vector3 is given, 2D otherwise
##   Sfx.footstep(position, horizontal_speed)    picks walk / run / sprint takes and levels them by speed
##   Sfx.loop_start(&"slide_loop", self)  /  Sfx.loop_set(self, volume_db, pitch)  /  Sfx.loop_stop(self)
##   Sfx.set_wind(speed_mps, spin_speed)         call every frame: air rush + cloth flutter follow the speed
##   Sfx.set_exertion(x)                         call every frame: 0 calm .. 1 out of breath -> breathing rate / level
##
## All *.wav and *.ogg in res://assets/audio/ are loaded at start. "name_1.wav, name_2.wav, ..." are takes of one sound: play(&"name")
## picks one at random (never the same twice in a row). Unknown names are ignored silently. Safe in headless mode and
## when called every frame.

const AUDIO_DIR := "res://assets/audio/"
const POOL_3D := 24
const POOL_2D := 8

## Mix: default level per sound in dB (all files are normalised to the same loudness, the balance lives here).
## Order of loudness: falls and hits - landings - hands, swings - steps - cloth - breath, wind, ambience.
const MIX := {
	&"footstep": -10.0, &"footstep_sprint": -9.0, &"footstep_walk": -11.0, &"scuff": -13.0, &"skid": -9.0,
	&"jump": -9.0, &"land_soft": -7.0, &"land_stick": -5.0, &"land_hard": -1.0, &"roll": -5.0, &"stumble": -7.0,
	&"bail": 0.0, &"body_thud": -4.0, &"get_up": -13.0,
	&"grab": -5.0, &"vault_slap": -6.0, &"climb": -10.0, &"shimmy": -11.0, &"step_up": -8.0,
	&"wall_step": -8.0, &"wall_kick": -5.0, &"bar_catch": -4.0, &"bar_swing": -12.0,
	&"slide_start": -6.0, &"slide_loop": -4.0, &"slide_box_loop": -6.0,
	&"cloth_whip": -14.0, &"whoosh_flip": -10.0, &"whoosh_twist": -11.0,
	&"swing_light": -8.0, &"swing_heavy": -5.0, &"swing_spin": -6.0, &"kick_whoosh": -10.0,
	&"sword_draw": -12.0, &"sword_return": -15.0,
	&"blade_hit": -2.0, &"plunge_hit": 0.0, &"kick_hit": -2.0, &"stomp_hit": -1.0, &"drop_impact": -1.0, &"dummy_break": -2.0,
	&"blade_stone": -9.0, &"blade_wood": -6.0, &"blade_metal": -11.0,
	&"effort_jump": -20.0, &"effort_climb": -21.0, &"effort_land": -19.0,
	&"breath_in": -18.0, &"breath_out": -17.0,
	&"wind_loop": 0.0, &"cloth_loop": -2.0, &"ambience_loop": -21.0,
	&"city_loop": -20.0, &"roof_wind_loop": -18.0, &"slide_metal_loop": -6.0, &"slide_gravel_loop": -5.0,
	&"phone_lid_open": 3.0, &"phone_lid_close": 4.0, &"phone_hinge": -12.0, &"phone_pocket": -15.0,      # the menu lowers all but hinge and pocket itself
	&"phone_move": -5.0, &"phone_tick": -4.0, &"phone_select": -5.0, &"phone_back": -5.0, &"phone_page": -5.0, &"phone_toggle": -5.0,
	&"phone_error": -5.0, &"phone_boot": -6.0, &"phone_off": -6.0,
}
## Name used in the code -> recorded sound.
const ALIAS := {&"whoosh_light": &"swing_light", &"whoosh_heavy": &"swing_heavy", &"land_heavy": &"drop_impact",
	&"phone_key": &"phone_move", &"phone_ok": &"phone_select", &"phone_open": &"phone_lid_open", &"phone_shut": &"phone_lid_close"}
## The speaker of the phone: always the same pitch and level, also in slow motion.
const SPEAKER: Array[StringName] = [&"phone_move", &"phone_tick", &"phone_select", &"phone_back", &"phone_page", &"phone_toggle", &"phone_error", &"phone_boot", &"phone_off"]
## Only used when `auto_efforts` is on: breath effort layered on top of a movement sound.
const AUTO_EFFORT := {
	&"jump": &"effort_jump", &"vault_slap": &"effort_jump", &"climb": &"effort_climb",
	&"land_hard": &"effort_land", &"bail": &"effort_land",
}
## How often an effort is actually voiced: [chance at rest, chance when out of breath]. Small moves are not always
## accompanied by an exhale, hard ones are.
const EFFORT_CHANCE := {&"effort_jump": [0.55, 1.0], &"effort_climb": [0.9, 1.0], &"effort_land": [1.0, 1.0]}
## Minimum time between two voiced efforts, seconds.
const EFFORT_COOLDOWN := 0.35

## Random pitch spread (+-) and level spread (+- dB) applied to every one-shot so repeats never sound identical.
@export var pitch_variation := 0.035
@export var volume_variation_db := 1.3
## Off (default): the game triggers effort_jump / effort_climb / effort_land itself (the player controller does).
## On: Sfx adds them to jump / vault_slap / climb / land_hard / bail by itself.
@export var auto_efforts := false
## Overall levels of the continuous layers, dB at full strength.
@export var wind_max_db := -7.0
@export var cloth_max_db := -11.0
@export var breath_max_db := -8.0
## Wind is silent below wind_min_speed and at full strength from wind_full_speed (m/s). A 9 m/s sprint gives a light
## rush, a long fall or a fast flip the full roar.
@export var wind_min_speed := 4.0
@export var wind_full_speed := 22.0
## Slow motion lowers the pitch a little (0 = not at all, 1 = fully follows Engine.time_scale).
@export_range(0.0, 1.0) var slowmo_pitch := 0.5

## Adds the sounds that follow from what the player's body does (see player_foley.gd).
var foley: PlayerFoley
## Test hook: called with (sound) for every one-shot that really starts.
var on_play := Callable()

var _streams := {}              # StringName -> Array[AudioStream]
var _last_take := {}            # StringName -> int
var _last_play_ms := {}         # StringName -> int (guards against the same sound twice in one frame)
var _pool_3d: Array[AudioStreamPlayer3D] = []
var _pool_2d: Array[AudioStreamPlayer] = []
var _next_3d := 0
var _next_2d := 0
var _loops := {}                # owner key -> Node (AudioStreamPlayer or AudioStreamPlayer3D)
var _fading: Array = []         # [player, seconds left, total seconds, start dB]
var _bus := &"Master"

var _wind_player: AudioStreamPlayer
var _cloth_player: AudioStreamPlayer
var _breath_player: AudioStreamPlayer
var _voice_player: AudioStreamPlayer
var _wind_target := 0.0
var _spin_target := 0.0
var _wind_level := 0.0          # 0..1 smoothed
var _cloth_level := 0.0
var _wind_age := 999.0          # seconds since the last set_wind call
var _exertion_target := 0.0
var _exertion := 0.0
var _exertion_age := 999.0
var _breath_timer := 0.0
var _breath_in_next := true
var _breath_rate := 0.0         # breaths per second (for the HUD / debugging)
var _cleanup_timer := 0.0
var _last_effort_ms := -10000


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS          # UI sounds must work while the game is paused
	_bus = &"SFX"
	if AudioServer.get_bus_index(_bus) == -1:        # the "Effects volume" setting works on this bus
		AudioServer.add_bus()
		AudioServer.set_bus_name(AudioServer.bus_count - 1, _bus)
		var settings := get_node_or_null(^"/root/Settings")
		if settings != null and settings.has_method(&"_set_bus"):
			settings.call(&"_set_bus", _bus, float(settings.get(&"sfx_volume")))
	_load_all()
	for i in POOL_3D:
		var p := AudioStreamPlayer3D.new()
		p.bus = _bus
		p.unit_size = 9.0                            # the listener is a third-person camera some metres away
		p.max_distance = 70.0
		p.attenuation_filter_cutoff_hz = 20500.0     # no distance low-pass: foley must stay crisp
		p.panning_strength = 0.7
		p.max_polyphony = 1
		p.tree_exiting.connect(p.stop)               # see _make_2d()
		add_child(p)
		_pool_3d.append(p)
	for i in POOL_2D:
		_pool_2d.append(_make_2d())
	_wind_player = _make_2d()
	_cloth_player = _make_2d()
	_breath_player = _make_2d()
	_voice_player = _make_2d()
	foley = PlayerFoley.new()
	foley.name = "PlayerFoley"
	foley.sfx = self
	add_child(foley)
	_protect_bus()


## Many layers at once (landing + hit + break) must not clip: a limiter at the end of the effects bus.
func _protect_bus() -> void:
	var bus := AudioServer.get_bus_index(_bus)
	for i in AudioServer.get_bus_effect_count(bus):
		if AudioServer.get_bus_effect(bus, i) is AudioEffectHardLimiter:
			return
	var limiter := AudioEffectHardLimiter.new()
	limiter.ceiling_db = -1.0
	AudioServer.add_bus_effect(bus, limiter)


# ======================================================================================================== one-shots
## Plays a sound. `pos`: Vector3 = at that world position, anything else (null) = not positional.
func play(sound: StringName, pos: Variant = null, volume_db: float = 0.0, pitch: float = 1.0) -> void:
	sound = ALIAS.get(sound, sound)
	if sound == &"footstep" and _wind_age < 0.25:
		# plain "footstep": pick the walk / run / sprint takes from the speed last reported through set_wind()
		if _wind_target < 2.8 and _streams.has(&"footstep_walk"):
			sound = &"footstep_walk"
		elif _wind_target > 7.0 and _streams.has(&"footstep_sprint"):
			sound = &"footstep_sprint"
			pitch *= 1.03
	if pos is Vector3 and foley != null and (PlayerFoley.ON_FEET.has(sound) or PlayerFoley.ON_HANDS.has(sound)):
		var ground := foley.surface(sound, pos)
		if ground != &"concrete":
			var own := StringName("%s_%s" % [sound, ground])
			if _streams.has(own):
				if MIX.has(sound) and not MIX.has(own):
					volume_db += float(MIX[sound])
				sound = own
			elif PlayerFoley.ON_FEET.has(sound):
				play(StringName("footstep_%s" % ground), pos, float(MIX.get(sound, 0.0)) - 3.0, pitch)
	var takes: Array = _streams.get(sound, [])
	if takes.is_empty() or String(sound).ends_with("_loop"):      # loops only through loop_start()
		return
	var now := Time.get_ticks_msec()
	var is_effort := String(sound).begins_with("effort_")
	if is_effort:
		if now - _last_effort_ms < int(EFFORT_COOLDOWN * 1000.0):
			return
		var chance: Array = EFFORT_CHANCE.get(_base_name(sound), [1.0, 1.0])
		if randf() > lerpf(chance[0], chance[1], _exertion):
			return
		_last_effort_ms = now
	if now - int(_last_play_ms.get(sound, -1000)) < 25:
		return
	_last_play_ms[sound] = now
	if on_play.is_valid():
		on_play.call(sound)
	var stream := _pick(sound, takes)
	var vol := volume_db + float(MIX.get(_base_name(sound), 0.0))
	var p := pitch
	if not SPEAKER.has(sound):
		vol += randf_range(-volume_variation_db, volume_variation_db)
		p = clampf(p * randf_range(1.0 - pitch_variation, 1.0 + pitch_variation) * _time_pitch(), 0.05, 4.0)
	if is_effort:
		_play_voice(stream, vol, p)
	elif pos is Vector3:
		var player := _pool_3d[_next_3d]
		for i in POOL_3D:                            # prefer an idle player, otherwise steal the oldest
			var candidate := _pool_3d[(_next_3d + i) % POOL_3D]
			if not candidate.playing:
				player = candidate
				break
		_next_3d = (_pool_3d.find(player) + 1) % POOL_3D
		player.stream = stream
		player.position = pos
		player.volume_db = vol
		player.pitch_scale = p
		player.play()
	else:
		var player2 := _pool_2d[_next_2d]
		for i in POOL_2D:
			var candidate2 := _pool_2d[(_next_2d + i) % POOL_2D]
			if not candidate2.playing:
				player2 = candidate2
				break
		_next_2d = (_pool_2d.find(player2) + 1) % POOL_2D
		player2.stream = stream
		player2.volume_db = vol
		player2.pitch_scale = p
		player2.play()
	if auto_efforts and AUTO_EFFORT.has(sound):
		play(AUTO_EFFORT[sound])


## Footstep matched to the horizontal speed in m/s: soft heel-toe steps when walking, heel + scuff when running,
## hard forefoot strikes when sprinting; louder and slightly higher with speed.
func footstep(pos: Variant, speed_mps: float, volume_db: float = 0.0) -> void:
	if foley != null and foley.on_wall():
		play(&"wall_step", pos, volume_db - 3.0)
		return
	var sound := &"footstep"
	if speed_mps < 2.8:
		sound = &"footstep_walk"
	elif speed_mps > 7.0:
		sound = &"footstep_sprint"
	var t := clampf(speed_mps / 9.0, 0.0, 1.2)
	play(sound, pos, volume_db + lerpf(-9.0, 1.0, t), lerpf(0.95, 1.06, t))


func has_sound(sound: StringName) -> bool:
	return _streams.has(sound)


func get_sound_names() -> Array:
	var names: Array = []
	for key: StringName in _streams:
		names.append(String(key))
	names.sort()
	return names


# ============================================================================================================ loops
## Starts a loop that belongs to `owner_key` (any value, usually `self`). One loop per key; starting again replaces it.
func loop_start(sound: StringName, owner_key: Variant, pos: Variant = null, volume_db: float = 0.0, pitch: float = 1.0) -> void:
	var takes: Array = _streams.get(sound, [])
	if takes.is_empty():
		return
	if foley != null and typeof(owner_key) == TYPE_STRING_NAME and owner_key == &"player_slide":
		sound = foley.slide_on(sound)                # the same slide sounds different on steel and on gravel
		takes = _streams.get(sound, takes)
	if _loops.has(owner_key):
		var existing: Node = _loops[owner_key]
		if is_instance_valid(existing) and existing.get(&"stream") == takes[0]:
			loop_set(owner_key, volume_db, pitch, pos)
			return
		loop_stop(owner_key)
	var player: Node
	if pos is Vector3:
		var p3 := AudioStreamPlayer3D.new()
		p3.bus = _bus
		p3.unit_size = 9.0
		p3.max_distance = 70.0
		p3.attenuation_filter_cutoff_hz = 20500.0
		p3.panning_strength = 0.7
		p3.tree_exiting.connect(p3.stop)
		add_child(p3)
		p3.position = pos
		player = p3
	else:
		player = _make_2d()
	player.set_meta(&"base_db", float(MIX.get(_base_name(sound), 0.0)))
	player.set(&"stream", takes[0])
	player.set(&"volume_db", volume_db + float(player.get_meta(&"base_db")))
	player.set(&"pitch_scale", clampf(pitch * _time_pitch(), 0.05, 4.0))
	player.call(&"play", randf() * (takes[0] as AudioStream).get_length())
	_loops[owner_key] = player


## Changes level / pitch (and position for positional loops) of a running loop, e.g. the slide scrape following the speed.
func loop_set(owner_key: Variant, volume_db: float = 0.0, pitch: float = 1.0, pos: Variant = null) -> void:
	var player: Node = _loops.get(owner_key)
	if player == null or not is_instance_valid(player):
		return
	player.set(&"volume_db", volume_db + float(player.get_meta(&"base_db", 0.0)))
	player.set(&"pitch_scale", clampf(pitch * _time_pitch(), 0.05, 4.0))
	if pos is Vector3 and player is AudioStreamPlayer3D:
		(player as AudioStreamPlayer3D).position = pos


## Stops the loop of `owner_key` with a short fade (no click). Unknown keys are ignored.
func loop_stop(owner_key: Variant, fade_time: float = 0.09) -> void:
	var player: Node = _loops.get(owner_key)
	_loops.erase(owner_key)
	if player == null or not is_instance_valid(player):
		return
	_fading.append([player, fade_time, maxf(fade_time, 0.001), float(player.get(&"volume_db"))])


func loop_is_playing(owner_key: Variant) -> bool:
	var player: Node = _loops.get(owner_key)
	return player != null and is_instance_valid(player) and bool(player.get(&"playing"))


# ================================================================================================= continuous layers
## Air rush + cloth flutter. `speed_mps` is the speed of the player through the air (use the full velocity length so
## falls are loud); `spin_speed` (rad/s, optional) adds cloth flutter during flips and twists. Call every frame; the
## layers fade out by themselves when the calls stop.
func set_wind(speed_mps: float, spin_speed: float = 0.0) -> void:
	_wind_target = maxf(speed_mps, 0.0) if is_finite(speed_mps) else 0.0
	_spin_target = absf(spin_speed) if is_finite(spin_speed) else 0.0
	_wind_age = 0.0


## Breathing. 0 = calm (inaudible), 1 = out of breath (fast, loud). Call every frame with the current exertion.
func set_exertion(x: float) -> void:
	_exertion_target = clampf(x, 0.0, 1.0) if is_finite(x) else 0.0
	_exertion_age = 0.0


func get_debug_state() -> Dictionary:
	return {
		"wind_level": _wind_level, "wind_db": _wind_player.volume_db if _wind_player.playing else -80.0,
		"cloth_level": _cloth_level, "exertion": _exertion, "breath_rate": _breath_rate,
		"loops": _loops.size(), "sounds": _streams.size(),
	}


func _process(delta: float) -> void:
	var dt := minf(delta, 0.1)
	var paused := get_tree().paused
	_wind_age += dt
	_exertion_age += dt
	_update_wind(dt, paused)
	_update_breath(dt, paused)
	# loop fade-outs
	var i := _fading.size() - 1
	while i >= 0:
		var f: Array = _fading[i]
		var player: Node = f[0]
		f[1] = float(f[1]) - dt
		if not is_instance_valid(player):
			_fading.remove_at(i)
		elif float(f[1]) <= 0.0:
			player.call(&"stop")
			player.queue_free()
			_fading.remove_at(i)
		else:
			player.set(&"volume_db", lerpf(-60.0, float(f[3]), float(f[1]) / float(f[2])))
		i -= 1
	# loops whose owner was freed without calling loop_stop
	_cleanup_timer -= dt
	if _cleanup_timer <= 0.0:
		_cleanup_timer = 0.5
		for key: Variant in _loops.keys():
			if typeof(key) == TYPE_OBJECT and not is_instance_valid(key):
				loop_stop(key)


func _update_wind(dt: float, paused: bool) -> void:
	var speed := 0.0 if (_wind_age > 0.35 or paused) else _wind_target
	var spin := 0.0 if (_wind_age > 0.35 or paused) else _spin_target
	var t := clampf((speed - wind_min_speed) / maxf(wind_full_speed - wind_min_speed, 0.1), 0.0, 1.0)
	var wind_goal := t * t * (3.0 - 2.0 * t)
	var cloth_goal := clampf(clampf((speed - 3.0) / 14.0, 0.0, 1.0) * 0.75 + clampf(spin / 12.0, 0.0, 1.0) * 0.85, 0.0, 1.0)
	_wind_level = _approach(_wind_level, wind_goal, dt, 0.22, 0.4)
	_cloth_level = _approach(_cloth_level, cloth_goal, dt, 0.1, 0.3)
	_drive_layer(_wind_player, &"wind_loop", _wind_level, wind_max_db, lerpf(0.72, 1.45, _wind_level))
	_drive_layer(_cloth_player, &"cloth_loop", _cloth_level, cloth_max_db, lerpf(0.8, 1.3, _cloth_level))


func _drive_layer(player: AudioStreamPlayer, sound: StringName, level: float, max_db: float, pitch: float) -> void:
	if level < 0.004:
		if player.playing:
			player.stop()
		return
	if not player.playing:
		var takes: Array = _streams.get(sound, [])
		if takes.is_empty():
			return
		player.stream = takes[0]
		player.volume_db = -60.0
		player.play(randf() * (takes[0] as AudioStream).get_length())
	player.volume_db = max_db + float(MIX.get(sound, 0.0)) + linear_to_db(level)
	player.pitch_scale = clampf(pitch * _time_pitch(), 0.05, 4.0)


func _update_breath(dt: float, paused: bool) -> void:
	var goal := 0.0 if (_exertion_age > 0.5 or paused) else _exertion_target
	_exertion = _approach(_exertion, goal, dt, 0.5, 0.9)
	if _exertion < 0.12:
		_breath_rate = 0.0
		_breath_timer = minf(_breath_timer, 0.3)
		return
	var x := clampf((_exertion - 0.12) / 0.88, 0.0, 1.0)
	var cycle := lerpf(3.0, 0.85, sqrt(x))               # seconds per full breath: calm 3 s -> panting 0.85 s
	_breath_rate = 1.0 / cycle
	_breath_timer -= dt * lerpf(1.0, Engine.time_scale, slowmo_pitch)
	if _breath_timer > 0.0:
		return
	var sound := &"breath_in" if _breath_in_next else &"breath_out"
	_breath_timer = cycle * (0.44 if _breath_in_next else 0.56) * randf_range(0.93, 1.07)
	_breath_in_next = not _breath_in_next
	var takes: Array = _streams.get(sound, [])
	if takes.is_empty() or _voice_player.playing:
		return
	_breath_player.stream = _pick(sound, takes)
	_breath_player.volume_db = breath_max_db + float(MIX.get(sound, 0.0)) + lerpf(-22.0, 0.0, x) + randf_range(-1.0, 1.0)
	_breath_player.pitch_scale = clampf(lerpf(0.92, 1.12, x) * randf_range(0.97, 1.03) * _time_pitch(), 0.05, 4.0)
	_breath_player.play()


func _play_voice(stream: AudioStream, vol: float, pitch: float) -> void:
	# an effort is an exhale: it interrupts the breathing, and the next breath is an inhale
	_breath_player.stop()
	_voice_player.stream = stream
	_voice_player.volume_db = vol + lerpf(0.0, 4.0, _exertion)
	_voice_player.pitch_scale = pitch
	_voice_player.play()
	_breath_in_next = true
	_breath_timer = stream.get_length() / maxf(pitch, 0.05) + 0.12


# ========================================================================================================== internals
func _make_2d() -> AudioStreamPlayer:
	var p := AudioStreamPlayer.new()
	p.bus = _bus
	# stop before leaving the tree: a player that is still playing when the game quits makes Godot report
	# leaked AudioStreamPlayback objects at exit
	p.tree_exiting.connect(p.stop)
	add_child(p)
	return p


func _approach(value: float, goal: float, dt: float, rise_time: float, fall_time: float) -> float:
	var tc := rise_time if goal > value else fall_time
	return lerpf(value, goal, 1.0 - exp(-dt / maxf(tc, 0.001)))


func _time_pitch() -> float:
	return lerpf(1.0, clampf(Engine.time_scale, 0.1, 2.0), slowmo_pitch)


func _pick(sound: StringName, takes: Array) -> AudioStream:
	if takes.size() == 1:
		return takes[0]
	var idx := randi() % takes.size()
	if idx == int(_last_take.get(sound, -1)):
		idx = (idx + 1 + randi() % (takes.size() - 1)) % takes.size()
	_last_take[sound] = idx
	return takes[idx]


func _base_name(sound: StringName) -> StringName:
	if MIX.has(sound):
		return sound
	var s := String(sound)
	var cut := s.rfind("_")
	if cut > 0 and s.substr(cut + 1).is_valid_int():
		return StringName(s.substr(0, cut))
	return sound


func _load_all() -> void:
	var dir := DirAccess.open(AUDIO_DIR)
	if dir == null:
		return
	var files := {}
	for f in dir.get_files():
		# exported games only list "x.wav.import"
		var file := f.trim_suffix(".import")
		if file.get_extension().to_lower() in ["wav", "ogg"]:
			files[file] = true
	var names := files.keys()
	names.sort()
	for file: String in names:
		if not ResourceLoader.exists(AUDIO_DIR + file):        # new file, not imported yet
			continue
		var stream := load(AUDIO_DIR + file) as AudioStream
		if stream == null:
			continue
		var key := file.get_basename()
		if key.ends_with("_loop") and stream is AudioStreamWAV:
			var wav := stream as AudioStreamWAV
			wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
			wav.loop_begin = 0
			wav.loop_end = int(round(wav.get_length() * wav.mix_rate))
		elif stream is AudioStreamOggVorbis:
			(stream as AudioStreamOggVorbis).loop = key.ends_with("_loop")
		_streams[StringName(key)] = [stream]
		var cut := key.rfind("_")
		if cut > 0 and key.substr(cut + 1).is_valid_int():
			var base := StringName(key.substr(0, cut))
			if not _streams.has(base):
				_streams[base] = []
			(_streams[base] as Array).append(stream)
