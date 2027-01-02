extends SceneTree
# Every action must make its sound: checks the files, every name used in the code, and plays through the real moves.
#   godot --headless --fixed-fps 60 --path . -s res://tests/sfx_test.gd
var p: Player
var sfx: Node
var heard: Array[StringName] = []
var bad := 0
const ACTIONS := ["move_forward", "move_back", "sprint", "hands", "jump", "slide", "flip", "blade", "kick", "twist_left", "twist_right"]


func _initialize() -> void:
	_run.call_deferred()


func check(ok: bool, text: String) -> void:
	if not ok:
		bad += 1
	print("ok   " if ok else "FAIL ", text)


func frames(n: int) -> void:
	for i in n:
		await physics_frame


func begin(pos: Vector3, dir: Vector3) -> void:
	for a: String in ACTIONS:
		if InputMap.has_action(a):
			Input.action_release(a)
	p._teleport(pos, dir)
	p.velocity = Vector3.ZERO
	p._sheath_timer = 0.0
	await frames(25)
	heard.clear()


func want(action: String, names: Array) -> void:
	var got := {}
	for h in heard:
		got[String(h)] = int(got.get(String(h), 0)) + 1
	var missing := []
	for n: String in names:
		if not got.keys().any(func(k: String) -> bool: return k.begins_with(n)):
			missing.append(n)
	check(missing.is_empty(), "%-22s %s%s" % [action, got, "" if missing.is_empty() else "   MISSING %s" % [missing]])


func hold(list: Array) -> void:
	for a: String in list:
		Input.action_press(a)


func tap(a: String) -> void:
	Input.action_press(a)
	await frames(3)
	Input.action_release(a)


