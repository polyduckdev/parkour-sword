class_name HitFx
extends Node3D
## One-shot impact effect (sparks / chips / dust + a small flash) that frees itself.
##     HitFx.spawn(parent, world_pos, world_dir, kind)
## kind: &"blade" = sharp sparks and straw chips, anything else (&"kick", &"slide", &"stomp") = dust burst and impact ring.
## `dir` is the world push direction of the attack (same as take_hit's info.dir).
## CPUParticles3D only, so it looks the same on Forward+, Mobile and Compatibility. Animated in _process, therefore
## top_level with physics interpolation off.

const SCENE_PATH := "res://scenes/hit_fx.tscn"
const LIFE := 0.95
const FLASH_TIME := 0.09
const RING_TIME := 0.24

static var _scene: PackedScene

var kind: StringName = &"blade"
var dir := Vector3.FORWARD

var _age := 0.0
var _flash_mat: StandardMaterial3D
var _ring_mat: StandardMaterial3D
var _light_energy := 0.0

@onready var _sparks: CPUParticles3D = get_node_or_null(^"Sparks")
@onready var _chips: CPUParticles3D = get_node_or_null(^"Chips")
@onready var _dust: CPUParticles3D = get_node_or_null(^"Dust")
@onready var _flash: MeshInstance3D = get_node_or_null(^"Flash")
@onready var _ring: MeshInstance3D = get_node_or_null(^"Ring")
@onready var _light: OmniLight3D = get_node_or_null(^"Light")


static func spawn(parent: Node, pos: Vector3, direction: Vector3 = Vector3.FORWARD, fx_kind: StringName = &"blade") -> HitFx:
	if parent == null or not is_instance_valid(parent) or not parent.is_inside_tree():
		return null
	if _scene == null:
		_scene = load(SCENE_PATH) as PackedScene
		if _scene == null:
			return null
	var fx := _scene.instantiate() as HitFx
	if fx == null:
		return null
	fx.kind = fx_kind
	fx.dir = direction.normalized() if direction.length() > 0.001 else Vector3.FORWARD
	fx.top_level = true
	fx.position = pos
	parent.add_child(fx)
	fx.reset_physics_interpolation()
	return fx


func _ready() -> void:
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	var blade := kind == &"blade"
	# sparks spray back toward the attacker and upward, chips and dust are carried along with the blow
	var back := (-dir * 0.55 + Vector3.UP * 0.6).normalized()
	var along := (dir * 0.8 + Vector3.UP * 0.55).normalized()
	if _sparks:
		_sparks.direction = back
		_sparks.emitting = blade
		_sparks.visible = blade
	if _chips:
		_chips.direction = along
		_chips.amount = 9 if blade else 5
		_chips.emitting = true
	if _dust:
		_dust.direction = along
		_dust.emitting = not blade
		_dust.visible = not blade
	if _flash:
		_flash_mat = (_flash.material_override as StandardMaterial3D).duplicate() as StandardMaterial3D
		_flash.material_override = _flash_mat
		_flash_mat.albedo_color = Color(1.0, 0.93, 0.7, 1.0) if blade else Color(1.0, 0.97, 0.9, 0.75)
		_flash.scale = Vector3.ONE * (0.7 if blade else 0.95)
	if _ring:
		_ring.visible = not blade
		if not blade:
			_ring_mat = (_ring.material_override as StandardMaterial3D).duplicate() as StandardMaterial3D
			_ring.material_override = _ring_mat
			var up := Vector3.UP if absf(dir.y) < 0.95 else Vector3.RIGHT
			_ring.basis = Basis.looking_at(dir, up)
	if _light:
		_light_energy = _light.light_energy * (1.0 if blade else 0.5)
		_light.light_energy = _light_energy


func _process(delta: float) -> void:
	_age += delta
	if _flash and _flash.visible:
		var t := _age / FLASH_TIME
		if t >= 1.0:
			_flash.visible = false
		else:
			_flash.scale = Vector3.ONE * lerpf(0.6, 1.5, t) * (0.7 if kind == &"blade" else 0.95)
			_flash_mat.albedo_color.a = (1.0 - t) * (1.0 - t)
	if _ring and _ring.visible:
		var t := _age / RING_TIME
		if t >= 1.0:
			_ring.visible = false
		else:
			var e := 1.0 - (1.0 - t) * (1.0 - t)
			_ring.scale = Vector3.ONE * lerpf(0.25, 1.25, e)
			_ring_mat.albedo_color.a = 0.8 * (1.0 - t)
	if _light and _light.visible:
		var t := _age / 0.11
		if t >= 1.0:
			_light.visible = false
		else:
			_light.light_energy = _light_energy * (1.0 - t)
	if _age >= LIFE:
		queue_free()
