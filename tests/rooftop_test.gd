extends SceneTree
# A bot plays every line of the skyscraper level with the real controller.   -- "name" runs one of them, -- list prints them
# godot --headless --fixed-fps 60 --path . -s res://tests/rooftop_test.gd
const N := Vector3(0, 0, -1)
const S := Vector3(0, 0, 1)
const E := Vector3(1, 0, 0)
const W := Vector3(-1, 0, 0)
const YA := 0.0
const YB := -1.0
const YC := 1.5
const YD := -1.5
const YE := 0.5
const YF := 1.0
const YG := 5.0
const YJ := 1.5
var p: Player
var map: Node
var t := 0.0
var k := -1
var ev: Array[String] = []
var fired := {}
var fails := 0
var best := {}
var only := ""
var zones: Array = []
var respawns := 0

# ---- hands on the controls
func _dir(d: Vector3, m := 1.0) -> void:
	for a in ["move_left","move_right","move_forward","move_back"]: Input.action_release(a)
	if d.x > 0.01: Input.action_press("move_right", d.x * m)
	if d.x < -0.01: Input.action_press("move_left", -d.x * m)
	if d.z > 0.01: Input.action_press("move_back", d.z * m)
	if d.z < -0.01: Input.action_press("move_forward", -d.z * m)
func _hold(a: String, on := true) -> void:
	if on and not Input.is_action_pressed(a): Input.action_press(a)
	elif not on and Input.is_action_pressed(a): Input.action_release(a)
func _tap(a: String, id: String, cond: bool) -> void:
	if cond and not fired.has(id): fired[id] = t; Input.action_press(a)
	elif fired.has(id) and t - fired[id] > 0.08 and t - fired[id] < 0.12: Input.action_release(a)
func _pulse(a: String, every: float, cond: bool) -> void:
	# presses again and again while cond holds
	if cond and t - float(fired.get("pulse_" + a, -9.0)) > every: fired["pulse_" + a] = t; Input.action_press(a)
	elif t - float(fired.get("pulse_" + a, -9.0)) > 0.06: Input.action_release(a)
func _edge(d: Vector3, dist: float) -> bool:
	var a := p.global_position + d * dist
	var q := PhysicsRayQueryParameters3D.create(a + Vector3(0, 0.3, 0), a + Vector3(0, -0.6, 0), 1)
	return p.is_on_floor() and p.get_world_3d().direct_space_state.intersect_ray(q).is_empty()
func _gap_jump(d: Vector3) -> void:
	if _edge(d, 0.45 + p.speed * 0.02): Input.action_release("jump"); Input.action_press("jump"); fired["gj"] = t
	elif fired.has("gj") and t - fired["gj"] > 0.06: Input.action_release("jump")
## towards a line through `at` along d, so that small errors do not grow over a long run
func _line(d: Vector3, at: Vector3, m := 1.0) -> void:
	var off := (at - p.global_position).slide(d)
	off.y = 0.0
	_dir((d + off.limit_length(1.0) * 0.35).normalized(), m)
func _go(a: Vector3, m := 1.0) -> bool:
	var to := a - p.global_position
	to.y = 0.0
	_dir(to.normalized() if to.length() > 0.12 else Vector3.ZERO, m if to.length() > 1.0 else minf(m, 0.35))
	return to.length() < 0.35
## sprint up to an edge, over the gap, hands out, pull up
func _gap(d: Vector3, at: Vector3, sprint := true, hands := true) -> void:
	_line(d, at)
	_hold("sprint", sprint)
	if p.state == Player.St.HANG: _hold("jump", false); _tap("jump", "c", p.state_time > 0.25)
	else: _gap_jump(d)
	_hold("hands", hands and not p.is_on_floor())
