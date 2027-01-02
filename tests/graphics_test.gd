extends SceneTree
# Graphics levels, render scale, FPS display, settings file and menu rows. Exit code 1 on failure.
# Saves only to its own file. With a renderer and "-- outdir" it writes a picture of every
# level, the settings page and the FPS display and prints the frame time of each level, instead of
# the checks (about 8 minutes on the software renderer).
const CFG := "user://graphics_test.cfg"
const NAMES := ["low", "medium", "high", "ultra"]
var fails := 0
var out := ""
var map: Node
var s: Node
var g: Node


func _initialize() -> void:
	if OS.get_cmdline_user_args().size() > 0:
		out = OS.get_cmdline_user_args()[0]
	map = (load("res://scenes/test_map.tscn") as PackedScene).instantiate()
	root.add_child.call_deferred(map)
	_run.call_deferred()


func check(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	print("%s  %s" % ["ok  " if ok else "FAIL", what])


func put(key: StringName, v: Variant) -> void:
	s.set_value(key, v)
	s._dirty = false  # never write the player's own settings file


func _run() -> void:
	for i in 5:
		await process_frame
	s = root.get_node("Settings")
	g = root.get_node("Graphics")
	var before := {}
	for k: StringName in s.keys():
		before[k] = s.get_value(k)
	s.graphics_quality = 2; s.render_scale = 1.0; s.show_fps = false; s._dirty = false
	if out == "":
		_test_file()
		_test_levels()
		_test_frame_rate()
		_test_surfaces()
		_test_models()
		await _test_reflections()
		await _test_menu()
		await _test_fps()
	else:
		await _pictures()
	for k: StringName in before:
		put(k, before[k])
	DirAccess.remove_absolute(CFG)
	print("graphics test: %d failures" % fails)
	quit(1 if fails > 0 else 0)


func _test_file() -> void:
	s.graphics_quality = 1; s.render_scale = 0.7; s.show_fps = true
	s.save_now(CFG)
	s.graphics_quality = 3; s.render_scale = 1.0; s.show_fps = false
	s.load_settings(CFG)
	check(s.graphics_quality == 1 and is_equal_approx(s.render_scale, 0.7) and s.show_fps, "save and load")
	for c: Array in [[99, 9.0, 3, 1.0], [-5, -1.0, 0, 0.5], [1e300, 1e300, 3, 1.0], ["Ultra", "big", 2, 1.0], [NAN, INF, 2, 1.0], [[], {}, 2, 1.0], [1.0, 1, 1, 1.0]]:
		put(&"graphics_quality", 2); put(&"render_scale", 1.0)
		var f := ConfigFile.new()
		f.set_value("settings", "graphics_quality", c[0]); f.set_value("settings", "render_scale", c[1])
		f.save(CFG)
		s.load_settings(CFG)
		check(s.graphics_quality == c[2] and is_equal_approx(s.render_scale, c[3]), "config %s / %s -> %d / %.2f" % [c[0], c[1], s.graphics_quality, s.render_scale])
	put(&"graphics_quality", 2); put(&"render_scale", 1.0); put(&"show_fps", false)


func _state() -> Dictionary:
	var env: Environment = (map.get_node("WorldEnvironment") as WorldEnvironment).environment
	var sun: DirectionalLight3D = map.get_node("Sun")
	var depth := root.get_node("SurfaceDepth")
	var m: ShaderMaterial = depth._shared["proto_floor"]
	return {"msaa": root.msaa_3d, "ss_aa": root.screen_space_aa, "lod": root.mesh_lod_threshold, "aniso": root.anisotropic_filtering_level,
		"ssao": env.ssao_enabled, "glow": env.glow_enabled, "fog": env.fog_enabled,
		"splits": sun.directional_shadow_mode, "blend": sun.directional_shadow_blend_splits, "dist": sun.directional_shadow_max_distance,
		"ssr": env.ssr_enabled,
		"parallax": m.shader.resource_path.get_file() != "surface_low.gdshader", "shader": m.shader.resource_path.get_file(),
		"layers": [int(m.get_shader_parameter(&"min_steps")), int(m.get_shader_parameter(&"max_steps"))]}


func _test_levels() -> void:
	var high := _state()
	# the scene file is the reference for High
	var ref := (load("res://scenes/test_map.tscn") as PackedScene).instantiate()
	var sun: DirectionalLight3D = ref.get_node("Sun")
	check(high["splits"] == sun.directional_shadow_mode and high["blend"] == sun.directional_shadow_blend_splits and high["dist"] == sun.directional_shadow_max_distance, "High keeps the sun of the scene file")
	ref.free()
	check(high["ssao"] and high["glow"] and high["fog"] and high["parallax"] and high["layers"] == [8, 28] and high["msaa"] == ProjectSettings.get_setting("rendering/anti_aliasing/quality/msaa_3d"), "High keeps environment, MSAA and depth maps")
	var seen := {}
	for l: int in [0, 1, 3, 0, 3, 1, 2]:
		put(&"graphics_quality", l)
		var now := _state()
		if not seen.has(l):
			print("      %s %s" % [NAMES[l], now])
		check(not seen.has(l) or seen[l] == now, "%s is the same every time" % NAMES[l])
		seen[l] = now
	check(seen[2] == high, "back on High nothing is left over")
	check(seen.values().map(func(x: Dictionary) -> bool: return x["ssr"]) == [false, false, false, true] or (seen[3]["ssr"] and not seen[2]["ssr"] and not seen[0]["ssr"]), "screen space reflections on Ultra only")
	check(seen[2]["shader"] == "surface_high.gdshader" and seen[1]["shader"] == "surface_medium.gdshader", "relief with its own shadows from High on")
	check(not seen[0]["ssao"] and not seen[0]["glow"] and not seen[0]["parallax"] and seen[0]["msaa"] == 0, "Low switches the expensive parts off")
	# a scene that is loaded while Low is active
	put(&"graphics_quality", 0)
	var extra := DirectionalLight3D.new(); extra.directional_shadow_max_distance = 200.0
	root.add_child(extra)
	check(extra.directional_shadow_max_distance == 60.0, "level reaches newly loaded nodes")
	put(&"graphics_quality", 2)
	check(extra.directional_shadow_max_distance == 200.0, "and gives their own values back")
	extra.free()
	root.get_node("Graphics").sharp = false  # the phone menu is open here and wants full resolution (menu_test checks that)
	put(&"render_scale", 0.6)
	check(is_equal_approx(root.scaling_3d_scale, 0.6), "render scale reaches the viewport (mode %d)" % root.scaling_3d_mode)
	put(&"render_scale", 1.0)
	check(root.scaling_3d_scale == 1.0 and root.scaling_3d_mode == Viewport.SCALING_3D_MODE_BILINEAR, "100 % is plain rendering")


func _test_frame_rate() -> void:
	check(s.get_default(&"max_fps") == 4 and s.MAX_FPS[4] == 144 and s.get_options(&"max_fps").size() == s.MAX_FPS.size(), "Max FPS: 144 by default, one value per option")
	check(s.get_default(&"dynamic_resolution") == 1 and s.DYNAMIC_FPS[1] == 60 and s.get_options(&"dynamic_resolution").size() == s.DYNAMIC_FPS.size(), "Dynamic resolution: 60 by default")
	# a simulated graphics card: 30 % of the work does not depend on the resolution
	var d: RefCounted = g.DYNAMIC.new()
	d.target_fps = 60
	var run := func(full_ms: float, seconds: float, cap_ms: float) -> Array:
		var t := 0.0; var changes := 0; var late := 0.0
		while t < seconds:
			var gpu: float = full_ms * (0.3 + 0.7 * d.scale * d.scale)
			var frame := maxf(gpu + 0.3, cap_ms)
			if t > seconds - 1.0: late = maxf(late, frame)
			if d.step(frame, gpu): changes += 1
			t += frame / 1000.0
		return [changes, late]
	var easy: Array = run.call(5.0, 5.0, 6.9)
	check(d.scale == 1.0 and easy[0] == 0, "fast card: resolution stays at 100 %")
	var heavy: Array = run.call(22.0, 6.0, 6.9)
	check(d.scale < 1.0 and d.scale >= d.MIN_SCALE and heavy[1] <= 16.7 and heavy[0] <= 6, "22 ms of work at 60 FPS: %d %% and %.1f ms after %d steps" % [roundi(d.scale * 100), heavy[1], heavy[0]])
	var still: Array = run.call(22.0, 20.0, 6.9)
	check(still[0] <= 1, "and it stays there (%d changes in 20 s)" % still[0])
	run.call(6.0, 30.0, 6.9)
	check(d.scale == 1.0, "back to 100 % when the scene is light again")
	run.call(60.0, 8.0, 6.9)
	check(is_equal_approx(d.scale, d.MIN_SCALE), "never below %d %%" % roundi(d.MIN_SCALE * 100))
	d.reset()
	for i in 200: d.step(30.0, 6.0)
	check(d.scale == 1.0, "a slow processor does not lower the resolution")
	d.step(900.0, 800.0)
	check(d.scale == 1.0, "nor does a loading hitch")
	var b: Dictionary = g.BENCHMARK.stats(PackedFloat32Array(range(198).map(func(_i: int) -> float: return 5.0) + [20.0, 40.0]))
	check(is_equal_approx(b.minimum, 25.0) and absf(b.low - 1000.0 / 30.0) < 0.01 and absf(b.average - 1000.0 * 200 / 1050.0) < 0.01, "benchmark: average, 1 %% low and minimum %s" % b)


func _test_surfaces() -> void:
	var depth := root.get_node("SurfaceDepth")
	var missing := []
	for m: ShaderMaterial in depth._shared.values():
		for k: StringName in [&"color_map", &"normal_map", &"orm_map", &"height_map", &"macro_map"]:
			if m.get_shader_parameter(k) == null: missing.append("%s %s" % [m.resource_name, k])
	check(depth._shared.size() > 20 and missing.is_empty(), "%d shared surface materials, all textures there %s" % [depth._shared.size(), missing])
	for n: String in ["tw_gravel", "tw_bitumen", "tw_panel", "tw_paver", "tw_deck", "tw_cassette", "tw_sheet"]:
		var p := "res://assets/materials/tower/%s.tres" % n
		if ResourceLoader.exists(p):
			var m: ShaderMaterial = depth.material_for(load(p))
			check(m != null and m.get_shader_parameter(&"height_map") != null and m.get_shader_parameter(&"detail_map") != null, "%s gets relief" % n)
	for n: String in ["tw_grating", "tw_glass", "tw_chain"]:
		var p := "res://assets/materials/tower/%s.tres" % n
		if ResourceLoader.exists(p):
			check(depth.material_for(load(p)) == null, "%s stays as it is" % n)


## Both characters and all weapons carry the fine layer; only hair and the like may keep their plain material.
func _test_models() -> void:
	for path: String in PlayerVisual.MODELS + PlayerVisual.WEAPONS.values().map(func(w: Array) -> String: return w[0]):
		var m := (load(path) as PackedScene).instantiate()
		DetailMaterials.apply_to(m)
		var made := 0; var plain := []; var empty := []
		for mi: MeshInstance3D in m.find_children("*", "MeshInstance3D", true, false):
			for i in mi.mesh.get_surface_count():
				var mat := mi.get_active_material(i)
				if mat is ShaderMaterial:
					made += 1
					for k: StringName in [&"color_map", &"normal_map", &"orm_map", &"detail_map"]:
						if mat.get_shader_parameter(k) == null: empty.append("%s %s" % [mat.resource_name, k])
				elif mat == null or not ["hair", "beard", "brow", "lash", "eye", "teeth"].any(func(w: String) -> bool: return mat.resource_name.to_lower().contains(w)):
					plain.append(mat.resource_name if mat != null else "none")
		check(made > 0 and plain.is_empty() and empty.is_empty(), "%s: %d surfaces with the fine layer %s %s" % [path.get_file(), made, plain, empty])
		m.free()


func _test_reflections() -> void:
	for path: String in ["res://scenes/test_map.tscn", "res://scenes/rooftops.tscn"]:
		if not ResourceLoader.exists(path): continue
		var level: Node3D = map if path.ends_with("test_map.tscn") else (load(path) as PackedScene).instantiate()
		if level != map:
			for c in level.get_children():
				if c is CanvasLayer or c.name in [&"Player", &"CameraRig", &"Combo"]: c.free()
			level.position.x = 2000.0  # away from the other map
			root.add_child(level)
		var r: Node3D = g.REFLECTIONS.build(level)
		var t := Time.get_ticks_usec()
		for i in 5: await physics_frame
		t = Time.get_ticks_usec() - t
		var boxes := 0
		for c: ReflectionProbe in r.get_children(): boxes += int(c.box_projection)
		check(r.get_child_count() <= r.MAX_PROBES and boxes >= 3, "%s: %d reflection probes, %d with a box (%.0f ms)" % [path.get_file(), r.get_child_count(), boxes, t / 1000.0])
		for c: ReflectionProbe in r.get_children():
			check(r._free(c.global_position + c.origin_offset, 0.5) and AABB(c.global_position - c.size * 0.5, c.size).has_point(c.global_position + c.origin_offset), "   eye at %s, size %s" % [(c.global_position + c.origin_offset).snapped(Vector3.ONE * 0.1), c.size.snapped(Vector3.ONE * 0.1)])
		if level != map: level.free()
		else: r.free()


func _press(e: InputEvent) -> void:
	Input.parse_input_event(e)
	await process_frame
	await process_frame


func _test_menu() -> void:
	var menu := get_first_node_in_group(&"phone_menu")
	while menu.state != menu.State.OPEN:
		await process_frame
	menu._push_page(&"settings_video")
	for i in 4:
		await process_frame
	var r: Dictionary = menu._setting_rows[&"graphics_quality"]
	var row: Control = r["row"]
	row.grab_focus()
	for i in 3:
		await process_frame
	check(r["value"].text == "High", "row shows the level name")
	for c: Array in [[KEY_RIGHT, 3, "Ultra"], [KEY_RIGHT, 3, "Ultra"], [KEY_LEFT, 2, "High"], [KEY_ENTER, 3, "Ultra"], [KEY_ENTER, 0, "Low"]]:
		for down: bool in [true, false]:
			var k := InputEventKey.new(); k.keycode = c[0]; k.physical_keycode = c[0]; k.pressed = down
			await _press(k)
		s._dirty = false
		check(s.graphics_quality == c[1] and r["value"].text == c[2], "key %s -> %s" % [OS.get_keycode_string(c[0]), r["value"].text])
	for c: Array in [[JOY_BUTTON_DPAD_RIGHT, 1], [JOY_BUTTON_A, 2], [JOY_BUTTON_DPAD_LEFT, 1]]:
		for down: bool in [true, false]:
			var b := InputEventJoypadButton.new(); b.button_index = c[0]; b.pressed = down; b.pressure = float(down)
			await _press(b)
		s._dirty = false
		check(s.graphics_quality == c[1], "controller button %d -> %s" % [c[0], r["value"].text])
	for down: bool in [true, false]:
		var a := InputEventJoypadMotion.new(); a.axis = JOY_AXIS_LEFT_X; a.axis_value = 1.0 if down else 0.0
		Input.parse_input_event(a)
		for i in 60:
			await process_frame
	s._dirty = false
	check(s.graphics_quality == 2, "stick held for a second moves one level -> %s" % r["value"].text)
	# stick down must move down one row, and back up (it used to be swallowed as "up released")
	for c: Array in [[1.0, &"render_scale"], [-1.0, &"graphics_quality"]]:
		for v: float in [c[0], 0.0]:
			var a := InputEventJoypadMotion.new(); a.axis = JOY_AXIS_LEFT_Y; a.axis_value = v
			await _press(a)
		check(menu._viewport.gui_get_focus_owner() == menu._setting_rows[c[1]]["row"], "stick %s moves to %s" % ["down" if c[0] > 0.0 else "up", c[1]])
	for i in 40:  # the list may still scroll to the row
		await process_frame
	for i in 4:
		var mb := InputEventMouseButton.new(); mb.button_index = MOUSE_BUTTON_LEFT; mb.pressed = true
		mb.position = row.get_global_rect().position + Vector2(26.0 + (row.size.x - 52.0) * (i + 0.5) / 4.0, row.size.y * 0.5)
		mb.global_position = mb.position
		menu._viewport.push_input(mb, true)
		await process_frame
		s._dirty = false
		check(s.graphics_quality == i, "mouse click on part %d -> %s" % [i + 1, r["value"].text])
	put(&"graphics_quality", 2)
	put(&"render_scale", 0.75)
	check(menu._setting_rows[&"render_scale"]["value"].text == "75%", "render scale row")
	put(&"render_scale", 1.0)


func _test_fps() -> void:
	var d: CanvasLayer = g.get_node("FpsDisplay")
	check(not d.visible and not d.is_processing(), "FPS display is off by default")
	put(&"show_fps", true)
	var changes := 0
	var last := ""
	var t0 := Time.get_ticks_msec()
	while Time.get_ticks_msec() - t0 < 2000:
		OS.delay_msec(4)
		await process_frame
		if d._frames == 0:
			changes += 1
			last = d.label.text
	check(last.contains("FPS") and changes >= 1 and changes <= 8, "FPS display: '%s', %d updates in 2 s" % [last, changes])
	# against everything the HUD can show
	var hud: CanvasLayer = get_nodes_in_group(&"hud").filter(func(n: Node) -> bool: return "_slowmo_badge" in n)[0]
	hud.visible = true
	for size: Vector2i in [Vector2i(1600, 900), Vector2i(1920, 1080), Vector2i(1280, 1024), Vector2i(2560, 1080)]:
		root.size = size
		for i in 3:
			await process_frame
		hud.set_process(false)
		hud._slowmo_badge.visible = true; hud._toast.visible = true; hud._air_box.visible = true
		hud.push_trick("Double back full to precision", 1)
		await process_frame
		await process_frame
		var mine: Rect2 = d.label.get_global_rect()
		var hits: Array[String] = []
		for c: Node in hud.get_node("Root").get_children():
			if c is Control and c.visible and c.name != &"Reticle" and mine.intersects((c as Control).get_global_rect()):
				hits.append(c.name)
		var combo := get_nodes_in_group(&"hud").filter(func(n: Node) -> bool: return n is ComboMeter)
		if not combo.is_empty():
			combo[0]._title.text = "123456  x12"; combo[0]._sub.text = "Double back full + Double back full + Double back full + Flip slash + Wall run"
			await process_frame
			if mine.intersects(combo[0]._title.get_parent().get_global_rect()): hits.append("Combo")
			combo[0]._title.text = ""; combo[0]._sub.text = ""
		check(hits.is_empty() and Rect2(Vector2.ZERO, root.get_visible_rect().size).encloses(mine), "%s: no overlap %s, rect %s" % [size, hits, mine])
		hud._slowmo_badge.visible = false; hud._toast.visible = false
		hud.set_process(true)
	hud.visible = false
	root.size = Vector2i(1600, 900)
	put(&"show_fps", false)


func _save(name: String, frames := 4) -> void:
	for i in frames:
		await process_frame
	await RenderingServer.frame_post_draw
	root.get_texture().get_image().save_png("%s/q_%s.png" % [out, name])


func _pictures() -> void:
	root.size = Vector2i(1280, 720)
	put(&"show_fps", true)
	var menu := get_first_node_in_group(&"phone_menu")
	while menu.state != menu.State.OPEN:
		await process_frame
	menu._push_page(&"settings_video")
	await process_frame
	await process_frame
	menu._setting_rows[&"graphics_quality"]["row"].grab_focus()
	await _save("menu", 12)
	# the world without player and menu, so that only the level changes the picture
	for n: Node in map.get_children():
		if n is CanvasLayer or n.is_in_group(&"player") or n.is_in_group(&"camera_rig") or n.is_in_group(&"phone_menu"):
			n.queue_free()
	paused = true
	var cam := Camera3D.new(); cam.fov = 65; root.add_child(cam); cam.make_current()
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	var views := {"yard": [Vector3(2.5, 2.2, 6), Vector3(0, 1.2, -8)], "house": [Vector3(-2.2, 1.7, 23.2), Vector3(-1.2, 1.5, 26.6)]}
	for v: String in views:
		cam.look_at_from_position(views[v][0], views[v][1])
		for c: Array in [[0, 1.0], [1, 1.0], [2, 1.0], [3, 1.0], [2, 0.5], [0, 0.5]]:
			put(&"graphics_quality", c[0]); put(&"render_scale", c[1])
			var id := "%s_%s_%d" % [v, NAMES[c[0]], roundi(c[1] * 100)]
			await _save(id, 4)
			# median of several frames: the machine is shared
			var times: Array[float] = []
			for i in 5:
				var t := Time.get_ticks_usec()
				await RenderingServer.frame_post_draw
				times.append((Time.get_ticks_usec() - t) / 1000.0)
			times.sort()
			print("time %s: median %.0f ms, min %.0f ms" % [id, times[2], times[0]])
