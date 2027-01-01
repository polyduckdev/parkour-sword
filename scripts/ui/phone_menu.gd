extends Node
## The menu lives on the flip phone in the player's hand (docs/ARCHITECTURE.md, "Phone menu").
##
## A 600 x 800 SubViewport holds the whole menu (start, pause, settings, controls) and is shown
## on the phone's `PhoneScreen` material. Game start: camera is already at the phone with the
## start page. Play / Resume: camera pulls out while the player pockets the phone. `pause`
## (Esc / Start): the player takes the phone out, the camera flies in, the menu becomes usable.
##
## Fallback: if the player has no set_phone() / no phone screen mesh, the same SubViewport is
## shown as a flat panel in the middle of the window (and the tree is paused while it is open),
## so the menu always works.
##
## Input while open: arrows / WASD / D-pad / left stick = move, Enter / Space / A = select,
## Esc / B / Start = back, mouse = point and click on the phone screen.

signal menu_opened(page: StringName)
signal menu_closed

enum State { CLOSED, OPENING, OPEN, CLOSING }

const VP_SIZE: Vector2i = Vector2i(600, 800)
const FALLBACK_SCREEN_SIZE: Vector2 = Vector2(0.045, 0.06)
const NAV_ACTIONS: Array[StringName] = [&"ui_accept", &"ui_up", &"ui_down", &"ui_left", &"ui_right"]

const COL_BG_TOP: Color = Color(0.06, 0.13, 0.30)
const COL_BG_BOTTOM: Color = Color(0.02, 0.04, 0.12)
const COL_BAR: Color = Color(0.03, 0.05, 0.12)
const COL_TEXT: Color = Color(0.93, 0.96, 1.0)
const COL_DIM: Color = Color(0.60, 0.70, 0.86)
const COL_HI: Color = Color(0.22, 0.77, 1.0)      # = UiKit.ACCENT
const COL_HI_TEXT: Color = Color(0.01, 0.05, 0.12)

## Show the start page on the phone when the scene starts.
@export var start_with_menu: bool = true
## Pause the SceneTree while the PAUSE page is open (after the phone is up and the camera is
## in). The start page never pauses. Turn off to let the world run behind the phone.
@export var pause_world: bool = true
@export var fly_in_time: float = 0.55
@export var fly_out_time: float = 0.7
## Safety net if the player never emits phone_opened / phone_closed (the player may first
## finish a fall or a climb before the hand is free for the phone).
@export var signal_timeout: float = 6.0

var state: State = State.CLOSED

var _player: Node = null
var _rig: Node = null
var _viewport: SubViewport = null
var _ui: Control = null
var _title: Label = null
var _clock: Label = null
var _scroll: ScrollContainer = null
var _list: VBoxContainer = null
var _soft_left: Button = null
var _soft_right: Button = null
var _panel_layer: CanvasLayer = null
var _panel_rect: TextureRect = null
var _font: Font = null
var _font_bold: Font = null

var _page: StringName = &""
var _root_page: StringName = &"start"
var _stack: Array[StringName] = []
var _remember: Dictionary = {}      # page -> index of the row that had the focus
var _rows: Array[Control] = []
var _setting_rows: Dictionary = {}  # key -> {row, value, meta}
var _controls_device: StringName = &"kbm"
var _own_device: StringName = &"kbm"

var _use_phone: bool = false
var _screen_size: Vector2 = FALLBACK_SCREEN_SIZE
var _screen_material: StandardMaterial3D = null
var _material_target: MeshInstance3D = null
var _wait_signal: bool = false
var _timer: float = 0.0
var _step: int = 0
var _after_close: Callable = Callable()
var _paused_by_me: bool = false
var _clock_timer: float = 0.0
var _repeat_time: float = 0.0
var _repeat_tick: float = 0.0
var _hover_inside: bool = false
var _phone_closed_seen: bool = false
var _nav_down: Dictionary = {}
var _axis_warned: bool = false


func _ready() -> void:
	add_to_group(&"phone_menu")
	process_mode = Node.PROCESS_MODE_ALWAYS
	_build()
	var settings: Node = UiKit.settings()
	if settings != null and settings.has_signal(&"changed"):
		settings.connect(&"changed", _on_setting_changed)
	if start_with_menu:
		_start_deferred()


func _start_deferred() -> void:
	# Give the player / camera rig two frames to enter the tree and run their _ready.
	await get_tree().process_frame
	await get_tree().process_frame
	if state == State.CLOSED and is_inside_tree():
		open_menu(&"start", true)


# ---------------------------------------------------------------------------------------
# Public
# ---------------------------------------------------------------------------------------

func is_open() -> bool:
	return state != State.CLOSED


## Opens the menu on `page` (&"start" or &"pause"). instant = camera cuts to the phone.
func open_menu(page: StringName = &"pause", instant: bool = false) -> void:
	if state != State.CLOSED:
		return
	_find_nodes()
	_root_page = page
	_stack.clear()
	_remember.clear()
	_page = &""  # do not carry the focus of the previous session over
	_set_hud_visible(false)
	_viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_show_page(page)
	_use_phone = _prepare_phone()
	if _player != null and not bool(UiKit.prop(_player, &"phone_active", false)):
		if instant and _player.has_method(&"set_phone_immediately"):
			_player.call(&"set_phone_immediately")  # game start: phone already in the hand
		elif _player.has_method(&"set_phone"):
			_player.call(&"set_phone", true)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	if not _use_phone:
		_panel_layer.visible = true
		_pause_tree(true)  # nothing else keeps the player from moving in fallback mode
		_enter_open()
		return
	if instant:
		_focus_camera(0.0)
		_enter_open()
		return
	state = State.OPENING
	_step = 0
	_timer = 0.0
	_wait_signal = _player.has_signal(&"phone_opened")


