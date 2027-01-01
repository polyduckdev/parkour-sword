class_name Dummy
extends StaticBody3D
## Training dummy (group "enemy"), see docs/ARCHITECTURE.md "Enemies".
## take_hit(info) -> loses health, wobbles like a weighted post (spring-damper around its base), flashes white, shows a
## floating damage number, spawns HitFx and plays a sound. At 0 health it breaks (tips over, dimmed) and is restored
## after `reset_time` seconds. Works without dummy.glb (fallback capsule) and in headless mode.

signal hit(info: Dictionary, health_left: float)
signal broke
signal restored

const MODEL_PATH := "res://assets/models/dummy.glb"
const FLASH_TIME := 0.13

@export var max_health := 100.0
@export var reset_time := 3.0
## Peak lean in degrees per point of damage (25 damage -> about 9 degrees). It is a heavy stand: it rocks, it does not whip.
@export var lean_per_damage := 0.35
@export var max_lean_deg := 20.0
@export var broken_lean_deg := 78.0
## Wobble frequency in Hz and damping ratio (0 = swings forever, 1 = no overshoot).
@export var wobble_hz := 2.0
@export var wobble_damping := 0.2
## Radius of the model's foot (dummy.glb: 0.56 m). The dummy rocks over the edge of its foot: while leaning, the model is
## lifted so that edge stays on the ground instead of dipping through the floor.
@export var base_radius := 0.56
@export var show_damage_numbers := true
@export var spawn_fx := true
@export var play_sounds := true

var health := 100.0
var broken := false

var _pivot: Node3D
var _lean := Vector2.ZERO          # lean of the top in local x / z, radians
var _lean_vel := Vector2.ZERO
var _rest := Vector2.ZERO          # where the spring wants to be (zero, or lying over when broken)
var _flash := 0.0                  # 1 -> 0
var _dim := 0.0                    # 0 = normal, 1 = broken look
var _broken_left := 0.0
var _meshes: Array[GeometryInstance3D] = []
var _saved_overlays: Array[Material] = []
var _overlay: StandardMaterial3D
var _overlay_on := false


func _ready() -> void:
	add_to_group(&"enemy")
	health = max_health
	_pivot = get_node_or_null(^"Pivot") as Node3D
	if _pivot == null:
		_pivot = Node3D.new()
		_pivot.name = "Pivot"
		add_child(_pivot)
	_load_model()
	_overlay = StandardMaterial3D.new()
	_overlay.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_overlay.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_overlay.albedo_color = Color(1, 1, 1, 0)
	_collect_meshes(_pivot)
	set_physics_process(false)


# --------------------------------------------------------------------------------------------------------- contract API
func take_hit(info: Dictionary) -> void:
	var damage := maxf(float(info.get("damage", 0.0)), 0.0)
	var kind: StringName = info.get("kind", &"blade")
	var contact: Vector3 = info.get("pos", get_aim_point())
	var world_dir := _hit_direction(info, contact)
	var local_dir := global_transform.basis.inverse() * world_dir
	var push := Vector2(local_dir.x, local_dir.z)
	push = push.normalized() if push.length() > 0.001 else Vector2(0, -1)

	var lean_deg := lean_per_damage * damage
	if broken:
		lean_deg *= 0.25
	else:
		health = maxf(health - damage, 0.0)
	var omega := TAU * wobble_hz
	_lean_vel += push * deg_to_rad(minf(lean_deg, max_lean_deg * 1.15)) * omega
	_flash = 1.0
	set_physics_process(true)

	if spawn_fx:
		HitFx.spawn(get_parent(), contact, world_dir, kind)
	if play_sounds:
		_play_sound(kind, contact, damage)
	if show_damage_numbers and damage > 0.0 and not broken:
		_spawn_damage_number(damage, contact)
	hit.emit(info, health)
	if not broken and health <= 0.0:
		_break(push)


func get_aim_point() -> Vector3:
	if _pivot and _pivot.is_inside_tree():
		return _pivot.global_transform * Vector3(0, 1.25, 0)
	return global_position + Vector3(0, 1.25, 0)


