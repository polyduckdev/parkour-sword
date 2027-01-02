extends SceneTree
# Pictures of surfaces near and far, and a shimmer check: the same view four times, turned by a part of a pixel each time.
# godot --rendering-method forward_plus -s res://tests/material_shots.gd -- outdir level names|all quality [--full-graphics]
# level: rooftops, test_map or player (close-ups of both characters and the swords). Pictures: <name>_0.png .. _3.png;
# tests/material_shots.py makes the report out of them.
const V := {
	"rooftops": {
		"spawn": [Vector3(1.0, 2.2, 9.6), Vector3(0, 1.0, -4), 75], "paver": [Vector3(0.5, 0.55, 4.2), Vector3(0.1, 0.0, 2.2), 60],
		"bitumen": [Vector3(-12.6, 0.7, 3.0), Vector3(-13.4, 0, 0.9), 60], "gravel": [Vector3(7.5, -0.35, -18.3), Vector3(6.6, -1.0, -19.8), 60],
		"panel": [Vector3(-1.9, 0.9, -25.2), Vector3(-2.6, 0.6, -26.5), 60], "duct": [Vector3(0.2, 0.9, -20.6), Vector3(1.9, -0.4, -23), 60],
		"facade": [Vector3(8, 1.9, -11.0), Vector3(30, -10, -30), 65], "glass": [Vector3(19, 3.2, -16.5), Vector3(32, -3.0, -10), 70],
		"deck": [Vector3(12, 2.0, 31.0), Vector3(8, 0.9, 35.5), 65], "crew": [Vector3(-26.5, 2.9, 28.0), Vector3(-20.8, 1.6, 32), 70],
		"over": [Vector3(-20, 14, -8), Vector3(20, 0, 0), 75], "heli": [Vector3(59, 3.4, -5), Vector3(68, 2.0, -16), 70]},
	"test_map": {
		"yard": [Vector3(2.5, 2.2, 6), Vector3(0, 1.2, -8), 75], "floor": [Vector3(2.5, 0.6, 6), Vector3(1.8, 0, 4.4), 60],
		"front": [Vector3(-1, 1.9, 17), Vector3(0, 1.3, 26), 65], "house": [Vector3(-2.2, 1.7, 22.5), Vector3(-1.2, 1.5, 27), 65],
		"inside": [Vector3(-2.4, 1.7, 28.2), Vector3(3, 1.2, 31.5), 70], "walls": [Vector3(27, 5.6, -10), Vector3(34, 1.5, -30), 70],
		"over": [Vector3(-20, 6, 20), Vector3(5, 1, -5), 75], "wall": [Vector3(-10.5, 1.5, -12), Vector3(-8, 1.2, -16), 60]},
	"player": {"hoodie": [], "hoodie_near": [], "knight": [], "knight_near": [], "sword": []},
}
var out := ""
var level := ""
var todo: Array = []
var quality := 2
var cam: Camera3D
var map: Node


func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	out = a[0]; level = a[1]; todo = V[level].keys() if a[2] == "all" else Array(a[2].split(",")); quality = int(a[3])
	map = (load("res://scenes/%s.tscn" % ("test_map" if level == "player" else level)) as PackedScene).instantiate()
	for c in map.get_children():
		if c is CanvasLayer or c.scene_file_path.ends_with("camera_rig.tscn") or (c.name == &"Player" and level != "player"):
			c.free()
	root.add_child.call_deferred(map)
	root.size = Vector2i(1280, 720)
	cam = Camera3D.new(); cam.near = 0.03; cam.far = 2000
	cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	root.add_child.call_deferred(cam)
	RenderingServer.render_loop_enabled = false
	_go.call_deferred()


func _go() -> void:
	for i in 10:
		await physics_frame
	var s := root.get_node("Settings")
	s._loading = true  # nothing is saved
	s.graphics_quality = quality
	cam.make_current()
	RenderingServer.render_loop_enabled = true
	if "--full-graphics" in OS.get_cmdline_user_args():
		cam.look_at_from_position(Vector3(-20, 14, -8), Vector3(20, 0, 0)); cam.fov = 120
		root.size = Vector2i(320, 180)
		for i in 110:  # reflection probes are drawn one side per frame
			await process_frame
		root.size = Vector2i(1280, 720)
	for n: String in todo:
		var v: Array = V[level][n] if level != "player" else await _pose(n)
		cam.make_current(); cam.fov = v[2]
		cam.look_at_from_position(v[0], v[1])
		var look := root.get_node("CameraLook")
		look._last = cam.global_basis.orthonormalized()  # a cut, no shutter blur
		look._pan = Vector2.ZERO
		var b := cam.basis
		var pixel := deg_to_rad(v[2]) / 720.0
		for k in 4:
			cam.basis = b * Basis.from_euler(Vector3([0.0, 0.5, 0.25, 0.75][k], [0.0, 0.25, 0.75, 0.5][k], 0.0) * pixel)
			for i in (3 if k == 0 else 1):
				await process_frame
			await RenderingServer.frame_post_draw
			root.get_texture().get_image().save_png("%s/%s_%s_q%d_%d.png" % [out, level, n, quality, k])
		print("shot %s q%d  draws %d  triangles %d  video memory %d MB" % [n, quality, Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME),
				Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME), Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED) / 1048576.0])
	quit()


## Close-ups: the character stands still in the yard.
func _pose(n: String) -> Array:
	var p: Player = get_first_node_in_group(&"player")
	var st := root.get_node("Settings")
	st.player_model = 0 if n.begins_with("hoodie") else 1
	st.sword_carry = 0
	for i in 50:
		await physics_frame
	var at := p.global_position
	var f := p.heading
	var side := f.cross(Vector3.UP)
	match n:
		"hoodie", "knight": return [at + f * 2.4 + side * 0.7 + Vector3.UP * 1.3, at + Vector3.UP * 0.95, 50]
		"hoodie_near", "knight_near": return [at + f * 0.75 + side * 0.25 + Vector3.UP * 1.45, at + Vector3.UP * 1.3, 50]
	return [at - f * 1.0 - side * 0.5 + Vector3.UP * 1.5, at - f * 0.24 + Vector3.UP * 1.3, 50]
