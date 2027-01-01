extends SceneTree
# Whole game: start menu -> play -> run, fight, pause menu. Optional screenshots: -- outdir
var t := 0.0
var i := 0
var out := ""
var map: Node
var ev := [[1.5,"shot","menu"],[2.0,"ui_accept",1],[2.05,"ui_accept",0],[2.2,"shot","out1"],[2.45,"shot","out2"],[3.1,"shot","out3"],[4.5,"info",""],[5.0,"pause",1],[5.05,"pause",0],[5.5,"shot","in1"],[5.9,"shot","in2"],[8.0,"shot","pause"],[8.1,"info",""]]
func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	if a.size() > 0: out = a[0]
	map = (load("res://scenes/test_map.tscn") as PackedScene).instantiate()
	root.add_child.call_deferred(map)
	if out != "": root.msaa_3d = Viewport.MSAA_DISABLED
func _process(dt: float) -> bool:
	t += dt
	RenderingServer.render_loop_enabled = out != "" and (t < 0.3 or ev.any(func(e: Array) -> bool: return e[1] == "shot" and t > e[0] - 0.25 and t < e[0] + 0.12))
	while i < ev.size() and ev[i][0] <= t:
		var e: Array = ev[i]; i += 1
		if e[1] == "shot": _shot(e[2])
		elif e[1] == "info":
			var p := get_first_node_in_group(&"player") as Player
			print("t=%.1f state=%s pos=%s phone=%s paused=%s fps_nodes=%d" % [t, p.state_name, p.global_position, p.phone_state, paused, get_node_count()])
		else:
			var x := InputEventAction.new(); x.action = e[1]; x.pressed = e[2] == 1; x.strength = float(e[2]); Input.parse_input_event(x)
	if t > 8.8: quit()
	return false
func _shot(n: String) -> void:
	if out == "": return
	await RenderingServer.frame_post_draw
	root.get_texture().get_image().save_png("%s/g_%s.png" % [out, n])
