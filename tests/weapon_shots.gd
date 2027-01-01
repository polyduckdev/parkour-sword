extends SceneTree
# Every weapon sheathed and drawn: -- out.png
var p: Player
var cam: Camera3D
var t := 0.0
var k := 0
var f := 0
var sheet: Image
func _initialize() -> void:
	var map := (load("res://scenes/test_map.tscn") as PackedScene).instantiate()
	for c in map.get_children():
		if c is CanvasLayer or c.name == "CameraRig" or String(c.name).to_upper() == "HUD": c.free()
	root.add_child.call_deferred(map); root.msaa_3d = Viewport.MSAA_DISABLED
	cam = Camera3D.new(); cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF; cam.fov = 38; root.add_child.call_deferred(cam)
func _process(dt: float) -> bool:
	t += dt
	if p == null: p = get_first_node_in_group(&"player") as Player; return false
	if t < 0.6: return false
	cam.current = true
	var v: PlayerVisual = p.visual
	var w := v.available_weapons()
	if sheet == null: sheet = Image.create_empty(420 * w.size(), 840, false, Image.FORMAT_RGB8)
	var drawn := k % 2
	f += 1
	RenderingServer.render_loop_enabled = f > 36
	p.weapon_name = w[k / 2]; p.weapon_drawn = drawn == 1; p._sheath_timer = 1.0
	var c := p.global_position + Vector3(0, 1.05, 0)
	if drawn: cam.look_at_from_position(c + Vector3(1.3, 0.25, -1.9), c + Vector3(0, -0.05, -0.15))
	else: cam.look_at_from_position(c + Vector3(-1.7, 0.1, 0.9), c + Vector3(0, -0.35, 0.15))
	if f == 42:
		var im := root.get_texture().get_image(); im.convert(Image.FORMAT_RGB8)
		var h := im.get_height(); im = im.get_region(Rect2i((im.get_width() - h) / 2, 0, h, h)); im.resize(420, 420, Image.INTERPOLATE_LANCZOS)
		sheet.blit_rect(im, Rect2i(0, 0, 420, 420), Vector2i((k / 2) * 420, drawn * 420))
		f = 0; k += 1
		if k >= w.size() * 2: sheet.save_png(OS.get_cmdline_user_args()[0]); quit()
	return false