## Closes the menu: camera pulls out, the player pockets the phone, then `after` runs.
func close_menu(after: Callable = Callable()) -> void:
	if state != State.OPEN:
		return
	_after_close = after
	state = State.CLOSING
	_timer = 0.0
	_step = 0
	_phone_closed_seen = false
	var settings: Node = UiKit.settings()
	if settings != null and settings.has_method(&"save_now"):
		settings.call(&"save_now")
	if _use_phone:
		_pause_tree(false)
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
		if _rig != null and is_instance_valid(_rig) and _rig.has_method(&"focus_release"):
			_rig.call(&"focus_release", fly_out_time)
		if _player != null and is_instance_valid(_player) and _player.has_method(&"set_phone"):
			_player.call(&"set_phone", false)
		_wait_signal = _player != null and is_instance_valid(_player) and _player.has_signal(&"phone_closed")
	else:
		_panel_layer.visible = false
		_wait_signal = false
		# flat panel, but the player may still have been told to hold a phone: give control back
		if _player != null and is_instance_valid(_player) and _player.has_method(&"set_phone"):
			_player.call(&"set_phone", false)


# ---------------------------------------------------------------------------------------
# State machine
# ---------------------------------------------------------------------------------------

func _process(delta: float) -> void:
	var real_dt: float = minf(delta / maxf(Engine.time_scale, 0.05), 0.1)
	match state:
		State.OPENING:
			_timer += real_dt
			if _step == 0:
				# wait until the phone is up and open (signal), then fly in
				if not _wait_signal or _timer >= signal_timeout:
					_on_phone_opened()
			elif _timer >= fly_in_time:
				if _root_page == &"pause" and pause_world:
					_pause_tree(true)
				_enter_open()
		State.CLOSING:
			_timer += real_dt
			if _use_phone:
				# done when the phone is in the pocket AND the camera is back (or on timeout)
				var pocketed: bool = _phone_closed_seen or not _wait_signal
				if (pocketed and _timer >= fly_out_time) or _timer >= maxf(signal_timeout, fly_out_time):
					_finish_close()
			else:
				# flat panel: wait until the button that closed the menu is released, so
				# A / Enter / click is not read as a jump or strike by the player
				var held: bool = false
				for action: String in ["ui_accept", "ui_cancel", "pause", "jump", "slide", "blade"]:
					if InputMap.has_action(action) and Input.is_action_pressed(action):
						held = true
				_step = 0 if held else _step + 1
				if _step >= 2 or _timer > 1.0:
					_finish_close()
		State.OPEN:
			_update_open(real_dt)


func _on_phone_opened() -> void:
	if state != State.OPENING or _step != 0:
		return
	_step = 1
	_timer = 0.0
	_use_phone = _prepare_phone()  # the screen mesh may only exist now
	if _use_phone:
		_focus_camera(fly_in_time)
	else:
		_panel_layer.visible = true
		_pause_tree(true)
		_enter_open()


func _on_phone_closed() -> void:
	if state == State.CLOSING:
		_phone_closed_seen = true


func _enter_open() -> void:
	state = State.OPEN
	_nav_down.clear()
	_focus_row_default()
	menu_opened.emit(_page)


func _finish_close() -> void:
	state = State.CLOSED
	_pause_tree(false)
	_panel_layer.visible = false
	_viewport.render_target_update_mode = SubViewport.UPDATE_DISABLED
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	_set_hud_visible(true)
	var after: Callable = _after_close
	_after_close = Callable()
	if after.is_valid():
		after.call()
	menu_closed.emit()


func _pause_tree(on: bool) -> void:
	if not is_inside_tree():
		return
	if on:
		if not get_tree().paused:
			get_tree().paused = true
			_paused_by_me = true
	elif _paused_by_me:
		_paused_by_me = false
		get_tree().paused = false


func _update_open(real_dt: float) -> void:
	_clock_timer -= real_dt
	if _clock_timer <= 0.0:
		_clock_timer = 1.0
		var t: Dictionary = Time.get_time_dict_from_system()
		_clock.text = "%02d:%02d" % [int(t.get("hour", 0)), int(t.get("minute", 0))]
	# The phone may have been rebuilt (respawn): keep the screen texture on it.
	if _use_phone and (_material_target == null or not is_instance_valid(_material_target)):
		_prepare_phone()
	if _page == &"controls" and _device() != _controls_device:
		_show_page(&"controls")
		_focus_row_default()
	# Sticks / D-pad do not auto-repeat: holding left / right keeps a setting moving.
	var axis: float = Input.get_axis(&"ui_left", &"ui_right")
	var key_held: bool = (Input.is_key_pressed(KEY_LEFT) or Input.is_key_pressed(KEY_RIGHT)
			or Input.is_physical_key_pressed(KEY_A) or Input.is_physical_key_pressed(KEY_D))
	if _page != &"settings" or absf(axis) < 0.5 or key_held:
		_repeat_time = 0.0
		_repeat_tick = 0.0
		return
	_repeat_time += real_dt
	if _repeat_time < 0.35:
		return
	_repeat_tick += real_dt
	while _repeat_tick >= 0.06:
		_repeat_tick -= 0.06
		_adjust_focused_setting(int(signf(axis)))


# ---------------------------------------------------------------------------------------
# Input
# ---------------------------------------------------------------------------------------

