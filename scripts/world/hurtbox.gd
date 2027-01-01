class_name Hurtbox
extends Area3D
## Hit volume on collision layer 3. Forwards hits to the node that owns it (default: the parent), so attack code may call
## take_hit() either on the collider it found or on the enemy itself.

@export var target_path: NodePath = ^".."

var target: Node


func _ready() -> void:
	target = get_node_or_null(target_path)
	monitoring = false
	monitorable = true


func take_hit(info: Dictionary) -> void:
	if target and target.has_method(&"take_hit"):
		target.call(&"take_hit", info)


func get_aim_point() -> Vector3:
	if target and target.has_method(&"get_aim_point"):
		return target.call(&"get_aim_point")
	return global_position
