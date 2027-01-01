extends Node
## Autoload "CameraLook": natural light in the picture (docs/PHOTOREALISM.md says why): film-like highlights, exposure
## that adapts like an eye, a light shutter blur in fast turns. No lens distortion, noise, colour fringes or shaking.
## Setting "Natural light" (on by default). One cheap fullscreen pass.

const SHADER := preload("res://shaders/camera_look.gdshader")
const LOOKS: Array[Dictionary] = [{}, {"sharpen": 0.2, "saturation": 0.95, "blur": 0.25}]

var _layer: CanvasLayer
var _rect: ColorRect
var _mat: ShaderMaterial
var _look := {}
var _focus := 0.0
var _last := Basis.IDENTITY
var _pan := Vector2.ZERO
var _rig: Node
var _player: Node3D
var _attributes: CameraAttributesPractical


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	process_priority = 1000                          # after the camera
	_layer = CanvasLayer.new()
	_layer.layer = -10                               # above the 3D picture, below every display and menu
	add_child(_layer)
	_rect = ColorRect.new()
	_rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_mat = ShaderMaterial.new()
	_mat.shader = SHADER
	_rect.material = _mat
	_layer.add_child(_rect)
	_attributes = CameraAttributesPractical.new()
	# like a camera on automatic: darker in front of the sky, brighter in the shade, with a short delay
	_attributes.auto_exposure_enabled = true
	_attributes.auto_exposure_scale = 0.33
	_attributes.auto_exposure_speed = 1.6
	_attributes.auto_exposure_min_sensitivity = 70.0
	_attributes.auto_exposure_max_sensitivity = 230.0
	get_tree().node_added.connect(_on_node)
	var s := get_node_or_null(^"/root/Settings")
	if s != null:
		s.connect(&"changed", func(k: StringName) -> void:
			if k == &"natural_light":
				apply())
	apply()


func apply() -> void:
	var s := get_node_or_null(^"/root/Settings")
	var i := int(bool(s.get(&"natural_light"))) if s != null and &"natural_light" in s else 1
	_look = LOOKS[i]
	_layer.visible = i > 0 and DisplayServer.get_name() != "headless"
	set_process(_layer.visible)
	for n: Node in get_tree().root.find_children("*", "WorldEnvironment", true, false):
		_on_node(n)


func _on_node(n: Node) -> void:
	if not n is WorldEnvironment or n.environment == null:
		return
	var w := n as WorldEnvironment
	var env := w.environment
	if not env.has_meta(&"look_base"):
		env.set_meta(&"look_base", [env.tonemap_mode, env.tonemap_white, env.tonemap_exposure, w.camera_attributes])
	var base: Array = env.get_meta(&"look_base")
	if _look.is_empty():
		env.tonemap_mode = base[0]
		env.tonemap_white = base[1]
		env.tonemap_exposure = base[2]
		w.camera_attributes = base[3]
	else:
		# AgX: bright colours fade to white like on film instead of turning into neon
		env.tonemap_mode = Environment.TONE_MAPPER_AGX
		env.tonemap_exposure = base[2] * 1.12
		w.camera_attributes = _attributes if RenderingServer.get_current_rendering_method() == "forward_plus" else base[3]


func _process(dt: float) -> void:
	var cam := get_viewport().get_camera_3d()
	if cam == null or dt <= 0.0:
		return
	if _rig == null or not is_instance_valid(_rig):
		_rig = null
		var p: Node = cam
		while p != null:
			if p.has_method(&"is_focused"):
				_rig = p
				break
			p = p.get_parent()
	# the phone screen has to stay readable: the lens effects fade out while the camera is there
	_focus = move_toward(_focus, 1.0 if _rig != null and _rig.call(&"is_focused") else 0.0, dt * 4.0)
	var k := 1.0 - _focus
	_mat.set_shader_parameter(&"sharpen", _look.sharpen)
	_mat.set_shader_parameter(&"saturation", lerpf(_look.saturation, 1.0, _focus))
	var size := get_viewport().get_visible_rect().size
	# shutter blur from the turn of the camera; the same at every frame rate
	var b := cam.global_basis.orthonormalized()
	var dir := b.inverse() * (_last * Vector3.FORWARD)
	_last = b
	var tan_y := tan(deg_to_rad(cam.fov) * 0.5)
	var move := Vector2.ZERO
	if dir.z < -0.5:
		move = Vector2(dir.x / -dir.z / (tan_y * size.x / maxf(size.y, 1.0)), -dir.y / -dir.z / tan_y) * 0.5
	var rate := move / dt                            # picture widths per second
	if rate.length() > 12.0:
		rate = Vector2.ZERO                          # a cut, not a pan
	_pan = _pan.lerp(rate, 1.0 - exp(-30.0 * dt))
	_mat.set_shader_parameter(&"pan", (_pan / 60.0 * float(_look.blur) * k).limit_length(0.05))
	if _player == null or not is_instance_valid(_player):
		_player = get_tree().get_first_node_in_group(&"player") as Node3D
	if _player != null and not cam.is_position_behind(_player.global_position + Vector3.UP):
		var o := _player.get_global_transform_interpolated().origin
		var mid := cam.unproject_position(o + Vector3.UP) / size
		var h := absf(cam.unproject_position(o + Vector3.UP * 1.9).y - cam.unproject_position(o).y) / size.y
		_mat.set_shader_parameter(&"keep", Vector4(mid.x, mid.y, maxf(h * 0.42 * size.y / size.x, 0.02), maxf(h * 0.62, 0.02)))