func _input(event: InputEvent) -> void:
	var dev: StringName = UiKit.device_of(event)
	if dev != &"":
		_own_device = dev
	if state == State.CLOSED:
		if InputMap.has_action(&"pause") and event.is_action_pressed(&"pause"):
			open_menu(&"pause")
			get_viewport().set_input_as_handled()
		return
	if state != State.OPEN:
		# Taking the phone out / putting it away: swallow input, the sequence always finishes.
		if not (event is InputEventMouseMotion):
			get_viewport().set_input_as_handled()
		return
	if event is InputEventMouse:
		_forward_mouse(event as InputEventMouse)
		get_viewport().set_input_as_handled()
		return
	if event is InputEventKey or event is InputEventJoypadButton or event is InputEventJoypadMotion \
			or event is InputEventAction:
		get_viewport().set_input_as_handled()
		# Gamepad A / B always work, even if the project's ui_accept / ui_cancel lack them.
		var jb := event as InputEventJoypadButton
		var pad_b: bool = jb != null and jb.pressed and jb.button_index == JOY_BUTTON_B
		var pad_a: bool = jb != null and jb.button_index == JOY_BUTTON_A
		if pad_b or event.is_action_pressed(&"ui_cancel") or (InputMap.has_action(&"pause") and event.is_action_pressed(&"pause")):
			_go_back()
			return
		# Translate everything into plain ui_* actions for the phone's own viewport: one code
		# path for keys, WASD, D-pad, stick and buttons, with edge detection for analog sticks.
		var nav: StringName = &""
		var pressed: bool = false
		var echo: bool = false
		if event is InputEventKey:
			var k := event as InputEventKey
			match k.physical_keycode:
				KEY_W: nav = &"ui_up"
				KEY_S: nav = &"ui_down"
				KEY_A: nav = &"ui_left"
				KEY_D: nav = &"ui_right"
			pressed = k.pressed
			echo = k.echo
		if pad_a:
			nav = &"ui_accept"
			pressed = jb.pressed
		if nav == &"":
			# A stick pushed right also counts as "left released" (same axis), so releases only
			# matter for directions that are down and must not hide the press.
			for action: StringName in NAV_ACTIONS:
				if bool(_nav_down.get(action, false)) and event.is_action_released(action):
					_push_nav(action, false)
			for action: StringName in NAV_ACTIONS:
				if event.is_action_pressed(action, true):
					nav = action
					pressed = true
					echo = event.is_echo()
					break
		if nav == &"":
			return
		var was_down: bool = _nav_down.get(nav, false)
		if pressed and was_down and not echo:
			return  # analog stick still held past the deadzone
		if not pressed and not was_down:
			return
		if echo and nav == &"ui_accept":
			return
		_push_nav(nav, pressed)


func _push_nav(action: StringName, pressed: bool) -> void:
	_nav_down[action] = pressed
	var a := InputEventAction.new()
	a.action = action
	a.pressed = pressed
	a.strength = 1.0 if pressed else 0.0
	_viewport.push_input(a, true)


func _forward_mouse(event: InputEventMouse) -> void:
	var hit: Variant = _screen_point(event.position)
	if hit == null:
		_hover_inside = false
		return  # cursor is not on the screen: nothing happens
	_hover_inside = true
	var ev: InputEventMouse = event.duplicate() as InputEventMouse
	ev.position = hit
	ev.global_position = hit
	if ev is InputEventMouseMotion:
		# keep the motion in screen pixels of the phone
		(ev as InputEventMouseMotion).relative = Vector2.ZERO
	_viewport.push_input(ev, true)


## Window position -> pixel on the 600 x 800 phone screen, or null if the screen is not hit.
func _screen_point(window_pos: Vector2) -> Variant:
	if not _use_phone:
		if _panel_rect == null or not _panel_rect.is_visible_in_tree():
			return null
		var rect: Rect2 = _panel_rect.get_global_rect()
		if rect.size.x < 1.0 or rect.size.y < 1.0 or not rect.has_point(window_pos):
			return null
		return (window_pos - rect.position) / rect.size * Vector2(VP_SIZE)
	var cam: Camera3D = get_viewport().get_camera_3d()
	if cam == null or _player == null or not is_instance_valid(_player):
		return null
	var xf: Transform3D = _screen_transform()
	if not xf.is_finite():
		return null
	var origin: Vector3 = cam.project_ray_origin(window_pos)
	var dir: Vector3 = cam.project_ray_normal(window_pos)
	var normal: Vector3 = xf.basis.z.normalized()
	var denom: float = dir.dot(normal)
	if absf(denom) < 0.00001:
		return null
	var t: float = (xf.origin - origin).dot(normal) / denom
	if t <= 0.0:
		return null
	var local: Vector3 = (origin + dir * t) - xf.origin
	var u: float = local.dot(xf.basis.x.normalized()) / _screen_size.x + 0.5
	var v: float = 0.5 - local.dot(xf.basis.y.normalized()) / _screen_size.y
	if u < 0.0 or u > 1.0 or v < 0.0 or v > 1.0:
		return null
	return Vector2(u, v) * Vector2(VP_SIZE)


# ---------------------------------------------------------------------------------------
# Phone / camera / HUD
# ---------------------------------------------------------------------------------------

func _find_nodes() -> void:
	if _player == null or not is_instance_valid(_player) or not _player.is_inside_tree():
		_player = get_tree().get_first_node_in_group(&"player")
		if _player != null:
			if _player.has_signal(&"phone_opened") and not _player.is_connected(&"phone_opened", _on_phone_opened):
				_player.connect(&"phone_opened", _on_phone_opened)
			if _player.has_signal(&"phone_closed") and not _player.is_connected(&"phone_closed", _on_phone_closed):
				_player.connect(&"phone_closed", _on_phone_closed)
	if _rig == null or not is_instance_valid(_rig) or not _rig.is_inside_tree():
		_rig = get_tree().get_first_node_in_group(&"camera_rig")


