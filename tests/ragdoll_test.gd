extends SceneTree
# Ragdoll check: godot --headless --fixed-fps 60 --path . -s res://tests/ragdoll_test.gd [-- random_starts]
# Head-first falls from flips, heights, walls, stairs, a dummy and random starts. Looks at the drawn bones, not only at the solver.
var p: Player
var vis: PlayerVisual
var rd: Ragdoll
var sk: Skeleton3D
var w: Node3D
var probe: SkeletonModifier3D
var cases: Array = []
var k := -1
var t := 0.0
var wait := 0.5
var rng := RandomNumberGenerator.new()
var fails := 0
var stats := {"ragdoll": 0, "down_max": 0.0, "total_max": 0.0, "sink_rest": 0.0, "sink_any": 0.0, "length": 0.0, "limit": 0.0, "gap": 0.0, "pop": 0.0, "jitter": 0.0, "supine": 0, "prone": 0, "start_pop": 0.0}
var began := -1.0
var cur := {}
var rest_len := {}
var last_pos := {}
var last2 := {}
var last_mode := 0
var q := PhysicsShapeQueryParameters3D.new()
var ball := SphereShape3D.new()
const LENGTHS := [["UpperLeg.L","LowerLeg.L"],["LowerLeg.L","Foot.L"],["UpperLeg.R","LowerLeg.R"],["LowerLeg.R","Foot.R"],["UpperArm.L","LowerArm.L"],["LowerArm.L","Hand.L"],["UpperArm.R","LowerArm.R"],["LowerArm.R","Hand.R"],["Hips","Spine"],["Spine","Chest"],["Chest","Neck"],["Neck","Head"]]
const POINTS := ["Hips","Spine","Chest","Head","UpperArm.L","UpperArm.R","LowerArm.L","LowerArm.R","Hand.L","Hand.R","UpperLeg.L","UpperLeg.R","LowerLeg.L","LowerLeg.R","Foot.L","Foot.R","Toes.L","Toes.R"]

class Probe extends SkeletonModifier3D:
	var pos := {}
	var names: Array
	func _process_modification_with_delta(_dt: float) -> void:
		var s := get_skeleton()
		var xf := s.get_global_transform_interpolated()
		for n: String in names:
			pos[n] = xf * s.get_bone_global_pose(ClothSim.find_bone(s, n)).origin

func _box(at: Vector3, size: Vector3) -> void:
	var s := StaticBody3D.new(); var c := CollisionShape3D.new(); var b := BoxShape3D.new(); b.size = size; c.shape = b; s.add_child(c); s.position = at; w.add_child(s)

