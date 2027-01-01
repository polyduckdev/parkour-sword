extends SceneTree
# Contact sheets of falls: xvfb-run -a godot --rendering-driver opengl3 --fixed-fps 30 --path . -s res://tests/ragdoll_shots.gd -- out_dir [scenario ...]
# 20 pictures per fall, 0.1 s apart, starting just before the impact.
var player: Player
var cam: Camera3D
var w: Node3D
var sheet: Image
var names: Array = []
var out := "/tmp/ragdoll"
var k := -1
var n := 0
var t := 0.0
var hit := -1.0
var wait := 0
var extra: Node3D
var focus := Vector3.ZERO
const COLS := 5
const ROWS := 4
const W := 480
const H := 400
const STEP := [0,1,2,3,4,5,6,8,10,12,15,18,22,26,30,34,38,42,46,52]
# height, flip kind, start angle (deg), power, velocity, tuck, box [pos, size] or node
var all := {
	"front3": {"h":3.0, "kind":"front", "a":60.0, "L":1.6, "v":Vector3(0,0,-3)},
	"back3": {"h":3.0, "kind":"back", "a":70.0, "L":1.6, "v":Vector3(0,0,1)},
	"side3": {"h":3.0, "kind":"side_l", "a":60.0, "L":1.6, "v":Vector3(0,0,-2)},
	"front1": {"h":1.0, "kind":"front", "a":100.0, "L":1.2, "v":Vector3(0,0,-4)},
	"back5": {"h":5.0, "kind":"back", "a":110.0, "L":0.6, "v":Vector3(0,0,2)},
	"sprint": {"h":1.3, "kind":"front", "a":90.0, "L":2.2, "v":Vector3(0,1,-9)},
	"wall": {"h":2.0, "kind":"front", "a":30.0, "L":1.4, "v":Vector3(0,0.5,-6), "box":[Vector3(0,2.5,-3.2), Vector3(6,5,1)]},
	"stairs": {"h":3.2, "kind":"front", "a":70.0, "L":1.4, "v":Vector3(0,0,-3), "stairs":true},
	"dummy": {"h":2.6, "kind":"front", "a":60.0, "L":1.6, "v":Vector3(0,0,-2.5), "node":"res://scenes/dummy.tscn", "npos":Vector3(0,0,-1.9)},
	"feet": {"h":6.5, "kind":"", "a":0.0, "L":0.0, "v":Vector3(0,0,-4)},
	"sword": {"h":3.0, "kind":"back", "a":70.0, "L":1.6, "v":Vector3(0,0,1), "sword":true},
}
func _box(p: Vector3, size: Vector3, to: Node3D) -> void:
	var s := StaticBody3D.new(); var c := CollisionShape3D.new(); var bs := BoxShape3D.new(); bs.size = size; c.shape = bs; s.add_child(c)
	var m := MeshInstance3D.new(); var bm := BoxMesh.new(); bm.size = size; m.mesh = bm; var mt := StandardMaterial3D.new(); mt.albedo_color = Color(0.33,0.36,0.4); bm.material = mt; s.add_child(m); s.position = p; to.add_child(s)
func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	out = a[0]; names = a.slice(1) if a.size() > 1 else all.keys()
	w = Node3D.new(); root.add_child.call_deferred(w)
	_box(Vector3(0,-0.5,0), Vector3(200,1,200), w)
	var l := DirectionalLight3D.new(); l.rotation_degrees = Vector3(-50, 40, 0); l.shadow_enabled = true; w.add_child(l)
	var e := WorldEnvironment.new(); var en := Environment.new(); en.background_mode = Environment.BG_COLOR; en.background_color = Color(0.72,0.8,0.9); en.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR; en.ambient_light_color = Color.WHITE; en.ambient_light_energy = 0.5; e.environment = en; w.add_child(e)
	player = (load("res://scenes/player.tscn") as PackedScene).instantiate(); w.add_child(player)
	player.landed.connect(func(_i: float, _k: StringName) -> void: if hit < 0.0: hit = 0.0)
	cam = Camera3D.new(); cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; cam.fov = 38; w.add_child(cam); cam.current = true
func _next() -> void:
	k += 1
	if k >= names.size(): quit(); return
	var s: Dictionary = all[names[k]]
	if extra != null: extra.free()
	extra = Node3D.new(); w.add_child(extra)
	if s.has("box"): _box(s.box[0], s.box[1], extra)
	if s.has("stairs"):
		for i in 8: _box(Vector3(0, 0.1 + 0.09 * (8 - i) - 0.1, -0.9 - i * 0.32), Vector3(3, 0.18 * (8 - i), 0.32), extra)
	if s.has("node"):
		var nd := (load(s.node) as PackedScene).instantiate() as Node3D; nd.position = s.npos; extra.add_child(nd)
	sheet = Image.create_empty(W * COLS, H * ROWS, false, Image.FORMAT_RGB8)
	n = 0; t = 0.0; hit = -1.0; wait = 0
	player._teleport(Vector3(0, s.h, 0), Vector3(0, 0, -1))
	player._enter_air(false)
	player.health = 100.0
	player._air_time = 1.0
	player.velocity = s.v
	player.weapon_drawn = s.has("sword"); player._sheath_timer = 9.0
	if s.kind != "":
		player._start_flip(1.0, StringName(s.kind)); player.flip_angle = deg_to_rad(s.a); player.flip_L = s.L
	player.tuck = s.get("tuck", 0.0)
	if s.has("tuck"): Input.action_press("flip")
	else: Input.action_release("flip")
	focus = player.global_position + Vector3(0, 0.9, 0)
func _process(dt: float) -> bool:
	if k < 0:
		RenderingServer.render_loop_enabled = false
		t += dt
		if t > 0.5: _next()
		return false
	if k >= names.size(): return true
	t += dt
	var sk: Skeleton3D = player.visual.skeleton
	var rd = player.visual.ragdoll
	var c := player.get_global_transform_interpolated().origin + Vector3(0, 0.55, 0)
	focus = c if player.airborne else focus.lerp(c, 0.25)
	cam.look_at_from_position(focus + Vector3(3.3, 1.1, 1.0), focus)
	# software rendering is slow: draw only the frames that are kept
	RenderingServer.render_loop_enabled = hit >= 0.0 and n < STEP.size() and wait == STEP[n]
	if hit >= 0.0:
		if n < STEP.size() and wait == STEP[n]: _grab(n, "%s %.2f %s%s" % [names[k], wait / 30.0, player.state_name, " back" if rd.supine and rd.mode == 2 else ""]); n += 1
		wait += 1
		if n >= STEP.size() and wait > STEP[-1] + 3:
			sheet.save_png("%s/%s.png" % [out, names[k]]); _next()
	elif t > 4.0:
		print("no impact in ", names[k]); _next()
	return false
func _grab(i: int, text: String) -> void:
	await RenderingServer.frame_post_draw
	var im := root.get_texture().get_image(); im.convert(Image.FORMAT_RGB8)
	var h := im.get_height(); var wd := int(h * float(W) / H); im = im.get_region(Rect2i((im.get_width() - wd) / 2, 0, wd, h)); im.resize(W, H, Image.INTERPOLATE_LANCZOS)
	sheet.blit_rect(im, Rect2i(0, 0, W, H), Vector2i((i % COLS) * W, (i / COLS) * H))
	if i == 0 or i > 9: print(text, " hip=", player.visual.ragdoll.hips_position().snappedf(0.01), " pos=", player.global_position.snappedf(0.01), " v=", snappedf(player.velocity.length(), 0.01))
