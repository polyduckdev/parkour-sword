extends SceneTree
# The menu on the phone, flat in the window and as fullscreen menu, switching between them, custom
# wallpapers, trick list and stats.
# Exit code 1 on failure. Never writes the player's settings file or wallpaper folders.
# With a renderer and "-- outdir" it writes pictures of every page instead of the checks.
const Wall := preload("res://scripts/ui/wallpapers.gd")
const Book := preload("res://scripts/ui/trick_book.gd")
const PAGES: Array[StringName] = [&"pause", &"tricks", &"character", &"stats", &"controls", &"settings", &"quit",
	&"settings_menu", &"settings_controls", &"settings_camera", &"settings_audio", &"settings_video", &"settings_screen", &"benchmark"]
var BOOK := "user://menu_test_tricks_%d.cfg" % OS.get_process_id()
var CFG := "user://menu_test_%d.cfg" % OS.get_process_id()  # several runs at a time are fine
var fails := 0
var out := ""
var map: Node
var s: Node
var menu: Node
var player: Node
var rig: Node
var dir := ""


func _initialize() -> void:
	if OS.get_cmdline_user_args().size() > 0:
		out = OS.get_cmdline_user_args()[0]
	dir = ProjectSettings.globalize_path("user://menu_test_%d" % OS.get_process_id())
	_remove(dir)
	Wall.folders_override = [dir.path_join("game"), dir.path_join("user")]
	Book.file_path = BOOK
	_run.call_deferred()


func check(ok: bool, what: String) -> void:
	if not ok:
		fails += 1
	print("%s  %s" % ["ok  " if ok else "FAIL", what])


func put(key: StringName, v: Variant) -> void:
	s.set_value(key, v)
	s._dirty = false


func frames(n: int) -> void:
	for i in n:
		await process_frame
		s._dirty = false


func until(cond: Callable, limit := 900) -> bool:
	for i in limit:
		if cond.call():
			return true
		await frames(1)
	return false


func _remove(path: String) -> void:
	if not DirAccess.dir_exists_absolute(path):
		return
	var d := DirAccess.open(path)
	d.include_hidden = true
	for f in d.get_files():
		DirAccess.remove_absolute(path.path_join(f))
	for f in DirAccess.get_directories_at(path):
		_remove(path.path_join(f))
	DirAccess.remove_absolute(path)


func _run() -> void:
	while root.get_node_or_null("Settings") == null:
		await process_frame
	s = root.get_node("Settings")
	s.file_path = CFG  # the menu saves when it closes
	root.size = Vector2i(1280, 720)  # headless starts with 64 x 64
	var before := {}
	for k: StringName in s.keys():
		before[k] = s.get_value(k)
	put(&"fullscreen", false)
	put(&"normal_menu", false)
	put(&"phone_wallpaper", "")
	if out != "":
		await _pictures()
	else:
		_test_settings()
		await _test_book()
		await _test_game(false)
		await _test_game(true)
		await _test_sounds(false)
		await _test_sounds(true)
		await _test_sharp()
		await _test_switching()
		await _test_air()
		await _test_wallpapers()
	for k: StringName in before:
		put(k, before[k])
	if map != null:
		map.queue_free()  # the trick book saves when it goes
		await frames(3)
	DirAccess.remove_absolute(CFG)
	DirAccess.remove_absolute(BOOK)
	_remove(dir)
	paused = false
	print("menu test: %d failures" % fails)
	quit(1 if fails > 0 else 0)


func load_map() -> void:
	paused = false
	if map != null:
		map.queue_free()
		await frames(3)
	map = (load(OS.get_environment("LEVEL") if OS.has_environment("LEVEL") else "res://scenes/test_map.tscn") as PackedScene).instantiate()
	root.add_child(map)
	await until(func() -> bool: return get_first_node_in_group(&"phone_menu") != null)
	menu = get_first_node_in_group(&"phone_menu")
	shown_for.clear()
	player = get_first_node_in_group(&"player")
	rig = get_first_node_in_group(&"camera_rig")


var shown_for := {}


## Open, and the camera has arrived.
func opened() -> bool:
	return menu.state == menu.State.OPEN and menu._pause_in <= 0.0 and not menu._rising and menu._settle_in <= 0.0 and rig._focus_raw == rig._focus_goal


func go(page: StringName) -> void:
	menu._push_page(page)
	await frames(10)


func home() -> void:
	while not menu._stack.is_empty():
		menu._go_back()
	await frames(10)


func row_named(text: String) -> Control:
	for r: Control in menu._rows:
		for l: Label in r.find_children("*", "Label", true, false):
			if l.text == text:
				return r
	return null


func closed() -> bool:
	return menu.state == menu.State.CLOSED


func key(code: Key) -> void:
	for down: bool in [true, false]:
		var k := InputEventKey.new(); k.keycode = code; k.physical_keycode = code; k.pressed = down
		Input.parse_input_event(k)
		await frames(2)


func pad(button: JoyButton) -> void:
	for down: bool in [true, false]:
		var b := InputEventJoypadButton.new(); b.button_index = button; b.pressed = down; b.pressure = float(down)
		Input.parse_input_event(b)
		await frames(2)


func stick(axis: JoyAxis, v: float) -> void:
	for x: float in [v, 0.0]:
		var a := InputEventJoypadMotion.new(); a.axis = axis; a.axis_value = x
		Input.parse_input_event(a)
		await frames(2)


## Position in the window of a point of a control on the page.
func window_pos(c: Control, at: Vector2) -> Vector2:
	var p := c.get_global_rect().position + c.size * at
	if menu._full:
		return p / menu._units * root.get_visible_rect().size
	if menu._panel:
		var rect: Rect2 = menu._panel_rect.get_global_rect()
		return rect.position + p / Vector2(600, 800) * rect.size
	var xf: Transform3D = menu._screen_transform()
	var uv := p / Vector2(600, 800)
	return root.get_camera_3d().unproject_position(xf * Vector3((uv.x - 0.5) * menu._screen_size.x, (0.5 - uv.y) * menu._screen_size.y, 0))


func mouse(c: Control, at := Vector2(0.5, 0.5), click := true, button := MOUSE_BUTTON_LEFT) -> void:
	var p := root.get_final_transform() * window_pos(c, at)
	var m := InputEventMouseMotion.new(); m.position = p; m.global_position = p; m.relative = Vector2(5, 5)
	Input.parse_input_event(m)
	await frames(2)
	if click:
		for down: bool in [true, false]:
			var b := InputEventMouseButton.new(); b.button_index = button; b.pressed = down; b.position = p; b.global_position = p
			Input.parse_input_event(b)
			await frames(2)


func focused() -> int:
	return menu._focused_index()


func row_of(k: StringName) -> Control:
	return menu._setting_rows[k]["row"]