func _screen_transform() -> Transform3D:
	if (_player != null and is_instance_valid(_player) and _player.is_inside_tree()
			and _player.has_method(&"get_phone_screen_transform")):
		var v: Variant = _player.call(&"get_phone_screen_transform")
		if v is Transform3D:
			return _checked_screen_transform(v)
	return Transform3D(Basis.IDENTITY, Vector3(INF, INF, INF))


## The contract says +Z = out of the screen, +Y = up. If the model was exported with other
## axes (the reported Z is not the thin axis of the screen mesh), rebuild the frame from the
## mesh bounds instead of flying the camera edge-on into the phone: Z = thin axis pointing at
## the player's head, Y = long axis pointing up.
func _checked_screen_transform(xf: Transform3D) -> Transform3D:
	var mesh: MeshInstance3D = _material_target
	if mesh == null or not is_instance_valid(mesh) or mesh.mesh == null or not mesh.is_inside_tree() or not xf.is_finite():
		return xf
	var box: Vector3 = mesh.mesh.get_aabb().size
	var mb: Basis = mesh.global_transform.basis
	var axes: Array[Vector3] = [mb.x * box.x, mb.y * box.y, mb.z * box.z]
	axes.sort_custom(func(p: Vector3, q: Vector3) -> bool: return p.length_squared() < q.length_squared())
	if axes[1].length_squared() < 0.0000001:
		return xf
	var in_plane_y: Vector3 = axes[2].normalized()
	var in_plane_x: Vector3 = axes[1].normalized()
	var thin: Vector3 = in_plane_x.cross(in_plane_y).normalized()
	if absf(thin.dot(xf.basis.z.normalized())) > 0.8 and absf(in_plane_y.dot(xf.basis.y.normalized())) > 0.8:
		return xf  # contract respected
	if not _axis_warned:
		_axis_warned = true
		push_warning("PhoneMenu: get_phone_screen_transform() axes do not match the Screen mesh (+Z out, +Y up expected); using the mesh bounds instead.")
	var head: Vector3 = (_player as Node3D).global_position + Vector3(0.0, 1.6, 0.0) if _player is Node3D else xf.origin + Vector3.UP
	if thin.dot(head - xf.origin) < 0.0:
		thin = -thin
	if in_plane_y.dot(Vector3.UP) < 0.0:
		in_plane_y = -in_plane_y
	return Transform3D(Basis(in_plane_y.cross(thin).normalized(), in_plane_y, thin), xf.origin)


## Puts the SubViewport texture on the phone's screen. False = no usable phone (flat panel).
func _prepare_phone() -> bool:
	_find_nodes()
	if _player == null or _rig == null:
		return false
	if not _player.has_method(&"set_phone") or not _player.has_method(&"get_phone_screen_transform"):
		return false
	if not _rig.has_method(&"focus_on") or not _rig.has_method(&"focus_release"):
		return false
	var phone: Variant = _player.get(&"phone_node") if (&"phone_node" in _player) else null
	if not (phone is Node3D) or not is_instance_valid(phone):
		return false
	var mesh: MeshInstance3D = _find_screen_mesh(phone as Node)
	if mesh == null or mesh.mesh == null:
		return false
	if _screen_material == null:
		_screen_material = StandardMaterial3D.new()
		_screen_material.resource_name = "PhoneScreenLive"
		_screen_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		_screen_material.albedo_texture = _viewport.get_texture()
		_screen_material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR
	var applied: bool = false
	for i: int in mesh.mesh.get_surface_count():
		var m: Material = mesh.mesh.surface_get_material(i)
		if m != null and m.resource_name == "PhoneScreen":
			mesh.set_surface_override_material(i, _screen_material)
			applied = true
	if not applied:
		for i: int in mesh.mesh.get_surface_count():
			mesh.set_surface_override_material(i, _screen_material)
	_material_target = mesh
	# Screen size in metres: extent of the mesh bounds along the X (width) and Y (height) axes
	# of the transform the player reports for the screen.
	var box: Vector3 = mesh.mesh.get_aabb().size
	var mb: Basis = mesh.global_transform.basis
	var sxf: Transform3D = _screen_transform()
	_screen_size = FALLBACK_SCREEN_SIZE
	if sxf.is_finite() and mb.is_finite():
		var bx: Vector3 = sxf.basis.x.normalized()
		var by: Vector3 = sxf.basis.y.normalized()
		var w: float = absf(mb.x.dot(bx)) * box.x + absf(mb.y.dot(bx)) * box.y + absf(mb.z.dot(bx)) * box.z
		var h: float = absf(mb.x.dot(by)) * box.x + absf(mb.y.dot(by)) * box.y + absf(mb.z.dot(by)) * box.z
		if w > 0.001 and h > 0.001 and is_finite(w) and is_finite(h):
			_screen_size = Vector2(w, h)
	return true


func _find_screen_mesh(root: Node) -> MeshInstance3D:
	var exact: Node = root.find_child("Screen", true, false)
	if exact is MeshInstance3D:
		return exact as MeshInstance3D
	for n: Node in root.find_children("*Screen*", "MeshInstance3D", true, false):
		return n as MeshInstance3D
	# last resort: any mesh with a surface material called PhoneScreen
	for n: Node in root.find_children("*", "MeshInstance3D", true, false):
		var mi := n as MeshInstance3D
		if mi.mesh == null:
			continue
		for i: int in mi.mesh.get_surface_count():
			var m: Material = mi.mesh.surface_get_material(i)
			if m != null and m.resource_name == "PhoneScreen":
				return mi
	return null


