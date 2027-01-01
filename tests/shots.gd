extends SceneTree
# Contact sheet of real gameplay: xvfb-run godot --rendering-driver opengl3 --fixed-fps 30 -s res://tests/shots.gd -- out.png scenario
var player: Player
var cam: Camera3D
var t := -0.6
var i := 0
var n := 0
var sheet: Image
var out := "/tmp/shots.png"
var sc := {}
var all := {
	"run": {"ev":[[0.0,"move_forward",1],[0.0,"sprint",1]], "at":[0.3,0.6,1.0,1.4,1.5,1.6,1.7,1.8,1.9,2.0,2.1,2.2]},
	"flip": {"ev":[[0.0,"move_forward",1],[0.0,"sprint",1],[1.2,"flip",1],[1.68,"flip",0]], "at":[1.17,1.24,1.3,1.37,1.44,1.5,1.57,1.64,1.7,1.77,1.84,1.95]},
	"vault": {"ev":[[0.0,"move_forward",1],[0.0,"hands",1]], "side":true, "at":[2.2,2.28,2.34,2.4,2.45,2.5,2.55,2.6,2.65,2.7,2.8,3.0], "box":[Vector3(0,0.5,-12), Vector3(6,1,1)]},
	"climb": {"ev":[[0.0,"move_forward",1],[1.45,"jump",1],[1.55,"jump",0],[1.45,"hands",1],[2.6,"jump",1],[2.7,"jump",0]], "at":[1.4,1.5,1.6,1.7,1.9,2.3,2.65,2.75,2.9,3.0,3.15,3.3], "box":[Vector3(0,1.25,-8.2), Vector3(6,2.5,3)]},
	"fight": {"ev":[[0.2,"blade",1],[0.25,"blade",0],[0.65,"blade",1],[0.7,"blade",0],[1.1,"blade",1],[1.2,"blade",0],[2.0,"kick",1],[2.1,"kick",0]], "at":[0.15,0.3,0.4,0.5,0.7,0.85,0.95,1.15,1.35,1.5,2.15,2.25]},
	"moves": {"ev":[[0.0,"move_forward",1],[0.0,"sprint",1],[1.0,"slide",1],[1.7,"slide",0],[2.0,"jump",1],[2.1,"jump",0],[2.1,"kick",1],[2.2,"kick",0],[2.6,"slide",1],[2.9,"slide",0]], "at":[1.1,1.3,1.5,1.8,2.1,2.25,2.4,2.55,2.75,2.9,3.05,3.3]},
	"wallrun": {"ev":[[0.0,"move_forward",1],[0.0,"sprint",1],[1.2,"jump",1],[1.3,"jump",0],[1.3,"hands",1],[2.1,"jump",1],[2.2,"jump",0]], "at":[1.3,1.4,1.5,1.6,1.7,1.8,1.9,2.0,2.1,2.15,2.25,2.4], "box":[Vector3(-1.1,2.5,-16), Vector3(1,5,30)]},
	"phone": {"ev":[], "at":[0.1,0.3,0.5,0.6,0.7,0.8,0.9,1.0,1.5,1.7,1.9,2.2], "phone":true},
}
func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	out = a[0]; sc = all[a[1]]
	var w := Node3D.new(); root.add_child.call_deferred(w)
	for b: Array in [[Vector3(0,-0.5,0), Vector3(200,1,200)]] + ([sc.box] if sc.has("box") else []):
		var s := StaticBody3D.new(); var c := CollisionShape3D.new(); var bs := BoxShape3D.new(); bs.size = b[1]; c.shape = bs; s.add_child(c)
		var m := MeshInstance3D.new(); var bm := BoxMesh.new(); bm.size = b[1]; m.mesh = bm; var mt := StandardMaterial3D.new(); mt.albedo_color = Color(0.3,0.32,0.35); mt.uv1_triplanar = true; bm.material = mt; s.add_child(m); s.position = b[0]; w.add_child(s)
	var l := DirectionalLight3D.new(); l.rotation_degrees = Vector3(-50, 40, 0); l.shadow_enabled = true; w.add_child(l)
	var e := WorldEnvironment.new(); var en := Environment.new(); en.background_mode = Environment.BG_COLOR; en.background_color = Color(0.72,0.8,0.9); en.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; en.ambient_light_color = Color.WHITE; en.ambient_light_energy = 0.35; e.environment = en; w.add_child(e)
	player = (load("res://scenes/player.tscn") as PackedScene).instantiate(); w.add_child(player)
	cam = Camera3D.new(); cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; cam.fov = 40; w.add_child(cam); cam.current = true
	root.msaa_3d = Viewport.MSAA_DISABLED
	sheet = Image.create_empty(480 * 4, 420 * 3, false, Image.FORMAT_RGB8)
func _process(dt: float) -> bool:
	t += dt
	RenderingServer.render_loop_enabled = n > 0 and t < sc.at[n - 1] + 0.1 or n < sc.at.size() and t > sc.at[n] - 0.1
	while i < sc.ev.size() and sc.ev[i][0] <= t:
		if sc.ev[i][2] > 0: Input.action_press(sc.ev[i][1])
		else: Input.action_release(sc.ev[i][1])
		i += 1
	if sc.has("phone"):
		if t > 0.0 and t < 0.05: player.set_phone(true)
		if t > 1.4 and player.phone_state == Player.Ph.HOLD: player.set_phone(false)
	var c := player.get_global_transform_interpolated().origin + Vector3(0, 0.95, 0)
	cam.look_at_from_position(c + Vector3(-2.9 if sc.has("side") else 2.9, 0.5, 1.3 if not sc.has("phone") else -2.6), c)
	if n < sc.at.size() and t >= sc.at[n]:
		_grab(n); n += 1
	if n >= sc.at.size() and t > sc.at[-1] + 0.2:
		sheet.save_png(out); quit()
	return false
func _grab(k: int) -> void:
	await RenderingServer.frame_post_draw
	var im := root.get_texture().get_image(); im.convert(Image.FORMAT_RGB8)
	var h := im.get_height(); var wd := int(h * 480.0 / 420.0); im = im.get_region(Rect2i((im.get_width() - wd) / 2, 0, wd, h)); im.resize(480, 420, Image.INTERPOLATE_LANCZOS)
	sheet.blit_rect(im, Rect2i(0, 0, 480, 420), Vector2i((k % 4) * 480, (k / 4) * 420))