func _run() -> void:
	sfx = root.get_node("Sfx")
	# --- files
	var names: Array = sfx.get_sound_names()
	check(names.size() > 200, "%d streams loaded" % names.size())
	var groups := {}
	for n: String in names:
		var takes: Array = sfx._streams[StringName(n)]
		if takes.size() > 1:
			groups[n] = takes.size()
			check(takes.size() >= 3, "%s: %d takes" % [n, takes.size()])
			var last: AudioStream = null
			for i in 60:
				var s: AudioStream = sfx._pick(StringName(n), takes)
				if s == last:
					check(false, n + " repeats a take")
				last = s
	for n: StringName in [&"slide_loop", &"slide_box_loop", &"slide_metal_loop", &"slide_gravel_loop", &"wind_loop", &"cloth_loop", &"ambience_loop", &"city_loop", &"roof_wind_loop"]:
		var s: AudioStream = sfx._streams.get(n, [null])[0]
		check(s is AudioStreamOggVorbis and (s as AudioStreamOggVorbis).loop, "%s loops" % n)
	# --- every name in the code has a file
	var re := RegEx.create_from_string("(?:_sfx|_play|_later|_sfx_loop)\\((?!sound)[^\\n]*|call\\(&\"play\", &[^\\n]*")
	var nm := RegEx.create_from_string("&\"([a-z_0-9]+)\"")
	var not_sounds := ["play", "stab", "blade", "knife", "concrete", "wood", "metal"]
	var used := {}
	for f: String in ["player/player.gd", "player/player_visual.gd", "core/player_foley.gd", "world/dummy.gd", "ui/trick_book.gd"]:
		for m in re.search_all(FileAccess.get_file_as_string("res://scripts/" + f)):
			for q in nm.search_all(m.get_string()):
				var n := StringName(q.get_string(1))
				if String(n) in not_sounds:
					continue
				n = sfx.ALIAS.get(n, n)
				used[n] = true
				if not sfx.has_sound(n):
					check(false, "%s uses unknown sound %s" % [f.get_file(), n])
	check(used.size() > 40, "%d different sounds are called by name" % used.size())
	# --- real moves
	var map: Node = (load("res://scenes/test_map.tscn") as PackedScene).instantiate()
	for n: Node in map.find_children("*", "", true, false):
		if n.has_method("_push_nav"):       # without the start menu, which holds the player
			n.free()
			break
	root.add_child(map)
	await frames(10)
	p = get_first_node_in_group(&"player")
	p.phone_state = Player.Ph.AWAY
	sfx.on_play = func(s: StringName) -> void: heard.append(s)
	var flat := Vector3(0, 0, 20)
	var fwd := Vector3(0, 0, -1)
	get_first_node_in_group(&"camera_rig").call("snap_behind_player")

	await begin(flat, fwd)
	check(sfx.loop_is_playing(&"ambience"), "ambience is running")
	p.speed = 2.0
	for i in 60:
		p.speed = 2.0
		await physics_frame
	want("walk", ["footstep_walk"])
	await begin(flat, fwd)
	for i in 60:
		p.speed = 5.0
		await physics_frame
	want("run", ["footstep"])
	await begin(flat, fwd)
	for i in 50:
		p.speed = 9.0
		await physics_frame
	want("sprint", ["footstep_sprint"])
	heard.clear()
	p.skidding = true
	hold(["move_back"])
	get_first_node_in_group(&"camera_rig").call("snap_behind_player")
	for i in 12:
		await process_frame
		p.skidding = true
		sfx.foley._ground(0.016)
	want("skid", ["skid"])
	await begin(flat, fwd)
	p.speed = 7.0
	for i in 12:
		p.speed = 7.0
		p.heading = p.heading.rotated(Vector3.UP, 0.12)
		await physics_frame
	want("hard turn", ["scuff"])
	await begin(flat, fwd)
	p._do_jump()
	await frames(70)
	want("jump, land", ["jump", "land_soft"])
	await begin(flat + Vector3(0, 3.0, 0), fwd)
	sfx._last_effort_ms = -100000      # the pause between two voices is real time, this test runs faster than that
	await frames(40)
	want("hard landing", ["land_hard", "effort_land"])
	await begin(flat, fwd)
	p.speed = 5.0
	p._do_jump()
	hold(["hands"])
	await frames(70)
	want("precision", ["land_"])
	await begin(flat, fwd)
	p._enter_roll(false)
	await frames(50)
	want("roll", ["roll"])
	await begin(flat, fwd)
	p.speed = 8.0
	hold(["slide"])
	p._enter_slide()
	await frames(20)
	check(sfx.loop_is_playing(&"player_slide"), "slide loop is running")
	Input.action_release("slide")
	await frames(100)
	check(not sfx.loop_is_playing(&"player_slide"), "slide loop has stopped")
	want("slide", ["slide_start"])
	await begin(flat, fwd)
	p._enter_boxslide()
	var on_box: Node = sfx._loops.get(&"player_slide")
	check(on_box != null and on_box.stream == sfx._streams[&"slide_box_loop"][0], "box slide loop")
	p._leave_boxslide()
	await begin(flat, fwd)
	p.velocity.y = 7.0
	p._enter_air(true)
	p.velocity.y = 7.0
	p._start_flip(1.0, &"front")
	hold(["flip"])
	await frames(60)
	want("flip", ["whoosh_flip"])
	await begin(flat, fwd)
	p._enter_air(true)
	p.velocity.y = 6.0
	hold(["twist_left"])
	await frames(50)
	want("twist slash", ["swing_spin", "whoosh_twist"])
	await begin(flat, fwd)
	await tap("twist_left")
	await frames(30)
	want("ground spin", ["swing_spin"])
	await begin(flat, fwd)
	p.weapon_drawn = false
	for i in 8:
		p._start_blade()
		await frames(34)
	want("draw + 6 strikes", ["sword_draw", "swing_light", "swing_heavy"])
	heard.clear()
	await frames(260)
	want("sword goes back", ["sword_return"])
	await begin(flat, fwd)
	for i in 3:
		p._start_kick()
		await frames(36)
	want("kicks", ["kick_whoosh"])
	await begin(flat, fwd)
	p._enter_bail(0.0)
	await frames(200)
	want("fall, get up", ["bail", "body_thud", "get_up"])
	await begin(flat + Vector3(0, 2.0, 0), fwd)
	p._enter_bail(0.0)
	await frames(20)
	var physical: bool = p.visual.ragdoll.mode == Ragdoll.Mode.SIM
	await frames(140)
	want("ragdoll falls 2 m", ["bail", "body_thud", "get_up"])
	check(physical and not sfx.foley._own_thuds, "its thuds come from the contacts of the limbs")
	await begin(flat, fwd)
	sfx.foley.limb_hit(p.global_position, 5.0)
	want("ragdoll limb", ["body_thud"])
	# dummy
	var dummy := get_first_node_in_group(&"enemy") as Node3D
	var front := dummy.global_position + Vector3(0, 0, 1.0)
	await begin(front, fwd)
	p._start_blade()
	await frames(40)
	p._start_blade()
	await frames(40)
	want("blade on dummy", ["blade_hit"])
	await begin(front, fwd)
	p._start_kick()
	await frames(40)
	want("kick on dummy", ["kick_hit"])
	heard.clear()
	p.drop_move = &"stab"
	p.drop_done = true
	p._deal_hit(dummy, 30.0, fwd, &"blade", dummy.global_position + Vector3.UP)
	p.drop_move = &"stomp"
	p._deal_hit(dummy, 500.0, fwd, &"kick", dummy.global_position + Vector3.UP)
	p.drop_move = &""
	p.drop_done = false
	want("plunge, stomp, break", ["plunge_hit", "stomp_hit", "dummy_break"])
	# hands and walls
	await begin(flat, fwd)
	p.velocity = Vector3(0, 0, -4)
	p._wall_kick(Vector3(0, 0, 1))
	p.velocity = Vector3(5, 0, -1)
	p._wall_kick(Vector3(0, 0, 1))
	want("wall step, tic-tac", ["wall_step", "wall_kick"])
	await begin(flat, fwd)
	p.wall_normal = Vector3(1, 0, 0)
	p._enter_wallrun(Vector3(1, 0, 0), Vector3(0, 0, -6))
	for i in 8:
		await process_frame
		p.state = Player.St.WALLRUN
		p.state_name = &"wallrun"
		sfx.foley._state = &"wallrun"
	heard.clear()
	await create_timer(0.03).timeout
	sfx.foley._state = &"wallrun"
	sfx._last_play_ms.clear()
	sfx.footstep(p.global_position, 6.0)
	p._wall_jump_off(false)
	want("wall run, kick off", ["wall_step", "wall_kick"])
	await begin(flat, fwd)
	p._enter_hang({"top": p.global_position + Vector3(0, 2.2, -0.4), "normal": Vector3(0, 0, 1), "height": 2.2})
	p._start_climb(p._ledge, false)
	want("hang, climb", ["grab", "climb"])
	p._set_state(Player.St.HANG)
	await process_frame
	heard.clear()
	for i in 60:
		p.shimmy = 1.2
		sfx.foley._state = &"hang"
		sfx.foley._air(1.0 / 60.0)
	want("shimmy", ["shimmy"])
	check(not sfx.has_sound(&"trick_clean") and not sfx.has_sound(&"trick_sketchy"), "no sound for good or bad tricks")
	for clip: StringName in Player.STRIKES:
		heard.clear()
		sfx._last_play_ms.clear()       # this loop takes no time
		p.strike = Player.STRIKES[clip]
		p.blade_dur = p.strike.dur
		for k in 24:
			p.blade_time = k / 23.0 * p.blade_dur
			sfx.foley._blade()
		p.blade_time = -1.0
		sfx.foley._blade()
		if not heard.any(func(s: StringName) -> bool: return String(s).begins_with("swing_")):
			check(false, "strike %s is silent" % clip)
	check(true, "%d strikes swing" % Player.STRIKES.size())
	# house and crate: wooden ground
	for n: Node in map.find_children("*rate*", "Node3D", true, false):
		if n.scene_file_path.contains("crate"):
			var c := n as Node3D
			await begin(c.global_position + Vector3(0, 1.3, 0), fwd)
			heard.clear()
			sfx.footstep(p.global_position, 5.0)
			want("step on a crate", ["footstep_"])
			check(heard.any(func(s: StringName) -> bool: return String(s).ends_with("_wood")), "crate sounds like wood")
			break
	var vault: Node3D = map.find_child("VaultWall", true, false)
	await begin(vault.global_position + Vector3(0, 0, 5.0), fwd)
	get_first_node_in_group(&"camera_rig").call("snap_behind_player")
	p.speed = 6.5
	hold(["move_forward", "sprint", "hands"])
	await frames(90)
	want("run + vault", ["vault_slap"])
	var bar := get_first_node_in_group(&"swing_bar") as Node3D
	await begin(bar.global_position + Vector3(0, 1.0, 0.6), -bar.global_basis.z)
	p._enter_air(true)
	p.velocity = -bar.global_basis.z * 1.5
	hold(["hands"])
	for i in 30:
		if p._try_bar():
			break
		await physics_frame
	p.swing_vel = 5.0
	await frames(150)
	p._bar_release(false)
	want("bar", ["bar_catch", "bar_swing", "whoosh_flip"])
	# phone and menu
	await begin(flat, fwd)
	p.set_phone(true)
	await frames(90)
	p.set_phone(false)
	await frames(90)
	want("phone", ["phone_pocket", "phone_hinge"])
	check(heard.count(&"phone_hinge") == 2, "the catch of the lid clicks once when opening, once when closing")
	var menu: Dictionary = (load("res://scripts/ui/phone_menu.gd") as GDScript).get_script_constant_map()["SOUNDS"]
	for action: StringName in menu:
		heard.clear()
		sfx.play(menu[action][1], null, menu[action][0])
		want("menu: " + action, [String(menu[action][1])])
	var tone: AudioStreamPlayer = null
	sfx.play(&"phone_boot", null, -12.0)
	for a: AudioStreamPlayer in sfx._pool_2d:
		if a.stream == sfx._streams[&"phone_boot"][0]:
			tone = a
	check(tone != null and tone.bus == &"SFX" and tone.pitch_scale == 1.0, "phone tones: effects slider, steady pitch")
	# quality of the mix
	check(AudioServer.get_bus_index(&"SFX") >= 0, "effects bus exists, limiter: %d" % AudioServer.get_bus_effect_count(AudioServer.get_bus_index(&"SFX")))
	root.get_node("Settings").set("sfx_volume", 0.5)
	check(absf(AudioServer.get_bus_volume_db(AudioServer.get_bus_index(&"SFX")) + 6.0) < 0.1, "effects volume reaches the bus")
	root.get_node("Settings").set("sfx_volume", 1.0)
	sfx.on_play = Callable()
	map.queue_free()
	await frames(5)
	await rooftops()
	quit(1 if bad > 0 else 0)


