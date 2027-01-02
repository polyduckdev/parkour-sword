extends SceneTree
# Sliding over things, steps and blocked vaults on synthetic obstacles:
# godot --headless --fixed-fps 60 --path . -s res://tests/box_slide_test.gd [-- name filter,another]
# Every frame: the real capsule (1.5 cm smaller) never overlaps anything solid and the shown hips never jump.
const HIP_MAX := 0.0435      # m per 1/60 s on top of what the velocity explains
var p: Player
var world: Node3D
var stuff: Node3D
var cases: Array = []
var i := -1
var c := {}
var t := 0.0
var fails := 0
var ev: Array[String] = []
var seen := {}
var bad := {}
var hip := INF
var lastv := 0.0
var held := 0.0
var top_time := 0.0
var inside := 0
var only := ""
var released := false
var worst := {}
var maxy := 0.0
var rig: Node3D
var cam_y := INF
var cam_v := 0.0
var cam_worst := 0.0
var cam_jerk := 0.0

func _box(pos: Vector3, size: Vector3, tilt := 0.0, yaw := 0.0) -> void:
	var b := StaticBody3D.new(); var cs := CollisionShape3D.new(); var sh := BoxShape3D.new(); sh.size = size; cs.shape = sh
	b.add_child(cs); b.position = pos; b.rotation.x = tilt; b.rotation.y = yaw; stuff.add_child(b)

func _add(n: String, boxes: Array, o := {}) -> void:
	var d := {"n": n, "b": boxes, "v": 5.6, "ang": 0.0, "dur": 3.2, "hold": 99.0, "z": 4.0, "x": 0.0, "y": 0.0}
	d.merge(o, true)
	if not d.has("h") and float(d.v) < 4.0: d.dur = float(d.dur) + 1.5
	if only == "" or Array(only.split(",")).any(func(f: String): return n.contains(f)): cases.append(d)

