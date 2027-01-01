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
const DROP_AT := [0.65,0.75,0.85,0.9,0.95,1.0,1.05,1.1,1.15,1.2,1.25,1.3,1.4,1.5,1.65,1.9]
var all := {
	"run": {"ev":[[0.0,"move_forward",1],[0.0,"sprint",1]], "at":[0.3,0.6,1.0,1.4,1.5,1.6,1.7,1.8,1.9,2.0,2.1,2.2]},
	"flip": {"ev":[[0.0,"move_forward",1],[0.0,"sprint",1],[1.2,"flip",1],[1.68,"flip",0]], "at":[1.17,1.24,1.3,1.37,1.44,1.5,1.57,1.64,1.7,1.77,1.84,1.95]},
	"vault": {"ev":[[0.0,"move_forward",1],[0.0,"hands",1]], "side":true, "at":[2.2,2.28,2.34,2.4,2.45,2.5,2.55,2.6,2.65,2.7,2.8,3.0], "box":[Vector3(0,0.5,-12), Vector3(6,1,1)]},
	"climb": {"ev":[[0.0,"move_forward",1],[1.45,"jump",1],[1.55,"jump",0],[1.45,"hands",1],[2.6,"jump",1],[2.7,"jump",0]], "at":[1.4,1.5,1.6,1.7,1.9,2.3,2.65,2.75,2.9,3.0,3.15,3.3], "box":[Vector3(0,1.25,-8.2), Vector3(6,2.5,3)]},
	"fight": {"ev":[[0.2,"blade",1],[0.25,"blade",0],[0.65,"blade",1],[0.7,"blade",0],[1.1,"blade",1],[1.2,"blade",0],[2.0,"kick",1],[2.1,"kick",0]], "at":[0.15,0.3,0.4,0.5,0.7,0.85,0.95,1.15,1.35,1.5,2.15,2.25]},
	"moves": {"ev":[[0.0,"move_forward",1],[0.0,"sprint",1],[1.0,"slide",1],[1.7,"slide",0],[2.0,"jump",1],[2.1,"jump",0],[2.1,"kick",1],[2.2,"kick",0],[2.6,"slide",1],[2.9,"slide",0]], "at":[1.1,1.3,1.5,1.8,2.1,2.25,2.4,2.55,2.75,2.9,3.05,3.3]},
	"wallrun": {"ev":[[0.0,"move_forward",1],[0.0,"sprint",1],[1.2,"jump",1],[1.3,"jump",0],[1.3,"hands",1],[2.1,"jump",1],[2.2,"jump",0]], "at":[1.3,1.4,1.5,1.6,1.7,1.8,1.9,2.0,2.1,2.15,2.25,2.4], "box":[Vector3(-1.1,2.5,-16), Vector3(1,5,30)]},
	"bar": {"node":"res://scenes/swing_bar.tscn", "npos":Vector3(0,0,-7), "side":true, "bot":"bar", "ev":[[0.0,"move_forward",1],[1.45,"jump",1],[1.55,"jump",0],[1.5,"hands",1]], "at":[1.55,1.7,1.8,1.9,2.05,2.2,2.35,2.5,2.7,2.9,3.1,3.3,3.5,3.7,3.9,4.1]},
	"float": {"ev":[[0.0,"move_forward",1],[1.5,"move_forward",0]], "side":true, "back":true, "at":[0.02,0.3,0.6,0.9,1.2,1.45,1.55,1.7,1.9,2.2,2.5,2.8,3.0,3.2,3.4,3.6]},
	"chain": {"ev":[[0.2,"blade",1],[0.25,"blade",0],[0.45,"blade",1],[0.5,"blade",0],[0.8,"blade",1],[0.85,"blade",0],[1.1,"blade",1],[1.15,"blade",0],[1.4,"blade",1],[1.45,"blade",0],[1.8,"blade",1],[1.85,"blade",0],[2.15,"blade",1],[2.2,"blade",0]], "at":[0.1,0.25,0.32,0.4,0.5,0.65,0.8,0.95,1.1,1.25,1.45,1.6,1.8,2.0,2.3,2.5]},
	"spin": {"ev":[[0.0,"move_forward",1],[0.8,"twist_left",1],[1.0,"twist_left",0],[1.9,"jump",1],[2.0,"jump",0],[2.0,"twist_left",1],[2.45,"twist_left",0]], "side":true, "at":[0.8,0.87,0.93,1.0,1.07,1.13,1.2,1.3,1.95,2.05,2.12,2.2,2.3,2.4,2.5,2.7]},
	"stab": {"node":"res://scenes/dummy.tscn", "npos":Vector3(0,0,-4.2), "up":3.0, "side":true, "bot":"blade", "box":[Vector3(0,1.5,0), Vector3(3,3,3)], "ev":[[0.0,"move_forward",1]], "at":DROP_AT},
	"stomp": {"node":"res://scenes/dummy.tscn", "npos":Vector3(0,0,-4.2), "up":3.0, "side":true, "bot":"kick", "box":[Vector3(0,1.5,0), Vector3(3,3,3)], "ev":[[0.0,"move_forward",1]], "at":DROP_AT},
	"heel": {"node":"res://scenes/dummy.tscn", "npos":Vector3(0,0,-5.2), "up":3.0, "side":true, "bot":"heel", "box":[Vector3(0,1.5,0), Vector3(3,3,3)], "ev":[[0.0,"move_forward",1],[0.55,"flip",1],[0.75,"flip",0]], "at":DROP_AT},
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
	if sc.has("up"): player.position.y = sc.up
	if sc.has("node"):
		var nd := (load(sc.node) as PackedScene).instantiate() as Node3D; nd.position = sc.npos; w.add_child(nd)
	cam = Camera3D.new(); cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; cam.fov = 40; w.add_child(cam); cam.current = true
	root.msaa_3d = Viewport.MSAA_DISABLED
	sheet = Image.create_empty(480 * 4, 420 * 4, false, Image.FORMAT_RGB8)
func _process(dt: float) -> bool:
	t += dt
	RenderingServer.render_loop_enabled = n > 0 and t < sc.at[n - 1] + 0.1 or n < sc.at.size() and t > sc.at[n] - 0.1
	while i < sc.ev.size() and sc.ev[i][0] <= t:
		if sc.ev[i][2] > 0: Input.action_press(sc.ev[i][1])
		else: Input.action_release(sc.ev[i][1])
		i += 1
	if sc.has("bot"):
		if player.state == Player.St.SWING:
			Input.action_release("move_back"); Input.action_release("move_forward")
			Input.action_press("move_forward" if player.swing_vel > 0.0 else "move_back")
			if t > 3.0 and player.swing_vel > 3.0 and player.swing_angle > 0.75: Input.action_press("flip")
		elif player.drop_target != null and player.drop_move == &"" and (sc.bot != "heel" or player.flip_angle > 2.2):
			Input.action_press("blade" if sc.bot == "blade" else "kick")
		if sc.bot != "bar" and player.state == Player.St.FINISH: Input.action_release("move_forward")
	if sc.has("phone"):
		if t > 0.0 and t < 0.05: player.set_phone(true)
		if t > 1.4 and player.phone_state == Player.Ph.HOLD: player.set_phone(false)
	var c := player.get_global_transform_interpolated().origin + Vector3(0, 0.95, 0)
	cam.look_at_from_position(c + Vector3(-2.9 if sc.has("side") else 2.9, 0.5, (1.3 if not sc.has("phone") else -2.6) if not sc.has("back") else 2.2), c)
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
