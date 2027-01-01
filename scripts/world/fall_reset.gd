class_name FallReset
extends Area3D
## Falling off a tower: after a short fall the player is back at the last place where he stood safely.
## "Safe" = on the ground, in control, with roof on all sides, for a moment. Nothing else is reset.

## Free roof needed around the feet (m).
const ROOM := 1.1
## He must have stood safely this long ago, so the place is not the run-up of the failed jump's last step.
const DELAY := 0.25

var _safe := Vector3.ZERO
var _safe_heading := Vector3.FORWARD
var _next := Vector3.INF
var _next_heading := Vector3.FORWARD
var _wait := 0.0
var _has_safe := false
var _fade: ColorRect


func _ready() -> void:
	body_entered.connect(_on_body_entered)
	var layer := CanvasLayer.new()
	layer.layer = 50
	_fade = ColorRect.new()
	_fade.color = Color(0, 0, 0, 0)
	_fade.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_fade.set_anchors_preset(Control.PRESET_FULL_RECT)
	layer.add_child(_fade)
	add_child(layer)


func _physics_process(dt: float) -> void:
	_fade.color.a = move_toward(_fade.color.a, 0.0, dt * 3.0)
	_fade.visible = _fade.color.a > 0.0
	var p := get_tree().get_first_node_in_group(&"player") as Player
	if p == null:
		return
	_wait -= dt
	if _wait > 0.0:
		return
	_wait = DELAY
	if _next.is_finite():
		_safe = _next
		_safe_heading = _next_heading
		_has_safe = true
	_next = Vector3.INF
	if p.state == Player.St.GROUND and p.is_on_floor() and _roomy(p):
		_next = p.global_position
		_next_heading = p.heading


func _roomy(p: Player) -> bool:
	var space := get_world_3d().direct_space_state
	for i in 6:
		var d := Vector3(ROOM, 0, 0).rotated(Vector3.UP, TAU * i / 6.0)
		var a := p.global_position + d
		var q := PhysicsRayQueryParameters3D.create(a + Vector3(0, 0.5, 0), a - Vector3(0, 0.5, 0), 1)
		if space.intersect_ray(q).is_empty():
			return false
	return true


func _on_body_entered(body: Node) -> void:
	var p := body as Player
	if p == null:
		return
	_back.call_deferred(p)


func _back(p: Player) -> void:
	_fade.color.a = 1.0
	_next = Vector3.INF
	if not _has_safe:
		p.respawn()
		return
	p._teleport(_safe, _safe_heading)
	p.respawned.emit()