func _focus_camera(time: float) -> void:
	if _rig != null and is_instance_valid(_rig) and _rig.has_method(&"focus_on"):
		_rig.call(&"focus_on", _screen_transform, _screen_size, time)


func _set_hud_visible(on: bool) -> void:
	if not is_inside_tree():
		return
	for n: Node in get_tree().get_nodes_in_group(&"hud"):
		if n is CanvasLayer:
			(n as CanvasLayer).visible = on


func _device() -> StringName:
	var d: StringName = UiKit.prop(_player, &"last_input_device", _own_device)
	if _player == null or not is_instance_valid(_player):
		d = _own_device
	return &"gamepad" if d == &"gamepad" else &"kbm"


# ---------------------------------------------------------------------------------------
# Build (phone OS look)
# ---------------------------------------------------------------------------------------

func _build() -> void:
	var base: Font = ThemeDB.fallback_font
	if base is FontFile:
		# crisp, un-smoothed glyphs like an old LCD phone
		var ff: FontFile = (base as FontFile).duplicate() as FontFile
		ff.antialiasing = TextServer.FONT_ANTIALIASING_NONE
		ff.hinting = TextServer.HINTING_NORMAL
		ff.subpixel_positioning = TextServer.SUBPIXEL_POSITIONING_DISABLED
		_font = ff
	else:
		_font = base
	var fv := FontVariation.new()
	fv.base_font = _font
	fv.variation_embolden = 0.9
	_font_bold = fv

	_viewport = SubViewport.new()
	_viewport.name = &"Screen"
	_viewport.size = VP_SIZE
	_viewport.disable_3d = true
	_viewport.transparent_bg = false
	_viewport.gui_snap_controls_to_pixels = true
	_viewport.render_target_update_mode = SubViewport.UPDATE_DISABLED
	_viewport.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(_viewport)

	_ui = Control.new()
	_ui.name = &"UI"
	_ui.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_viewport.add_child(_ui)

	var bg := TextureRect.new()
	var grad := Gradient.new()
	grad.set_color(0, COL_BG_TOP)
	grad.set_color(1, COL_BG_BOTTOM)
	var gt := GradientTexture2D.new()
	gt.gradient = grad
	gt.fill_from = Vector2(0.0, 0.0)
	gt.fill_to = Vector2(0.0, 1.0)
	gt.width = 8
	gt.height = 128
	bg.texture = gt
	bg.stretch_mode = TextureRect.STRETCH_SCALE
	bg.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	bg.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui.add_child(bg)

	var col := VBoxContainer.new()
	col.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	col.add_theme_constant_override(&"separation", 0)
	_ui.add_child(col)

	# --- status bar: signal, carrier, clock, battery ---
	var status := PanelContainer.new()
	status.custom_minimum_size = Vector2(0.0, 50.0)
	status.add_theme_stylebox_override(&"panel", _flat(COL_BAR, 14, 4))
	col.add_child(status)
	var sh := HBoxContainer.new()
	sh.add_theme_constant_override(&"separation", 12)
	status.add_child(sh)
	var sig := StatusIcon.new()
	sig.kind = 0
	sig.custom_minimum_size = Vector2(46.0, 34.0)
	sh.add_child(sig)
	var carrier: Label = _label("PKR-NET", 26, COL_DIM)
	carrier.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sh.add_child(carrier)
	_clock = _label("12:00", 28, COL_TEXT, true)
	sh.add_child(_clock)
	var bat := StatusIcon.new()
	bat.kind = 1
	bat.custom_minimum_size = Vector2(54.0, 34.0)
	sh.add_child(bat)

	# --- title ---
	var title_box := PanelContainer.new()
	title_box.custom_minimum_size = Vector2(0.0, 84.0)
	var tsb: StyleBoxFlat = _flat(Color(0, 0, 0, 0.0), 22, 10)
	tsb.border_color = COL_HI
	tsb.border_width_bottom = 4
	title_box.add_theme_stylebox_override(&"panel", tsb)
	col.add_child(title_box)
	_title = _label("Parkour Sword", 46, COL_TEXT, true)
	_title.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_title.clip_text = true
	title_box.add_child(_title)

	# --- list ---
	_scroll = ScrollContainer.new()
	_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_SHOW_NEVER
	_scroll.follow_focus = true
	col.add_child(_scroll)
	_list = VBoxContainer.new()
	_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_list.add_theme_constant_override(&"separation", 0)
	_scroll.add_child(_list)

	# --- soft keys ---
	var soft := PanelContainer.new()
	soft.custom_minimum_size = Vector2(0.0, 70.0)
	soft.add_theme_stylebox_override(&"panel", _flat(COL_BAR, 0, 0))
	col.add_child(soft)
	var soft_h := HBoxContainer.new()
	soft_h.add_theme_constant_override(&"separation", 0)
	soft.add_child(soft_h)
	_soft_left = _soft_button("Select", HORIZONTAL_ALIGNMENT_LEFT)
	_soft_left.pressed.connect(_soft_select)
	soft_h.add_child(_soft_left)
	_soft_right = _soft_button("Back", HORIZONTAL_ALIGNMENT_RIGHT)
	_soft_right.pressed.connect(_go_back)
	soft_h.add_child(_soft_right)

	# --- flat fallback panel (hidden unless there is no phone) ---
	_panel_layer = CanvasLayer.new()
	_panel_layer.name = &"FlatPanel"
	_panel_layer.layer = 30
	_panel_layer.visible = false
	add_child(_panel_layer)
	var dim := ColorRect.new()
	dim.color = Color(0.0, 0.01, 0.03, 0.7)
	dim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_panel_layer.add_child(dim)
	var aspect := AspectRatioContainer.new()
	aspect.ratio = float(VP_SIZE.x) / float(VP_SIZE.y)
	aspect.anchor_left = 0.0
	aspect.anchor_right = 1.0
	aspect.anchor_top = 0.075
	aspect.anchor_bottom = 0.925   # 85 % of the window height
	aspect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_panel_layer.add_child(aspect)
	_panel_rect = TextureRect.new()
	_panel_rect.texture = _viewport.get_texture()
	_panel_rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_panel_rect.stretch_mode = TextureRect.STRETCH_SCALE
	_panel_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	aspect.add_child(_panel_rect)


