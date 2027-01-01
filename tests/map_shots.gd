extends SceneTree
# Views of the finished map: -- outdir
var cams := [["spawn", Vector3(2.5,2.2,6), Vector3(0,1.2,-8)], ["house_close", Vector3(-2.2,1.7,23.2), Vector3(-1.2,1.5,26.6)], ["inside", Vector3(-2.8,1.7,28.2), Vector3(3,1.2,31.5)], ["drop", Vector3(27,5.6,-23), Vector3(36,1.5,-30)], ["bars", Vector3(14.5,2.4,18), Vector3(20,1.6,28)], ["yard", Vector3(8,2,5), Vector3(16,1,-1)]]
var k := -1
var f := 0
var cam: Camera3D
var map: Node
func _initialize() -> void:
	map = (load("res://scenes/test_map.tscn") as PackedScene).instantiate()
	for n in ["Player","CameraRig","Hud","HUD"]:
		var c := map.get_node_or_null(n)
		if c: c.free()
	root.add_child.call_deferred(map)
	root.msaa_3d = Viewport.MSAA_DISABLED
	cam = Camera3D.new(); cam.fov = 65; root.add_child.call_deferred(cam)
func _process(_d: float) -> bool:
	f += 1
	if f < 5: return false
	if (f - 5) % 4 == 0:
		k += 1
		if k >= cams.size(): quit(); return false
		cam.make_current(); cam.look_at_from_position(cams[k][1], cams[k][2])
	elif (f - 5) % 4 == 3: root.get_texture().get_image().save_png("%s/m_%s.png" % [OS.get_cmdline_user_args()[0], cams[k][0]])
	return false
