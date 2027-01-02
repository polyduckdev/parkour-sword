extends CanvasLayer
## Measures the game on this computer. Start:  ParkourSword.exe --benchmark      (or  godot --path . -- --benchmark)
## Flies the same path through the level once per quality level, without limits (no V-Sync, no FPS limit, no automatic
## resolution), and writes average, 1 % low and minimum on the screen and to benchmark.txt next to the game (if that folder
## is write protected, or from the editor: to user://benchmark.txt).
## More options (after " -- "): --benchmark-level=res://...tscn  --benchmark-seconds=20  --benchmark-quality=0,2  --benchmark-quit

const LEVELS: PackedStringArray = ["res://scenes/rooftops.tscn", "res://scenes/test_map.tscn"]
const NAMES: PackedStringArray = ["Low", "Medium", "High", "Ultra"]
const FILE := "benchmark.txt"
## Frames before the clock starts: shaders are built and reflections drawn in them.
const WARMUP_FRAMES := 90
## Camera paths: eye, then the point it looks at. Through the level as the player would see it, including long views.
const PATHS := {
	"rooftops": [
		[Vector3(0.5, 2.1, 10), Vector3(0, 1.3, 0)], [Vector3(-7, 2.0, 3), Vector3(-9, 1.2, -9)], [Vector3(-2, 1.9, -9), Vector3(0, 0.4, -22)],
		[Vector3(-6, 2.3, -19.5), Vector3(2, 1.0, -27)], [Vector3(8, 1.2, -21), Vector3(14, 0.4, -30)], [Vector3(18, 2.4, -17), Vector3(30, 2.0, -24)],
		[Vector3(27, 3.4, -18), Vector3(40, 1.5, -24)], [Vector3(41, 6.0, -12), Vector3(20, -6.0, 10)], [Vector3(33, 2.0, 0), Vector3(30, -1.0, 15)],
		[Vector3(25, 1.0, 13), Vector3(25, 0.5, 25)], [Vector3(14, 3.0, 24), Vector3(8, 1.2, 34)], [Vector3(-3, 3.2, 31), Vector3(-20, 2.0, 30)],
		[Vector3(-25, 2.8, 26), Vector3(-21, 1.8, 32)], [Vector3(-29, 2.9, 12), Vector3(-30, 1.8, -4)], [Vector3(-27, 3.4, -6), Vector3(-34, 6.0, -25)],
		[Vector3(-20, 14, -8), Vector3(20, 0, 0)], [Vector3(4, 9, 22), Vector3(20, 0, -20)],
	],
	"test_map": [
		[Vector3(2.5, 2.2, 6), Vector3(0, 1.2, -8)], [Vector3(-1, 1.9, 12), Vector3(0, 1.3, 26)], [Vector3(-2.2, 1.7, 22.5), Vector3(-1.2, 1.5, 27)],
		[Vector3(-2.4, 1.7, 28.2), Vector3(3, 1.2, 31.5)], [Vector3(8, 3, 22), Vector3(20, 1.5, 27)], [Vector3(27, 5.6, -10), Vector3(34, 1.5, -30)],
		[Vector3(-12, 2.2, -12), Vector3(-5, 2.0, -35)], [Vector3(-20, 6, 20), Vector3(5, 1, -5)],
	],
}

var _label: Label
var _cam: Camera3D
var _report: PackedStringArray = []
var _done := false


static func wanted() -> bool:
	return "--benchmark" in OS.get_cmdline_args() or "--benchmark" in OS.get_cmdline_user_args()


static func _option(name: String, fallback: String) -> String:
	for a in OS.get_cmdline_args() + OS.get_cmdline_user_args():
		if a.begins_with(name + "="):
			return a.get_slice("=", 1)
	return fallback


func _ready() -> void:
	name = &"Benchmark"
	layer = 100
	process_mode = Node.PROCESS_MODE_ALWAYS
	_label = Label.new()
	_label.position = Vector2(40, 30)
	_label.add_theme_font_size_override(&"font_size", 22)
	_label.add_theme_color_override(&"font_outline_color", Color(0, 0, 0, 0.85))
	_label.add_theme_constant_override(&"outline_size", 8)
	add_child(_label)
	_run.call_deferred()