func _flat(color: Color, margin_h: int, margin_v: int) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = color
	sb.content_margin_left = float(margin_h)
	sb.content_margin_right = float(margin_h)
	sb.content_margin_top = float(margin_v)
	sb.content_margin_bottom = float(margin_v)
	sb.anti_aliasing = false
	return sb


func _label(text: String, size: int, color: Color, bold: bool = false) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_override(&"font", _font_bold if bold else _font)
	l.add_theme_font_size_override(&"font_size", size)
	l.add_theme_color_override(&"font_color", color)
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return l


func _soft_button(text: String, align: HorizontalAlignment) -> Button:
	var b := Button.new()
	b.text = text
	b.alignment = align
	b.focus_mode = Control.FOCUS_NONE
	b.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	b.add_theme_font_override(&"font", _font_bold)
	b.add_theme_font_size_override(&"font_size", 34)
	b.add_theme_color_override(&"font_color", COL_TEXT)
	b.add_theme_color_override(&"font_hover_color", COL_HI)
	b.add_theme_color_override(&"font_pressed_color", COL_HI)
	for st: StringName in [&"normal", &"hover", &"pressed", &"focus", &"disabled"]:
		b.add_theme_stylebox_override(st, _flat(Color(0, 0, 0, 0), 22, 8))
	return b


## One focusable line of the list. `on_event(event)` gets its gui input.
func _row(min_height: float) -> PanelContainer:
	var row := PanelContainer.new()
	row.focus_mode = Control.FOCUS_ALL
	row.mouse_filter = Control.MOUSE_FILTER_STOP
	row.custom_minimum_size = Vector2(0.0, min_height)
	var normal: StyleBoxFlat = _flat(Color(0, 0, 0, 0), 26, 8)
	normal.border_color = Color(1, 1, 1, 0.07)
	normal.border_width_bottom = 2
	var focused: StyleBoxFlat = _flat(COL_HI, 26, 8)
	row.add_theme_stylebox_override(&"panel", normal)
	row.focus_entered.connect(func() -> void:
		row.add_theme_stylebox_override(&"panel", focused)
		_tint_row(row, true)
		_refresh_soft_keys())
	row.focus_exited.connect(func() -> void:
		row.add_theme_stylebox_override(&"panel", normal)
		_tint_row(row, false))
	row.mouse_entered.connect(func() -> void:
		if row.is_inside_tree():
			row.grab_focus())
	_list.add_child(row)
	_rows.append(row)
	return row


func _tint_row(row: Control, focused: bool) -> void:
	for l: Node in row.find_children("*", "Label", true, false):
		var lab := l as Label
		var base: Color = lab.get_meta(&"base_color", COL_TEXT)
		lab.add_theme_color_override(&"font_color", COL_HI_TEXT if focused else base)


func _row_label(text: String, size: int, color: Color, bold: bool = false) -> Label:
	var l: Label = _label(text, size, color, bold)
	l.set_meta(&"base_color", color)
	return l


func _add_item(text: String, action: Callable) -> void:
	var row: PanelContainer = _row(92.0)
	var l: Label = _row_label(text, 50, COL_TEXT, true)
	l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	row.add_child(l)
	row.set_meta(&"action", action)
	row.gui_input.connect(func(event: InputEvent) -> void:
		if _is_accept(event):
			_viewport.set_input_as_handled()
			action.call())


func _is_accept(event: InputEvent) -> bool:
	if event.is_action_pressed(&"ui_accept"):
		return true
	var mb := event as InputEventMouseButton
	return mb != null and mb.pressed and mb.button_index == MOUSE_BUTTON_LEFT


func _add_heading(text: String) -> void:
	var l: Label = _label(text.to_upper(), 24, COL_HI, true)
	l.custom_minimum_size = Vector2(0.0, 52.0)
	l.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
	var m := MarginContainer.new()
	m.add_theme_constant_override(&"margin_left", 26)
	m.add_theme_constant_override(&"margin_bottom", 4)
	m.mouse_filter = Control.MOUSE_FILTER_IGNORE
	m.add_child(l)
	_list.add_child(m)


# ---------------------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------------------

func _show_page(page: StringName) -> void:
	if _page != &"":
		_remember[_page] = _focused_index()
	for child: Node in _list.get_children():
		_list.remove_child(child)
		child.queue_free()
	_rows.clear()
	_setting_rows.clear()
	_page = page
	match page:
		&"start":
			_title.text = "Parkour Sword"
			_add_item("Play", _on_play)
			_add_item("Settings", _push_page.bind(&"settings"))
			_add_item("Controls", _push_page.bind(&"controls"))
			_add_item("Quit", _on_quit)
		&"pause":
			_title.text = "Paused"
			_add_item("Resume", _on_resume)
			_add_item("Settings", _push_page.bind(&"settings"))
			_add_item("Controls", _push_page.bind(&"controls"))
			_add_item("Respawn", _on_respawn)
			_add_item("Start page", _on_start_page)
			_add_item("Quit", _on_quit)
		&"settings":
			_title.text = "Settings"
			_build_settings()
		&"controls":
			_controls_device = _device()
			_title.text = "Controls: " + ("Gamepad" if _controls_device == &"gamepad" else "Keys")
			_build_controls()
	_scroll.scroll_vertical = 0
	_refresh_soft_keys()


