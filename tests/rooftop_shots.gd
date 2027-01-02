extends SceneTree
# Views of the skyscraper level: xvfb-run godot --rendering-method forward_plus -s res://tests/rooftop_shots.gd -- outdir [view ...]
const FRAMES := 5                   # a software renderer needs a minute for each
const V := {
	"start_left": [Vector3(0.4, 2.0, 9.0), Vector3(-10, 1.0, -7), 65],
	"start_right": [Vector3(0.0, 2.0, 9.0), Vector3(12, 1.8, -6), 65],
	"camp": [Vector3(-7.5, 1.7, -3.2), Vector3(-13, 0.9, -7.6), 65],
	"g_roof": [Vector3(-16.5, 7.3, -25.6), Vector3(10, 2.0, 5), 75],
	"f1_back": [Vector3(-31, 2.9, -9), Vector3(-24, 1.6, 6), 70],
	"city_n": [Vector3(2, 2.6, -36.5), Vector3(40, -30, -160), 65],
	"city_e": [Vector3(75, 5.1, 2), Vector3(300, -10, -120), 65],
	"start": [Vector3(0.9, 1.9, 9.6), Vector3(0, 1.1, -4), 70],
	"start_back": [Vector3(-3.0, 1.9, -10.5), Vector3(0.5, 1.0, 8), 72],
	"b_line": [Vector3(-12.8, 0.9, -21.6), Vector3(6, -0.4, -23.2), 65],
	"b_mural": [Vector3(3.0, 0.8, -17.0), Vector3(-2, 0.6, -27), 65],
	"b_west": [Vector3(15.5, 0.9, -34.2), Vector3(0, -0.2, -32.6), 65],
	"c_top": [Vector3(21.5, 3.5, -12), Vector3(40, 2.0, -28), 65],
	"bridge": [Vector3(40, 3.4, -18.5), Vector3(60, 1.0, -23), 65],
	"helipad": [Vector3(58.5, 4.2, -3.5), Vector3(68, 2.0, -17), 65],
	"d_bars": [Vector3(21.2, 0.4, 7.5), Vector3(27, 0.2, 24), 65],
	"crane": [Vector3(30.5, 1.2, 10.5), Vector3(46, 1.5, 13.5), 65],
	"e_terrace": [Vector3(-3, 2.6, 27), Vector3(12, 1.0, 35.5), 65],
	"wallrun": [Vector3(-7.0, 2.1, 27.4), Vector3(-22, 1.6, 26), 70],
	"crew": [Vector3(-29.4, 2.6, 29.8), Vector3(-21.2, 1.5, 32.6), 65],
	"f1_wall": [Vector3(-26, 2.8, 4), Vector3(-31, 2.9, -12), 65],
	"g_core": [Vector3(-23.2, 6.8, -15), Vector3(-34, 8.0, -29), 70],
	"down": [Vector3(3, 2.6, -36.6), Vector3(12, -60, -62), 75],
	"core_top": [Vector3(-38, 12.6, -30), Vector3(-30, 11, -34), 70],
	"quarter": [Vector3(-38.2, 2.7, 34.5), Vector3(-33, 1.4, 31), 65],
	"laundry": [Vector3(-7.0, 1.7, -5.0), Vector3(-8.6, 1.3, -7.7), 65],
	"over_all": [Vector3(-62, 46, 62), Vector3(10, -4, 0), 55],
	"over_east": [Vector3(98, 30, -62), Vector3(20, 0, 0), 55],
	"skyline": [Vector3(-38, 12.6, -30), Vector3(40, -8, 8), 70],
	"gallery": [Vector3(55.0, 0.0, -22.4), Vector3(47, -0.6, -23.2), 75],
}
var todo: Array = []
var map: Node3D
var cam: Camera3D
var out := "/tmp/rooftops"
var f := 0
func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	out = a[0]; todo = Array(a.slice(1)) if a.size() > 1 else V.keys()
	root.size = Vector2i(1120, 630)
	map = (load(OS.get_environment("ROOF_SCENE") if OS.has_environment("ROOF_SCENE") else "res://scenes/rooftops.tscn") as PackedScene).instantiate()
	for c in map.get_children():
		if c is CanvasLayer or c.name == "CameraRig": c.free()
	root.add_child.call_deferred(map)
	cam = Camera3D.new(); cam.far = 1600.0; cam.near = 0.05; cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	root.add_child.call_deferred(cam)
func _process(_dt: float) -> bool:
	f += 1
	if f < 4: return false
	if todo.is_empty(): quit(); return false
	var s := (f - 4) % FRAMES
	var v: Array = V[todo[0]]
	if s == 0:
		cam.current = true; cam.fov = v[2]; cam.look_at_from_position(v[0], v[1])
	elif s == FRAMES - 1:
		root.get_texture().get_image().save_jpg("%s/r_%s.jpg" % [out, todo[0]], 0.92)
		print("%-12s tris %d  draws %d  objects %d" % [todo[0], _info(RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME), _info(RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME), _info(RenderingServer.VIEWPORT_RENDER_INFO_OBJECTS_IN_FRAME)])
		todo.pop_front()
	return false
## only what the camera sees, without the shadow passes
func _info(what: int) -> int:
	return RenderingServer.viewport_get_render_info(root.get_viewport_rid(), RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE, what)