func _input(event: InputEvent) -> void:
	get_viewport().set_input_as_handled()
	if event is InputEventKey or event is InputEventJoypadButton or event is InputEventMouseButton:
		if event.pressed and (_done or (event is InputEventKey and event.keycode == KEY_ESCAPE)):
			if _from_menu():
				OS.set_restart_on_exit(true, OS.get_cmdline_args())
			get_tree().quit()


## Started from the phone menu: the normal game starts again at the end.
static func _from_menu() -> bool:
	return "--benchmark-return" in OS.get_cmdline_user_args()


func _run() -> void:
	var tree := get_tree()
	var level := _option("--benchmark-level", "")
	if level == "":
		level = LEVELS[0] if ResourceLoader.exists(LEVELS[0]) else LEVELS[1]
	_label.text = "Benchmark: loading ..."
	await tree.process_frame
	await tree.process_frame
	if tree.current_scene != null:
		tree.current_scene.free()
	tree.paused = false
	var t0 := Time.get_ticks_msec()
	var scene := (load(level) as PackedScene).instantiate()
	# the phone menu would pause the game; the player stays: he is part of the cost
	for c in scene.get_children():
		if c is CanvasLayer or c.scene_file_path.ends_with("camera_rig.tscn"):
			c.free()
	tree.root.add_child(scene)
	tree.current_scene = scene
	_cam = Camera3D.new()
	_cam.fov = 75.0
	_cam.far = 2000.0
	_cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	tree.root.add_child(_cam)
	_cam.make_current()
	var load_s := (Time.get_ticks_msec() - t0) / 1000.0
	print("Benchmark: %s loaded in %.1f s" % [level, load_s])

	var graphics := get_parent()
	graphics.dynamic_allowed = false
	graphics.apply_dynamic()
	Engine.max_fps = 0
	if DisplayServer.get_name() != "headless":
		DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	RenderingServer.viewport_set_measure_render_time(tree.root.get_viewport_rid(), true)
	var was: int = Settings.graphics_quality
	Settings._loading = true  # the levels tried here are never written to the player's settings, not even after Esc
	var size := tree.root.size
	_report = [
		"Parkour Sword benchmark, %s" % Time.get_datetime_string_from_system(false, true),
		"GPU: %s (%s), %s" % [RenderingServer.get_video_adapter_name(), RenderingServer.get_video_adapter_vendor(), RenderingServer.get_video_adapter_api_version()],
		"CPU: %s, %d threads" % [OS.get_processor_name(), OS.get_processor_count()],
		"Resolution: %d x %d, render scale %d %%   Level: %s, loaded in %.1f s" % [size.x, size.y, roundi(Settings.render_scale * 100.0), level.get_file().get_basename(), load_s],
		"",
		"%-8s %8s %8s %8s %9s %9s %9s %8s" % ["Quality", "average", "1% low", "minimum", "GPU ms", "CPU ms", "triangles", "draws"],
	]
	var results := {}
	for q in _option("--benchmark-quality", "0,1,2,3").split_floats(","):
		results[int(q)] = await _measure(int(q), PATHS.get(level.get_file().get_basename(), PATHS.test_map), float(_option("--benchmark-seconds", "20")))
	Settings.graphics_quality = was
	Settings._loading = false
	_report.append("")
	_report.append("Video memory: %.0f MB (textures %.0f MB)" % [Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED) / 1048576.0, Performance.get_monitor(Performance.RENDER_TEXTURE_MEM_USED) / 1048576.0])
	_report.append_array(_advice(results))
	var text := "\n".join(_report)
	var saved := _save(text)
	print(text)
	print("Saved: ", saved)
	var panel := ColorRect.new()
	panel.color = Color(0.03, 0.03, 0.04, 0.88)
	panel.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(panel)
	move_child(panel, 0)
	var mono := SystemFont.new()
	mono.font_names = ["Consolas", "DejaVu Sans Mono", "monospace"]
	_label.add_theme_font_override(&"font", mono)
	_label.add_theme_font_size_override(&"font_size", 20)
	_label.text = text + "\n\nSaved: %s\nPress any key to %s" % [saved, "go back to the game" if _from_menu() else "quit"]
	_done = true
	if "--benchmark-quit" in OS.get_cmdline_args() + OS.get_cmdline_user_args():
		for i in 3:
			await tree.process_frame
		tree.quit()