func _make() -> void:
	# front face of every obstacle at z = 0, he comes from +z
	var crate := [Vector3(0, 0.5, -0.5), Vector3(6, 1, 1)]
	for a: float in [-40, -30, -15, 0, 15, 30, 40]:
		for v: float in [2.0, 5.6, 9.0]:
			_add("crate a%d v%.0f" % [a, v], [crate], {"ang": a, "v": v, "ok": func(): return absf(a) > 36 or p.global_position.z < -1.0})
	for g: float in [0.0, 0.2, 0.5, 0.57, 0.8, 1.2, 2.0]:
		for v: float in [2.5, 5.6, 9.0]:
			for a: float in [0.0, 25.0]:
				_add("wall behind %.2f v%.0f a%.0f" % [g, v, a], [crate, [Vector3(0, 2, -1.25 - g), Vector3(8, 4, 0.5)]], {"v": v, "ang": a})
				_add("thin, wall behind %.2f v%.0f a%.0f" % [g, v, a], [[Vector3(0, 0.5, -0.15), Vector3(6, 1, 0.3)], [Vector3(0, 2, -0.55 - g), Vector3(8, 4, 0.5)]], {"v": v, "ang": a})
	for v: float in [3.0, 5.6, 9.0]:
		_add("two crates v%.0f" % v, [crate, [Vector3(0, 0.5, -1.5), Vector3(6, 1, 1)]], {"v": v, "want": "Box slide"})
		_add("crate gap crate v%.0f" % v, [crate, [Vector3(0, 0.5, -2.0), Vector3(6, 1, 1)]], {"v": v})
		_add("corner v%.0f" % v, [crate, [Vector3(1.2, 2, -3), Vector3(0.5, 4, 8)], [Vector3(0, 2, -2), Vector3(8, 4, 0.5)]], {"v": v, "ang": -20.0})
		_add("single crate off centre v%.0f" % v, [[Vector3(0.45, 0.5, -0.5), Vector3(1, 1, 1)]], {"v": v})
		_add("dummy behind v%.0f" % v, [crate], {"v": v, "dummy": 1.0})
		_add("long hold v%.0f" % v, [[Vector3(0, 0.5, -6), Vector3(4, 1, 12)]], {"v": v, "dur": 6.0, "want": "Box slide", "ok": func(): return p.state == Player.St.BOXSLIDE and p.global_position.y > 0.97 or v > 8.0})
		for r: float in [0.02, 0.12, 0.25, 0.5, 1.0, 1.6]:
			_add("long release %.2f v%.0f" % [r, v], [[Vector3(0, 0.5, -7), Vector3(4, 1, 14)]], {"v": v, "hold": r, "stop": true, "ok": func(): return p.state == Player.St.GROUND and absf(p.global_position.y - 1.0) < 0.03 and p._cap_h > 1.79})
			_add("crate release %.2f v%.0f" % [r, v], [crate], {"v": v, "hold": r})
		_add("slope down v%.0f" % v, [[Vector3(0, 0.5, -1), Vector3(4, 1, 2)], [Vector3(0, -0.13, -4.7), Vector3(4, 1, 6), -0.2]], {"v": v, "y": 0.0})
		_add("beam above v%.0f" % v, [[Vector3(0, 0.5, -4), Vector3(4, 1, 8)], [Vector3(0, 2.25, -4), Vector3(6, 0.4, 3)]], {"v": v, "hold": 0.45, "dur": 7.0, "ok": func(): return p.state != Player.St.BOXSLIDE and p._cap_h > 1.79})
		_add("ceiling too low v%.0f" % v, [crate, [Vector3(0, 1.9, -0.5), Vector3(6, 0.4, 1)]], {"v": v})
		_add("jump off v%.0f" % v, [[Vector3(0, 0.5, -8), Vector3(4, 1, 30)]], {"v": v, "tap": ["jump", 0.55], "z": 9.0, "dur": 2.6})
		_add("slide button v%.0f" % v, [[Vector3(0, 0.5, -6), Vector3(4, 1, 12)]], {"v": v, "tap": ["slide", 0.45]})
		_add("blade v%.0f" % v, [[Vector3(0, 0.5, -6), Vector3(4, 1, 12)]], {"v": v, "tap": ["blade", 0.45]})
		_add("kong v%.0f" % v, [crate], {"v": v, "tap": ["jump", 0.1]})
		_add("kong wall behind v%.0f" % v, [crate, [Vector3(0, 2, -1.75), Vector3(8, 4, 0.5)]], {"v": v, "tap": ["jump", 0.1]})
	# the other button picks the vault: before, together with and after Hands
	for v: float in [4.8, 6.5, 9.0]:
		for d: float in [0.3, 1.0, 1.8]:
			var ob := [[Vector3(0, 0.5, -d * 0.5), Vector3(6, 1, d)]]
			for off: float in [-0.18, 0.0, 0.07]:
				_add("choose kong v%.1f d%.1f t%.2f" % [v, d, off], ob, {"v": v, "act": ["jump", off], "want": "Kong vault", "dur": 2.6})
				_add("choose spin v%.1f d%.1f t%.2f" % [v, d, off], ob, {"v": v, "act": ["twist_left", off], "want": "360 vault", "dur": 2.6})
				_add("choose flip v%.1f d%.1f t%.2f" % [v, d, off], ob, {"v": v, "act": ["flip", off], "want": "Front flip", "dur": 2.6})
		if v > 5.0: _add("kong over two v%.1f" % v, [[Vector3(0, 0.5, -0.5), Vector3(6, 1, 1)], [Vector3(0, 0.5, -2.3), Vector3(6, 1, 0.6)]], {"v": v, "act": ["jump", 0.0], "want": "Kong vault", "dur": 2.6})
	# Hands held while he comes flying at a long block: lies down on it and keeps sliding, no second take-off
	for h: float in [0.95, 1.05, 1.2]:
		for v: float in [5.0, 7.0]:
			for vy: float in ([2.0, -1.0, -3.0] if h < 1.1 else [2.0, -1.0]):
				_add("flying vault %.1f v%.0f vy%.0f" % [h, v, vy], [[Vector3(0, 1.0, -6), Vector3(20, 2, 12)]], {"v": v, "vy": vy, "h": h, "z": 1.2, "dur": 1.2, "want": "->boxslide", "not": "->ground", "ok": func(): return p.global_position.y > 1.97})
	# high walls from a sprint
	for h: float in [1.3, 1.4, 1.5, 1.6, 1.7]:
		for d: float in [0.3, 1.0, 8.0]:
			for a: float in [0.0, 30.0]:
				_add("high %.1f deep %.1f a%.0f" % [h, d, a], [[Vector3(0, h * 0.5, -d * 0.5), Vector3(14, h, d)]], {"v": 9.0, "ang": a, "z": 7.0, "dur": 3.2, "not": "hang", "ok": func(): return p.global_position.z < -d or d > 5.0 and p.global_position.y > h - 0.05})
	# up a wall without Hands
	for h: float in [2.1, 2.5, 2.8, 3.5, 6.0]:
		for a: float in [0.0, 30.0]:
			_add("wallup %.1f a%.0f" % [h, a], [[Vector3(0, h * 0.5, -4), Vector3(30, h, 8)]], {"v": 9.0, "ang": a, "z": 7.0, "hold": -1.0, "dur": 2.5, "want": "Wall sprint", "ok": func(): return (maxy > h - 0.05) if h < 2.6 or h < 2.9 and absf(a) < 1.0 else maxy > 0.9 and maxy < 2.0})
	_add("wallup grab", [[Vector3(0, 1.75, -4), Vector3(30, 3.5, 8)]], {"v": 9.0, "z": 7.0, "hold": -1.0, "dur": 2.2, "grab": true, "want": "->hang"})
	_add("wallup jump", [[Vector3(0, 3, -4), Vector3(30, 6, 8)]], {"v": 9.0, "z": 7.0, "hold": -1.0, "dur": 2.6, "up": "jump", "want": "Wall kick-off"})
	_add("wallup flip", [[Vector3(0, 3, -4), Vector3(30, 6, 8)]], {"v": 9.0, "z": 7.0, "hold": -1.0, "dur": 2.6, "up": "flip", "want": "Back flip"})
	_add("wallup not at run speed", [[Vector3(0, 3, -4), Vector3(30, 6, 8)]], {"v": 5.6, "hold": -1.0, "not": "wallup"})
	_add("wallup not brushing", [[Vector3(0, 3, -4), Vector3(60, 6, 8)]], {"v": 9.0, "ang": 50.0, "hold": -1.0, "not": "wallup"})
	_add("wallup not at low walls", [[Vector3(0, 0.75, -4), Vector3(30, 1.5, 8)]], {"v": 9.0, "z": 7.0, "hold": -1.0, "not": "wallup"})
	# let go every 10 cm along a 4 m block: up on the top if that fits, otherwise over the edge lying down
	for v: float in [3.0, 5.6, 9.0]:
		for cm in range(0, 40):
			for stick: bool in [true, false]:
				_add("letgo v%.0f at %.1f %s" % [v, 0.1 * cm, "stick" if stick else "free"], [[Vector3(0, 0.5, -2), Vector3(6, 1, 4)]], {"v": v, "relz": -0.1 * cm, "stop": not stick, "dur": 2.6, "onto": true})
	# Hands from standing
	for h: float in [0.4, 0.5, 0.8, 1.0, 1.2, 1.4, 1.7, 1.9, 2.1, 2.4, 2.6]:
		for d: float in [0.5, 6.0]:
			for a: float in [0.0, 30.0]:
				for z: float in [0.45, 0.75]:
					if z / cos(deg_to_rad(a)) > 0.86: continue
					_add("stand %.1f deep %.1f a%.0f z%.2f" % [h, d, a, z], [[Vector3(0, h * 0.5, -d * 0.5), Vector3(8, h, d)]], {"v": 0.0, "ang": a, "z": z, "press": 0.3, "dur": 2.6, "ok": func(): return (p.state == Player.St.HANG) if h > 2.05 else (p.global_position.y > h - 0.03 or p.global_position.z < -d or p.state == Player.St.HANG)})
	for h: float in [0.8, 1.3, 1.9, 2.1, 2.5, 3.0, 5.0]:
		for z: float in [0.1, 0.5]:
			for a: float in [0.0, 30.0]:
				_add("edge %.1f z%.1f a%.0f" % [h, z, a], [[Vector3(0, h * 0.5, 5), Vector3(8, h, 10)]], {"v": 0.0, "ang": a, "z": z, "y": h, "press": 0.3, "dur": 2.6, "ok": func(): return (p.state == Player.St.HANG) if h > 2.03 else (p.state == Player.St.GROUND and p.global_position.y < 0.05)})
	_add("edge running", [[Vector3(0, 1.5, 5), Vector3(8, 3, 10)]], {"v": 5.0, "z": 5.0, "y": 3.0, "not": "->hang"})
	_add("stand nothing there", [], {"v": 0.0, "press": 0.3, "ok": func(): return absf(p.global_position.z - 4.0) < 0.05})
	_add("stand huge wall", [[Vector3(0, 3, -2), Vector3(8, 6, 4)]], {"v": 0.0, "z": 0.6, "press": 0.3, "ok": func(): return p.state == Player.St.GROUND})
	# sideways along a ledge
	for d: float in [-1.0, 1.0]:
		for fast: bool in [false, true]:
			var nm := " %s%s" % ["left" if d > 0 else "right", " fast" if fast else ""]
			var hang := {"v": 0.0, "z": 0.6, "press": 0.3, "dur": 9.0, "shimmy": d, "fast": fast}
			var still := func(): return p.state == Player.St.HANG
			_add("shimmy around a block" + nm, [[Vector3(0, 1.2, -1.2), Vector3(3, 2.4, 2.4)]], hang.merged({"ok": func(): return p.state == Player.St.HANG and turned > 2.5}))
			for at: float in [0.9, 2.2, 3.4]:
				_add("shimmy, then climb up %.1f" % at + nm, [[Vector3(0, 1.2, -1.2), Vector3(3, 2.4, 2.4)]], hang.merged({"dur": 6.5, "climb": at, "want": "->climb", "ok": func(): return p.state == Player.St.GROUND and p.global_position.y > 2.37}))
				_add("shimmy, then let go %.1f" % at + nm, [[Vector3(0, 1.2, -1.2), Vector3(3, 2.4, 2.4)]], hang.merged({"dur": 6.5, "climb": at, "button": "slide", "not": "->climb", "ok": func(): return p.state == Player.St.GROUND and p.global_position.y < 0.05}))
			_add("shimmy inner corner" + nm, [[Vector3(0, 1.2, -1.2), Vector3(12, 2.4, 2.4)], [Vector3(2, 1.2, 0), Vector3(1, 2.4, 6)], [Vector3(-2, 1.2, 0), Vector3(1, 2.4, 6)]], hang.merged({"dur": 5.0, "ok": func(): return p.state == Player.St.HANG and turned > 1.5}))
			_add("shimmy against a high wall" + nm, [[Vector3(0, 1.2, -1.2), Vector3(12, 2.4, 2.4)], [Vector3(2, 3, 0), Vector3(1, 6, 6)], [Vector3(-2, 3, 0), Vector3(1, 6, 6)]], hang.merged({"dur": 4.0, "ok": func(): return p.state == Player.St.HANG and absf(p.global_position.x) > 1.0 and absf(p.shimmy) < 0.02}))
			_add("shimmy offset edge" + nm, [[Vector3(0, 1.2, -1.2), Vector3(1.6, 2.4, 2.4)], [Vector3(2.8, 1.24, -1.16), Vector3(4, 2.48, 2.4)], [Vector3(-2.8, 1.16, -1.24), Vector3(4, 2.32, 2.4)]], hang.merged({"dur": 3.0, "ok": func(): return p.state == Player.St.HANG and absf(p.global_position.x) > 2.0}))
			_add("shimmy free end" + nm, [[Vector3(0, 2.3, -0.1), Vector3(3, 0.2, 0.2)]], hang.merged({"dur": 3.0, "ok": func(): return p.state == Player.St.HANG or p.state == Player.St.GROUND and p.global_position.y > 2.3 }))
	_add("flip off", [[Vector3(0, 0.5, -6), Vector3(4, 1, 12)]], {"v": 7.0, "tap": ["flip", 0.45], "want": "flip"})
	# anything he may meet: turned blocks, a wall somewhere behind, a beam above, every button
	var rng := RandomNumberGenerator.new()
	for k in range(240):
		rng.seed = 1000 + k
		var h := rng.randf_range(0.3, 1.9)
		var d := rng.randf_range(0.15, 4.0) if k % 3 else rng.randf_range(0.15, 0.8)
		var bs := [[Vector3(rng.randf_range(-1.2, 1.2), h * 0.5, -d * 0.5 - 0.3), Vector3(rng.randf_range(0.8, 6.0), h, d), 0.0, rng.randf_range(-0.6, 0.6)]]
		if rng.randf() < 0.75:
			var hw := rng.randf_range(0.8, 4.0)
			bs.append([Vector3(rng.randf_range(-1.5, 1.5), hw * 0.5, -d - 0.8 - rng.randf_range(0.0, 2.0)), Vector3(rng.randf_range(1.0, 8.0), hw, 0.5), 0.0, rng.randf_range(-0.8, 0.8)])
		if rng.randf() < 0.3: bs.append([Vector3(0, h + rng.randf_range(0.95, 2.2) + 0.15, -rng.randf_range(0.0, d + 1.5)), Vector3(8, 0.3, 0.4)])
		var o := {"v": rng.randf_range(2.0, 9.0), "ang": rng.randf_range(-35.0, 35.0), "hold": [99.0, -1.0, rng.randf_range(0.0, 1.0)][rng.randi() % 3]}
		if rng.randf() < 0.45: o["act"] = [["jump", "twist_left", "twist_right", "flip"][rng.randi() % 4], rng.randf_range(-0.2, 0.15)]
		_add("random %d" % k, bs, o)
	# low obstacles: one step, speed kept
	for h: float in [0.35, 0.5, 0.65]:
		for d: float in [0.3, 1.0, 6.0]:
			for v: float in [2.5, 5.6, 9.0]:
				for a: float in [0.0, 30.0]:
					_add("low %.2f deep %.1f v%.0f a%.0f" % [h, d, v, a], [[Vector3(0, h * 0.5, -d * 0.5), Vector3(8, h, d)]], {"v": v, "ang": a, "keep": 0.9, "ok": func(): return p.global_position.z < -d or d > 5.0 and p.global_position.y > h - 0.03})
	# ledges in the air, no Hands
	for hh in range(1, 21):
		var h := 0.05 * hh
		for v: float in [2.0, 5.0, 8.0]:
			for a: float in [0.0, 30.0, 50.0]:
				for vy: float in [1.5, -0.5, -3.0]:
					_add("air %.2f v%.0f a%.0f vy%.1f" % [h, v, a, vy], [[Vector3(0, 1.0, -6), Vector3(40, 2, 12)]], {"v": v, "ang": a, "vy": vy, "h": h, "z": 0.42, "hold": -1.0, "dur": 0.9, "keep": 0.85 if h < 0.74 else 0.0, "ok": func(): return h > 0.72 or p.global_position.y > 1.97})

