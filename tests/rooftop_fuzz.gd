extends SceneTree
# Random play all over the skyscraper level.   -- seed [seconds]
# Finds: NaN, falling through a roof, standing inside geometry, places without a way out, endless states, a respawn that hangs.
var p: Player
var map: Node
var t := 0.0
var rng := RandomNumberGenerator.new()
var next_change := 0.0
var next_warp := 0.0
var total := 600.0
var issues := {}
var first := {}
var recent: Array[String] = []
var inside := 0
var falling := 0.0
var respawns := 0
var falls := 0
var d := Vector2.ZERO
var spot := Vector3.ZERO
var spot_t := 0.0
var bodies: Array[Rect2] = []
var tops: Array[float] = []
const TAPS := ["jump","flip","slide","kick","blade"]
const HOLDS := ["sprint","hands","twist_left","twist_right","hands"]
const MOVES := ["move_left","move_right","move_forward","move_back"]
func _initialize() -> void:
	var a := OS.get_cmdline_user_args()
	rng.seed = int(a[0]) if a.size() > 0 else 1
	if a.size() > 1: total = float(a[1])
	map = (load(OS.get_environment("ROOF_SCENE") if OS.has_environment("ROOF_SCENE") else "res://scenes/rooftops.tscn") as PackedScene).instantiate()
	for c in map.get_children():
		if c is CanvasLayer and c.name != "Combo" or c.name == "CameraRig": c.free()
	root.add_child.call_deferred(map)
func _issue(k: String) -> void:
	issues[k] = issues.get(k, 0) + 1
	if not first.has(k): first[k] = "t=%.1f pos=%s v=%s state=%s (%.1fs) recent=%s" % [t, p.global_position.snappedf(0.01), p.velocity.snappedf(0.1), p.state_name, p.state_time, " ".join(recent)]
func _warp() -> void:
	# somewhere on a roof, where there is room to stand
	var space := p.get_world_3d().direct_space_state
	for _i in 60:
		var n := rng.randi() % bodies.size()
		var r := bodies[n].grow(-0.8)
		var at := Vector3(rng.randf_range(r.position.x, r.end.x), tops[n] + 9.0, rng.randf_range(r.position.y, r.end.y))
		var hit := space.intersect_ray(PhysicsRayQueryParameters3D.create(at, at - Vector3(0, 12, 0), 1))
		if hit.is_empty() or (hit.normal as Vector3).y < 0.9: continue
		var q := PhysicsShapeQueryParameters3D.new(); var c := CapsuleShape3D.new(); c.radius = 0.3; c.height = 1.75; q.shape = c; q.collision_mask = 1
		q.transform.origin = hit.position + Vector3(0, 0.92, 0)
		if not space.intersect_shape(q, 1).is_empty(): continue
		p._teleport(hit.position, Vector3(0, 0, -1).rotated(Vector3.UP, rng.randf() * TAU)); p.health = 100.0
		recent.clear(); inside = 0
		return
func _physics_process(dt: float) -> bool:
	if p == null:
		p = get_first_node_in_group(&"player") as Player
		if p == null: return false
		p.state_changed.connect(func(s: StringName): recent.append("%s@%s" % [s, p.global_position.snappedf(0.1)]); recent = recent.slice(-4))
		p.respawned.connect(func(): respawns += 1; falling = 0.0)
		for b: Node in map.get_node(^"Collision").get_children():
			var s := b.get_node_or_null(^"Body") as CollisionShape3D
			if s != null:
				var z: Vector3 = (s.shape as BoxShape3D).size
				bodies.append(Rect2(s.global_position.x - z.x / 2, s.global_position.z - z.z / 2, z.x, z.z)); tops.append(s.global_position.y + z.y / 2)
	t += dt
	var a := p.global_position
	if t > next_warp: next_warp = t + 14.0; _warp(); spot = p.global_position; spot_t = t; a = p.global_position
	for b in TAPS:
		if Input.is_action_pressed(b) and rng.randf() < 0.15: Input.action_release(b)
		elif rng.randf() < (0.002 if b == "flip" else (0.02 if b == "jump" else 0.006)): Input.action_press(b)
	if t > next_change:
		next_change = t + rng.randf_range(0.6, 2.8)
		d = Vector2.RIGHT.rotated(rng.randf() * TAU) if rng.randf() < 0.95 else Vector2.ZERO
		for b in HOLDS:
			if rng.randf() < 0.5: Input.action_press(b)
			else: Input.action_release(b)
		for b in MOVES: Input.action_release(b)
		Input.action_press("move_right" if d.x > 0 else "move_left", absf(d.x)); Input.action_press("move_back" if d.y > 0 else "move_forward", absf(d.y))
	if not a.is_finite() or not p.velocity.is_finite(): _issue("nan"); quit(1); return false
	for i in bodies.size():
		if bodies[i].grow(-0.35).has_point(Vector2(a.x, a.z)) and a.y < tops[i] - 0.25 and a.y > tops[i] - 30.0: _issue("inside a tower")
	if p.velocity.length() > 26.0: _issue("too fast")
	falling = falling + dt if p.velocity.y < -14.0 else 0.0
	if falling > 2.5: _issue("endless fall")
	if a.y < -14.0 and falling < dt * 1.5 and p.velocity.y < -14.0: falls += 1
	if p.state_time > 6.0 and not p.state in [Player.St.GROUND, Player.St.HANG, Player.St.BOXSLIDE, Player.St.SWING]: _issue("endless " + p.state_name)
	if p.state == Player.St.AIR and p.state_time > 1.5 and p.velocity.length() < 0.3: _issue("stuck in air")
	# a place without a way out: random input for 13 s and never further than 0.8 m
	if a.distance_to(spot) > 0.8: spot = a; spot_t = t
	elif t - spot_t > 12.5 and p.state != Player.St.HANG and p.state != Player.St.SWING: _issue("no way out at %s" % a.snappedf(0.5)); spot_t = t
	var q := PhysicsShapeQueryParameters3D.new(); var c := CapsuleShape3D.new(); c.radius = 0.2; c.height = 0.5; q.shape = c; q.collision_mask = 1
	q.transform.origin = a + Vector3(0, p._cap_y, 0)
	inside = inside + 1 if p.state != Player.St.CLIMB and not p.get_world_3d().direct_space_state.intersect_shape(q, 1).is_empty() else 0
	if inside > 90: _issue("inside geometry"); inside = 0
	if t > total:
		print("seed %s: %.0f s, %d falls with respawn, issues %s" % [OS.get_cmdline_user_args(), t, respawns, issues])
		for k in first: print("  ", k, ": ", first[k])
		quit(0 if issues.is_empty() else 1)
	return false