func _climb(d: Vector3, at: Vector3, face: float, before := 0.9) -> void:
	# run at a wall, jump, wall step, catch the edge, pull up
	_line(d, at)
	var x := face - p.global_position.dot(d)
	_tap("jump", "j", x < before)
	_tap("jump", "w", p.state == Player.St.AIR and fired.has("j") and t > fired["j"] + 0.13 and x < 0.6)
	_hold("hands", fired.has("j"))
	_tap("jump", "c", p.state == Player.St.HANG and p.state_time > 0.3)
func _up(d: Vector3, at: Vector3) -> void:
	# sprint straight at a high wall, hands only on the way up
	_line(d, at)
	_hold("sprint")
	_hold("hands", p.state == Player.St.WALLUP and p.state_time > 0.25 or p.state == Player.St.HANG)
	_tap("jump", "c", p.state == Player.St.HANG and p.state_time > 0.3)
func _did(x: String) -> bool: return x in " ".join(ev)
func _clean() -> bool: return not _did("->bail") and respawns == 0
func _at() -> Vector3: return p.global_position
func _on(y: float) -> bool: return absf(p.global_position.y - y) < 0.12
func _swing(need: float) -> void:
	if p.state == Player.St.SWING:
		fired.erase("j")
		_dir(S * signf(p.swing_vel))
		_hold("hands")
		_hold("jump", p.swing_vel > need and p.swing_angle > 0.45 and p.swing_angle < 1.3)
	else:
		if p.airborne: _hold("jump", false)
		_dir(S)
		_tap("jump", "j", p.global_position.z > 12.1 and p.is_on_floor() and p.global_position.z < 13.5)
		_hold("hands", not p.is_on_floor())
func _bars() -> void:
	if _at().z > 24.0: fired["over"] = 1
	if fired.has("over"): _dir(Vector3.ZERO); _hold("hands", false); _hold("jump", false)
	else: _swing(1.9 if _at().z < 21.0 else 2.3)
func _drop(button: String, jump := false, flip := false, again := false) -> void:
	_line(S if p.state != Player.St.FINISH else Vector3.ZERO, Vector3(31.5, 0, 0)) if p.state != Player.St.FINISH else _dir(Vector3.ZERO)
	var edge := p.global_position.z > -1.7
	if jump and not flip: _tap("jump", "j", edge)
	if flip: _tap("flip", "j", edge)
	if p.drop_target != null and p.drop_move == &"" and p.state == Player.St.AIR and not Input.is_action_pressed(button) and (not flip or p.flip_angle > 2.2):
		if not fired.has("x") or again: fired["x"] = t; Input.action_press(button)
	else: Input.action_release(button)
func _wallrun(z: float) -> void:
	# along the wall's line to the edge, jump, lean into the wall, kick off at its end
	var side := signf(z - 26.25)
	if not fired.has("j"): _line(W, Vector3(0, 0, z - 0.75 * side))
	else: _dir(Vector3(-1, 0, 0.14 * side))
	_hold("sprint")
	_tap("jump", "j", _edge(W, 0.5 + p.speed * 0.02))
	_hold("hands", fired.has("j") and p.state != Player.St.GROUND)
	_tap("jump", "k", p.state == Player.St.WALLRUN and _at().x < -17.6)
func _run_up(d: Vector3, at: Vector3, off: String) -> void:
	# sprint up a wall that is too high and leave it again
	if fired.has("o"): _dir(Vector3.ZERO)
	else: _line(d, at)
	_hold("sprint", not fired.has("o"))
	if p.state == Player.St.WALLUP and p.state_time > 0.3 and not fired.has("o"): fired["o"] = t
	_hold(off, fired.has("o") and t < float(fired["o"]) + (0.1 if off == "jump" else 0.42))