func _test_settings() -> void:
	s.normal_menu = true; s.phone_wallpaper = "Löwe & Bär (1).png"
	s.save_now(CFG)
	s.normal_menu = false; s.phone_wallpaper = ""
	s.load_settings(CFG)
	check(s.normal_menu and s.phone_wallpaper == "Löwe & Bär (1).png", "both settings are saved and loaded")
	check(s.get_option(&"phone_wallpaper") == 0, "missing picture counts as Default, name is kept")
	for v: Variant in [5, 1.5, [], null, true]:
		put(&"phone_wallpaper", "")
		var f := ConfigFile.new(); f.set_value("settings", "phone_wallpaper", v); f.save(CFG)
		s.load_settings(CFG)
		check(s.phone_wallpaper == "", "broken config value %s is ignored" % [v])
	put(&"phone_wallpaper", "../../secret.png")
	check(s.phone_wallpaper == "secret.png", "only file names are stored")
	check(s.get_options(&"graphics_quality").size() == 4, "fixed options still work")
	s.set_option(&"graphics_quality", 1); s._dirty = false
	check(s.graphics_quality == 1 and s.get_option(&"graphics_quality") == 1, "fixed option by index")
	put(&"graphics_quality", 2); put(&"normal_menu", false); put(&"phone_wallpaper", "")
	print("      window %s, visible %s" % [root.size, root.get_visible_rect()])


func _test_book() -> void:
	var b := Book.new()
	root.add_child(b)
	b.set_process(false)
	var known := {}
	for g: Dictionary in Book.CATALOGUE:
		for x: Array in g["rows"]:
			check(not known.has(x[0]), "listed once: %s" % x[0]) if known.has(x[0]) else null
			known[x[0]] = x[1]
			for d: StringName in [&"kbm", &"gamepad"]:
				var how: String = Book.how(x[1], d)
				if how == "" or "{" in how or "  " in how or how.ends_with("+ "):
					check(false, "input text of %s (%s): '%s'" % [x[0], d, how])
	for t: String in ComboMeter.WORTH:
		if not known.has(t):
			check(false, "%s is missing in the trick list" % t)
	check(known.size() == b.total_count() and known.size() > 50, "trick list: %d tricks, every one the combo meter knows" % known.size())
	var fresh := []
	b.new_trick.connect(func(t: String) -> void: fresh.append(t))
	for x: Array in [["Back flip", 1], ["Back flip to roll", 1], ["Back flip - sketchy", 2], ["Back flip to precision to switch", 1], ["Back flip - bail", 3], ["Barani", 1],
			["Triple front flip 540", 1], ["720 spin", 1], ["Bail", 3], ["Marker set", 0], ["Weapon: Knife", 0], ["Late flip (40%)", 0], ["Missed grab - too fast", 2], ["Sketchy landing", 2], ["Rudi - bail", 3]]:
		b.add(x[0], x[1])
	check(b.tricks["Back flip"] == {"landed": 4, "clean": 3, "bails": 1, "streak": 0, "best_streak": 2}, "counts of one trick: %s" % b.tricks["Back flip"])
	check(fresh == ["Back flip", "Barani", "Triple front flip 540", "720 spin"] and b.unread.size() == 4, "first landings are reported once, crashes are not landings: %s" % [fresh])
	check(b.bails == 3 and b.found_count() == 2 and b.extra_names() == ["Triple front flip 540", "720 spin"] and b.tricks.size() == 5, "other messages are not tricks")
	b._on_line(900, ["Barani", "Roll"]); b._on_line(300, ["Roll", "Kick"])
	check(b.best_line == 900 and b.lines == 2, "best line")
	b.top_speed = 8.5; b.play_time = 100.0
	b.save_book()
	var c := Book.new(); root.add_child(c)
	check(c.tricks == b.tricks and c.best_line == 900 and c.best_line_names == PackedStringArray(["Barani", "Roll"]) and c.bails == 3 and c.unread == b.unread and c.top_speed == 8.5, "saved and loaded")
	c.mark_read(); check(c.unread.is_empty(), "read")
	c._dirty = false; c.free()
	for text: String in ["", "garbage [[[", "[total]\nbails=\"x\"\nbest_line=-5\ntop_speed=inf\nunread=3\n[tricks]\nBarani=5\nRoll=PackedInt32Array(1, 2)\nNonsense=PackedInt32Array(1, 1, 1, 1, 1)\nKick=PackedInt32Array(-4, 1, 1, 1, 1)\n"]:
		var f := FileAccess.open(BOOK, FileAccess.WRITE); f.store_string(text); f.close()
		c = Book.new(); root.add_child(c)
		check(c.bails == 0 and c.best_line == 0 and not c.tricks.has("Barani") and not c.tricks.has("Nonsense") and (not c.tricks.has("Kick") or c.tricks["Kick"]["landed"] == 0), "damaged file is survived")
		c._dirty = false; c.free()
	b._dirty = false; b.free()
	DirAccess.remove_absolute(BOOK)
	await frames(1)


