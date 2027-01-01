extends SceneTree
# A simple bot plays every zone of the real map with the real controller.
var p: Player
var map: Node
var t := 0.0
var k := -1
var ev: Array[String] = []
var fired := {}
var fails := 0
var best := {}
var only := ""

func _dir(d: Vector2, m := 1.0) -> void:
	for a in ["move_left","move_right","move_forward","move_back"]: Input.action_release(a)
	if d.x > 0.01: Input.action_press("move_right", d.x * m)
	if d.x < -0.01: Input.action_press("move_left", -d.x * m)
	if d.y > 0.01: Input.action_press("move_back", d.y * m)
	if d.y < -0.01: Input.action_press("move_forward", -d.y * m)
func _hold(a: String, on := true) -> void:
	if on and not Input.is_action_pressed(a): Input.action_press(a)
	elif not on and Input.is_action_pressed(a): Input.action_release(a)
func _tap(a: String, id: String, cond: bool) -> void:
	if cond and not fired.has(id): fired[id] = t; Input.action_press(a)
	elif fired.has(id) and t - fired[id] > 0.08 and t - fired[id] < 0.12: Input.action_release(a)
func _edge(d: Vector3, dist: float) -> bool:
	var a := p.global_position + d * dist
	var q := PhysicsRayQueryParameters3D.create(a + Vector3(0, 0.3, 0), a + Vector3(0, -0.6, 0), 1)
	return p.is_on_floor() and p.get_world_3d().direct_space_state.intersect_ray(q).is_empty()
func _gap_jump(d: Vector3) -> void:
	if _edge(d, 0.45 + p.speed * 0.02): Input.action_release("jump"); Input.action_press("jump"); fired["gj"] = t
	elif fired.has("gj") and t - fired["gj"] > 0.06: Input.action_release("jump")

var S := Vector3(0, 0, 1)
var zones: Array = []
func _make() -> void:
	zones = [
		{"n":"vault lane", "pos":Vector3(-14,0,-2), "h":S, "dur":11.0, "do":func(): _dir(Vector2(0,1)); _hold("sprint"); _hold("hands"), "ok":func(): return p.global_position.z > 37.5 and p.state_name != &"bail"},
		{"n":"slide gate", "pos":Vector3(-14,0,37.5), "h":S, "dur":3.5, "do":func(): _dir(Vector2(0,1)); _hold("sprint"); _hold("slide", p.global_position.z > 39.8 and p.global_position.z < 43.0), "ok":func(): return p.global_position.z > 44.0},
		{"n":"gap line", "pos":Vector3(-36,2,-3.6), "h":S, "dur":9.0, "do":func(): _dir(Vector2(0,1)); _hold("sprint"); _hold("hands", p.state != Player.St.GROUND); _gap_jump(S), "ok":func(): return p.global_position.z > 26.5 and best.y > 1.9},
		{"n":"stairs up", "pos":Vector3(-49,0,42), "h":Vector3(1,0,0), "dur":8.0, "do":func(): _dir(Vector2(1,0)); _hold("hands"), "ok":func(): return best.y > 3.9},
		{"n":"wall run lane", "pos":Vector3(-44,0,-33.2), "h":Vector3(1,0,0), "dur":4.5, "do":func(): _dir(Vector2(1,-0.12 if p.global_position.x > -32.0 else 0.0)); _hold("sprint"); _tap("jump","j",p.global_position.x > -32.3); _hold("hands", fired.has("j")), "ok":func(): return "->wallrun" in " ".join(ev) and best.x > -22.0},
		{"n":"ramp and beam", "pos":Vector3(34,0,46), "h":Vector3(0,0,-1), "dur":8.0, "do":func(): _dir(Vector2(0,-1)); _hold("sprint", false), "ok":func(): return best.minz < 23.0 and best.y > 1.95},
		{"n":"house door", "pos":Vector3(0,0,22.5), "h":S, "dur":3.5, "do":func(): _dir(Vector2(0,1), 0.6 if p.global_position.z < 29.0 else 0.0), "ok":func(): return p.global_position.z > 28.5 and absf(p.global_position.y) < 0.12},
		{"n":"house roof", "pos":Vector3(4.4,2,22.3), "h":S, "dur":5.0, "do":func(): _dir(Vector2(0,1)); _tap("jump","j",_edge(S, 0.45)); _hold("hands", fired.has("j")); _tap("jump","c",p.state == Player.St.HANG and p.state_time > 0.3), "ok":func(): return best.y > 2.75},
		{"n":"height 2.5", "pos":Vector3(4,0,-14), "h":Vector3(0,0,-1), "dur":4.5, "do":func(): _dir(Vector2(0,-1)); _tap("jump","j",p.global_position.z < -20.3); _hold("hands", fired.has("j")); _tap("jump","c",p.state == Player.St.HANG and p.state_time > 0.3), "ok":func(): return best.y > 2.45},
		{"n":"height 3.0", "pos":Vector3(12,0,-14), "h":Vector3(0,0,-1), "dur":5.0, "do":func(): _dir(Vector2(0,-1)); _tap("jump","j",p.global_position.z < -19.9); _tap("jump","w",p.state == Player.St.AIR and p.global_position.z < -20.65); _hold("hands", fired.has("w")); _tap("jump","c",p.state == Player.St.HANG and p.state_time > 0.3), "ok":func(): return best.y > 2.95},
		{"n":"running slash", "pos":Vector3(22,0,0), "h":Vector3(-1,0,0), "dur":2.5, "do":func(): _dir(Vector2(-1,0) if p.global_position.x > 14.8 else Vector2.ZERO); _tap("blade","b",p.global_position.x < 17.6), "ok":func(): return fired.has("hit_blade")},
		{"n":"flip slash", "pos":Vector3(25,0,0), "h":Vector3(-1,0,0), "dur":3.0, "do":func(): _dir(Vector2(-1,0)); _tap("flip","f",p.global_position.x < 19.0); _tap("blade","b",fired.has("f") and t > fired["f"] + 0.2), "ok":func(): return fired.has("hit_blade")},
		{"n":"dive kick", "pos":Vector3(25,0,0), "h":Vector3(-1,0,0), "dur":3.0, "do":func(): _dir(Vector2(-1,0)); _hold("sprint"); _tap("jump","j",p.global_position.x < 19.4); _tap("kick","k",fired.has("j") and t > fired["j"] + 0.15), "ok":func(): return fired.has("hit_kick")},
		{"n":"flip kick", "pos":Vector3(25,0,0), "h":Vector3(-1,0,0), "dur":3.0, "do":func(): _dir(Vector2(-1,0)); _hold("flip", p.global_position.x < 17.9 and p.global_position.x > 15.0 and (not fired.has("f") or t < fired["f"] + 0.3)); (fired.get_or_add("f", t) if p.global_position.x < 17.9 else null); _tap("kick","k",fired.has("f") and t > fired["f"] + 0.25), "ok":func(): return fired.has("hit_kick")},
		{"n":"slide sweep", "pos":Vector3(25,0,0), "h":Vector3(-1,0,0), "dur":3.0, "do":func(): _dir(Vector2(-1,0)); _hold("sprint"); _hold("slide", p.global_position.x < 19.0), "ok":func(): return fired.has("hit_slide")},
	]