func _chimney() -> void:
	# through the gap between the flues, from wall to wall
	_hold("hands", false); _hold("sprint", false)
	var n := " ".join(ev).count("Tic-tac")
	var side := -1.0 if n % 2 == 0 else 1.0
	if not fired.has("j"):
		_dir(Vector3(-0.35, 0, -1).normalized()) if _at().z < -1.0 else _line(N, Vector3(-39.1, 0, 0))
		_tap("jump", "j", _at().z < -2.2)
	else:
		_dir(Vector3(side * 0.7, 0, -0.7))
		_pulse("jump", 0.12, p.state == Player.St.AIR and t > fired["j"] + 0.12)
func _shimmy() -> void:
	# hang on the west face of the drop house, go round its south-west corner
	if not fired.has("hang"):
		_climb(E, Vector3(0, YD, -2.6), 29.0)
		fired.erase("c")
		_hold("jump", fired.has("j") and t < fired["j"] + 0.08 or fired.has("w") and t < fired["w"] + 0.08)
		if p.state == Player.St.HANG: fired["hang"] = t
	else:
		_hold("hands"); _hold("jump", false)
		# along the wall: seen from his side always to his right
		_dir(p.heading.cross(Vector3.UP))

func _make() -> void:
	zones = [
		{"n":"A > B gap 3 m, 1 m down", "pos":Vector3(0,YA,5), "h":N, "dur":3.2, "do":func(): _gap(N, Vector3(0,0,0), true, false), "ok":func(): return _at().z < -15.5 and best.miny > -1.1 and _clean()},
		{"n":"vault line B", "pos":Vector3(-12.3,YB,-23), "h":E, "dur":8.0, "do":func(): _line(E, Vector3(0,0,-23)); _hold("sprint"); _hold("hands"); if _at().x > 14.6: _dir(Vector3.ZERO); _hold("sprint", false), "ok":func(): return best.x > 14.3 and _clean()},
		{"n":"kong gap", "pos":Vector3(-0.5,YB,-20.2), "h":E, "dur":6.0, "do":func(): _line(E, Vector3(0,0,-20.2 if _at().x < 6.3 else -23.0)); _hold("sprint"); _hold("hands", _at().x > 7.6 and _at().x < 11.0); _tap("jump","j",_at().x > 8.5); if _at().x > 12.9 and p.is_on_floor(): _dir(W); _hold("sprint", false), "ok":func(): return _did("Kong") and best.x > 13.3 and _clean()},
		{"n":"B > C edge 2.5 m", "pos":Vector3(14.2,YB,-23), "h":E, "dur":4.5, "do":func(): _gap(E, Vector3(0,0,-23)), "ok":func(): return _at().x > 20.5 and best.y > 1.45 and _clean()},
		{"n":"slide over 4 m", "pos":Vector3(17.4,YB,-33), "h":W, "dur":3.2, "do":func(): _line(W, Vector3(0,0,-33)); _hold("sprint"); _hold("hands", _at().x > 8.6), "ok":func(): return _did("Box slide") and best.minx < 8.6 and _clean()},
		{"n":"slide under 1.05 m", "pos":Vector3(8.5,YB,-33), "h":W, "dur":2.6, "do":func(): _line(W, Vector3(0,0,-33)); _hold("sprint"); _hold("slide", _at().x < 6.6 and _at().x > 3.4), "ok":func(): return best.minx < 2.6 and best.y < -0.6 and _clean()},
		{"n":"1.5 m wall from a sprint", "pos":Vector3(10.0,YB,-30.8), "h":W, "dur":3.5, "do":func(): _line(W, Vector3(0,0,-30.8)); _hold("sprint"); _hold("hands", _at().x < 3.0 and _at().x > -2.5), "ok":func(): return best.minx < -3.0 and _clean()},
		{"n":"whole line B west", "pos":Vector3(17.4,YB,-33), "h":W, "dur":7.5, "do":func(): _line(W, Vector3(0,0,-33)); _hold("sprint"); _hold("hands", _at().x > 9.2 or _at().x < 2.4 and _at().x > -2.5); _hold("slide", _at().x < 6.6 and _at().x > 3.4), "ok":func(): return best.minx < -4.0 and _clean()},
		{"n":"stair B > G, 6 m", "pos":Vector3(-13.4,YB,-16), "h":N, "dur":7.0, "do":func(): _line(N, Vector3(-13.4,0,0)); if _at().z < -27.0: _dir(W), "ok":func(): return best.y > 4.9 and _at().x < -14.0 and _clean()},
		{"n":"steps 0.1-0.7 m", "pos":Vector3(21.6,YC,-23), "h":E, "dur":4.5, "do":func(): _line(E, Vector3(0,0,-23)); _hold("sprint"); _hold("hands", _at().x > 34.9 and _at().x < 38.0), "ok":func(): return best.x > 44.0 and _clean()},
		{"n":"sky bridge C > J", "pos":Vector3(41,YC,-23), "h":E, "dur":3.5, "do":func(): _line(E, Vector3(0,0,-23)); _hold("sprint"); if _at().x > 58.0: _dir(Vector3.ZERO); _hold("sprint", false), "ok":func(): return best.x > 57.5 and best.miny > 1.4 and _clean()},
		{"n":"35 degree roof", "pos":Vector3(36,YC,-26), "h":N, "dur":4.5, "do":func(): _line(N, Vector3(35.2,0,0)); if _at().z < -33.4: _dir(Vector3.ZERO), "ok":func(): return best.y > 4.5 and _clean()},
		{"n":"35 degree roof, over the ridge, 3.5 m down", "pos":Vector3(36,YC,-26), "h":N, "dur":7.0, "do":func(): _line(N, Vector3(35.2,0,0), 0.7); if _at().z < -34.0: _dir(Vector3.ZERO), "ok":func(): return best.y > 4.5 and _on(YC) and _at().z < -34.0 and respawns == 0},
		{"n":"C > D gap 4.5 m", "pos":Vector3(31.8,1.65,-19.6), "h":S, "dur":3.0, "do":func(): _gap(S, Vector3(31.8,0,0)); if _at().z > -4.6: _dir(Vector3.ZERO); _hold("sprint", false), "ok":func(): return _at().z > -6.0 and _on(1.5) and _clean()},
		{"n":"drop stab", "pos":Vector3(31.5,1.5,-4.4), "h":S, "dur":3.5, "do":func(): _drop("blade"), "ok":func(): return _did("Death from above") and _clean()},
		{"n":"stomp chain", "pos":Vector3(31.5,1.5,-4.4), "h":S, "dur":4.5, "do":func(): _drop("kick", false, false, true), "ok":func(): return _did("Head stomp") and _did("Stomp chain") and _clean()},
		{"n":"heel drop", "pos":Vector3(31.5,1.5,-5.0), "h":S, "dur":3.5, "do":func(): _drop("kick", true, true), "ok":func(): return _did("Heel drop") and _clean()},
		{"n":"three bars", "pos":Vector3(25,YD,7), "h":S, "dur":22.0, "do":func(): _bars(), "ok":func(): return " ".join(ev).count("Bar catch") >= 3 and _at().z > 24.0 and best.y > -0.6 and _clean()},
		{"n":"D > A gap 4 m, 1.5 m up", "pos":Vector3(27.5,YD,3), "h":W, "dur":4.5, "do":func(): _gap(W, Vector3(0,0,3)), "ok":func(): return _at().x < 16.0 and best.miny > -3.2 and best.y > -0.05 and _clean()},
		{"n":"D > E gap 2 m, 2 m up", "pos":Vector3(28.5,YD,23.7), "h":W, "dur":4.5, "do":func(): _gap(W, Vector3(0,0,23.7)), "ok":func(): return _at().x < 18.0 and best.y > 0.45 and _clean()},
		{"n":"wall run, wall on the right", "pos":Vector3(6,YE,26), "h":W, "dur":4.5, "do":func(): _wallrun(24.0), "ok":func(): return _did("->wallrun") and _at().x < -20.0 and best.miny > -0.3 and _clean()},
		{"n":"wall run, wall on the left", "pos":Vector3(6,YE,26.5), "h":W, "dur":4.5, "do":func(): _wallrun(28.5), "ok":func(): return _did("->wallrun") and _at().x < -20.0 and best.miny > -0.3 and _clean()},
		{"n":"climb 2.0 m", "pos":Vector3(-28,YF,25.75), "h":W, "dur":4.0, "do":func(): _climb(W, Vector3(0,0,25.75), 35.0, 1.2), "ok":func(): return best.y > 2.95 and _clean()},
		{"n":"climb 2.5 m", "pos":Vector3(-2,YA,10.2), "h":E, "dur":4.5, "do":func(): _climb(E, Vector3(0,0,10.2), 6.0, 1.2), "ok":func(): return best.y > 2.45 and _clean()},
		{"n":"climb 3.0 m", "pos":Vector3(-26,YF,-9.8), "h":W, "dur":5.0, "do":func(): _climb(W, Vector3(0,0,-9.8), 36.5, 1.1), "ok":func(): return best.y > 3.95 and _clean()},
		{"n":"sprint up and grab, 3 m", "pos":Vector3(-0.4,YB,-15.6), "h":N, "dur":4.5, "do":func(): _up(N, Vector3(-0.4,0,0)), "ok":func(): return _did("Wall sprint") and best.y > 1.95 and _clean()},
		{"n":"sprint up the 4 m wall, kick off", "pos":Vector3(-29,YF,6), "h":N, "dur":5.0, "do":func(): _run_up(N, Vector3(-29,0,0), "jump"), "ok":func(): return _did("Wall sprint") and _did("Wall kick-off") and _clean()},
		{"n":"sprint up the 6 m wall, wall flip", "pos":Vector3(-34.9,YG,-13), "h":N, "dur":5.5, "do":func(): _run_up(N, Vector3(-34.9,0,0), "flip"), "ok":func(): return _did("Wall sprint") and _did("Back flip") and _clean()},
		{"n":"tic-tac in the corner", "pos":Vector3(-28.6,YF,-5.6), "h":Vector3(-1,0,-1).normalized(), "dur":4.0, "do":func(): _tictac(), "ok":func(): return (_did("Tic-tac") or _did("Wall step")) and best.y > 3.95 and _clean()},
		{"n":"chimney 2 m", "pos":Vector3(-39,YF,2.6), "h":N, "dur":4.0, "do":func(): _chimney(), "ok":func(): return " ".join(ev).count("Tic-tac") >= 2 and best.y > 2.0 and _clean()},
		{"n":"F2 > F1 gap 5 m", "pos":Vector3(-26.5,YF,27.5), "h":N, "dur":4.0, "do":func(): _gap(N, Vector3(-28,0,0)), "ok":func(): return _at().z < 10.0 and best.y > 0.95 and best.miny > -1.6 and _clean()},
		{"n":"F1 > A gap 4 m, 1 m down", "pos":Vector3(-32,YF,-1), "h":E, "dur":3.5, "do":func(): _gap(E, Vector3(0,0,-1), true, false); if _at().x > -13.0: _dir(Vector3.ZERO); _hold("sprint", false), "ok":func(): return _at().x > -16.0 and _on(YA) and _clean()},
		{"n":"A > F1 back", "pos":Vector3(-4,YA,-1), "h":W, "dur":4.5, "do":func(): _gap(W, Vector3(0,0,-1)), "ok":func(): return _at().x < -20.0 and best.y > 0.95 and _clean()},
		{"n":"E > A gap 3.5 m", "pos":Vector3(-2,YE,27.5), "h":N, "dur":3.0, "do":func(): _gap(N, Vector3(-2,0,0), true, false), "ok":func(): return _at().z < 14.0 and best.miny > -0.1 and _clean()},
		{"n":"A > E back", "pos":Vector3(-2,YA,3), "h":S, "dur":3.5, "do":func(): _gap(S, Vector3(-2,0,0)), "ok":func(): return _at().z > 17.5 and best.y > 0.45 and _clean()},
		{"n":"balance beam E > A", "pos":Vector3(-6,YE,20), "h":N, "dur":7.0, "do":func(): _line(N, Vector3(-6,0,0), 0.45), "ok":func(): return _at().z < 12.2 and best.miny > -0.1 and _clean()},
		{"n":"drop 4 m G > F1, roll", "pos":Vector3(-26,YG,-17), "h":S, "dur":3.5, "do":func(): _line(S, Vector3(-26,0,0)); _tap("slide","s",p.state == Player.St.AIR and _at().y < 2.3 and p.velocity.y < -4.0), "ok":func(): return _on(YF) and best.y < 5.3 and _clean()},
		{"n":"J > cradle > D", "pos":Vector3(67,YJ,11), "h":W, "dur":4.5, "do":func(): _gap(W, Vector3(0,0,11), true, false), "ok":func(): return _at().x < 42.0 and best.miny > -1.7 and _clean()},
		{"n":"helipad", "pos":Vector3(67,YJ,-0.5), "h":N, "dur":3.5, "do":func(): _line(N, Vector3(67,0,0), 0.7); if _at().z < -14.0: _dir(Vector3.ZERO), "ok":func(): return _on(YJ + 1.2) and _clean()},
		{"n":"shimmy round a corner", "pos":Vector3(23,YD,-2.6), "h":E, "dur":12.0, "do":func(): _shimmy(), "ok":func(): return fired.has("hang") and (_did("->corner") or best.x > 29.6) and best.z > -1.2 and p.state == Player.St.HANG},
		{"n":"flips on the free roof", "pos":Vector3(0,YA,6), "h":N, "dur":3.5, "do":func(): _dir(N); _hold("flip", t > 0.9 and t < 1.22), "ok":func(): return _did("Front flip") and _clean()},
		{"n":"fall and come back", "pos":Vector3(-8,YA,-1), "h":W, "dur":6.0, "do":func(): _dir(W if respawns == 0 else Vector3.ZERO), "ok":func(): return respawns == 1 and p.is_on_floor() and _on(YA) and _at().x > -16.0 and float(fired.get("back", 99.0)) < 6.0},
		{"n":"whole round", "pos":Vector3(0,YA,5), "h":N, "dur":46.0, "do":func(): _round(), "ok":func(): return int(fired.get("leg", 0)) >= 8 and _clean()},
	]
	_secret_zones()