func _test_game(full: bool) -> void:
	var tag := "fullscreen: " if full else "phone: "
	put(&"normal_menu", full)
	await load_map()
	check(await until(opened), tag + "start menu opens")
	await frames(3)
	if full:
		check(menu._cover == null, tag + "no dark start")
	else:
		check(menu._cover != null, tag + "dark while the arm swings up")
		var n0 := 0
		while menu._cover != null and n0 < 99: n0 += 1; await frames(1)
		var tilt: float = absf(root.get_camera_3d().global_basis.x.y)
		check(n0 < 40 and tilt < 0.05, tag + "the first picture is level (%d frames, %.2f)" % [n0, tilt])
	check(menu._full == full and menu._page == &"start" and menu._full_layer.visible == full and not menu._panel, tag + "right display at game start")
	check(player.phone_state == (player.Ph.IN if full else player.Ph.HOLD), tag + "phone in hand only if needed")
	check(rig.is_focused() != full, tag + "camera at the phone only if needed")
	check(not paused, tag + "world runs behind the start page")
	check(not get_nodes_in_group(&"hud").any(func(n: Node) -> bool: return n is CanvasLayer and n.visible), tag + "HUD is hidden")
	var at: Vector3 = player.global_position
	Input.action_press(&"move_forward"); Input.action_press(&"jump")
	await frames(90)
	Input.action_release(&"move_forward"); Input.action_release(&"jump")
	check(player.global_position.distance_to(at) < 0.2, tag + "player stays put on the start page")
	if full:
		check(not player.visual.phone.visible and player.phone_state == player.Ph.IN, tag + "no phone to be seen")
	if not full:
		var fill: float = absf(window_pos(menu._ui, Vector2.ZERO).y - window_pos(menu._ui, Vector2.ONE).y) / root.get_visible_rect().size.y
		check(absf(fill - rig.focus_fill) < 0.03 and absf(menu._screen_size.x / menu._screen_size.y - 0.75) < 0.02, tag + "the screen fills %d%% of the window height" % roundi(fill * 100.0))
	# every device moves the selection; the home page is a list on top of a grid of three columns
	check(menu._rows.size() == 7 and focused() == 0, tag + "first row has the focus")
	await key(KEY_DOWN); check(focused() in [1, 2, 3], tag + "arrow key")
	menu._rows[1].grab_focus()
	await key(KEY_D); check(focused() == 2, tag + "D key")
	await key(KEY_S); check(focused() == 5, tag + "S key")
	await key(KEY_S); check(focused() == 5, tag + "the grid ends at the bottom")
	await pad(JOY_BUTTON_DPAD_LEFT); check(focused() == 4, tag + "D-pad")
	await stick(JOY_AXIS_LEFT_Y, -1.0); check(focused() == 1, tag + "stick")
	check(menu._soft_left.text.begins_with("A ") and not menu._numbers[0].visible, tag + "footer names the controller button")
	await key(KEY_ESCAPE); check(opened() and menu._page == &"start" and menu._soft_left.text.begins_with("Enter "), tag + "nothing behind the start page")
	await key(KEY_6); await frames(8); check(menu._page == &"settings", tag + "number key")
	# lists go round
	await key(KEY_UP); check(focused() == menu._rows.size() - 1, tag + "up from the first row: last row")
	await key(KEY_DOWN); check(focused() == 0, tag + "and round again")
	await _test_settings_pages(tag)
	await pad(JOY_BUTTON_B); await frames(8); check(menu._page == &"start" and focused() == 5, tag + "B goes back to the same key")
	await mouse(menu._rows[1], Vector2(0.3, 0.5), false); check(focused() == 1, tag + "mouse moves the selection")
	await mouse(menu._rows[4]); await frames(8); check(menu._page == &"controls", tag + "mouse click opens the controls")
	await pad(JOY_BUTTON_DPAD_DOWN); await frames(3); check(menu._page == &"controls" and menu._title.text.contains("Gamepad"), tag + "controls page for the controller")
	await key(KEY_DOWN); await frames(3); check(menu._page == &"controls" and menu._title.text.contains("Keys"), tag + "controls page follows the device")
	menu._rows[0].grab_focus(); await frames(2)
	await key(KEY_RIGHT); check(focused() == menu._sections[1], tag + "right: next group")
	await key(KEY_RIGHT); await key(KEY_LEFT); check(focused() == menu._sections[1], tag + "left: previous group")
	# a held stick runs through the list and stops at its end
	var a := InputEventJoypadMotion.new(); a.axis = JOY_AXIS_LEFT_Y; a.axis_value = 1.0
	Input.parse_input_event(a)
	await frames(260)
	check(focused() == menu._rows.size() - 1 and menu._scroll.scroll_vertical > 0, tag + "held stick runs to the end of the list")
	if not full:
		var mark: Control = menu._scroll.get_parent().get_child(1)
		check(mark.visible and absf(mark.position.y + mark.size.y - menu._scroll.size.y) < 2.0, tag + "position mark at the end of the list")
	a = InputEventJoypadMotion.new(); a.axis = JOY_AXIS_LEFT_Y; a.axis_value = 0.0
	Input.parse_input_event(a); await frames(3)
	await mouse(menu._soft_right); await frames(8)
	check(menu._page == &"start" and focused() == 4, tag + "back with a click on the soft key")
	# all pages can be opened and left with a click on their key
	for i in range(1, 7):
		await mouse(menu._rows[i]); await frames(8)
		check(menu._page != &"start" and menu._rows.size() > 1 and menu._scroll.get_rect().is_equal_approx(Rect2(Vector2.ZERO, menu._scroll.get_parent().size)), tag + "page %s" % menu._page)
		await pad(JOY_BUTTON_B); await frames(8)
	menu._rows[0].grab_focus(); await frames(1)
	await key(KEY_SPACE)
	var n := 0
	while not closed(): n += 1; await frames(1)
	check(n <= (14 if full else 42), tag + "Play: controls are back after %d frames" % n)
	await frames(30)
	check(not paused and not menu._full_layer.visible and player.phone_state == player.Ph.AWAY and not rig.is_focused(), tag + "game runs, camera is back")
	check(player.state_name != &"air" and player.velocity.y < 1.0, tag + "the key for Play does not make him jump")
	# pause in the middle of a run
	Input.action_press(&"move_forward")
	await frames(60)
	var speed: float = player.hspeed
	check(speed > 1.0, tag + "player runs (%.1f m/s)" % speed)
	await key(KEY_ESCAPE)
	check(menu.state == menu.State.OPEN and menu._page == &"pause", tag + "menu takes input at once")
	# blind input during the flight counts
	await pad(JOY_BUTTON_DPAD_DOWN)
	check(focused() == 1, tag + "selection moves while the phone comes up")
	n = 4
	while not opened(): n += 1; await frames(1)
	check(n <= (20 if full else 110), tag + "camera arrived %d frames after Esc" % n)
	check(paused, tag + "world is stopped")
	if full:
		check(player.phone_state == player.Ph.AWAY and not rig.is_focused(), tag + "no phone, no camera flight")
	else:
		check(player.phone_state == player.Ph.HOLD and player.visual.phone.visible and rig.is_focused() and not menu._panel, tag + "phone in the hand")
	var p0: Vector3 = player.global_position
	await frames(30)
	check(player.global_position == p0, tag + "world stands still")
	await key(KEY_ESCAPE)
	check(await until(closed) and not paused, tag + "Esc resumes")
	if full:
		await frames(3)
		check(player.hspeed > speed * 0.6, tag + "he keeps running after the pause (%.1f m/s)" % player.hspeed)
	Input.action_release(&"move_forward")
	await frames(60)
	# restart and start page
	var spawn: Vector3 = player.spawn_transform.origin
	player.global_position += Vector3(3, 1, 0)
	await frames(40)
	await pad(JOY_BUTTON_START)
	await until(opened)
	check(menu._rows.size() == 8 and row_named("Restart") == menu._rows[1], tag + "restart is the second entry")
	await mouse(menu._rows[1])
	n = 4
	while not closed(): n += 1; await frames(1)
	await frames(2)
	check(n <= 10 and player.global_position.distance_to(spawn) < 1.0 and not rig.is_focused(), tag + "restart is instant (%d frames)" % n)
	await frames(30)
	player.global_position += Vector3(2, 0, 0); await frames(20)
	player.set_marker()
	var mark: Vector3 = player.global_position
	player.global_position += Vector3(2, 0, 0); await frames(20)
	await key(KEY_ESCAPE); await until(opened)
	check(menu._rows.size() == 9 and row_named("Marker") == menu._rows[1], tag + "with a marker: back to the marker or to the start")
	await key(KEY_2)
	await until(closed); await frames(3)
	check(player.global_position.distance_to(mark) < 0.5, tag + "restart at the marker")
	await key(KEY_ESCAPE); await until(opened)
	await key(KEY_9); await frames(8)
	check(menu._page == &"quit" and row_named("Quit game") != null and focused() == 0, tag + "quit asks first")
	await mouse(row_named("Start page"))
	await frames(40)
	check(opened() and menu._page == &"start" and not paused and player.global_position.distance_to(spawn) < 1.0, tag + "start page from the quit page")
	check(player.phone_state == (player.Ph.IN if full else player.Ph.HOLD), tag + "player waits on the start page")
	check(focused() == 0, tag + "the cursor that lies there does not take the selection")
	await key(KEY_ENTER)
	check(await until(closed), tag + "Play again")
	# Esc while the phone is being put away: the menu comes back
	await frames(40)
	await key(KEY_ESCAPE); await until(opened)
	await key(KEY_ESCAPE)
	if not full:
		await key(KEY_ESCAPE)
		await frames(20)
		check(menu.state == menu.State.OPEN, tag + "Esc during closing opens it again")
		await until(opened)
		await key(KEY_ESCAPE)
	await until(closed)
	# opening and closing as fast as possible must not leave anything behind
	for i in 31:
		await key(KEY_ESCAPE)
		await frames(i % 5)
	await frames(60)
	if not closed():
		await key(KEY_ESCAPE)
		await until(closed)
	await frames(60)
	check(closed() and not paused and player.phone_state == player.Ph.AWAY and not rig.is_focused() and rig.process_mode == Node.PROCESS_MODE_INHERIT, tag + "clean after hammering Esc")
	check(get_nodes_in_group(&"hud").all(func(x: Node) -> bool: return not x is CanvasLayer or x.visible), tag + "HUD is back")