## Back to full health immediately (also used after the break timer).
func restore() -> void:
	var was_broken := broken
	health = max_health
	broken = false
	_rest = Vector2.ZERO
	_broken_left = 0.0
	set_physics_process(true)
	if was_broken:
		restored.emit()


# ------------------------------------------------------------------------------------------------------------ internals
func _physics_process(delta: float) -> void:
	# spring-damper on the lean vector, sub-stepped so it stays stable at low frame rates / slow motion
	var omega := TAU * wobble_hz
	var steps := clampi(ceili(delta * 120.0), 1, 8)
	var h := minf(delta, 0.1) / steps
	var limit := deg_to_rad(broken_lean_deg + 4.0 if broken else max_lean_deg)
	for i in steps:
		var acc := -(omega * omega) * (_lean - _rest) - 2.0 * wobble_damping * omega * _lean_vel
		_lean_vel += acc * h
		_lean += _lean_vel * h
		var l := _lean.length()
		if l > limit:
			var n := _lean / l
			_lean = n * limit
			_lean_vel -= n * maxf(_lean_vel.dot(n), 0.0)      # hard stop: it never folds through the floor
	if not (is_finite(_lean.x) and is_finite(_lean.y) and is_finite(_lean_vel.x) and is_finite(_lean_vel.y)):
		_lean = _rest
		_lean_vel = Vector2.ZERO
	_apply_lean()

	_flash = maxf(_flash - delta / FLASH_TIME, 0.0)
	_dim = move_toward(_dim, 1.0 if broken else 0.0, delta * 4.0)
	_apply_overlay()

	if broken:
		_broken_left -= delta
		if _broken_left <= 0.0:
			restore()
	elif _flash <= 0.0 and _dim <= 0.0 and (_lean - _rest).length() < 0.0005 and _lean_vel.length() < 0.002:
		_lean = _rest
		_lean_vel = Vector2.ZERO
		_apply_lean()
		set_physics_process(false)


func _apply_lean() -> void:
	var angle := _lean.length()
	if angle < 0.00001:
		_pivot.transform = Transform3D.IDENTITY
		return
	# rotating around (lean.z, 0, -lean.x) tips the top toward (lean.x, 0, lean.z)
	var axis := Vector3(_lean.y, 0.0, -_lean.x) / angle
	_pivot.basis = Basis(axis, angle)
	# it tips over the edge of its foot: keep that edge on the ground
	var toward := Vector3(_lean.x, 0.0, _lean.y) / angle
	_pivot.position = Vector3(0.0, base_radius * sin(angle), 0.0) + toward * (base_radius * (1.0 - cos(angle)))


func _hit_direction(info: Dictionary, contact: Vector3) -> Vector3:
	var d: Vector3 = info.get("dir", Vector3.ZERO)
	d.y = 0.0
	if d.length() < 0.01:
		var attacker := info.get("attacker") as Node3D
		var from := attacker.global_position if attacker and is_instance_valid(attacker) else contact
		d = global_position - from
		d.y = 0.0
	if d.length() < 0.01:
		d = -global_transform.basis.z
	return d.normalized()


func _break(push: Vector2) -> void:
	broken = true
	_broken_left = reset_time
	_rest = push * deg_to_rad(broken_lean_deg)
	if play_sounds:
		var sfx := get_node_or_null(^"/root/Sfx")
		if sfx and sfx.has_method(&"play"):
			sfx.call(&"play", &"dummy_break", global_position + Vector3(0, 1, 0))
	broke.emit()


func _play_sound(kind: StringName, pos: Vector3, damage: float) -> void:
	var sfx := get_node_or_null(^"/root/Sfx")
	if sfx == null or not sfx.has_method(&"play"):
		return
	var sound := &"blade_hit" if kind == &"blade" else &"kick_hit"
	sfx.call(&"play", sound, pos, clampf(remap(damage, 5.0, 50.0, -5.0, 2.0), -5.0, 2.0))