func _tictac() -> void:
	# at 45 degrees to the high wall, step off it onto the 3 m platform
	_dir(Vector3(-1, 0, -1).normalized() if not fired.has("w") else W)
	_tap("jump", "j", _at().z < -10.3)
	_tap("jump", "w", fired.has("j") and t > fired["j"] + 0.13 and p.state == Player.St.AIR and _at().z < -11.1)
	_hold("hands", fired.has("w") and t > fired["w"] + 0.1)
	_tap("jump", "c", p.state == Player.St.HANG and p.state_time > 0.3)
## The round trip without a teleport: A > B > C > D > E > F2 > F1 > A
func _round() -> void:
	var leg := int(fired.get("leg", 0))
	var a := _at()
	var next := func(): fired["leg"] = leg + 1; fired.erase("j"); fired.erase("c"); fired.erase("gj"); fired.erase("k"); Input.action_release("jump"); ev.append("LEG%d@%.1f" % [leg + 1, t])
	match leg:
		0:
			_gap(N, Vector3(0,0,0), true, false)
			if a.z < -17.5: next.call()
		1:
			_hold("sprint", false); _hold("hands", false)
			if _go(Vector3(-0.6, 0, -19.9)): next.call()
		2:
			_line(E, Vector3(0,0,-20.0)); _hold("sprint")
			if a.x > 5.0: next.call()
		3:
			_gap(E, Vector3(0,0,-20.0))
			if a.x > 21.5 and p.is_on_floor(): next.call()
		4:
			_hold("hands", false)
			if not fired.has("g"):
				_hold("sprint", false)
				if _go(Vector3(31.8,0,-20.9)): fired["g"] = t
			else:
				_gap(S, Vector3(31.8,0,0))
				if a.z > -5.4 and p.is_on_floor(): next.call()
		5:
			_hold("hands", false); _hold("sprint", false)
			_tap("slide", "s", p.state == Player.St.AIR and a.y < -0.4)
			if a.y > 0.0 and a.x > 28.8: _dir(W)
			elif _go(Vector3(26.5,0,3)) and a.y < -1.3: next.call()
		6:
			_gap(W, Vector3(0,0,3))
			if a.x < 14.0 and p.is_on_floor(): next.call()
		7:
			_hold("hands", false); _hold("sprint", false)
			if _go(Vector3(0, 0, 5)): next.call()
