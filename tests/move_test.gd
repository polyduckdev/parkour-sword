extends SceneTree
# Headless movement test: godot --headless --fixed-fps 60 --path . -s res://tests/move_test.gd [-- scenario_name]
const PlayerScript := preload("res://scripts/player/player.gd")
var player: Player
var world: Node3D
var t := 0.0
var scen_i := -1
var scen := {}
var ev_i := 0
var log_t := 0.0
var events_seen: Array[String] = []
var max_y := 0.0
var only := ""
var fails := 0

const ACTIONS := ["move_left","move_right","move_forward","move_back","look_left","look_right","look_up","look_down","jump","sprint","hands","slide","flip","twist_left","twist_right","twist_mod","kick","blade","weapon_swap","lock_on","marker_set","marker_go","slowmo","help","respawn","pause"]

func box(pos: Vector3, size: Vector3, nm := "box") -> void:
	var b := StaticBody3D.new(); b.name = nm
	var cs := CollisionShape3D.new(); var sh := BoxShape3D.new(); sh.size = size; cs.shape = sh
	b.add_child(cs); b.position = pos; b.collision_layer = 1; world.add_child(b)

func _initialize() -> void:
	for a in ACTIONS:
		if not InputMap.has_action(a): InputMap.add_action(a, 0.1)
	var args := OS.get_cmdline_user_args()
	if args.size() > 0: only = args[0]
	world = Node3D.new(); root.add_child(world)
	box(Vector3(0,-0.5,0), Vector3(400,1,400), "floor")
	box(Vector3(0,0.5,-20), Vector3(6,1,1), "wall1")          # 1 m vault wall, near face z=-19.5
	box(Vector3(20,1.25,-20), Vector3(6,2.5,1), "wall25")     # 2.5 m wall
	box(Vector3(40,1.5,-20), Vector3(6,3.0,1), "wall30")      # 3 m wall
	box(Vector3(-20.5,3,-20), Vector3(1,6,30), "wallrun")     # face at x=-20
	box(Vector3(60,1.25,-20), Vector3(6,0.4,0.4), "beam")     # underside at 1.05
	box(Vector3(80,1.5,-10), Vector3(6,3,6), "block3")        # 3 m platform, top z from -13..-7
	box(Vector3(100,0.5,-20), Vector3(6,1,4), "deep1")        # deep 1 m block (vault onto)
	player = PlayerScript.new(); player.name = "Player"
	world.add_child(player)
	player.trick_event.connect(func(txt: String, q: int): events_seen.append("%s[%d]" % [txt, q]))
	player.state_changed.connect(func(s: StringName): events_seen.append("->" + String(s)))
	_boot.call_deferred()

func _boot() -> void:
	next_scenario()