func _initialize() -> void:
	if OS.get_cmdline_user_args().size() > 0: only = OS.get_cmdline_user_args()[0]
	world = Node3D.new(); root.add_child.call_deferred(world)
	var f := StaticBody3D.new(); var cs := CollisionShape3D.new(); var sh := BoxShape3D.new(); sh.size = Vector3(300, 1, 300); cs.shape = sh
	f.add_child(cs); f.position.y = -0.5; world.add_child(f)
	p = (load("res://scenes/player.tscn") as PackedScene).instantiate(); world.add_child(p)
	# the camera only watches: it must not turn the input
	p._cam = Node.new(); p.add_child(p._cam)
	rig = (load("res://scenes/camera_rig.tscn") as PackedScene).instantiate(); world.add_child(rig)
	p.trick_event.connect(func(s: String, _q: int): ev.append(s))
	p.state_changed.connect(func(s: StringName): ev.append("->" + String(s)))
	_make()

func _next() -> void:
	i += 1
	if stuff != null: stuff.free()
	if i >= cases.size():
		print("camera: fastest %.3f m, hardest change %.3f m per 1/60 s" % [cam_worst, cam_jerk])
		if worst.is_empty(): fails += 1; print("FAIL no character model: the hips were not measured (import running?)")
		print("worst hip step beyond velocity (m per 1/60 s): ", worst)
		print("DONE cases=%d fails=%d" % [cases.size(), fails]); quit(0 if fails == 0 else 1); c = {}; return
	c = cases[i]
	stuff = Node3D.new(); world.add_child(stuff)
	for b: Array in c.b: _box(b[0], b[1], b[2] if b.size() > 2 else 0.0, b[3] if b.size() > 3 else 0.0)
	if c.has("dummy"):
		var d := (load("res://scenes/dummy.tscn") as PackedScene).instantiate() as Node3D; d.position = Vector3(0, 0, -1.5 - float(c.dummy)); stuff.add_child(d)
	for a in InputMap.get_actions(): Input.action_release(a)
	var dir := Vector3(0, 0, -1).rotated(Vector3.UP, deg_to_rad(c.ang))
	var pos := Vector3(0, 0, 0) - dir * (float(c.z) / cos(deg_to_rad(c.ang)))
	pos.y = c.y
	if c.has("h"): pos.y = 2.0 - float(c.h)
	p._teleport(pos, dir); p.health = 100.0; p.speed = c.v
	if c.has("h"):
		p._enter_air(false); p._air_time = 0.3; p._cap_h = 1.8; p._cap_y = 0.9; p.velocity = dir * float(c.v) + Vector3(0, c.vy, 0)
	rig._have_follow = false; cam_y = INF; cam_v = 0.0
	rose = -1.0; checked = false
	t = 0.0; ev.clear(); bad.clear(); hip = INF; top_time = -1.0; released = false; inside = 0; maxy = 0.0
	_dir(dir)