func _secret_zones() -> void:
	zones.append_array([
		{"n":"marker and restart", "pos":Vector3(4,YB,-23), "h":E, "dur":4.0, "do":func(): _marker(), "ok":func(): return fired.get("m2", INF) < 0.5 and fired.get("m4", INF) < 0.5 and p.is_on_floor()},
		{"n":"secret 1", "pos":Vector3(-18,YG,-36.5), "h":E, "dur":8.0, "do":func(): _line(E, Vector3(0,0,-36.5), 0.45 if _at().x > -16.5 else 0.45); if not p.is_on_floor(): _dir(Vector3.ZERO), "ok":func(): return fired.has("secret_skip") and not _did("->bail")},
		{"n":"secret 2", "pos":Vector3(-16,5.5,21), "h":S, "dur":8.0, "do":func(): _go(Vector3(-16,0,22.6), 0.35), "ok":func(): return _secrets()._gig_left > 0.0 and _clean()},
		{"n":"secret 3", "pos":Vector3(38.2,3.35,16.6), "h":E, "dur":22.0, "do":func(): _jib(), "ok":func(): return fired.has("secret_jib") and _clean()},
		{"n":"secret 4", "pos":Vector3(-10,YA,1), "h":N, "dur":24.0, "do":func(): _go(Vector3(-9.5,0,-3.5) if fmod(t, 11.0) < 7.0 else Vector3(-1,0,9.5)), "ok":func(): return fired.has("secret_cat") and _clean()},
		{"n":"secret 5", "pos":Vector3(59,YJ,12.8), "h":W, "dur":40.0, "do":func(): _gallery(), "ok":func(): return fired.has("secret_gallery") and _clean()},
	])