func _spawn_damage_number(damage: float, contact: Vector3) -> void:
	var label := DamageNumber.new()
	var big := damage >= 30.0
	label.text = str(int(round(damage)))
	label.font_size = int(clampf(remap(damage, 5.0, 60.0, 56.0, 120.0), 56.0, 120.0))
	label.modulate = Color(1.0, 0.86, 0.25) if big else Color(1, 1, 1)
	label.top_level = true
	label.position = Vector3(contact.x, maxf(contact.y, global_position.y + 1.2) + 0.35, contact.z) \
			+ Vector3(randf_range(-0.18, 0.18), 0.0, randf_range(-0.18, 0.18))
	add_child(label)
	label.reset_physics_interpolation()


func _load_model() -> void:
	if _pivot.get_node_or_null(^"Model") != null:
		return
	var model: Node3D = null
	if ResourceLoader.exists(MODEL_PATH):
		var packed := load(MODEL_PATH) as PackedScene
		if packed:
			model = packed.instantiate() as Node3D
	if model == null:
		model = _make_fallback_model()
		base_radius = minf(base_radius, 0.1)
	model.name = "Model"
	_pivot.add_child(model)


func _make_fallback_model() -> Node3D:
	var root := Node3D.new()
	var straw := StandardMaterial3D.new()
	straw.albedo_color = Color(0.78, 0.62, 0.32)
	straw.roughness = 0.95
	var wood := StandardMaterial3D.new()
	wood.albedo_color = Color(0.36, 0.24, 0.14)
	wood.roughness = 0.9
	var post := MeshInstance3D.new()
	var post_mesh := CylinderMesh.new()
	post_mesh.top_radius = 0.06
	post_mesh.bottom_radius = 0.09
	post_mesh.height = 0.9
	post_mesh.material = wood
	post.mesh = post_mesh
	post.position = Vector3(0, 0.45, 0)
	root.add_child(post)
	var body := MeshInstance3D.new()
	var body_mesh := CapsuleMesh.new()
	body_mesh.radius = 0.26
	body_mesh.height = 0.95
	body_mesh.material = straw
	body.mesh = body_mesh
	body.position = Vector3(0, 1.1, 0)
	root.add_child(body)
	var head := MeshInstance3D.new()
	var head_mesh := SphereMesh.new()
	head_mesh.radius = 0.17
	head_mesh.height = 0.34
	head_mesh.material = straw
	head.mesh = head_mesh
	head.position = Vector3(0, 1.73, 0)
	root.add_child(head)
	return root


func _collect_meshes(node: Node) -> void:
	for child in node.get_children():
		if child is GeometryInstance3D and not (child is Label3D):
			_meshes.append(child)
			_saved_overlays.append((child as GeometryInstance3D).material_overlay)
		_collect_meshes(child)


func _apply_overlay() -> void:
	var alpha := maxf(_flash * 0.85, _dim * 0.5)
	if alpha <= 0.001:
		if _overlay_on:
			_overlay_on = false
			for i in _meshes.size():
				if is_instance_valid(_meshes[i]):
					_meshes[i].material_overlay = _saved_overlays[i]      # restore whatever the model had
		return
	_overlay.albedo_color = Color(_flash, _flash, _flash, alpha)
	if not _overlay_on:
		_overlay_on = true
		for m in _meshes:
			if is_instance_valid(m):
				m.material_overlay = _overlay


## Floating number: rises, then fades and frees itself. Moved in _process, so it is top_level and not interpolated.
class DamageNumber extends Label3D:
	const LIFE := 0.9
	var _age := 0.0
	var _base := Color.WHITE

	func _ready() -> void:
		physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
		billboard = BaseMaterial3D.BILLBOARD_ENABLED
		no_depth_test = true
		fixed_size = false
		pixel_size = 0.0045
		outline_size = 16
		outline_modulate = Color(0.05, 0.05, 0.08, 1)
		render_priority = 2
		_base = modulate

	func _process(delta: float) -> void:
		_age += delta
		var t := _age / LIFE
		position.y += (1.6 * (1.0 - t) + 0.2) * delta
		var pop := 1.0 + 0.5 * maxf(0.0, 1.0 - t * 8.0)
		scale = Vector3.ONE * pop
		var a := clampf((1.0 - t) * 2.5, 0.0, 1.0)
		modulate = Color(_base.r, _base.g, _base.b, a)
		outline_modulate.a = a
		if _age >= LIFE:
			queue_free()
