class_name DropMarker
extends MeshInstance3D
## Ring over the head of the enemy that a drop attack would hit right now.
var player: Player
var _a := 0.0


func _ready() -> void:
	top_level = true
	physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var ring := TorusMesh.new()
	ring.inner_radius = 0.30
	ring.outer_radius = 0.34
	ring.rings = 40
	ring.ring_segments = 8
	mesh = ring
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.albedo_color = Color(1.0, 0.55, 0.12, 0.9)
	material_override = m
	visible = false


func _process(dt: float) -> void:
	var t: Node3D = player.drop_target if is_instance_valid(player) and is_instance_valid(player.drop_target) else null
	_a = move_toward(_a, 1.0 if t != null and not player.drop_done else 0.0, dt * 9.0)
	visible = _a > 0.01
	if t != null:
		global_position = t.global_position + Vector3(0, 2.02, 0)
	scale = Vector3.ONE * (1.7 - 0.7 * _a)
	(material_override as StandardMaterial3D).albedo_color.a = 0.9 * _a