## The phone is part of the 3D picture: its text must not suffer from a low render scale.
func _test_sharp() -> void:
	put(&"normal_menu", false); put(&"render_scale", 0.5)
	await load_map(); await until(opened)
	check(root.scaling_3d_scale == 1.0, "render scale 50 %: the phone is read at full resolution")
	put(&"normal_menu", true); await frames(5)
	check(is_equal_approx(root.scaling_3d_scale, 0.5), "not needed behind the fullscreen menu")
	put(&"normal_menu", false); await frames(5)
	check(root.scaling_3d_scale == 1.0, "phone again")
	await key(KEY_ENTER); await until(closed)
	check(is_equal_approx(root.scaling_3d_scale, 0.5), "the game runs at 50 %")
	put(&"render_scale", 1.0)


## Every action of the menu is heard, on the phone and in the fullscreen menu.
func _test_sounds(full: bool) -> void:
	var tag := "sound, fullscreen: " if full else "sound, phone: "
	var sfx: Node = root.get_node("Sfx")
	var heard: Array = []
	sfx.on_play = func(n: StringName) -> void: heard.append(n)
	var want := func(action: StringName, what: String) -> void:
		var n: StringName = menu.sound_for(action)
		n = sfx.ALIAS.get(n, n)
		check(n in heard, tag + "%s -> %s" % [what, n] + ("" if n in heard else ", heard %s" % [heard]))
		heard.clear()
		OS.delay_msec(30)  # Sfx drops the same sound within 25 ms of real time, the test runs faster than that
	put(&"normal_menu", full)
	await load_map(); await until(opened); await frames(2)
	want.call(&"boot", "switched on at game start")
	await key(KEY_ESCAPE); want.call(&"error", "nothing behind the start page")
	await key(KEY_DOWN); want.call(&"move", "move")
	await mouse(menu._rows[5], Vector2(0.5, 0.5), false); want.call(&"move", "mouse over another entry")
	await key(KEY_ENTER); await frames(4); want.call(&"page", "open a page")
	await key(KEY_ESCAPE); await frames(4); want.call(&"back", "back")
	menu._push_page(&"settings_camera"); await frames(4); heard.clear()
	put(&"fov", 75.0); row_of(&"fov").grab_focus(); await frames(1)
	await key(KEY_RIGHT); want.call(&"tick", "slider")
	put(&"fov", 105.0); await key(KEY_RIGHT); want.call(&"error", "end of the slider")
	put(&"fov", 75.0)
	row_of(&"camera_auto_follow").grab_focus(); await frames(1)
	await key(KEY_ENTER); want.call(&"toggle", "switch"); put(&"camera_auto_follow", true)
	await home(); menu._rows[0].grab_focus(); await frames(1); heard.clear()
	await key(KEY_ENTER); want.call(&"select", "select")
	await until(closed); await frames(12)
	for i in 2:
		heard.clear()
		await key(KEY_ESCAPE)
		var n := 2
		var name: StringName = menu.sound_for(&"lid_open" if i == 0 else &"lid_close")
		while not name in heard and n < 40: n += 1; await frames(1)
		var lid: float = player.visual._lid_open
		check(name in heard and (full or (lid > 0.9 if i == 0 else lid < 0.1)), tag + "%s after %d frames, lid %.2f open" % [name, n, lid])
		await frames(40)
		check(heard.count(name) == 1, tag + "once")
	sfx.on_play = Callable()


func _test_settings_pages(tag: String) -> void:
	var seen := {}
	check(menu._full or menu._list.size.y <= menu._scroll.size.y + 1.0, tag + "all settings pages in view")
	for i in menu._rows.size():
		menu._rows[i].grab_focus(); await frames(1)
		await key(KEY_ENTER); await frames(8)
		check(menu._page != &"settings" and menu._rows.size() in range(2, 8), tag + "%s: %d rows" % [menu._page, menu._rows.size()])
		if menu._page != &"settings_menu" and not menu._full:
			check(menu._scroll.get_v_scroll_bar().max_value <= menu._scroll.size.y + 1.0 or menu._page == &"settings_camera", tag + "fits without scrolling")
		for k: StringName in menu._setting_rows:
			seen[k] = true
		match menu._page:
			&"settings_camera": await _test_slider(tag)
			&"settings_controls": await _test_switch(tag)
			&"settings_video":
				menu._rows[-1].grab_focus(); await frames(1)
				check(menu._soft_left.text.ends_with("Select"), tag + "benchmark is an entry, not a setting")
				await pad(JOY_BUTTON_A); await frames(8)
				check(menu._page == &"benchmark" and focused() == 0 and row_named("Start benchmark") != null, tag + "benchmark asks first")
				await pad(JOY_BUTTON_B); await frames(8)
				check(menu._page == &"settings_video" and focused() == menu._rows.size() - 1, tag + "back to the graphics page")
		await key(KEY_ESCAPE); await frames(8)
		check(menu._page == &"settings" and focused() == i, tag + "back in the settings")
	menu._show_page(&"character"); await frames(5)
	for k: StringName in menu._setting_rows:
		seen[k] = true
	check(menu._preview != null and menu._preview._model != null, tag + "character is shown")
	row_of(&"weapon").grab_focus(); await frames(2)
	var w: StringName = player.weapon_name
	await key(KEY_RIGHT); check(player.weapon_name != w and s.weapon == String(player.weapon_name), tag + "weapon is changed at once (%s)" % player.weapon_name)
	await key(KEY_LEFT); check(player.weapon_name == w, tag + "and back")
	player.weapon_name = &"knife"
	menu._show_page(&"character"); await frames(3)
	check(menu._setting_rows[&"weapon"]["value"].text == "Knife", tag + "a weapon swapped in the game is shown")
	player.weapon_name = w
	put(&"weapon", "")
	menu._show_page(&"settings"); menu._focus_row_default(); await frames(5)
	check(menu._preview == null, tag + "preview is gone")
	check(seen.size() == s.keys().size(), tag + "every setting has a row (%d)" % seen.size())


