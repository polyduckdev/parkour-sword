extends SceneTree
# Flip towards a wall, then reach for the ledge: he has to get hold of it. godot --headless --fixed-fps 60 -s res://tests/flip_grab_test.gd
var world: Node3D; var p: Player; var bad := 0; var none := 0; var got := 0
func _initialize() -> void: _go.call_deferred()
func act(a: StringName, on: bool) -> void:
	if on: Input.action_press(a)
	else: Input.action_release(a)
func run(kind: String, h: float, dist: float, tuck_time: float) -> void:
	world = Node3D.new(); root.add_child(world)
	for b: Array in [[Vector3(0, -0.5, 0), Vector3(60, 1, 60)], [Vector3(0, h / 2.0, -10.0 - 2.0), Vector3(8, h, 4)]]:
		var s := StaticBody3D.new(); var c := CollisionShape3D.new(); var x := BoxShape3D.new(); x.size = b[1]; c.shape = x; s.add_child(c); s.position = b[0]; world.add_child(s)
	p = (load("res://scenes/player.tscn") as PackedScene).instantiate(); world.add_child(p)
	p.global_position = Vector3(0, 0, 0)
	var seen := {}; var reach := false; var jumped := false; var flip_t := -1.0; var at := -1.0; var turns := 0.0
	p.trick_event.connect(func(t: String, _q: Variant = null) -> void: seen[t] = true)
	act(&"move_forward", true)
	for i in 420:
		await physics_frame
		var d := p.global_position.z + 10.0
		if not jumped and d < dist:
			jumped = true; act(&"flip", true); flip_t = 0.0
		if jumped:
			flip_t += 1.0 / 60.0
			if flip_t > tuck_time: act(&"flip", false)
			if flip_t > 0.25: act(&"hands", true)
			turns = maxf(turns, absf(p.flip_angle) / TAU)
			reach = reach or (flip_t > 0.3 and absf(d) < 0.9 and absf(p.flip_angle) / TAU > 0.8 and p.global_position.y > h - 2.2 and p.global_position.y < h - 1.3)
			if p.state in [Player.St.HANG, Player.St.CLIMB, Player.St.VAULT, Player.St.WALLRUN]: at = flip_t; break
			if flip_t > 0.3 and p.state != Player.St.AIR: break
	for a: StringName in [&"move_forward", &"flip", &"hands"]: act(a, false)
	var ok := at > 0.0
	if ok:
		got += 1
		for i in 20: await physics_frame
		if p.flip_active or p.state == Player.St.AIR: bad += 1; print("FAIL let go again  ", kind, " h ", h, " dist ", dist)
	elif reach: bad += 1; print("FAIL in reach but not caught  h %.1f dist %.1f tuck %.2f turns %.2f end %s %s" % [h, dist, tuck_time, turns, p.global_position, seen.keys()])
	else: none += 1
	world.queue_free(); await physics_frame; await physics_frame
func _go() -> void:
	for h: float in [1.8, 2.1, 2.4, 2.7, 3.0]:
		for dist: float in [2.0, 2.6, 3.2, 3.8, 4.4]:
			for tk: float in [0.3, 0.5]: await run("front", h, dist, tk)
	print("caught %d, out of reach %d" % [got, none])
	if got < 8: bad += 1; print("FAIL too few catches")
	print("%d failures" % bad); quit(1 if bad else 0)
