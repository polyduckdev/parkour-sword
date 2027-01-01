class_name SwingBar
extends Node3D
## A horizontal bar to swing on. The bar lies along local X at `height`.
@export var height := 2.7
@export var half_length := 1.05


func _ready() -> void:
	add_to_group(&"swing_bar")


func axis() -> Vector3:
	return global_basis.x.normalized()


## Point on the bar next to `p`.
func closest(p: Vector3) -> Vector3:
	var c := global_position + Vector3(0, height, 0)
	return c + axis() * clampf((p - c).dot(axis()), -half_length, half_length)