func _test_slider(tag: String) -> void:
	put(&"fov", 75.0)
	row_of(&"fov").grab_focus()
	await frames(2)
	await key(KEY_RIGHT); check(s.fov == 76.0, tag + "right key on a slider")
	await pad(JOY_BUTTON_DPAD_LEFT); check(s.fov == 75.0, tag + "D-pad on a slider")
	var bar: Control = menu._setting_rows[&"fov"]["bar"]
	await mouse(bar, Vector2(0.9, 0.5)); check(absf(s.fov - 100.0) <= 1.0, tag + "click on the bar (%.0f)" % s.fov)
	await frames(40)
	check(absf(rig.get_normal_view()["fov"] - s.fov) < 1.0, tag + "view settings are live (%.0f)" % rig.get_normal_view()["fov"])
	if not menu._full:
		check(menu._preview != null and absf(menu._preview._cam.fov - s.fov) < 1.0, tag + "and shown on the phone")
	put(&"fov", 75.0)
	# the wheel scrolls
	for r: Control in menu._rows:
		r.grab_focus()
		await frames(2)
		var view: Rect2 = menu._scroll.get_global_rect().grow(1.0)
		if not view.encloses(r.get_global_rect()):
			check(false, tag + "row %s is fully visible when selected" % r.get_meta(&"setting"))


func _test_switch(tag: String) -> void:
	put(&"invert_y", false)
	row_of(&"invert_y").grab_focus()
	await frames(3)
	await mouse(row_of(&"invert_y")); check(s.invert_y, tag + "click on a switch")
	await key(KEY_ENTER); check(not s.invert_y, tag + "Enter on a switch")
	var a := InputEventJoypadMotion.new(); a.axis = JOY_AXIS_LEFT_X; a.axis_value = 1.0
	Input.parse_input_event(a)
	await frames(90)
	check(s.invert_y, tag + "held stick switches only once")
	a = InputEventJoypadMotion.new(); a.axis = JOY_AXIS_LEFT_X; a.axis_value = 0.0
	Input.parse_input_event(a)
	await frames(2)
	put(&"invert_y", false)


## In the air, in a strike, hanging: the page is shown flat, the move goes on where it was.
func _test_air() -> void:
	put(&"normal_menu", false)
	await load_map()
	await until(opened)
	await key(KEY_ENTER); await until(closed); await frames(40)
	Input.action_press(&"move_forward"); await frames(50)
	Input.action_press(&"jump"); await frames(12); Input.action_release(&"jump")
	var v: Vector3 = player.velocity
	check(player.state_name == &"air", "he is in the air")
	await key(KEY_ESCAPE)
	var at: Vector3 = player.global_position
	check(menu.state == menu.State.OPEN and menu._panel and menu._panel_layer.visible and paused and not rig.is_focused(), "air: page is there at once, game stopped")
	await frames(20)
	check(player.global_position == at and player.phone_state == player.Ph.AWAY, "air: he hangs still")
	await mouse(menu._rows[6], Vector2(0.5, 0.5), false); check(focused() == 6, "air: mouse")
	await mouse(menu._rows[6]); await frames(8); check(menu._page == &"settings", "air: click")
	await mouse(row_named("Menu & display")); await frames(5)
	row_of(&"normal_menu").grab_focus(); await frames(1)
	await key(KEY_ENTER); await frames(3)
	check(menu._full and not menu._panel and not menu._panel_layer.visible and paused, "air: switch to the fullscreen menu")
	await key(KEY_ENTER); await frames(3)
	check(not menu._full and menu._panel and menu._panel_layer.visible and paused and menu._page == &"settings_menu", "air: and back")
	await home()
	await key(KEY_ESCAPE); await until(closed)
	await frames(2)
	check(player.state_name == &"air" and absf(player.velocity.x - v.x) + absf(player.velocity.z - v.z) < 0.5, "air: the jump goes on")
	Input.action_release(&"move_forward")
	await frames(90)
	Input.action_press(&"blade"); await frames(3); Input.action_release(&"blade")
	await key(KEY_ESCAPE)
	check(menu._panel and paused, "strike: flat page, too")
	await key(KEY_9 if player.has_marker else KEY_8); await frames(5)
	await mouse(row_named("Start page")); await frames(30)
	check(opened() and menu._page == &"start" and not paused, "start page from there")
	await key(KEY_ENTER); await until(closed); await frames(40)
	check(not paused and player.phone_state == player.Ph.AWAY and not menu._panel_layer.visible, "and into the game")
	# tricks reach the menu
	player.trick_event.emit("Barani to roll", 1)
	await frames(30)
	check(menu.book._box.visible and menu.book._text.text == "Barani" and menu.book.unread.has("Barani"), "message for a new trick")
	await key(KEY_ESCAPE); await until(opened)
	check(menu._mail.visible and row_named("Tricks").find_children("*", "Label", true, false).any(func(l: Label) -> bool: return l.text == str(menu.book.unread.size())), "badge on the home page")
	menu._push_page(&"tricks"); await frames(8)
	check(menu._rows[focused()] == row_named("Barani") or menu.book.tricks.size() > 1, "the list opens at the new trick")
	check(row_named("NEW") != null and menu.book.unread.is_empty(), "marked as new, badge cleared")
	check(menu._list.size.x <= 600.5, "a new trick does not widen the page (%d)" % menu._list.size.x)
	menu._go_back(); await frames(8)
	check(not menu._mail.visible, "nothing unread any more")
	menu._push_page(&"stats"); await frames(8)
	check(row_named("Barani") != null or row_named("Favourite") != null, "stats")
	await home(); await key(KEY_ESCAPE); await until(closed); await frames(40)
	# the real combo meter reports its lines
	var combo: ComboMeter = get_nodes_in_group(&"hud").filter(func(n: Node) -> bool: return n is ComboMeter)[0]
	combo._finish(false); combo.best = 0; menu.book.best_line = 0
	combo.add_trick("Kong vault", 1); combo.add_trick("Roll", 1)
	await frames(300)
	check(menu.book.best_line == (180 + 80) * 2, "best line reaches the stats (%d)" % menu.book.best_line)
	# nothing may be between the camera and the screen, and the flight must not go through him
	for model in 2:
		put(&"player_model", model); await frames(10)
		for turn in 4:
			rig.yaw = turn * PI / 2.0
			await frames(30)
			await key(KEY_ESCAPE)
			var clear := 9.0
			var seen := 0  # frames with the phone in the picture
			for i in 30:
				var c3: Camera3D = root.get_camera_3d()
				if c3.is_position_in_frustum(menu._screen_transform().origin): seen += 1
				var cam: Vector3 = root.get_camera_3d().global_position
				for c: Array in rig._body_capsules():
					clear = minf(clear, Geometry3D.get_closest_point_to_segment(cam, c[0], c[1]).distance_to(cam) - float(c[2]))
				await frames(1)
			check(seen >= 27, "the phone stays in the picture on the way (%d of 30 frames)" % seen)
			await until(opened)
			var end: Vector3 = root.get_camera_3d().global_position
			check(clear > 0.03 and rig._free_line(end, menu._screen_transform().origin, rig._body_capsules(), 0.0), "model %d, from direction %d: %.2f m clear of the body on the way, free view at the end" % [model, turn, clear])
			await key(KEY_ESCAPE); await until(closed); await frames(30)


