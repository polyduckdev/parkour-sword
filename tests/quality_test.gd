extends SceneTree
# Measures foot sliding and pose jumps at several speeds and in transitions.
var player: Player
var t := 0.0
var hooked := false
var last_dt := 0.016
var i := 0
var ev := [[0.3,"move_forward",0.5],[2.3,"move_forward",1.0],[4.5,"sprint",1.0],[6.5,"jump",1.0],[6.6,"jump",0.0],[8.0,"slide",1.0],[8.5,"slide",0.0],[9.5,"flip",1.0],[10.0,"flip",0.0],[11.0,"sprint",0.0],[11.0,"move_forward",0.0],[12.0,"blade",1.0],[12.05,"blade",0.0]]
var prev := {}
var slide_sum := {}
var slide_n := {}
var pop := 0.0
var pops: Array[String] = []
func _initialize() -> void:
	var f := StaticBody3D.new(); var c := CollisionShape3D.new(); var b := BoxShape3D.new(); b.size = Vector3(400,1,400); c.shape = b; f.add_child(c); f.position.y = -0.5
	root.add_child.call_deferred(f)
	player = (load("res://scenes/player.tscn") as PackedScene).instantiate(); player.position.z = 90
	root.add_child.call_deferred(player)
func _process(dt: float) -> bool:
	t += dt
	while i < ev.size() and ev[i][0] <= t:
		if ev[i][2] > 0.0: Input.action_press(ev[i][1], ev[i][2])
		else: Input.action_release(ev[i][1])
		i += 1
	var v: PlayerVisual = player.visual
	if v == null or v.skeleton == null: return false
	last_dt = dt
	if not hooked:
		hooked = true
		v.skeleton.skeleton_updated.connect(func() -> void:
			if t > 0.25: _measure(v, last_dt))
	if t > 13.5:
		for k in slide_sum: print("foot slide %s: %.3f m/s over %d frames" % [k, slide_sum[k] / slide_n[k], slide_n[k]])
		print("largest joint step %.1f deg  |  steps > 45 deg: %d %s" % [pop, pops.size(), " ".join(pops.slice(0, 12))])
		quit()
	return false
func _measure(v: PlayerVisual, dt: float) -> void:
	var sk := v.skeleton
	var xf := sk.get_global_transform_interpolated()
	for n: String in ["Foot.L","Foot.R"]:
		var b := ClothSim.find_bone(sk, n); var p := xf * sk.get_bone_global_pose(b).origin
		if prev.has(n) and player.state_name == &"ground" and p.y - player.global_position.y < sk.get_bone_global_rest(b).origin.y + 0.02:
			var s := Vector2(p.x - prev[n].x, p.z - prev[n].z).length() / dt
			var loc := (p - player.global_position).dot(player.heading); var was: float = prev.get("f" + n, loc); prev["f" + n] = loc
			if (was - loc) / dt < player.hspeed * 0.5 - 0.1: prev[n] = p; continue
			var key := "walk" if player.hspeed < 2.6 else ("run" if player.hspeed < 6.0 else "sprint")
			if player.hspeed < 0.2: key = "idle"
			slide_sum[key] = slide_sum.get(key, 0.0) + s; slide_n[key] = slide_n.get(key, 0) + 1
		prev[n] = p
	for n: String in ["Chest","Head","UpperLeg.L","LowerLeg.R","UpperArm.R","LowerArm.L"]:
		var q := sk.get_bone_pose_rotation(ClothSim.find_bone(sk, n)).normalized()
		if prev.has("q" + n):
			var a := rad_to_deg(q.angle_to(prev["q" + n])) * (1.0 / 60.0) / dt
			pop = maxf(pop, a)
			if a > 45.0: pops.append("%.2fs:%s:%.0f:%s" % [t, n, a, v._full])
		prev["q" + n] = q