## Windows line ends, so that every editor shows it well. Returns where the file is.
func _save(text: String) -> String:
	var folders: PackedStringArray = [OS.get_user_data_dir()]
	if OS.has_feature("template"):
		folders.insert(0, OS.get_executable_path().get_base_dir())
	for folder in folders:
		var f := FileAccess.open(folder.path_join(FILE), FileAccess.WRITE)
		if f != null:
			f.store_string((text + "\n").replace("\n", "\r\n"))
			f.close()
			return folder.path_join(FILE)
	return "nowhere, no folder can be written"


func _measure(q: int, path: Array, seconds: float) -> Dictionary:
	var tree := get_tree()
	Settings.graphics_quality = q
	# look at every part of the path once, so that no shader is built while the clock runs
	for i in WARMUP_FRAMES:
		_label.text = "Benchmark: preparing %s ..." % NAMES[q]
		_fly(path, float(i) / WARMUP_FRAMES)
		await tree.process_frame
	var ms := PackedFloat32Array()
	var gpu := 0.0
	var cpu := 0.0
	var tris := 0.0
	var draws := 0.0
	var start := Time.get_ticks_usec()
	var last := start
	var vp := tree.root.get_viewport_rid()
	var shown := 0
	while last - start < seconds * 1e6:
		_fly(path, (last - start) / (seconds * 1e6))
		if last - shown > 500_000:
			shown = last
			_label.text = "Benchmark: %s  %d s" % [NAMES[q], ceili(seconds - (last - start) / 1e6)]
		await tree.process_frame
		var now := Time.get_ticks_usec()
		ms.append((now - last) / 1000.0)
		last = now
		gpu += RenderingServer.viewport_get_measured_render_time_gpu(vp)
		cpu += (Performance.get_monitor(Performance.TIME_PROCESS) + Performance.get_monitor(Performance.TIME_PHYSICS_PROCESS)) * 1000.0 \
				+ RenderingServer.viewport_get_measured_render_time_cpu(vp) + RenderingServer.get_frame_setup_time_cpu()
		tris += Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)
		draws += Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)
	var r := stats(ms)
	var n := float(ms.size())
	_report.append("%-8s %8.1f %8.1f %8.1f %9.2f %9.2f %8dk %8d" % [NAMES[q], r.average, r.low, r.minimum, gpu / n, cpu / n, roundi(tris / n / 1000.0), roundi(draws / n)])
	print(_report[-1])
	return r


## average = frames / time, low = average of the slowest 1 % of the frames, minimum = the slowest one (all in FPS)
static func stats(ms: PackedFloat32Array) -> Dictionary:
	if ms.is_empty():
		return {"average": 0.0, "low": 0.0, "minimum": 0.0}
	var s := ms.duplicate()
	s.sort()
	s.reverse()
	var sum := 0.0
	for v in s:
		sum += v
	var n := maxi(1, s.size() / 100)
	var worst := 0.0
	for i in n:
		worst += s[i]
	return {"average": 1000.0 * s.size() / sum, "low": 1000.0 * n / worst, "minimum": 1000.0 / s[0]}


static func _advice(results: Dictionary) -> PackedStringArray:
	var for144 := -1
	var for60 := -1
	for q: int in results:
		if results[q].average >= 144.0 and results[q].low >= 60.0:
			for144 = maxi(for144, q)
		if results[q].low >= 60.0:
			for60 = maxi(for60, q)
	return [
		"For 144 FPS: %s" % (NAMES[for144] if for144 >= 0 else "no level reached it here; Low with Render scale 70 % comes closest"),
		"Never under 60 FPS: %s" % (NAMES[for60] if for60 >= 0 else "no level reached it here; Low with Dynamic resolution 60 FPS comes closest"),
	]


func _fly(path: Array, t: float) -> void:
	var f := clampf(t, 0.0, 0.9999) * (path.size() - 1)
	var i := int(f)
	f -= i
	var k: Array = [path[maxi(i - 1, 0)], path[i], path[i + 1], path[mini(i + 2, path.size() - 1)]]
	var eye: Vector3 = k[1][0].cubic_interpolate(k[2][0], k[0][0], k[3][0], f)
	var aim: Vector3 = k[1][1].cubic_interpolate(k[2][1], k[0][1], k[3][1], f)
	_cam.look_at_from_position(eye, aim)
	if not _cam.current:
		_cam.make_current()