func _test_switching() -> void:
	put(&"normal_menu", false)
	await load_map()
	await until(opened)
	for where: StringName in [&"start", &"pause"]:
		if where == &"pause":
			await home()
			menu._rows[0].grab_focus(); await frames(1)
			await key(KEY_ENTER); await until(closed); await frames(30)
			await key(KEY_ESCAPE); await until(opened)
		var t := "switch (%s): " % where
		await go(&"settings"); await go(&"settings_menu")
		row_of(&"normal_menu").grab_focus(); await frames(2)
		await key(KEY_ENTER)
		check(s.normal_menu and menu.state == menu.State.OPEN and menu._full and menu._full_layer.visible, t + "fullscreen menu is there at once")
		check(menu._page == &"settings_menu" and menu._viewport.gui_get_focus_owner() == row_of(&"normal_menu"), t + "same page and row")
		check(await until(func() -> bool: return paused if where == &"pause" else player.phone_state == player.Ph.IN and player.phone_time > 0.6), t + "phone goes into the pocket")
		await frames(90)
		check(not player.visual.phone.visible and not rig.is_focused() and paused == (where == &"pause"), t + "phone gone, camera back, world as before")
		await key(KEY_ENTER)
		check(not s.normal_menu and not menu._full and not menu._full_layer.visible, t + "fullscreen menu gone")
		check(await until(opened), t + "phone is out again")
		await frames(2)
		check(rig.is_focused() and player.phone_state == player.Ph.HOLD and paused == (where == &"pause"), t + "camera at the phone")
		check(menu._page == &"settings_menu" and menu._viewport.gui_get_focus_owner() == row_of(&"normal_menu"), t + "same page and row on the phone")
		check(menu._screen_material.albedo_texture != null, t + "phone screen is on")
		# back and forth without waiting
		for i in 5:
			await key(KEY_ENTER)
		await until(opened); await frames(150)
		await until(opened)
		check(menu._full == s.normal_menu and menu._page == &"settings_menu", t + "display fits the setting after quick toggling")
		if s.normal_menu:
			await key(KEY_ENTER); await until(opened)
	# switch and leave at once
	await key(KEY_ENTER)
	await key(KEY_ESCAPE); await key(KEY_ESCAPE); await key(KEY_ESCAPE)
	check(await until(closed), "switch, then close at once")
	await frames(150)
	check(closed() and not paused and player.phone_state == player.Ph.AWAY and not rig.is_focused(), "nothing left over")
	put(&"normal_menu", false)
	# a player without a phone: fullscreen whatever the setting says
	var phone: Node = player.visual.phone
	player.visual.phone = null
	await key(KEY_ESCAPE)
	check(opened() and menu._full and paused, "without a phone the fullscreen menu opens")
	await frames(5)
	check(opened() and menu._full, "and stays")
	await key(KEY_ESCAPE); await until(closed)
	player.visual.phone = phone
	# window sizes
	put(&"normal_menu", true)
	await key(KEY_ESCAPE)
	var old := root.size
	for size: Vector2i in [Vector2i(1280, 720), Vector2i(1920, 1080), Vector2i(3840, 2160), Vector2i(1024, 768), Vector2i(2560, 1080), Vector2i(800, 600)]:
		root.size = size
		await frames(4)
		for page: StringName in PAGES:
			if page != menu._page:
				menu._show_page(page)
			await frames(4)
			var screen := Rect2(Vector2.ZERO, menu._units)
			var ok := screen.encloses(menu._full_column.get_global_rect())
			for r: Control in menu._rows:
				ok = ok and r.get_global_rect().end.x <= menu._units.x
				for l: Label in r.find_children("*", "Label", true, false):
					ok = ok and l.get_global_rect().end.x <= r.get_global_rect().end.x + 1.0
			check(ok and menu._viewport.size == size, "%s fits into %s" % [page, size])
		menu._show_page(&"pause")
		menu._focus_row_default()
		await frames(3)
		await mouse(menu._rows[4], Vector2(0.5, 0.5), false)
		check(focused() == 4, "mouse hits the right row at %s" % size)
	root.size = old
	menu._show_page(&"pause"); menu._focus_row_default(); await frames(3)
	await key(KEY_ESCAPE); await until(closed)


func picture(file: String, size: Vector2i, c: Color, folder := "game") -> String:
	var img := Image.create_empty(size.x, size.y, false, Image.FORMAT_RGBA8)
	img.fill(c)
	var path := dir.path_join(folder).path_join(file)
	match file.get_extension().to_lower():
		"jpg", "jpeg": img.save_jpg(path)
		"webp": img.save_webp(path)
		"bmp": _save_bmp(path, img)
		_: img.save_png(path)
	return path


func _save_bmp(path: String, img: Image) -> void:
	var b := PackedByteArray([0x42, 0x4D]); b.resize(54)
	var line := (img.get_width() * 3 + 3) / 4 * 4
	b.encode_u32(2, 54 + line * img.get_height()); b.encode_u32(10, 54); b.encode_u32(14, 40)
	b.encode_s32(18, img.get_width()); b.encode_s32(22, img.get_height()); b.encode_u16(26, 1); b.encode_u16(28, 24)
	for y in img.get_height():
		var l := PackedByteArray(); l.resize(line)
		for x in img.get_width():
			var c := img.get_pixel(x, y); l[x * 3] = c.b8; l[x * 3 + 1] = c.g8; l[x * 3 + 2] = c.r8
		b.append_array(l)
	write(path, b)


func write(path: String, data: PackedByteArray) -> void:
	var f := FileAccess.open(path, FileAccess.WRITE); f.store_buffer(data); f.close()


