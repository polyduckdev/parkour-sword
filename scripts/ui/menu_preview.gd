extends SubViewport
## Live pictures for the settings pages: the chosen character turning on the spot with his weapon, or the
## game seen through the camera with the current view settings. Shown by the phone menu in a TextureRect.

enum Kind { CHARACTER, CAMERA }

const WEAPON_SCENES: String = "WEAPONS"

var kind: Kind = Kind.CHARACTER
var _cam: Camera3D = null
var _spin: Node3D = null
var _model: Node3D = null
var _visual: Node = null
var _rig: Node = null


func setup(k: Kind, px: Vector2i, player: Node, rig: Node) -> void:
	kind = k
	size = px
	_rig = rig
	_visual = UiKit.prop(player, &"visual", null) if player != null and (&"visual" in player) else null
	if player != null and (&"visual" in player):
		_visual = player.get(&"visual")
	process_mode = Node.PROCESS_MODE_ALWAYS
	render_target_update_mode = SubViewport.UPDATE_ALWAYS
	msaa_3d = Viewport.MSAA_2X
	_cam = Camera3D.new()
	_cam.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	add_child(_cam)
	if k == Kind.CAMERA:
		world_3d = player.get_world_3d() if player is Node3D else null
		return
	own_world_3d = true
	transparent_bg = true
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0, 0, 0, 0)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.72, 0.8, 1.0)
	env.ambient_light_energy = 0.7
	env.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	_cam.environment = env
	_cam.fov = 26.0
	_cam.look_at_from_position(Vector3(0, 1.25, 4.5), Vector3(0, 0.98, 0))
	for l: Array in [[Vector3(-35, 35, 0), 1.5, Color(1, 0.95, 0.88)], [Vector3(-20, -150, 0), 1.6, Color(0.5, 0.75, 1.0)]]:
		var sun := DirectionalLight3D.new()
		sun.rotation_degrees = l[0]
		sun.light_energy = l[1]
		sun.light_color = l[2]
		add_child(sun)
	_spin = Node3D.new()
	_spin.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	_spin.rotation.y = 0.5
	add_child(_spin)


## Shows a character model (index of PlayerVisual.MODELS) with a weapon. carry: 0 floating behind the
## back, 1 on the hip, 2 drawn.
func show_character(model: int, weapon: StringName, carry: int) -> void:
	if _model != null:
		_spin.remove_child(_model)
		_model.queue_free()
		_model = null
	if _visual == null or _visual.get_script() == null:
		return
	var consts: Dictionary = (_visual.get_script() as Script).get_script_constant_map()
	var models: Array = consts.get("MODELS", [])
	var path: String = models[clampi(model, 0, models.size() - 1)] if not models.is_empty() else ""
	if not ResourceLoader.exists(path):
		path = models[-1] if not models.is_empty() else ""
	if not ResourceLoader.exists(path):
		return
	_model = (load(path) as PackedScene).instantiate() as Node3D
	_model.rotation.y = PI  # the model looks along -Z
	_spin.add_child(_model)
	var anim: AnimationPlayer = _first(_model, "AnimationPlayer") as AnimationPlayer
	if anim != null:
		anim.process_mode = Node.PROCESS_MODE_ALWAYS
		for clip: String in (["combat_idle", "idle"] if carry == 2 else ["idle"]):
			if anim.has_animation(clip):
				anim.get_animation(clip).loop_mode = Animation.LOOP_LINEAR
				anim.play(clip)
				break
	var sk: Skeleton3D = _first(_model, "Skeleton3D") as Skeleton3D
	var weapons: Dictionary = consts.get(WEAPON_SCENES, {})
	if sk == null or not weapons.has(weapon) or not ResourceLoader.exists(weapons[weapon][0]):
		return
	var node: Node3D = (load(weapons[weapon][0]) as PackedScene).instantiate() as Node3D
	var bone: int = -1
	match carry:
		1: bone = _bone(sk, "Sheath.L")
		2: bone = _bone(sk, "Weapon.R")
	if bone >= 0:
		var at := BoneAttachment3D.new()
		sk.add_child(at)
		at.bone_idx = bone
		at.add_child(node)
		var scabbard := "res://assets/models/scabbard_%s.glb" % weapon
		if carry == 1 and ResourceLoader.exists(scabbard):
			at.add_child((load(scabbard) as PackedScene).instantiate())
		return
	# floating: diagonally behind the back, grip at the right shoulder
	node.transform = Transform3D(Basis(Vector3(0, 0, 1), deg_to_rad(145.0)), Vector3(0.24, 1.55, 0.30))
	_model.add_child(node)


static func _bone(sk: Skeleton3D, name: String) -> int:
	for n: String in [name, name.replace(".", "_")]:
		if sk.find_bone(n) >= 0:
			return sk.find_bone(n)
	return -1


static func _first(root: Node, type: String) -> Node:
	var found: Array[Node] = root.find_children("*", type, true, false)
	return found[0] if not found.is_empty() else null


func _process(dt: float) -> void:
	if kind == Kind.CHARACTER:
		_spin.rotation.y += minf(dt / maxf(Engine.time_scale, 0.05), 0.1) * 0.6
	elif _rig != null and is_instance_valid(_rig) and _rig.has_method(&"get_normal_view"):
		var v: Dictionary = _rig.call(&"get_normal_view")
		_cam.global_transform = v["transform"]
		_cam.fov = v["fov"]