func _push_page(page: StringName) -> void:
	_stack.append(_page)
	_show_page(page)
	_focus_row_default()


func _go_back() -> void:
	if state != State.OPEN:
		return
	if not _stack.is_empty():
		var prev: StringName = _stack.pop_back()
		_show_page(prev)
		_focus_row_default()
	elif _root_page == &"pause":
		_on_resume()
	# start page: nothing behind it


func _focused_index() -> int:
	var f: Control = _viewport.gui_get_focus_owner()
	return _rows.find(f) if f != null else -1


func _focus_row_default() -> void:
	if _rows.is_empty():
		return
	var idx: int = clampi(int(_remember.get(_page, 0)), 0, _rows.size() - 1)
	# layout has to settle before follow_focus can scroll to the row
	_rows[idx].grab_focus.call_deferred()


func _refresh_soft_keys() -> void:
	if _soft_left == null:
		return
	match _page:
		&"settings":
			_soft_left.text = "Change"
		&"controls":
			_soft_left.text = ""
		_:
			_soft_left.text = "Select"
	_soft_right.text = "" if (_stack.is_empty() and _root_page == &"start") else (
			"Resume" if _stack.is_empty() else "Back")


func _soft_select() -> void:
	var a := InputEventAction.new()
	a.action = &"ui_accept"
	a.pressed = true
	a.strength = 1.0
	_viewport.push_input(a, true)
	var r := InputEventAction.new()
	r.action = &"ui_accept"
	r.pressed = false
	_viewport.push_input(r, true)


# --- settings page ---

func _build_settings() -> void:
	var settings: Node = UiKit.settings()
	if settings == null or not (&"META" in settings):
		var row: PanelContainer = _row(120.0)
		var l: Label = _row_label("Settings autoload is not registered.", 30, COL_TEXT)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		row.add_child(l)
		return
	var meta: Array = settings.get(&"META")
	for m: Dictionary in meta:
		if m.has("section"):
			_add_heading(String(m["section"]))
			continue
		var key: StringName = m["key"]
		var row: PanelContainer = _row(96.0)
		var v := VBoxContainer.new()
		v.add_theme_constant_override(&"separation", 2)
		v.mouse_filter = Control.MOUSE_FILTER_IGNORE
		row.add_child(v)
		var h := HBoxContainer.new()
		h.mouse_filter = Control.MOUSE_FILTER_IGNORE
		v.add_child(h)
		var name_l: Label = _row_label(String(m["label"]), 34, COL_TEXT, true)
		name_l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		name_l.clip_text = true
		h.add_child(name_l)
		var value_l: Label = _row_label("", 34, COL_DIM, true)
		value_l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		h.add_child(value_l)
		var bar: ProgressBar = null
		if String(m["kind"]) != "bool":
			bar = ProgressBar.new()
			# levels fill the bar in equal parts, so the lowest one is not an empty bar
			bar.min_value = float(m["min"]) - (1.0 if String(m["kind"]) == "enum" else 0.0)
			bar.max_value = float(m["max"])
			bar.step = 0.0
			bar.show_percentage = false
			bar.custom_minimum_size = Vector2(0.0, 14.0)
			bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
			bar.add_theme_stylebox_override(&"background", _flat(Color(1, 1, 1, 0.16), 0, 0))
			bar.add_theme_stylebox_override(&"fill", _flat(COL_TEXT, 0, 0))
			v.add_child(bar)
		_setting_rows[key] = {"row": row, "value": value_l, "bar": bar, "meta": m}
		row.set_meta(&"setting", key)
		row.gui_input.connect(_on_setting_input.bind(key, row))
		_sync_setting(key)


func _on_setting_input(event: InputEvent, key: StringName, row: Control) -> void:
	var m: Dictionary = (_setting_rows[key] as Dictionary)["meta"]
	var is_bool: bool = String(m["kind"]) == "bool"
	var dir: int = 0
	if event.is_action_pressed(&"ui_left", true):
		dir = -1
	elif event.is_action_pressed(&"ui_right", true):
		dir = 1
	elif event.is_action_pressed(&"ui_accept"):
		dir = 2  # toggle / step forward
	else:
		var mb := event as InputEventMouseButton
		if mb != null and mb.pressed:
			if mb.button_index == MOUSE_BUTTON_LEFT:
				if is_bool:
					dir = 2
				elif row.size.x > 1.0:
					# click along the row sets the value directly, like dragging a slider
					var frac: float = clampf((mb.position.x - 26.0) / maxf(row.size.x - 52.0, 1.0), 0.0, 1.0)
					var target: float = lerpf(float(m["min"]), float(m["max"]), frac)
					if String(m["kind"]) == "enum":
						var count: int = (m["options"] as Array).size()
						target = float(mini(int(frac * count), count - 1))
					_set_setting(key, snappedf(target, float(m["step"])))
					_viewport.set_input_as_handled()
					return
			elif mb.button_index == MOUSE_BUTTON_WHEEL_UP or mb.button_index == MOUSE_BUTTON_WHEEL_DOWN:
				return  # let the list scroll
	if dir == 0:
		return
	_viewport.set_input_as_handled()
	_adjust_setting(key, dir)


func _adjust_focused_setting(dir: int) -> void:
	var f: Control = _viewport.gui_get_focus_owner()
	if f != null and f.has_meta(&"setting"):
		var entry: Dictionary = _setting_rows.get(f.get_meta(&"setting"), {})
		if not entry.is_empty() and String((entry["meta"] as Dictionary)["kind"]) == "enum":
			return  # levels change once per push, they do not run through while held
		_adjust_setting(f.get_meta(&"setting") as StringName, dir)


