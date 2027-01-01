class_name DustPuff
extends Node3D
## Small ground dust puff for landings, slides and rolls; frees itself.
##     DustPuff.spawn(parent, world_pos, strength, drift)
## strength 0.3 (footstep scuff) .. 1 (normal landing) .. 2 (hard landing); `drift` (optional) is a world direction the dust
## is carried in, e.g. -velocity while sliding.

const SCENE_PATH := "res://scenes/dust_puff.tscn"

static var _scene: PackedScene

var strength := 1.0
var drift := Vector3.ZERO

var _age := 0.0
var _life := 1.2

@onready var _puff: CPUParticles3D = get_node_or_null(^"Puff")


static func spawn(parent: Node, pos: Vector3, puff_strength: float = 1.0, drift_dir: Vector3 = Vector3.ZERO) -> DustPuff:
	if parent == null or not is_instance_valid(parent) or not parent.is_inside_tree():
		return null
	if _scene == null:
		_scene = load(SCENE_PATH) as PackedScene
		if _scene == null:
			return null
	var fx := _scene.instantiate() as DustPuff
	if fx == null:
		return null
	fx.strength = clampf(puff_strength, 0.1, 3.0)
	fx.drift = drift_dir
	fx.top_level = true
	fx.position = pos + Vector3(0, 0.04, 0)
	parent.add_child(fx)
	fx.reset_physics_interpolation()
	return fx


func _ready() -> void:
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	if _puff == null:
		return
	var s := sqrt(strength)
	_puff.amount = clampi(int(round(8.0 * strength)), 3, 22)
	_puff.scale_amount_min *= s
	_puff.scale_amount_max *= s
	_puff.initial_velocity_min *= s
	_puff.initial_velocity_max *= s
	if drift.length() > 0.01:
		var d := drift.normalized()
		_puff.direction = (Vector3.UP * 0.6 + d).normalized()
		_puff.spread = 50.0
		_puff.gravity = d * 0.8 + Vector3(0, 0.35, 0)
	_life = _puff.lifetime + 0.25
	_puff.emitting = true


func _process(delta: float) -> void:
	_age += delta
	if _age >= _life:
		queue_free()