func _initialize() -> void:
	w = Node3D.new(); root.add_child.call_deferred(w)
	_box(Vector3(0, -0.5, 0), Vector3(400, 1, 400))
	_box(Vector3(20, 3, -3), Vector3(8, 6, 1))
	for i in 10: _box(Vector3(40, 0.09 * (10 - i), -1.0 - i * 0.32), Vector3(4, 0.18 * (10 - i), 0.32))
	_box(Vector3(60, 0.5, -2.0), Vector3(3, 1, 1)); _box(Vector3(62, 1.0, 1.0), Vector3(1, 2, 1)); _box(Vector3(58.3, 0.3, 0.6), Vector3(0.8, 0.6, 0.8))
	var d := (load("res://scenes/dummy.tscn") as PackedScene).instantiate() as Node3D; d.position = Vector3(80, 0, -1.6); w.add_child(d)
	p = (load("res://scenes/player.tscn") as PackedScene).instantiate(); w.add_child(p)
	rng.seed = 4
	for kind: String in ["front", "back", "side_l", "side_r"]:
		for h: float in [1.0, 3.0, 5.0]:
			cases.append({"n":"%s %dm" % [kind, h], "pos":Vector3(0, h, 0), "kind":kind, "must":true})
		cases.append({"n":kind + " wall", "pos":Vector3(20, 2.0, -0.9), "kind":kind, "v":Vector3(0, 0, -5), "a":40.0})
		cases.append({"n":kind + " stairs", "pos":Vector3(40, 3.2, 0), "kind":kind, "v":Vector3(0, 0, -3), "must":true})
		cases.append({"n":kind + " dummy", "pos":Vector3(80, 2.4, 0), "kind":kind, "v":Vector3(0, 0, -2.5), "must":true})
	cases.append({"n":"hard landing on the feet", "pos":Vector3(0, 6.5, 0), "kind":"", "v":Vector3(0, 0, -4), "must":true})
	cases.append({"n":"teleport in the middle", "pos":Vector3(0, 3, 0), "kind":"front", "must":true, "warp":true})
	cases.append({"n":"jump recovers early", "pos":Vector3(0, 3, 0), "kind":"front", "must":true, "jump":true})
	cases.append({"n":"phone waits", "pos":Vector3(0, 3, 0), "kind":"back", "must":true, "phone":true})
	cases.append({"n":"slow motion", "pos":Vector3(0, 3, 0), "kind":"front", "must":true, "slow":true})
	cases.append({"n":"dies in the fall", "pos":Vector3(0, 3, 0), "kind":"back", "dies":true})
	cases.append({"n":"landing upright", "pos":Vector3(0, 1.0, 0), "kind":"", "never":true})
	cases.append({"n":"low roof", "pos":Vector3(0, 0.2, 0), "kind":"", "v":Vector3(0, 3.2, 0), "never":true})
	var a := OS.get_cmdline_user_args()
	for i in (int(a[0]) if a.size() > 0 else 200):
		var spot: Vector3 = [Vector3(0, 0, 0), Vector3(20, 0, -1.2), Vector3(40, 1.8, -1.5), Vector3(60, 1.2, 0), Vector3(80, 0.8, -0.5)][rng.randi() % 5]
		cases.append({"n":"random %d" % i, "pos":spot + Vector3(rng.randf_range(-0.8, 0.8), rng.randf_range(1.0, 5.0), 0), "kind":["front", "back", "side_l", "side_r"][rng.randi() % 4], "a":rng.randf_range(0, 360), "L":rng.randf_range(0.5, 3.6),
			"v":Vector3(rng.randf_range(-7, 7), rng.randf_range(-3, 2), rng.randf_range(-7, 7)), "tw":rng.randf_range(-4, 4), "yaw":rng.randf_range(0, TAU)})

func _bad(what: String) -> void:
	fails += 1
	if fails < 40: print("FAIL ", cur.get("n", "-"), ": ", what, " t=%.2f state=%s rd=%.2f" % [t, p.state_name, rd.time])

func _next() -> void:
	k += 1
	if k >= cases.size():
		print("cases ", cases.size(), " ", stats)
		# cost: lying on the floor with every contact active
		p._teleport(Vector3.ZERO, Vector3(0, 0, -1))
		rd.mode = Ragdoll.Mode.SIM
		for i in rd._nb: rd._x[i].y -= 0.0
		for i in 60: rd.step(1.0 / 60.0)
		# best of many short batches: other programs may be using the machine
		var lie := _cost(func() -> void: rd.step(1.0 / 60.0))
		var hit := _cost(func() -> void: rd.time = 0.0; rd.step(1.0 / 60.0))
		var pose := _cost(func() -> void: rd._process_modification_with_delta(1.0 / 60.0))
		print("cost: lying %.3f ms, impact %.3f ms per tick (%d contacts), pose %.3f ms per frame" % [lie, hit, rd._cs.size(), pose])
		if maxf(lie, hit) + pose > 0.5: _bad("too slow")
		rd.reset()
		print("DONE fails=", fails)
		quit(0 if fails == 0 else 1)
		return
	cur = cases[k]
	vis.cloth.active = k < 30      # the random part runs without cloth to save time
	t = 0.0; began = -1.0; last_pos = {}; last2 = {}; last_mode = 0
	p._teleport(cur.pos, Vector3(0, 0, -1).rotated(Vector3.UP, cur.get("yaw", 0.0)))
	if rd.is_on(): _bad("teleport does not stop it")
	p._enter_air(false)
	p.health = 5.0 if cur.has("dies") else 1000.0
	p.slowmo = cur.has("slow")
	p._air_time = 1.0
	p.velocity = cur.get("v", Vector3.ZERO)
	if cur.kind != "":
		p._start_flip(1.0, StringName(cur.kind))
		p.flip_L = cur.get("L", 0.6)
		var fall := (p.velocity.y + sqrt(p.velocity.y * p.velocity.y + 19.62 * maxf(cur.pos.y - 0.2, 0.0))) / 9.81
		p.flip_angle = deg_to_rad(cur.a) if cur.has("a") else PI - p.flip_L * p.ratio_open * fall
	p.twist_angle = 0.0
	p.twist_vel = cur.get("tw", 0.0)