## what the phone menu does: marker, somewhere else, back to the marker, back to the start
func _marker() -> void:
	var step := int(t / 0.6)
	if step == 1 and not fired.has("m1"): fired["m1"] = _at(); p.set_marker()
	if step == 2 and not fired.has("m"): fired["m"] = t; p._teleport(Vector3(31, 1.5, -18), N)
	if step == 3 and not fired.has("g"): fired["g"] = t; p.goto_marker()
	if step == 4 and not fired.has("m2"): fired["m2"] = _at().distance_to(fired["m1"])
	if step == 5 and not fired.has("r"): fired["r"] = t; p.respawn()
	if step == 6 and not fired.has("m4"): fired["m4"] = _at().distance_to(map.get_node(^"SpawnPoint").global_position)
func _secrets() -> Node: return map.get_node(^"Secrets")
func _jib() -> void:
	var a := Vector3(36.6, 0, 17.35); var b := Vector3(49.0, 0, 11.17); var d := (b - a).normalized()
	var s := (_at() - a).slide(Vector3.UP).dot(d)
	_go(a + d * minf(s + 0.9, (b - a).length()), 0.35)
func _gallery() -> void:
	# over the edge of J onto the narrow ledge, along it to the bridge, in through the missing pane
	var a := _at()
	if a.y > 1.0 and not fired.has("down"):
		if _go(Vector3(57.35, 0, 12.8), 0.3): fired["down"] = t
		return
	if a.y > -1.5 and a.x < 58.0 and a.y > 1.0 or p.state == Player.St.HANG or p.state == Player.St.VAULT:
		_hold("hands", t < fired["down"] + 2.0); _dir(W, 0.4) if t < fired["down"] + 1.5 and p.state != Player.St.HANG else _dir(Vector3.ZERO)
		_tap("slide", "let", p.state == Player.St.HANG and p.state_time > 0.5); return
	_hold("hands", false); _hold("slide", false)
	if a.z > -21.3: _line(N, Vector3(56.72, 0, 0), 0.4)
	elif a.z > -22.6 and a.x > 55.0: _go(Vector3(56.3, 0, -23.0), 0.5)
	else: _go(Vector3(52.0, 0, -23.0), 0.5)