## Skyscraper level: its own air, and the right ground under the feet.
func rooftops() -> void:
	var map: Node = (load("res://scenes/rooftops.tscn") as PackedScene).instantiate()
	for n: Node in map.find_children("*", "", true, false):
		if n.has_method("_push_nav"):
			n.free()
			break
	root.add_child(map)
	sfx.foley.p = null
	await frames(15)
	p = get_first_node_in_group(&"player")
	check(sfx.foley._roof and sfx.foley.p == p, "foley knows the skyscraper level")
	var city: Node = sfx._loops.get(&"ambience")
	check(city != null and city.stream == sfx._streams[&"city_loop"][0], "distant city is running")
	check(sfx.loop_is_playing(&"ambience_wind"), "wind above the roofs is running")
	var spots := {
		"bitumen roof": [Vector3(-13.0, 0.0, 0.0), &"concrete"], "gravel roof": [Vector3(-9.0, -1.0, -28.0), &"gravel"],
		"paved path on gravel": [Vector3(0.0, -1.0, -18.0), &"concrete"], "wooden deck": [Vector3(10.0, 0.8, 37.5), &"wood"],
		"steel grating": [Vector3(31.8, 1.65, -15.0), &"metal"],
	}
	for what: String in spots:
		sfx.foley._surface_ms = -1000
		var got: StringName = sfx.foley.surface(&"footstep", spots[what][0])
		check(got == spots[what][1], "%s: %s" % [what, got])
	sfx.on_play = func(s: StringName) -> void: heard.append(s)
	heard.clear()
	sfx.foley._surface_ms = -1000
	sfx.set_wind(5.0)            # the player tells its speed every tick, here it stands
	sfx.footstep(Vector3(-9.0, -1.0, -28.0), 5.0)
	want("run on gravel", ["footstep_gravel"])
	sfx.on_play = Callable()
	map.queue_free()
	await frames(5)
	print("END ", "all good" if bad == 0 else "%d problems" % bad)