func scenarios() -> Array:
	return [
		{"name":"sprint", "pos":Vector3(0,0,50), "dur":4.0, "log":1.0, "ev":[[0.0,"move_forward",1.0],[0.0,"sprint",1.0]]},
		{"name":"run_stop", "pos":Vector3(0,0,50), "dur":3.5, "log":0.5, "ev":[[0.0,"move_forward",1.0],[2.0,"move_forward",0.0]]},
		{"name":"turn90", "pos":Vector3(0,0,50), "dur":3.5, "log":0.25, "ev":[[0.0,"move_forward",1.0],[2.0,"move_forward",0.0],[2.0,"move_right",1.0]]},
		{"name":"jump", "pos":Vector3(0,0,50), "dur":1.5, "log":0.1, "ev":[[0.2,"jump",1.0],[0.3,"jump",0.0]]},
		{"name":"run_jump", "pos":Vector3(0,0,50), "dur":4.0, "log":0.5, "ev":[[0.0,"move_forward",1.0],[0.0,"sprint",1.0],[3.0,"jump",1.0],[3.1,"jump",0.0]]},
		{"name":"backflip_tuck", "pos":Vector3(0,0,50), "dur":2.0, "log":0.2, "ev":[[0.2,"flip",1.0],[0.70,"flip",0.0]]},
		{"name":"backflip_notuck", "pos":Vector3(0,0,50), "dur":3.5, "log":0.5, "ev":[[0.2,"flip",1.0],[0.25,"flip",0.0]]},
		{"name":"run_frontflip", "pos":Vector3(0,0,50), "dur":3.5, "log":0.25, "ev":[[0.0,"move_forward",1.0],[0.0,"sprint",1.0],[2.0,"flip",1.0],[2.48,"flip",0.0]]},
		{"name":"tuck_held_land", "pos":Vector3(0,0,50), "dur":2.0, "log":0.25, "ev":[[0.2,"jump",1.0],[0.3,"jump",0.0],[0.35,"sprint",1.0]]},
		{"name":"vault_speed", "pos":Vector3(0,0,-8), "dur":3.5, "log":0.25, "ev":[[0.0,"move_forward",1.0],[0.0,"hands",1.0]]},
		{"name":"vault_kong", "pos":Vector3(0,0,0), "dur":4.0, "log":0.25, "ev":[[0.0,"move_forward",1.0],[0.0,"sprint",1.0],[0.0,"hands",1.0],[2.84,"jump",1.0],[2.95,"jump",0.0]]},
		{"name":"vault_onto", "pos":Vector3(100,0,-8), "dur":3.5, "log":0.25, "ev":[[0.0,"move_forward",1.0],[0.0,"hands",1.0]]},
		{"name":"nohands_wall", "pos":Vector3(0,0,-8), "dur":3.0, "log":0.5, "ev":[[0.0,"move_forward",1.0]]},
		{"name":"wall25_climb", "pos":Vector3(20,0,-12), "dur":5.0, "log":0.25, "ev":[[0.0,"move_forward",1.0],[1.55,"jump",1.0],[1.6,"jump",0.0],[1.55,"hands",1.0],[2.6,"jump",1.0],[2.7,"jump",0.0]]},
		{"name":"wall30_step", "pos":Vector3(40,0,-12), "dur":5.0, "log":0.25, "ev":[[0.0,"move_forward",1.0],[1.62,"jump",1.0],[1.66,"jump",0.0],[1.80,"jump",1.0],[1.85,"jump",0.0],[1.8,"hands",1.0],[3.0,"jump",1.0],[3.1,"jump",0.0]]},
		{"name":"wallrun", "pos":Vector3(-19.3,0,10), "dur":4.5, "log":0.2, "ev":[[0.0,"move_forward",1.0],[0.0,"sprint",1.0],[2.0,"jump",1.0],[2.05,"jump",0.0],[2.15,"hands",1.0]]},
		{"name":"slide_beam", "pos":Vector3(60,0,-8), "dur":4.0, "log":0.25, "ev":[[0.0,"move_forward",1.0],[0.0,"sprint",1.0],[1.55,"slide",1.0],[2.6,"slide",0.0]]},
		{"name":"drop3_normal", "pos":Vector3(80,3,-10), "dur":3.5, "log":0.5, "ev":[[0.0,"move_forward",1.0]]},
		{"name":"drop3_roll", "pos":Vector3(80,3,-10), "dur":3.5, "log":0.5, "ev":[[0.0,"move_forward",1.0],[1.72,"slide",1.0],[1.95,"slide",0.0]]},
		{"name":"drop3_precision", "pos":Vector3(80,3,-10), "dur":3.5, "log":0.5, "ev":[[0.0,"move_forward",1.0],[1.3,"move_forward",0.0],[1.3,"hands",1.0]]},
	]

func next_scenario() -> void:
	while true:
		scen_i += 1
		var all := scenarios()
		if scen_i >= all.size():
			print("DONE fails=", fails)
			quit(0 if fails == 0 else 1)
			return
		scen = all[scen_i]
		if only == "" or only == scen.name: break
	for a in ACTIONS: Input.action_release(a)
	player.call("_teleport", scen.pos, Vector3(0,0,-1))
	player.health = 100.0
	t = 0.0; ev_i = 0; log_t = 0.0; max_y = -99.0
	events_seen.clear()
	(scen.ev as Array).sort_custom(func(a, b): return a[0] < b[0])
	print("\n=== ", scen.name, " ===")

func _physics_process(delta: float) -> bool:
	if scen.is_empty(): return false
	var evs: Array = scen.ev
	while ev_i < evs.size() and evs[ev_i][0] <= t:
		var e: Array = evs[ev_i]
		if e[2] > 0.0: Input.action_press(e[1], e[2])
		else: Input.action_release(e[1])
		ev_i += 1
	max_y = maxf(max_y, player.global_position.y)
	if t >= log_t:
		log_t += scen.log
		print("t=%.2f %s pos=(%.2f,%.2f,%.2f) v=(%.2f,%.2f,%.2f) spd=%.2f flip=%.0f tuck=%.2f" % [t, player.state_name, player.global_position.x, player.global_position.y, player.global_position.z, player.velocity.x, player.velocity.y, player.velocity.z, player.speed, rad_to_deg(player.flip_angle), player.tuck])
	t += delta
	if t >= scen.dur:
		print("END pos=(%.2f,%.2f,%.2f) max_y=%.2f hp=%.0f events: %s" % [player.global_position.x, player.global_position.y, player.global_position.z, max_y, player.health, " ".join(events_seen)])
		next_scenario()
	return false