func _cost(f: Callable) -> float:
	var best := INF
	for i in 80:
		var t0 := Time.get_ticks_usec()
		for j in 5: f.call()
		best = minf(best, (Time.get_ticks_usec() - t0) / 5000.0)
	return best

func _sink(at: Vector3, r: float) -> float:
	# depth of a small ball in any solid
	ball.radius = r; q.transform = Transform3D(Basis.IDENTITY, at)
	var deep := 0.0
	var h := p.get_world_3d().direct_space_state.collide_shape(q, 4)
	for i in range(0, h.size(), 2): deep = maxf(deep, h[i].distance_to(h[i + 1]))
	return deep

func _physics_process(dt: float) -> bool:
	if rd == null:
		wait -= dt
		if wait > 0.0 or p.visual == null: return false
		vis = p.visual; rd = vis.ragdoll; sk = vis.skeleton
		probe = Probe.new(); probe.names = POINTS + ["Neck"]; sk.add_child(probe)
		for l: Array in LENGTHS: rest_len[l[1]] = sk.get_bone_global_rest(ClothSim.find_bone(sk, l[0])).origin.distance_to(sk.get_bone_global_rest(ClothSim.find_bone(sk, l[1])).origin)
		q.shape = ball; q.collision_mask = 1; q.exclude = [p.get_rid()]
		_next(); return false
	if k >= cases.size(): return true
	t += dt
	if probe.pos.is_empty(): return false
	for n: String in POINTS:
		if not (probe.pos[n] as Vector3).is_finite(): _bad("NaN"); _next(); return false
	if not p.global_position.is_finite(): _bad("NaN player"); _next(); return false
	if rd.is_on():
		if began < 0.0:
			began = t; stats.ragdoll += 1
			if cur.has("slow") and rd._v[0].length() < 3.0: _bad("slow motion loses the speed of the fall: %.1f m/s" % rd._v[0].length())
		for l: Array in LENGTHS:
			stats.length = maxf(stats.length, absf((probe.pos[l[0]] as Vector3).distance_to(probe.pos[l[1]]) - rest_len[l[1]]))
		if rd.mode == Ragdoll.Mode.SIM:
			var qq := rd.get_quality()
			# nothing may launch him: moving plus height energy only ever goes down
			var mass := 0.0
			var mv := Vector3.ZERO
			var mh := 0.0
			for b in rd._nb:
				mass += 1.0 / rd._im[b]; mv += rd._v[b] / rd._im[b]; mh += rd._x[b].y / rd._im[b]
			var en := 0.5 * (mv / mass).length_squared() + 9.81 * mh / mass
			if not cur.has("energy"): cur["energy"] = en
			if en > float(cur.energy) + 2.5: _bad("launched, energy %.1f -> %.1f" % [cur.energy, en])
			if en - float(cur.energy) > stats.get("gain", 0.0): stats["gain"] = en - float(cur.energy); stats["gain_at"] = cur.n
			cur.energy = minf(cur.energy, en)
			if rd.rest_time > 0.05 and last2.size() > 0:
				for n: String in POINTS:
					var jit: float = ((probe.pos[n] as Vector3) - (last_pos[n] as Vector3) * 2.0 + (last2[n] as Vector3)).length()
					if jit > stats.jitter: stats.jitter = jit; stats["jitter_at"] = "%s %s %.2f" % [cur.n, n, rd.time]
			if qq.limit > 0.35 and rd.time > 0.15: _bad("joint limit %s %.2f" % [qq.limit_joint, qq.limit])
			if rd.time > 0.15: stats.limit = maxf(stats.limit, qq.limit)
			stats.gap = maxf(stats.gap, qq.gap)
			if qq.gap > 0.14: _bad("joint gap %.2f %s" % [qq.gap, qq.gap_joint])
			var deep := 0.0
			var who := 0
			for s in rd._sb.size():
				var d := _sink(rd.sphere_position(s), rd._srad[s])
				if d > deep: deep = d; who = s
			if rd.time > 0.1: stats.sink_any = maxf(stats.sink_any, deep)
			if rd.rest_time > 0.05:
				stats.sink_rest = maxf(stats.sink_rest, deep)
				if deep > 0.02: _bad("sphere %d sinks %.3f at rest" % [who, deep])
			if p.global_position.distance_to(rd.hips_position()) > 1.6: _bad("player lost the body")
		elif last_mode == Ragdoll.Mode.SIM:
			if rd.supine: stats.supine += 1
			else: stats.prone += 1
			if t - began > 2.0: _bad("down for %.2f s" % (t - began))
			if t - began > stats.down_max: stats.down_max = t - began; stats["down_at"] = cur.n
			stats["down_sum"] = stats.get("down_sum", 0.0) + t - began
		if last_pos.size() > 0 and rd.mode == Ragdoll.Mode.GETUP:
			for n: String in POINTS:
				var d2: float = (probe.pos[n] as Vector3).distance_to(last_pos[n])
				if d2 > stats.pop: stats.pop = d2; stats["pop_at"] = "%s %s %.2f" % [cur.n, n, rd.time]
				if d2 > 0.30: _bad("pop %s %.2f" % [n, d2])
		if cur.has("warp") and t - began > 0.4: p._teleport(Vector3(5, 0, 5), Vector3(0, 0, -1)); cur.erase("warp"); cur["warped"] = true
		if cur.has("jump") and t - began > 0.45: Input.action_press("jump")
		if cur.has("phone") and t - began > 0.1 and not p.phone_active: p.set_phone(true)
		if cur.has("phone") and p.phone_state == Player.Ph.OUT: _bad("phone during the ragdoll")
	last2 = last_pos.duplicate()
	for n: String in POINTS: last_pos[n] = probe.pos[n]
	last_mode = rd.mode
	var over := p.state == Player.St.GROUND and p.state_time > 0.3 or (began < 0.0 and t > 2.5)
	if over:
		Input.action_release("jump")
		if cur.has("phone"):
			if p.phone_state == Player.Ph.WAIT or p.phone_state == Player.Ph.OUT: return false
			p.set_phone(false)
			if p.phone_state != Player.Ph.AWAY: return false
		if began >= 0.0:
			stats.total_max = maxf(stats.total_max, t - began)
			if cur.has("jump") and t - began > 1.55: _bad("no early recovery")
			if cur.has("warped") and p.global_position.distance_to(Vector3(5, 0, 5)) > 0.1: _bad("teleport lost")
		elif cur.has("must"): _bad("no ragdoll")
		if cur.has("never") and began >= 0.0: _bad("ragdoll without a reason")
		if cur.has("dies") and (rd.is_on() or p.health != p.max_health or p.global_position.distance_to(p.spawn_transform.origin) > 0.5): _bad("respawn in the fall failed")
		ball.radius = 0.2
		if _sink(p.global_position + Vector3(0, 0.55, 0), 0.2) > 0.05: _bad("inside geometry")
		_next()
	elif t > 9.0:
		_bad("no control after 9 s"); _next()
	return false
