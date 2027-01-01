extends Node3D
## Pigeons on a roof: they stand about until the player comes near, then they fly off over the edge.
## They are back when he has been away for a while. Costs one distance check per tick while nothing happens.

const SCARE := 3.4
const AWAY := 16.0
const FLIGHT := 5.0
const YAW := [0.3, 2.2, -1.2, 3.6, 1.2]

var _player: Node3D
var _birds: Array[Dictionary] = []
var _t := -1.0


func _ready() -> void:
	for i in YAW.size():
		var b := find_child("bird_%d" % i, true, false) as Node3D
		if b == null:
			continue
		var d := {"body": b, "at": b.position, "axis": Vector3(cos(YAW[i]), 0, sin(YAW[i])), "wings": [], "off": [], "delay": 0.12 * i}
		for side: String in ["l", "r"]:
			var w := find_child("wing_%d_%s" % [i, side], true, false) as Node3D
			if w != null:
				w.visible = false
				d.wings.append(w)
				d.off.append(w.position - b.position)
		_birds.append(d)


func _physics_process(dt: float) -> void:
	if _player == null:
		_player = get_tree().get_first_node_in_group(&"player") as Node3D
		return
	var far := _player.global_position.distance_to(global_position)
	if _t < 0.0:
		if far < SCARE:
			_t = 0.0
			for d in _birds:
				var out: Vector3 = global_basis.inverse() * (global_position - _player.global_position)
				out.y = 0.0
				d.dir = (out.normalized() + Vector3(randf_range(-0.5, 0.5), 0, randf_range(-0.5, 0.5))).normalized()
	elif _t < FLIGHT:
		_t += dt
		for d in _birds:
			_fly(d, _t - float(d.delay))
	elif far > AWAY:
		_t = -1.0
		for d in _birds:
			d.body.position = d.at
			d.body.rotation = Vector3.ZERO
			d.body.visible = true


func _fly(d: Dictionary, t: float) -> void:
	if t <= 0.0:
		return
	var b: Node3D = d.body
	b.visible = t < FLIGHT - 0.8
	b.position = Vector3(d.at) + Vector3(d.dir) * (1.2 * t + 1.5 * t * t) + Vector3.UP * (2.3 * t + 0.25 * t * t)
	var axis: Vector3 = d.axis
	b.rotation.y = lerp_angle(0.0, atan2(axis.z, axis.x) - atan2(d.dir.z, d.dir.x), minf(t * 3.0, 1.0))
	var beat := sin(t * 52.0) * 0.95 + 0.15
	for i in d.wings.size():
		var w: Node3D = d.wings[i]
		w.visible = b.visible
		w.position = b.position + b.basis * Vector3(d.off[i])
		w.basis = b.basis * Basis(axis, beat * (1.0 if i == 0 else -1.0))