func _initialize() -> void:
	if OS.get_cmdline_user_args().size() > 0: only = OS.get_cmdline_user_args()[0]
	map = (load("res://scenes/test_map.tscn") as PackedScene).instantiate()
	for c in map.get_children():
		if c is CanvasLayer or c.name == "CameraRig" or String(c.name).to_upper() == "HUD": c.free()
	root.add_child.call_deferred(map)
	_boot.call_deferred()
func _boot() -> void:
	p = get_first_node_in_group(&"player") as Player
	p.trick_event.connect(func(s: String, q: int): ev.append("%s[%d]" % [s, q]))
	p.state_changed.connect(func(s: StringName): ev.append("->" + String(s)))
	p.hit_landed.connect(func(_n: Node, i: Dictionary): fired["hit_" + String(i.kind)] = t; ev.append("HIT %s %.0f" % [i.kind, i.damage]))
	_make(); _next()
func _next() -> void:
	while true:
		k += 1
		if k >= zones.size(): print("DONE fails=", fails); quit(0 if fails == 0 else 1); return
		if only == "" or zones[k].n == only: break
	for a in InputMap.get_actions(): Input.action_release(a)
	p._teleport(zones[k].pos, zones[k].h); p.health = 100.0
	t = 0.0; ev.clear(); fired.clear(); best = {"y": -99.0, "x": -999.0, "minz": 999.0}
func _physics_process(dt: float) -> bool:
	if p == null or k < 0 or k >= zones.size(): return false
	t += dt
	best.y = maxf(best.y, p.global_position.y); best.x = maxf(best.x, p.global_position.x); best.minz = minf(best.minz, p.global_position.z)
	zones[k].do.call()
	if t >= zones[k].dur:
		var ok: bool = zones[k].ok.call()
		if not ok: fails += 1
		print("%s %-14s end=%s maxy=%.2f | %s" % ["ok  " if ok else "FAIL", zones[k].n, p.global_position.snappedf(0.01), best.y, " ".join(ev).left(330)])
		_next()
	return false
