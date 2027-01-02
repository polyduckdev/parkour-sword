extends SceneTree
# slip of the ball of the foot while it carries weight, per phase of movement
var player: Player
var t := 0.0
var i := 0
var hooked := false
var dt_ := 0.016
var ev := [[0.3,"move_forward",0.35],[2.3,"move_forward",0.7],[4.3,"move_forward",1.0],[6.3,"sprint",1.0],[9.0,"sprint",0.0],[9.0,"move_forward",0.0],[10.2,"move_forward",1.0],[11.2,"move_forward",0.0],[11.2,"move_back",1.0],[12.4,"move_back",0.0],[13.4,"move_forward",1.0],[14.0,"move_right",1.0],[14.0,"move_forward",0.0],[14.8,"move_right",0.0]]
var seg := [["walk",1.0,2.3],["jog",3.0,4.3],["run",5.0,6.3],["sprint",7.2,9.0],["stop",9.0,10.2],["start",10.2,11.0],["turn180",11.2,12.2],["stop2",12.4,13.4],["turn90",14.0,14.7],["stop3",14.8,16.0]]
var acc := {}
var prev := {}
var log_ := false
func _initialize() -> void:
	log_ = "log" in OS.get_cmdline_user_args()
	var f := StaticBody3D.new(); var c := CollisionShape3D.new(); var b := BoxShape3D.new(); b.size = Vector3(600,1,600); c.shape = b; f.add_child(c); f.position.y = -0.5
	root.add_child.call_deferred(f)
	player = (load("res://scenes/player.tscn") as PackedScene).instantiate(); player.position.z = 90
	root.add_child.call_deferred(player)
func _process(dt: float) -> bool:
	t += dt; dt_ = dt
	while i < ev.size() and ev[i][0] <= t:
		if ev[i][2] > 0.0: Input.action_press(ev[i][1], ev[i][2])
		else: Input.action_release(ev[i][1])
		i += 1
	var v: PlayerVisual = player.visual
	if v == null or v.skeleton == null: return false
	if not hooked:
		hooked = true
		v.skeleton.skeleton_updated.connect(_m)
	if t > 16.0:
		for s: Array in seg:
			var a: Dictionary = acc.get(s[0], {})
			if a.is_empty(): continue
			print("%-8s v=%.1f  ball slip mean %.3f max %.3f m/s (%d)  contact %.0f%%  low %.3f  joint step %.0f" % [s[0], a.v / a.f, a.s / maxi(a.n, 1), a.m, a.n, 50.0 * a.n / a.f, a.low, a.j])
		quit()
	return false
func _m() -> void:
	var key := ""
	for s: Array in seg:
		if t >= s[1] and t < s[2]: key = s[0]
	var sk: Skeleton3D = player.visual.skeleton; var xf := sk.get_global_transform_interpolated()
	var a: Dictionary = acc.get_or_add(key, {"s":0.0,"m":0.0,"n":0,"f":0,"v":0.0,"low":9.0,"j":0.0}) if key != "" else {}
	if key != "": a.f += 1; a.v += player.hspeed
	for n: String in ["Toes.L","Toes.R"]:
		var b := ClothSim.find_bone(sk, n); var p := xf * sk.get_bone_global_pose(b).origin; var h := p.y - player.global_position.y - sk.get_bone_global_rest(b).origin.y
		if prev.has(n) and key != "":
			a.low = minf(a.low, h)
			if h < 0.012 and prev[n].y - player.global_position.y - sk.get_bone_global_rest(b).origin.y < 0.012:
				var s := Vector2(p.x - prev[n].x, p.z - prev[n].z).length() / dt_
				a.s += s; a.n += 1; a.m = maxf(a.m, s)
				if log_: print("%.3f %s h %.3f slip %.2f v %.1f %s lock %s lag %.3f sk %s" % [t, n, h, s, player.hspeed, player.visual._full, player.visual.polish._legs[0 if n == "Toes.L" else 1].locked, player.visual.polish.hip_lag, player.skidding])
		prev[n] = p
	for n: String in ["Chest","Head","UpperLeg.L","LowerLeg.L","LowerLeg.R","UpperArm.R","LowerArm.L","Hips"]:
		var q := sk.get_bone_pose_rotation(ClothSim.find_bone(sk, n)).normalized()
		if prev.has("q" + n) and key != "": a.j = maxf(a.j, rad_to_deg(q.angle_to(prev["q" + n])))
		if log_ and prev.has("q" + n) and rad_to_deg(q.angle_to(prev["q" + n])) > 15.0 and key != "": print("STEP %.3f %s %.0f %s err %s %s lock %s %s" % [t, n, rad_to_deg(q.angle_to(prev["q" + n])), key, player.visual.polish._legs[0].err, player.visual.polish._legs[1].err, player.visual.polish._legs[0].locked, player.visual.polish._legs[1].locked])
		prev["q" + n] = q
