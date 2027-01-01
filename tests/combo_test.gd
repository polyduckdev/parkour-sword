extends SceneTree
# Combo meter: a bot line through the vault lane must chain; a bail must end it. -- optional screenshot path
var t := 0.0
var p: Player
var c: ComboMeter
var peak := 0
var map: Node
var shot := false
func _initialize() -> void:
	map = (load("res://scenes/test_map.tscn") as PackedScene).instantiate()
	for n in map.get_children():
		if String(n.name).to_upper() == "HUD" : n.free()
	root.msaa_3d = Viewport.MSAA_DISABLED
	root.add_child.call_deferred(map)
func _process(dt: float) -> bool:
	t += dt
	if p == null:
		p = get_first_node_in_group(&"player"); c = map.get_node("Combo") as ComboMeter; return false
	if t > 0.5 and t < 0.55: p._teleport(Vector3(-14,0,-2), Vector3(0,0,1)); get_first_node_in_group(&"camera_rig").call("snap_behind_player")
	if t > 0.6:
		for a in ["move_forward","hands","sprint"]: Input.action_press(a)
	peak = maxi(peak, c.names.size())
	if not shot and c.names.size() >= 4 and OS.get_cmdline_user_args().size() > 0:
		shot = true; _shot()
	if t > 7.5:
		for a in ["move_forward","hands","sprint"]: Input.action_release(a)
		c.add_trick("Front flip - bail", Player.Q_BAIL)
		print("peak chain ", peak, " after bail ", c.names.size(), " ", c._title.text); quit(0 if peak >= 4 and c.names.is_empty() else 1)
	return false
func _shot() -> void:
	for i in 12: await process_frame
	await RenderingServer.frame_post_draw
	root.get_texture().get_image().save_png(OS.get_cmdline_user_args()[0])
