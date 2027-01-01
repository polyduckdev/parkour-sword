extends Area3D
## Safety net below the map: anything on the player layer that falls in is sent back to the spawn.
## Uses the contract method Player.respawn(); bodies without it are moved to the SpawnPoint of the current scene.

func _ready() -> void:
	body_entered.connect(_on_body_entered)


func _on_body_entered(body: Node) -> void:
	if body.has_method(&"respawn"):
		body.call_deferred(&"respawn")
		return
	var body3d := body as Node3D
	if body3d == null:
		return
	var spawn := get_tree().current_scene.find_child("SpawnPoint", true, false) as Node3D if get_tree().current_scene else null
	body3d.global_position = spawn.global_position if spawn else Vector3(0, 1, 0)
	if body3d is CharacterBody3D:
		(body3d as CharacterBody3D).velocity = Vector3.ZERO
	body3d.reset_physics_interpolation()