func _adjust_setting(key: StringName, dir: int) -> void:
	var settings: Node = UiKit.settings()
	if settings == null or not _setting_rows.has(key):
		return
	var m: Dictionary = (_setting_rows[key] as Dictionary)["meta"]
	var cur: Variant = settings.call(&"get_value", key)
	if String(m["kind"]) == "bool":
		_set_setting(key, not bool(cur))
		return
	var step: float = float(m["step"])
	var lo: float = float(m["min"])
	var hi: float = float(m["max"])
	var v: float = float(cur)
	if dir == 2:
		# "Change" on a number steps up in tenths of the range and wraps around
		v += maxf(step, snappedf((hi - lo) / 10.0, step))
		if v > hi + step * 0.5:
			v = lo
	else:
		v += step * float(dir)
	_set_setting(key, clampf(snappedf(v, step), lo, hi))


func _set_setting(key: StringName, value: Variant) -> void:
	var settings: Node = UiKit.settings()
	if settings != null and settings.has_method(&"set_value"):
		settings.call(&"set_value", key, value)
	_sync_setting(key)


func _on_setting_changed(key: StringName) -> void:
	if _setting_rows.has(key):
		_sync_setting(key)


func _sync_setting(key: StringName) -> void:
	var settings: Node = UiKit.settings()
	if settings == null or not _setting_rows.has(key):
		return
	var entry: Dictionary = _setting_rows[key]
	var m: Dictionary = entry["meta"]
	var v: Variant = settings.call(&"get_value", key)
	var label: Label = entry["value"]
	if not is_instance_valid(label):
		return
	if String(m["kind"]) == "bool":
		label.text = "ON" if bool(v) else "OFF"
		return
	var f: float = float(v)
	match "enum" if String(m["kind"]) == "enum" else String(m.get("fmt", "2")):
		"enum":
			label.text = String((m["options"] as Array)[roundi(f)])
		"x":
			label.text = "%.2fx" % f
		"deg":
			label.text = "%d\u00b0" % roundi(f)
		"m":
			label.text = "%.1f m" % f
		"%":
			label.text = "%d%%" % roundi(f * 100.0)
		_:
			label.text = "%.2f" % f
	var bar: ProgressBar = entry["bar"]
	if bar != null and is_instance_valid(bar):
		bar.value = f


# --- controls page ---

func _build_controls() -> void:
	for r: Dictionary in ControlsTable.ROWS:
		if r.has("title"):
			_add_heading(String(r["title"]).split("  -  ")[0])
			continue
		var row: PanelContainer = _row(0.0)
		var v := VBoxContainer.new()
		v.add_theme_constant_override(&"separation", 0)
		v.mouse_filter = Control.MOUSE_FILTER_IGNORE
		row.add_child(v)
		var h := HBoxContainer.new()
		h.mouse_filter = Control.MOUSE_FILTER_IGNORE
		h.add_theme_constant_override(&"separation", 14)
		v.add_child(h)
		var name_l: Label = _row_label(String(r["name"]), 32, COL_TEXT, true)
		name_l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		h.add_child(name_l)
		var bind_l: Label = _row_label(ControlsTable.bind_text(r, _controls_device), 32, COL_HI, true)
		bind_l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		bind_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		bind_l.custom_minimum_size = Vector2(250.0, 0.0)
		h.add_child(bind_l)
		var desc: Label = _row_label(String(r.get("desc", "")), 25, COL_DIM)
		desc.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		desc.custom_minimum_size = Vector2(540.0, 0.0)
		v.add_child(desc)


# --- actions ---

func _on_play() -> void:
	close_menu()


func _on_resume() -> void:
	close_menu()


func _on_respawn() -> void:
	close_menu(func() -> void:
		var p: Node = get_tree().get_first_node_in_group(&"player")
		if p != null and p.has_method(&"respawn"):
			p.call(&"respawn"))


func _on_start_page() -> void:
	# back to the "title screen": fresh run, world no longer paused, start page on the phone
	Engine.time_scale = 1.0
	_pause_tree(not _use_phone)
	if _player != null and is_instance_valid(_player) and _player.has_method(&"respawn"):
		_player.call(&"respawn")
		if _use_phone and not bool(UiKit.prop(_player, &"phone_active", true)) and _player.has_method(&"set_phone"):
			_player.call(&"set_phone", true)  # respawn may have put the phone away
	_root_page = &"start"
	_stack.clear()
	_remember.clear()
	_show_page(&"start")
	_focus_row_default()


func _on_quit() -> void:
	var settings: Node = UiKit.settings()
	if settings != null and settings.has_method(&"save_now"):
		settings.call(&"save_now")
	get_tree().quit()


## Signal bars (kind 0) and battery (kind 1) for the status bar.
class StatusIcon extends Control:
	var kind: int = 0

	func _init() -> void:
		mouse_filter = Control.MOUSE_FILTER_IGNORE

	func _draw() -> void:
		var col := Color(0.93, 0.96, 1.0)
		if kind == 0:
			for i: int in 4:
				var h: float = 8.0 + float(i) * 7.0
				draw_rect(Rect2(float(i) * 11.0, size.y - h - 2.0, 8.0, h), col)
		else:
			var w: float = size.x - 8.0
			var top: float = size.y * 0.5 - 11.0
			draw_rect(Rect2(0.0, top, w, 22.0), col, false, 3.0)
			draw_rect(Rect2(w + 1.0, top + 6.0, 5.0, 10.0), col)
			draw_rect(Rect2(5.0, top + 5.0, (w - 10.0) * 0.8, 12.0), Color(0.42, 0.93, 0.48))