func _dir(d: Vector3) -> void:
	# analog strength gives the wanted cruising speed
	var v: float = c.v if c.size() > 0 else 5.6
	if v <= 0.0:
		for a in ["move_left","move_right","move_forward","move_back","sprint"]: Input.action_release(a)
		return
	var m := clampf(pow(minf(v / 5.6, 1.0), 1.0 / 1.35), 0.0, 1.0)
	for a in ["move_left","move_right","move_forward","move_back"]: Input.action_release(a)
	var raw := d * (m * 0.85 + 0.15 if m < 1.0 else 1.0)
	if raw.x > 0.001: Input.action_press("move_right", raw.x)
	if raw.x < -0.001: Input.action_press("move_left", -raw.x)
	if raw.z < -0.001: Input.action_press("move_forward", -raw.z)
	if v > 6.0: Input.action_press("sprint")

func _physics_process(dt: float) -> bool:
	if p == null or not p.is_inside_tree() or p.visual == null: return false
	if c.is_empty():
		if i < 0: _next()
		return false
	t += dt
	maxy = maxf(maxy, p.global_position.y)
	if top_time < 0.0 and (p.state == Player.St.VAULT): top_time = t
	var rel: bool = float(c.hold) < 0.0 or (top_time >= 0.0 and t > top_time + float(c.hold))
	if c.has("relz"):
		released = released or p.global_position.z < float(c.relz)
		rel = released
		if p.box_up: rose = t
		if rose > 0.0 and t < rose + 0.3 and not p.box_up and not checked:
			checked = true
			if p.state != Player.St.GROUND or p.global_position.y < 0.97 or p.global_position.z < -3.85: bad["got up beside it"] = "%s %s" % [p.state_name, p.global_position.snappedf(0.01)]
		if rose > 0.0 and c.stop and c.v < 6.0 and p.global_position.y < 0.97: bad["fell off after getting up"] = "%s" % p.global_position.snappedf(0.01)
		if p.state == Player.St.GROUND and p.state_time > 0.1 and rose < 0.0 and p.global_position.y > 0.9: bad["upright without getting up"] = ""
	if c.has("press") and t < float(c.press): rel = true
	if rel: Input.action_release("hands")
	else: Input.action_press("hands")
	if rel and c.has("stop"):
		for a in ["move_left","move_right","move_forward","move_back"]: Input.action_release(a)
	if c.has("tap") and top_time >= 0.0:
		if t > top_time + c.tap[1] and t < top_time + c.tap[1] + 0.05: Input.action_press(c.tap[0])
		elif t > top_time + c.tap[1] + 0.3: Input.action_release(c.tap[0])
	if c.has("act"):
		# relative to the moment the plain vault would start
		var at := (float(c.z) - (0.85 + 0.11 * float(c.v))) / float(c.v) + float(c.act[1])
		if t >= at and t < at + 0.05 and not Input.is_action_pressed(c.act[0]): Input.action_press(c.act[0])
		elif c.act[0] == "flip":
			if p.state == Player.St.AIR and p.state_time > 0.2: Input.action_release("flip")
		elif t > at + 0.2: Input.action_release(c.act[0])
	if c.has("up") and p.state == Player.St.WALLUP and p.state_time > 0.3: Input.action_press(c.up)
	elif c.has("up") and p.state == Player.St.AIR and p.state_time > 0.4: Input.action_release(c.up)
	if c.has("grab") and p.state == Player.St.WALLUP and p.state_time > 0.15: Input.action_press("hands")
	if c.has("shimmy") and p.state == Player.St.HANG:
		if p.state_time < 0.1: turned = 0.0; lastn = p.wall_normal; lastp = p.global_position
		if p.state_time > 0.3:
			if turned == 0.0 and not Input.is_action_pressed("move_left") and not Input.is_action_pressed("move_right"): Input.action_press("move_left" if c.shimmy > 0 else "move_right")
			if c.fast: Input.action_press("sprint")
			turned += lastn.angle_to(p.wall_normal)
			if lastp.distance_to(p.global_position) > 0.055: bad["jumped"] = "%.2fs %.3f" % [t, lastp.distance_to(p.global_position)]
			for sd: float in [1.0, -1.0]:
				if p._corner.is_empty() and p.hang_hand(sd) == Vector3.INF: bad["hand off the edge"] = "%.2fs %s" % [t, p.global_position.snappedf(0.01)]
		lastn = p.wall_normal; lastp = p.global_position
	if c.has("climb") and "->hang" in ev and p.state == Player.St.HANG and p.state_time > float(c.climb):
		for b in ["move_left", "move_right", "sprint", "hands"]: Input.action_release(b)
		if p._corner.is_empty() or c.get("button", "") == "slide": Input.action_press(c.get("button", "jump"))
	elif c.has("climb") and p.state != Player.St.HANG: Input.action_release(c.get("button", "jump"))
	# right after climbing up he stands: in the air only when there is really nothing below him
	if p.state == Player.St.AIR and p.state_time < dt * 1.5 and p.velocity.y <= 0.0 and ev.size() > 2 and ev[-1] == "->air" and ev[-2] == "->ground" and ev[-3] == "->climb" and p._feet_clearance() < 0.05:
		bad["airborne after the climb"] = "%.2fs %.3f" % [t, p._feet_clearance()]
	# --- overlap ---
	if p.state != Player.St.CLIMB and p.state != Player.St.BAIL:      # the ragdoll moves the capsule there: ragdoll_test
		var q := PhysicsShapeQueryParameters3D.new(); var cap := CapsuleShape3D.new(); cap.radius = p._capsule.radius - 0.015; cap.height = maxf(p._capsule.height - 0.03, cap.radius * 2.0 + 0.001); q.shape = cap; q.collision_mask = 1; q.exclude = [p.get_rid()]
		q.transform.origin = p.global_position + p._shape_node.position
		var hit := p.get_world_3d().direct_space_state.intersect_shape(q, 4)
		if not hit.is_empty() and t > dt * 2.0: bad["overlap"] = "%.2fs %s %s" % [t, p.state_name, p.global_position.snappedf(0.01)]
	if rig._have_follow:
		var cy: float = rig._follow.y
		if cam_y < INF and t > 0.15 and p.state != Player.St.BAIL:
			var cv := cy - cam_y
			if p.state in [Player.St.VAULT, Player.St.BOXSLIDE] or p.state == Player.St.GROUND and p.state_time < 0.4 and cv > 0.0:
				cam_worst = maxf(cam_worst, cv)
				if t > 0.2: cam_jerk = maxf(cam_jerk, absf(cv - cam_v))
				if not c.has("dummy") and (cv > 0.085 or t > 0.2 and absf(cv - cam_v) > 0.03): bad["camera"] = "%.2fs %s step %.3f change %.3f" % [t, p.state_name, cv, cv - cam_v]
			cam_v = cv
		cam_y = cy
	var pp: PosePolish = p.visual.polish
	if pp != null and t > 0.1:
		var h: float = pp.hip_y
		if hip < INF and not p.flip_active and p.state in [Player.St.GROUND, Player.St.AIR, Player.St.SLIDE, Player.St.BOXSLIDE, Player.St.VAULT, Player.St.WALLUP]:
			# the picture is one tick behind the physics
			var vs: Array = [p.velocity.y if p.airborne or p.state == Player.St.VAULT else p.get_real_velocity().y, lastv, last2]
			var d := h - hip
			var over := maxf(d - maxf(vs.max(), 0.0) * dt, minf(vs.min(), 0.0) * dt - d)
			var k: String = ("up " if d > 0 else "down ") + String(p.state_name)
			if over > float(worst.get(k, 0.0)): worst[k] = snappedf(over, 0.001)
			if over > HIP_MAX: bad["hip"] = "%.2fs %s %.3f" % [t, p.state_name, over]
		hip = h
		last2 = lastv; lastv = p.velocity.y if p.airborne or p.state == Player.St.VAULT else p.get_real_velocity().y
	if p.state == Player.St.AIR and p.state_time > 1.5: bad["stuck in air"] = "%s" % p.global_position
	if c.has("keep") and p.state == Player.St.GROUND and "->vault" in ev and not seen.has(i):
		seen[i] = true
		if p.speed < float(c.v) * float(c.keep) and not c.v < 2.5: bad["speed lost"] = "%.2f of %.2f" % [p.speed, c.v]
	if t >= float(c.dur):
		if c.has("ok") and not c.ok.call(): bad["result"] = "%s %s" % [p.state_name, p.global_position.snappedf(0.01)]
		if c.has("want") and not String(c.want) in " ".join(ev): bad["trick"] = c.want
		if c.has("not") and String(c["not"]) in " ".join(ev): bad["unwanted"] = c["not"]
		if (p.state_time > 0.8 or not String(c.n).begins_with("random")) and p.state in [Player.St.VAULT, Player.St.AIR, Player.St.BAIL]: bad["no control"] = p.state_name
		if float(c.hold) < 90.0 and p.state == Player.St.BOXSLIDE and p._can_stand(): bad["still down"] = ""
		if not bad.is_empty(): fails += 1
		if not bad.is_empty() or only != "": print("%s %s | %s end=%s maxy=%.2f v=%.1f | %s" % ["FAIL" if not bad.is_empty() else "ok  ", c.n, bad, p.global_position.snappedf(0.01), maxy, p.speed, " ".join(ev).left(200)])
		_next()
	return false
var last2 := 0.0
var rose := -1.0
var checked := false
var turned := 0.0
var lastn := Vector3.ZERO
var lastp := Vector3.ZERO
