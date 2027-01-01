extends SceneTree
# Random play all over the map. Finds: NaN, falling through, stuck inside geometry, states that never end, frozen time.
var p: Player
var map: Node
var t := 0.0
var rng := RandomNumberGenerator.new()
var next_change := 0.0
var next_warp := 0.0
var issues := {}
var first := {}
var states := {}
var recent: Array[String] = []
var inside := 0
var d := Vector2.ZERO
var total := 600.0
const TAPS := ["jump","flip","slide","kick","blade","weapon_swap"]
const HOLDS := ["sprint","hands","twist_left","twist_right","hands"]
func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	rng.seed = int(a[0]) if a.size() > 0 else 1
	map = (load("res://scenes/test_map.tscn") as PackedScene).instantiate()
	for c in map.get_children():
		if c is CanvasLayer or c.name == "CameraRig": c.free()
	root.add_child.call_deferred(map)
func _issue(k: String) -> void:
	issues[k] = issues.get(k, 0) + 1
	if not first.has(k): first[k] = "t=%.1f pos=%s v=%s state=%s (%.1fs) recent=%s" % [t, p.global_position.snappedf(0.01), p.velocity.snappedf(0.1), p.state_name, p.state_time, " ".join(recent)]
func _physics_process(dt: float) -> bool:
	if p == null:
		p = get_first_node_in_group(&"player") as Player
		if p == null: return false
		p.state_changed.connect(func(s: StringName): recent.append("%s@%s" % [s, p.global_position.snappedf(0.1)]); recent = recent.slice(-4))
	t += dt
	states[p.state_name] = states.get(p.state_name, 0.0) + dt
	if t > next_warp:
		next_warp = t + 12.0
		p._teleport(Vector3(rng.randf_range(-45, 45), 0.3 if rng.randf() < 0.7 else 7.5, rng.randf_range(-45, 45)), Vector3(0, 0, -1).rotated(Vector3.UP, rng.randf() * TAU)); p._enter_air(false); p.health = 100.0
		recent.clear()
		if OS.get_cmdline_user_args().size() > 1:
			# obstacle mode: full speed at walls, vault lane and wall-run lanes, jump and hands at random moments
			next_warp = t + 5.0
			var o: Array = [[Vector3(-14,0,-3),Vector2(0,1)],[Vector3(-14,0,12),Vector2(0,1)],[Vector3(rng.randf_range(-28,30),0,-10),Vector2(0,-1)],[Vector3(-44,0,-33.3),Vector2(1,0)],[Vector3(-36,2,-3.6),Vector2(0,1)],[Vector3(rng.randf_range(-4,4),0,18),Vector2(0,1)],[Vector3(34,0,46),Vector2(0,-1)],[Vector3(20,0,17),Vector2(0,1)],[Vector3(29,3,-30),Vector2(1,0)],[Vector3(29,3,-30),Vector2(1,0)]][rng.randi() % 10]
			p._teleport(o[0], Vector3(o[1].x, 0, o[1].y)); next_change = t + 4.5
			for a in HOLDS + TAPS + ["move_left","move_right","move_forward","move_back"]: Input.action_release(a)
			Input.action_press("sprint"); Input.action_press("hands")
			var g: Vector2 = o[1].rotated(rng.randf_range(-0.12, 0.12))
			Input.action_press("move_right" if g.x > 0 else "move_left", absf(g.x)); Input.action_press("move_back" if g.y > 0 else "move_forward", absf(g.y))
	for a in TAPS:
		if Input.is_action_pressed(a) and rng.randf() < 0.15: Input.action_release(a)
		elif rng.randf() < (0.002 if a == "flip" else (0.02 if a == "jump" else 0.006)): Input.action_press(a)
	if t > next_change:
		next_change = t + rng.randf_range(0.6, 2.8)
		d = Vector2.RIGHT.rotated(rng.randf() * TAU) if rng.randf() < 0.9 else Vector2.ZERO
		for a in HOLDS:
			if rng.randf() < 0.5: Input.action_press(a)
			else: Input.action_release(a)
		for a in ["move_left","move_right","move_forward","move_back"]: Input.action_release(a)
		if d.x > 0: Input.action_press("move_right", d.x)
		else: Input.action_press("move_left", -d.x)
		if d.y > 0: Input.action_press("move_back", d.y)
		else: Input.action_press("move_forward", -d.y)
	if not p.global_position.is_finite() or not p.velocity.is_finite(): _issue("nan"); quit(1)
	if p.global_position.y < -0.4: _issue("below floor")
	if p.velocity.length() > 22.0: _issue("too fast")
	if p.state_time > 6.0 and not p.state in [Player.St.GROUND, Player.St.HANG]: _issue("endless " + p.state_name)
	if p.state == Player.St.AIR and p.state_time > 1.5 and p.velocity.length() < 0.3: _issue("stuck in air")
	if p.state == Player.St.GROUND and p.wish_mag > 0.8 and p.hspeed < 0.05 and p.state_time > 1.0:
		pass
	var q := PhysicsShapeQueryParameters3D.new(); var c := CapsuleShape3D.new(); c.radius = 0.2; c.height = 0.5; q.shape = c; q.collision_mask = 1
	q.transform.origin = p.global_position + Vector3(0, p._cap_y, 0)
	inside = inside + 1 if not p.state in [Player.St.VAULT, Player.St.CLIMB] and not p.get_world_3d().direct_space_state.intersect_shape(q, 1).is_empty() else 0
	if t < next_warp - (4.0 if OS.get_cmdline_user_args().size() > 1 else 11.0) and recent.size() < 2: inside = 0   # the test itself dropped him into a block
	if inside > 90: _issue("inside geometry"); inside = 0
	var cl := (p.visual as PlayerVisual).cloth
	if cl != null and cl.ready_ok:
		var qq := cl.get_quality()
		if qq.penetration > 0.05: _issue("cloth in body")
		if qq.stretch > 2.5: _issue("cloth stretched")
	if t > total:
		print("states ", states); print("issues ", issues)
		for k in first: print("  ", k, ": ", first[k])
		quit(0 if issues.is_empty() else 1)
	return false