# ---- runner
func _initialize() -> void:
	if OS.get_cmdline_user_args().size() > 0: only = OS.get_cmdline_user_args()[0]
	map = (load(OS.get_environment("ROOF_SCENE") if OS.has_environment("ROOF_SCENE") else "res://scenes/rooftops.tscn") as PackedScene).instantiate()
	for c in map.get_children():
		if c is CanvasLayer and c.name != "Combo" or c.name == "CameraRig": c.free()
	root.add_child.call_deferred(map)
	_boot.call_deferred()
func _boot() -> void:
	p = get_first_node_in_group(&"player") as Player
	p.trick_event.connect(func(s: String, q: int): ev.append("%s[%d]" % [s, q]))
	p.state_changed.connect(func(s: StringName): ev.append("->" + String(s)))
	p.respawned.connect(func(): respawns += 1; ev.append("RESPAWN@%.1f" % t); fired["back"] = t)
	_make()
	if only == "list":
		for z: Dictionary in zones: print(z.n)
		quit(); return
	_next()
func _next() -> void:
	while true:
		k += 1
		if k >= zones.size(): print("DONE %d lines, fails=%d" % [zones.size(), fails]); quit(0 if fails == 0 else 1); return
		if only == "" or (zones[k].n as String).contains(only): break
	for a in InputMap.get_actions(): Input.action_release(a)
	_secrets()._found.clear(); _secrets()._cat_runs = 0; _secrets()._cat_away = true; _secrets()._cat_t = -1.0
	p._teleport(zones[k].pos, zones[k].h); p.health = 100.0
	t = 0.0; respawns = 0; ev.clear(); fired.clear(); best = {"y": -99.0, "x": -999.0, "z": -999.0, "minx": 999.0, "minz": 999.0, "miny": 999.0}
func _physics_process(dt: float) -> bool:
	if p == null or k < 0 or k >= zones.size(): return false
	t += dt
	var a := p.global_position
	best.y = maxf(best.y, a.y); best.x = maxf(best.x, a.x); best.z = maxf(best.z, a.z); best.minx = minf(best.minx, a.x); best.minz = minf(best.minz, a.z); best.miny = minf(best.miny, a.y)
	for s: StringName in _secrets()._found:
		if not fired.has("secret_" + String(s)): fired["secret_" + String(s)] = t
	zones[k].do.call()
	if t >= zones[k].dur or (zones[k].n == "whole round" and int(fired.get("leg", 0)) >= 8):
		var ok: bool = zones[k].ok.call()
		if not ok: fails += 1
		print("%s %-42s end=%s y=%.2f..%.2f | %s" % ["ok  " if ok else "FAIL", zones[k].n, a.snappedf(0.01), best.miny, best.y, " ".join(ev).left(330)])
		_next()
	return false