func idle() -> bool:
	return not menu._wallpapers.is_busy()


func choose(file: String) -> void:
	put(&"phone_wallpaper", file)
	await until(idle, 6000)


func _test_wallpapers() -> void:
	# folder
	_remove(dir)
	check(Wall.ensure_folder() == dir.path_join("game"), "folder is created next to the game")
	var readme := FileAccess.get_file_as_string(dir.path_join("game/README.txt"))
	check(readme.contains("PHONE WALLPAPERS") and readme.contains("HANDY-HINTERGRÜNDE"), "readme in English and German")
	_remove(dir)
	DirAccess.make_dir_recursive_absolute(dir)
	write(dir.path_join("game"), [1])  # a file is in the way: same as a folder that can not be written
	check(Wall.ensure_folder() == dir.path_join("user") and FileAccess.file_exists(dir.path_join("user/README.txt")), "user folder if the game folder is not possible")
	DirAccess.remove_absolute(dir.path_join("game"))
	DirAccess.make_dir_recursive_absolute(dir.path_join("game"))
	# files
	picture("red.png", Vector2i(300, 900), Color.RED)
	picture("green photo 10.JPG", Vector2i(900, 300), Color.GREEN)
	picture("green photo 9.jpeg", Vector2i(900, 300), Color.GREEN)
	picture("Ünï cödé 猫 & 100% [x] 'q'.webp", Vector2i(700, 700), Color.BLUE)
	picture("tiny.bmp", Vector2i(1, 1), Color.WHITE)
	picture("only user.png", Vector2i(64, 64), Color.YELLOW, "user")
	picture("red.png", Vector2i(64, 64), Color.YELLOW, "user")
	picture("clear.png", Vector2i(64, 64), Color(1, 1, 1, 0))
	var jpg := FileAccess.get_file_as_bytes(picture("x.jpg", Vector2i(300, 400), Color.MAGENTA))
	DirAccess.remove_absolute(dir.path_join("game/x.jpg"))
	write(dir.path_join("game/really a jpg.png"), jpg)
	write(dir.path_join("game/empty.png"), [])
	write(dir.path_join("game/text.jpg"), "hello, this is not a picture at all, really".to_utf8_buffer())
	write(dir.path_join("game/half.png"), FileAccess.get_file_as_bytes(dir.path_join("game/red.png")).slice(0, 60))
	var bomb := FileAccess.get_file_as_bytes(dir.path_join("game/red.png"))
	for i in [16, 17, 20, 21]:
		bomb[i] = 0x30  # claims to be 805 million pixels wide
	write(dir.path_join("game/bomb.png"), bomb)
	write(dir.path_join("game/notes.txt"), [65])
	write(dir.path_join("game/.hidden.png"), jpg)
	var long := "l".repeat(200) + ".png"
	picture(long, Vector2i(64, 64), Color.RED)
	DirAccess.make_dir_absolute(dir.path_join("game/folder.png"))
	Wall.rescan()
	var names: PackedStringArray = Wall.names()
	check(names.size() == 13 and not names.has("notes.txt") and not names.has(".hidden.png") and not names.has("folder.png"), "%d pictures found" % names.size())
	check(names.find("green photo 9.jpeg") < names.find("green photo 10.JPG"), "sorted naturally")
	check(Wall.path_of("red.png").contains("/game/"), "the game folder wins")
	# on the phone
	put(&"normal_menu", false)
	await load_map()
	await until(opened)
	await go(&"settings"); await go(&"settings_menu")
	var want := {"red.png": Color.RED, "green photo 10.JPG": Color.GREEN, "green photo 9.jpeg": Color.GREEN, "Ünï cödé 猫 & 100% [x] 'q'.webp": Color.BLUE,
		"tiny.bmp": Color.WHITE, "only user.png": Color.YELLOW, "really a jpg.png": Color.MAGENTA, long: Color.RED}
	for file: String in want:
		await choose(file)
		var tex: Texture2D = menu._wall_rect.texture
		var got: Color = tex.get_image().get_pixel(300, 400) if tex != null else Color.BLACK
		var c: Color = want[file]
		check(tex != null and tex.get_size() == Vector2(600, 800) and absf(got.r - c.r) + absf(got.g - c.g) + absf(got.b - c.b) < 0.1, "shows %s" % file.left(40))
		check(menu._setting_rows[&"phone_wallpaper"]["value"].text.contains(file), "its name is in the row")
	await choose("tiny.bmp"); var bright: float = menu._scrim_rect.color.a
	await choose("Ünï cödé 猫 & 100% [x] 'q'.webp")
	check(bright > 0.5 and menu._scrim_rect.color.a < bright, "bright pictures are darkened more (%.2f / %.2f)" % [bright, menu._scrim_rect.color.a])
	for file: String in ["empty.png", "text.jpg", "half.png", "bomb.png"]:
		await choose(file)
		check(menu._wall_rect.texture == null and menu._setting_rows[&"phone_wallpaper"]["hint"].text.contains("picture"), "%s -> default and a message: %s" % [file, menu._wall_problem])
	await choose("not there.png")
	check(menu._wall_rect.texture == null and menu._setting_rows[&"phone_wallpaper"]["value"].text.contains("Default"), "missing file -> Default")
	# choosing in the menu
	put(&"phone_wallpaper", "")
	row_of(&"phone_wallpaper").grab_focus(); await frames(2)
	await key(KEY_RIGHT); check(s.phone_wallpaper == names[0], "right key: first picture")
	await pad(JOY_BUTTON_DPAD_LEFT); check(s.phone_wallpaper == "", "D-pad left: default")
	await key(KEY_LEFT); check(s.phone_wallpaper == names[-1], "left of default: last picture")
	await key(KEY_ENTER); check(s.phone_wallpaper == "", "Enter steps on")
	var value: Control = menu._setting_rows[&"phone_wallpaper"]["value"]
	await mouse(value, Vector2(0.9, 0.5)); check(s.phone_wallpaper == names[0], "click on the right arrow")
	await mouse(value, Vector2(0.1, 0.5)); check(s.phone_wallpaper == "", "click on the left arrow")
	for i in names.size() * 2:
		s.set_option(&"phone_wallpaper", i % names.size()); s._dirty = false
	await choose("red.png")
	check(menu._wall_rect.texture != null and menu._wall_rect.texture.get_image().get_pixel(5, 5).is_equal_approx(Color.RED), "last choice wins after running through the list")
	# files that come and go
	picture("new one.png", Vector2i(600, 800), Color.BLUE)
	picture("red.png", Vector2i(300, 400), Color.BLUE)
	await until(func() -> bool: return false, 2)
	menu._go_back(); await frames(2)
	menu._push_page(&"settings_menu"); await frames(2)
	check(Wall.names().has("new one.png"), "new files appear when the settings are opened")
	DirAccess.remove_absolute(dir.path_join("game/red.png")); DirAccess.remove_absolute(dir.path_join("user/red.png"))
	menu._go_back(); await frames(2)
	menu._push_page(&"settings_menu"); await until(idle)
	check(menu._wall_rect.texture == null and s.phone_wallpaper == "red.png", "deleted file -> default, choice is kept")
	# a real photo size
	var big := Image.create_empty(6000, 8000, false, Image.FORMAT_RGB8); big.fill(Color.ORANGE)
	big.save_jpg(dir.path_join("game/big.jpg"))
	big = null
	Wall.rescan()
	var t0 := Time.get_ticks_msec()
	s.set_value(&"phone_wallpaper", "big.jpg"); s._dirty = false
	check(Time.get_ticks_msec() - t0 < 100, "48 megapixels do not stop the game (%d ms)" % (Time.get_ticks_msec() - t0))
	await until(idle, 100000)
	check(menu._wall_rect.texture != null and menu._wall_rect.texture.get_size() == Vector2(600, 800), "48 megapixel photo is shown after %d ms" % (Time.get_ticks_msec() - t0))
	# leaving while a picture is being loaded
	s.set_value(&"phone_wallpaper", "new one.png"); s._dirty = false
	map.queue_free(); map = null
	await frames(5)
	check(true, "closing the game while loading")
	# camera photos that are stored lying on their side: left half red, right half blue
	var lying := Image.create_empty(800, 600, false, Image.FORMAT_RGB8); lying.fill(Color.RED)
	lying.fill_rect(Rect2i(400, 0, 400, 600), Color.BLUE)
	var plain := lying.save_jpg_to_buffer()
	for c: Array in [[1, Color.RED], [6, Color.RED], [8, Color.BLUE], [3, Color.BLUE]]:
		var exif := PackedByteArray([0xFF, 0xD8, 0xFF, 0xE1, 0, 34, 0x45, 0x78, 0x69, 0x66, 0, 0, 0x4D, 0x4D, 0, 42, 0, 0, 0, 8, 0, 1, 1, 0x12, 0, 3, 0, 0, 0, 1, 0, c[0], 0, 0, 0, 0, 0, 0])
		exif.append_array(plain.slice(2))
		write(dir.path_join("game/exif.jpg"), exif)
		var r: Dictionary = Wall._load_picture(dir.path_join("game/exif.jpg"))
		var img: Image = r["image"]
		var px: Color = img.get_pixel(20, 20) if img != null else Color.BLACK
		check(img != null and img.get_size() == Vector2i(600, 800) and absf(px.r - c[1].r) < 0.1 and absf(px.b - c[1].b) < 0.1, "EXIF orientation %d -> upright" % c[0])


