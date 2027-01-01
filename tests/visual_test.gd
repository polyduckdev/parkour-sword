extends SceneTree
# Headless check of the player scene: clips, cloth stability and cost, blade tip, phone sequence.
var player: Player
var t := 0.0
var i := 0
var worst := {"stretch": 0.0, "penetration": 0.0}
var cost := 0
var frames := 0
var script_ev := [[0.3,"move_forward",1.0],[0.3,"sprint",1.0],[2.0,"blade",1.0],[2.1,"blade",0.0],[2.6,"flip",1.0],[3.05,"flip",0.0],[3.8,"slide",1.0],[4.3,"slide",0.0],[4.6,"jump",1.0],[4.7,"jump",0.0],[4.75,"kick",1.0],[4.8,"kick",0.0],[5.6,"move_forward",0.0],[5.6,"sprint",0.0]]
var phone_log: Array[String] = []
func _initialize() -> void:
	for a in ["move_left","move_right","move_forward","move_back","jump","sprint","hands","slide","flip","twist_left","twist_right","twist_mod","kick","blade","weapon_swap","marker_set","marker_go","slowmo","respawn"]:
		if not InputMap.has_action(a): InputMap.add_action(a, 0.1)
	var f := StaticBody3D.new(); var c := CollisionShape3D.new(); var b := BoxShape3D.new(); b.size = Vector3(300,1,300); c.shape = b; f.add_child(c); f.position.y = -0.5
	root.add_child.call_deferred(f)
	player = (load("res://scenes/player.tscn") as PackedScene).instantiate()
	root.add_child.call_deferred(player)
	player.phone_opened.connect(func() -> void: phone_log.append("opened %.2f" % t); player.set_phone(false))
	player.phone_closed.connect(func() -> void: phone_log.append("closed %.2f" % t))
func _process(dt: float) -> bool:
	t += dt
	while i < script_ev.size() and script_ev[i][0] <= t:
		var e: Array = script_ev[i]
		if e[2] > 0.0: Input.action_press(e[1]) 
		else: Input.action_release(e[1])
		i += 1
	if t > 6.5 and phone_log.is_empty() and not player.phone_active: player.set_phone(true)
	var v: PlayerVisual = player.visual
	if v.cloth != null and v.cloth.ready_ok and t > 0.2:
		var q := v.cloth.get_quality()
		for k in worst: worst[k] = maxf(worst[k], q[k])
		frames += 1
		if frames == 1: print("particles ", q.particles)
		if frames % 20 == 0: print("%.2f %s clip=%s v=%.1f stretch=%.3f pen=%.3f" % [t, player.state_name, v._full, player.hspeed, q.stretch, q.penetration])
	if t > 9.5 and v.cloth == null:
		print("NO CLOTH sk=", v.skeleton, " anim=", v.anim, " exists=", ResourceLoader.exists("res://assets/models/player.glb")); quit(1); return false
	if t > 9.5:
		print("WORST ", worst, " phone ", phone_log, " weapons ", v.available_weapons(), " clips ", v._clips.size())
		var t0 := Time.get_ticks_usec()
		for n in 100: v.cloth._process_modification_with_delta(1.0/60.0)
		print("cloth ms/frame ", float(Time.get_ticks_usec() - t0) / 100000.0)
		quit()
	return false