## Needs --fixed-fps: frames that are not saved are not drawn.
func save(name: String, n := 14) -> void:
	await frames(n)
	RenderingServer.render_loop_enabled = true
	for i in 2:  # the page first, then the picture it is shown in
		await frames(1)
	await RenderingServer.frame_post_draw
	var view: Viewport = menu._viewport if root.disable_3d and not menu._full else root
	view.get_texture().get_image().save_png("%s/%s.png" % [out, name])
	RenderingServer.render_loop_enabled = false
	print("saved ", name)


func _pictures() -> void:
	RenderingServer.render_loop_enabled = false
	DirAccess.make_dir_recursive_absolute(dir.path_join("game"))
	for f in DirAccess.get_files_at(out.path_join("in")) if DirAccess.dir_exists_absolute(out.path_join("in")) else PackedStringArray():
		DirAccess.copy_absolute(out.path_join("in").path_join(f), dir.path_join("game").path_join(f))
	Wall.rescan()
	put(&"graphics_quality", 0)
	for size: Vector2i in [Vector2i(1280, 720), Vector2i(1920, 1080)]:
		root.size = size
		for full: bool in [false, true]:
			if OS.has_environment("ONLY") and OS.get_environment("ONLY") != "%s_%d" % ["full" if full else "phone", size.y]:
				continue
			put(&"normal_menu", full)
			await load_map()
			for x: Array in [["Back flip", 1], ["Back flip", 1], ["Kong vault", 1], ["Speed vault", 1], ["Speed vault", 1], ["Speed vault", 2], ["Roll", 1], ["Front flip", 1], ["Front flip - bail", 3]]:
				menu.book.add(x[0], x[1])
			menu.book.mark_read()
			for x: String in ["Barani", "Wall run", "Double back flip 360"]:
				menu.book.add(x, 1)
			menu.book._on_line(5240, ["Speed vault", "Kong vault", "Wall run", "Barani", "Roll"])
			menu.book._queue.clear()
			menu.book.top_speed = 8.7; menu.book.play_time = 5000.0
			await until(opened)
			var t := "%s_%d_" % ["full" if full else "phone", size.y]
			root.disable_3d = OS.has_environment("PAGES")
			await save(t + "00_start", 30)
			await key(KEY_ENTER); await until(closed); await frames(40)
			await key(KEY_ESCAPE); await until(opened)
			await save(t + "01_pause")
			# software rendering takes minutes per picture of the map: the pages alone, unless WORLD is set
			root.disable_3d = not OS.has_environment("WORLD")
			for i in range(1, PAGES.size() if not OS.has_environment("SHOTS") else 1):
				menu._push_page(PAGES[i]); await frames(4)
				if PAGES[i] == &"controls": menu._rows[3].grab_focus()
				await save(t + "%02d_%s" % [i + 1, PAGES[i]], 30)
				menu._go_back(); await frames(3)
			root.disable_3d = false
			await key(KEY_ESCAPE); await until(closed)
			if not full:
				put(&"player_model", 1); await frames(40)
				await key(KEY_ESCAPE); await until(opened)
				await save(t + "19_knight")
				await key(KEY_ESCAPE); await until(closed)
				put(&"player_model", 0); await frames(40)
			if full or size.y != 720 or OS.has_environment("PAGES"):
				continue
			put(&"phone_wallpaper", Wall.names()[0] if not Wall.names().is_empty() else "")
			await until(idle, 9000)
			player.set_marker(); await frames(40)
			# the flight, picture by picture
			await key(KEY_ESCAPE)
			for i in 6:
				RenderingServer.render_loop_enabled = true
				await RenderingServer.frame_post_draw
				root.get_texture().get_image().save_png("%s/flight_%d.png" % [out, i])
				await frames(3)
			await until(opened)
			await save(t + "20_wallpaper_marker")
			await key(KEY_ESCAPE); await until(closed); await frames(30)
			Input.action_press(&"jump"); await frames(10); Input.action_release(&"jump")
			await key(KEY_ESCAPE)
			await save(t + "21_air")
			await key(KEY_ESCAPE); await until(closed); await frames(60)
			player.trick_event.emit("Cork left", 1)
			await save(t + "22_message", 8)
