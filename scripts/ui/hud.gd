extends CanvasLayer
## In-game HUD (group "hud"). Everything is built in code in "1080p units" and scaled to the
## window by UiKit.fit(), so it stays readable at any resolution.
##
## Reads the player through the contract (duck-typed, every read has a fallback) and never
## assumes the player, the camera rig or the Settings autoload exist in a given frame.

const TRICK_LIFETIME: float = 3.0
const TRICK_FADE: float = 0.6
const TRICK_MAX: int = 7
const TOAST_TIME: float = 1.6
const QUALITY_COLORS: Array[Color] = [UiKit.TEXT, UiKit.GOOD, UiKit.WARN, UiKit.BAD]

const PHONE_MENU_SCENE: String = "res://scenes/phone_menu.tscn"

## Instance scenes/phone_menu.tscn next to the HUD if no node of group "phone_menu" exists.
@export var auto_add_phone_menu: bool = true

var _player: Node = null
var _rig: Node = null
var _own_device: StringName = &"kbm"
var _shown_device: StringName = &""

var _root: Control = null
var _scale: float = 1.0
var _fit_size: Vector2 = Vector2.ZERO

var _speed_box: Control = null
var _state_label: Label = null
var _speed_label: Label = null
var _kmh_label: Label = null

var _air_box: PanelContainer = null
var _flip_bar: ProgressBar = null
var _flip_fill: StyleBoxFlat = null
var _tuck_bar: ProgressBar = null
var _spin_label: Label = null
var _air_alpha: float = 0.0

var _health_bar: ProgressBar = null
var _health_fill: StyleBoxFlat = null
var _health_label: Label = null
var _weapon_label: Label = null
var _health_flash: float = 0.0

var _trick_box: VBoxContainer = null
var _slowmo_badge: PanelContainer = null
var _toast: PanelContainer = null
var _toast_label: Label = null
var _toast_left: float = 0.0
var _hint_label: Label = null
var _reticle: Reticle = null

var _overlay: PanelContainer = null
var _overlay_title: Label = null
var _overlay_rows: VBoxContainer = null


## Lock-on reticle, drawn in HUD units at `point`.
class Reticle extends Control:
	var active: bool = false
	var point: Vector2 = Vector2.ZERO
	var spin: float = 0.0
	var pop: float = 0.0  # 1 right after locking, eases to 0

	func _draw() -> void:
		if not active:
			return
		var r: float = 20.0 + 16.0 * pop
		var col: Color = UiKit.ACCENT
		var shadow := Color(0, 0, 0, 0.45)
		for i: int in 4:
			var a0: float = spin + float(i) * TAU * 0.25 + 0.28
			var a1: float = a0 + TAU * 0.25 - 0.56
			draw_arc(point, r, a0, a1, 10, shadow, 5.0, true)
			draw_arc(point, r, a0, a1, 10, col, 2.5, true)
		draw_circle(point, 3.5, shadow)
		draw_circle(point, 2.2, col)


func _ready() -> void:
	add_to_group(&"hud")
	layer = 5
	_build()
	_refit()
	get_viewport().size_changed.connect(_refit)
	var settings: Node = UiKit.settings()
	if settings != null and settings.has_signal(&"changed"):
		settings.connect(&"changed", _on_setting_changed)
	_apply_settings()
	_refresh_device_texts(true)
	_ensure_phone_menu.call_deferred()


## The phone menu (start / pause / settings) is its own scene. If the map did not instance it,
## the HUD adds it, so every map with a HUD can be paused.
func _ensure_phone_menu() -> void:
	if not auto_add_phone_menu or not is_inside_tree():
		return
	if get_tree().get_first_node_in_group(&"phone_menu") != null:
		return
	if not ResourceLoader.exists(PHONE_MENU_SCENE):
		return
	var scene: PackedScene = load(PHONE_MENU_SCENE) as PackedScene
	if scene == null:
		return
	var menu: Node = scene.instantiate()
	var parent: Node = get_parent() if get_parent() != null else self
	parent.add_child(menu)


func _input(event: InputEvent) -> void:
	var d: StringName = UiKit.device_of(event)
	if d != &"":
		_own_device = d


func _unhandled_input(event: InputEvent) -> void:
	if not visible:
		return  # hidden while the phone menu is up
	if InputMap.has_action(&"help") and event.is_action_pressed(&"help"):
		toggle_help()
		get_viewport().set_input_as_handled()


func _process(delta: float) -> void:
	# size_changed is not emitted for every change (e.g. the first frame of some platforms)
	if get_viewport().get_visible_rect().size != _fit_size:
		_refit()
	_find_nodes()
	var real_dt: float = minf(delta / maxf(Engine.time_scale, 0.05), 0.1)
	_update_speed()
	_update_air(real_dt)
	_update_health(real_dt)
	_update_tricks(real_dt)
	_update_badges(real_dt)
	_update_reticle(real_dt)
	_refresh_device_texts(false)


# ---------------------------------------------------------------------------------------
# Public
# ---------------------------------------------------------------------------------------

func toggle_help() -> void:
	set_help_visible(not _overlay.visible)


func set_help_visible(on: bool) -> void:
	if on:
		_rebuild_overlay(_device())
	_overlay.visible = on


func is_help_visible() -> bool:
	return _overlay != null and _overlay.visible


## Adds a line to the trick log. quality: 0 info, 1 clean, 2 sketchy, 3 bail.
func push_trick(text: String, quality: int = 0) -> void:
	if _trick_box == null or text.is_empty():
		return
	var q: int = clampi(quality, 0, QUALITY_COLORS.size() - 1)
	var l: Label = UiKit.label(text, 34 if q != 0 else 28, QUALITY_COLORS[q], true)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	l.add_theme_constant_override(&"outline_size", 6)
	l.add_theme_color_override(&"font_outline_color", Color(0, 0, 0, 0.55))
	l.set_meta(&"age", 0.0)
	_trick_box.add_child(l)
	_trick_box.move_child(l, 0)  # newest on top
	while _trick_box.get_child_count() > TRICK_MAX:
		var old: Node = _trick_box.get_child(_trick_box.get_child_count() - 1)
		_trick_box.remove_child(old)
		old.queue_free()


func show_toast(text: String) -> void:
	if _toast == null:
		return
	_toast_label.text = text
	_toast_left = TOAST_TIME
	_toast.visible = true
	_toast.modulate.a = 1.0


# ---------------------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------------------

func _build() -> void:
	_root = Control.new()
	_root.name = &"Root"
	_root.theme = UiKit.theme()
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)

	# --- lock-on reticle (below everything else) ---
	_reticle = Reticle.new()
	_reticle.name = &"Reticle"
	_reticle.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_reticle.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_root.add_child(_reticle)

	# --- speedometer, bottom centre ---
	var speed_v := VBoxContainer.new()
	speed_v.name = &"Speed"
	speed_v.alignment = BoxContainer.ALIGNMENT_END
	speed_v.add_theme_constant_override(&"separation", -6)
	_pin(speed_v, 0.5, 1.0, 0.0, -34.0, Control.GROW_DIRECTION_BOTH, Control.GROW_DIRECTION_BEGIN)
	_root.add_child(speed_v)
	_speed_box = speed_v
	_state_label = UiKit.label("GROUND", 20, UiKit.ACCENT, true)
	_state_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	speed_v.add_child(_state_label)
	var speed_h := HBoxContainer.new()
	speed_h.alignment = BoxContainer.ALIGNMENT_CENTER
	speed_h.add_theme_constant_override(&"separation", 10)
	speed_v.add_child(speed_h)
	_speed_label = UiKit.label("0.0", 76, UiKit.TEXT, true)
	_speed_label.custom_minimum_size = Vector2(170.0, 0.0)
	_speed_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_speed_label.add_theme_constant_override(&"outline_size", 8)
	_speed_label.add_theme_color_override(&"font_outline_color", Color(0, 0, 0, 0.5))
	speed_h.add_child(_speed_label)
	var unit: Label = UiKit.label("m/s", 28, UiKit.TEXT_DIM, true)
	unit.size_flags_vertical = Control.SIZE_SHRINK_END
	unit.custom_minimum_size = Vector2(64.0, 52.0)
	speed_h.add_child(unit)
	_kmh_label = UiKit.label("0 km/h", 24, UiKit.TEXT_DIM)
	_kmh_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	speed_v.add_child(_kmh_label)

	# --- air panel (flip timing, tuck, spin), above the speedometer ---
	_air_box = PanelContainer.new()
	_air_box.name = &"Air"
	_air_box.add_theme_stylebox_override(&"panel", UiKit.panel_box(14))
	_air_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_pin(_air_box, 0.5, 1.0, 0.0, -196.0, Control.GROW_DIRECTION_BOTH, Control.GROW_DIRECTION_BEGIN)
	_root.add_child(_air_box)
	var air_grid := GridContainer.new()
	air_grid.columns = 2
	air_grid.add_theme_constant_override(&"h_separation", 14)
	air_grid.add_theme_constant_override(&"v_separation", 8)
	_air_box.add_child(air_grid)
	air_grid.add_child(UiKit.label("FLIP", 18, UiKit.TEXT_DIM, true))
	_flip_bar = _bar(240.0, 12.0)
	_flip_fill = UiKit.box(UiKit.GOOD, 4)
	_flip_bar.add_theme_stylebox_override(&"fill", _flip_fill)
	air_grid.add_child(_flip_bar)
	air_grid.add_child(UiKit.label("TUCK", 18, UiKit.TEXT_DIM, true))
	_tuck_bar = _bar(240.0, 12.0)
	air_grid.add_child(_tuck_bar)
	air_grid.add_child(UiKit.label("SPIN", 18, UiKit.TEXT_DIM, true))
	_spin_label = UiKit.label("0.0 rev/s", 20, UiKit.TEXT, true)
	air_grid.add_child(_spin_label)
	_air_box.modulate.a = 0.0
	_air_box.visible = false

	# --- health + weapon, bottom left ---
	var hp_v := VBoxContainer.new()
	hp_v.name = &"Health"
	hp_v.add_theme_constant_override(&"separation", 6)
	_pin(hp_v, 0.0, 1.0, 40.0, -40.0, Control.GROW_DIRECTION_END, Control.GROW_DIRECTION_BEGIN)
	_root.add_child(hp_v)
	var hp_top := HBoxContainer.new()
	hp_v.add_child(hp_top)
	_weapon_label = UiKit.label("SWORD", 22, UiKit.TEXT, true)
	_weapon_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	hp_top.add_child(_weapon_label)
	_health_label = UiKit.label("100", 22, UiKit.TEXT_DIM, true)
	hp_top.add_child(_health_label)
	_health_bar = _bar(340.0, 16.0)
	_health_fill = UiKit.box(UiKit.ACCENT, 4)
	_health_bar.add_theme_stylebox_override(&"fill", _health_fill)
	_health_bar.value = 1.0
	hp_v.add_child(_health_bar)

	# --- trick log, right side ---
	_trick_box = VBoxContainer.new()
	_trick_box.name = &"TrickLog"
	_trick_box.add_theme_constant_override(&"separation", 2)
	_trick_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_pin(_trick_box, 1.0, 0.36, -48.0, 0.0, Control.GROW_DIRECTION_BEGIN, Control.GROW_DIRECTION_END)
	_root.add_child(_trick_box)

	# --- slow-mo badge, top right ---
	_slowmo_badge = PanelContainer.new()
	_slowmo_badge.name = &"SlowMo"
	_slowmo_badge.add_theme_stylebox_override(&"panel",
			UiKit.box(Color(UiKit.ACCENT, 0.2), 8, 10, UiKit.ACCENT, 2))
	_slowmo_badge.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_pin(_slowmo_badge, 1.0, 0.0, -40.0, 36.0, Control.GROW_DIRECTION_BEGIN, Control.GROW_DIRECTION_END)
	_slowmo_badge.add_child(UiKit.label("SLOW-MO  0.4x", 22, Color.WHITE, true))
	_slowmo_badge.visible = false
	_root.add_child(_slowmo_badge)

	# --- toast, top centre ---
	_toast = PanelContainer.new()
	_toast.name = &"Toast"
	_toast.add_theme_stylebox_override(&"panel", UiKit.panel_box(14))
	_toast.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_pin(_toast, 0.5, 0.0, 0.0, 90.0, Control.GROW_DIRECTION_BOTH, Control.GROW_DIRECTION_END)
	_toast_label = UiKit.label("", 26, UiKit.TEXT, true)
	_toast.add_child(_toast_label)
	_toast.visible = false
	_root.add_child(_toast)

	# --- hint, bottom right ---
	_hint_label = UiKit.label("", 20, UiKit.TEXT_DIM)
	_hint_label.name = &"Hint"
	_hint_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_pin(_hint_label, 1.0, 1.0, -40.0, -36.0, Control.GROW_DIRECTION_BEGIN, Control.GROW_DIRECTION_BEGIN)
	_root.add_child(_hint_label)

	# --- controls overlay ---
	_overlay = PanelContainer.new()
	_overlay.name = &"Controls"
	_overlay.add_theme_stylebox_override(&"panel", UiKit.panel_box(26, true))
	_overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_pin(_overlay, 0.5, 0.5, 0.0, 0.0, Control.GROW_DIRECTION_BOTH, Control.GROW_DIRECTION_BOTH)
	var ov := VBoxContainer.new()
	ov.add_theme_constant_override(&"separation", 8)
	_overlay.add_child(ov)
	_overlay_title = UiKit.label("Controls", 32, UiKit.TEXT, true)
	ov.add_child(_overlay_title)
	_overlay_rows = VBoxContainer.new()
	_overlay_rows.add_theme_constant_override(&"separation", 3)
	ov.add_child(_overlay_rows)
	_overlay.visible = false
	_root.add_child(_overlay)


## Pins a self-sizing control to an anchor point (ax, ay in 0..1) with a pixel offset.
func _pin(c: Control, ax: float, ay: float, dx: float, dy: float,
		grow_h: Control.GrowDirection, grow_v: Control.GrowDirection) -> void:
	c.anchor_left = ax
	c.anchor_right = ax
	c.anchor_top = ay
	c.anchor_bottom = ay
	c.offset_left = dx
	c.offset_right = dx
	c.offset_top = dy
	c.offset_bottom = dy
	c.grow_horizontal = grow_h
	c.grow_vertical = grow_v
	c.mouse_filter = Control.MOUSE_FILTER_IGNORE


func _bar(width: float, height: float) -> ProgressBar:
	var b := ProgressBar.new()
	b.min_value = 0.0
	b.max_value = 1.0
	b.step = 0.0
	b.show_percentage = false
	b.custom_minimum_size = Vector2(width, height)
	b.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	b.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return b


func _refit() -> void:
	if _root == null or not is_inside_tree():
		return
	_fit_size = get_viewport().get_visible_rect().size
	_scale = UiKit.fit(_root, get_viewport())


# ---------------------------------------------------------------------------------------
# Nodes / signals
# ---------------------------------------------------------------------------------------

func _find_nodes() -> void:
	if _player == null or not is_instance_valid(_player) or not _player.is_inside_tree():
		_player = get_tree().get_first_node_in_group(&"player")
		if _player != null:
			_connect(_player, &"trick_event", _on_trick_event)
			_connect(_player, &"marker_changed", _on_marker_changed)
			_connect(_player, &"took_damage", _on_took_damage)
			_connect(_player, &"respawned", _on_respawned)
	if _rig == null or not is_instance_valid(_rig) or not _rig.is_inside_tree():
		_rig = get_tree().get_first_node_in_group(&"camera_rig")
		if _rig != null:
			_connect(_rig, &"lock_target_changed", _on_lock_changed)


func _connect(node: Node, sig: StringName, callable: Callable) -> void:
	if node.has_signal(sig) and not node.is_connected(sig, callable):
		node.connect(sig, callable)


func _on_trick_event(text: String, quality: int) -> void:
	push_trick(text, quality)


func _on_marker_changed(_pos: Vector3) -> void:
	show_toast("Marker set")


func _on_took_damage(_amount: float, _health: float) -> void:
	_health_flash = 1.0


func _on_respawned() -> void:
	_health_flash = 0.0
	show_toast("Respawned")


func _on_lock_changed(target: Node3D) -> void:
	if target != null and _reticle != null:
		_reticle.pop = 1.0


func _on_setting_changed(_key: StringName) -> void:
	_apply_settings()


func _apply_settings() -> void:
	if _speed_box != null:
		_speed_box.visible = bool(UiKit.setting(&"show_speedometer", true))
	if _trick_box != null:
		_trick_box.visible = bool(UiKit.setting(&"show_trick_log", true))


func _device() -> StringName:
	var d: StringName = UiKit.prop(_player, &"last_input_device", _own_device)
	return &"gamepad" if d == &"gamepad" else &"kbm"


# ---------------------------------------------------------------------------------------
# Per-frame updates
# ---------------------------------------------------------------------------------------

func _update_speed() -> void:
	var vel: Vector3 = UiKit.prop(_player, &"velocity", Vector3.ZERO)
	var hs: float = UiKit.prop(_player, &"hspeed", Vector2(vel.x, vel.z).length())
	if not is_finite(hs):
		hs = 0.0
	_speed_label.text = "%.1f" % hs
	_kmh_label.text = "%d km/h" % roundi(hs * 3.6)
	var st: StringName = UiKit.prop(_player, &"state_name", &"")
	var st_text: String = String(st).to_upper()
	if _state_label.text != st_text:
		_state_label.text = st_text


func _update_air(real_dt: float) -> void:
	var airborne: bool = UiKit.prop(_player, &"airborne", false)
	_air_alpha = move_toward(_air_alpha, 1.0 if airborne else 0.0, real_dt * (10.0 if airborne else 4.0))
	_air_box.visible = _air_alpha > 0.01
	_air_box.modulate.a = _air_alpha
	if not _air_box.visible:
		return
	var flip: float = clampf(float(UiKit.prop(_player, &"flip_window", 0.0)), 0.0, 1.0)
	_flip_bar.value = flip
	# green = perfect timing, fades through yellow to red as the window closes
	_flip_fill.bg_color = UiKit.BAD.lerp(UiKit.WARN, clampf(flip * 2.0, 0.0, 1.0)).lerp(
			UiKit.GOOD, clampf(flip * 2.0 - 1.0, 0.0, 1.0))
	_tuck_bar.value = clampf(float(UiKit.prop(_player, &"tuck", 0.0)), 0.0, 1.0)
	var spin: float = float(UiKit.prop(_player, &"spin_speed", 0.0))
	if not is_finite(spin):
		spin = 0.0
	_spin_label.text = "%.1f rev/s" % (absf(spin) / TAU)


func _update_health(real_dt: float) -> void:
	var max_hp: float = maxf(float(UiKit.prop(_player, &"max_health", 100.0)), 0.001)
	var hp: float = clampf(float(UiKit.prop(_player, &"health", max_hp)), 0.0, max_hp)
	var frac: float = hp / max_hp
	_health_bar.value = frac
	_health_label.text = str(ceili(hp))
	_health_flash = maxf(_health_flash - real_dt * 2.5, 0.0)
	var base: Color = UiKit.ACCENT if frac > 0.3 else UiKit.BAD
	_health_fill.bg_color = base.lerp(Color.WHITE, _health_flash)
	var weapon: String = String(UiKit.prop(_player, &"weapon_name", &"")).to_upper()
	if _weapon_label.text != weapon:
		_weapon_label.text = weapon


func _update_tricks(real_dt: float) -> void:
	for child: Node in _trick_box.get_children():
		var l := child as Label
		if l == null:
			continue
		var age: float = float(l.get_meta(&"age", 0.0)) + real_dt
		l.set_meta(&"age", age)
		if age >= TRICK_LIFETIME + TRICK_FADE:
			l.queue_free()
		elif age > TRICK_LIFETIME:
			l.modulate.a = 1.0 - (age - TRICK_LIFETIME) / TRICK_FADE
		else:
			l.modulate.a = minf(age / 0.08, 1.0)


func _update_badges(real_dt: float) -> void:
	_slowmo_badge.visible = bool(UiKit.prop(_player, &"slowmo", false))
	if _toast.visible:
		_toast_left -= real_dt
		_toast.modulate.a = clampf(_toast_left / 0.35, 0.0, 1.0)
		if _toast_left <= 0.0:
			_toast.visible = false


func _update_reticle(real_dt: float) -> void:
	var show: bool = false
	if _rig != null and is_instance_valid(_rig):
		var target: Variant = _rig.get(&"lock_target")
		if target is Node3D and is_instance_valid(target) and (target as Node3D).is_inside_tree():
			var t3 := target as Node3D
			var cam: Camera3D = get_viewport().get_camera_3d()
			if cam != null:
				var p: Vector3 = t3.global_position + Vector3.UP
				if t3.has_method(&"get_aim_point"):
					var v: Variant = t3.call(&"get_aim_point")
					if v is Vector3:
						p = v
				if p.is_finite() and not cam.is_position_behind(p):
					_reticle.point = cam.unproject_position(p) / maxf(_scale, 0.001)
					show = true
	if show or _reticle.active:
		_reticle.spin = fmod(_reticle.spin + real_dt * 1.2, TAU)
		_reticle.pop = maxf(_reticle.pop - real_dt * 5.0, 0.0)
		_reticle.active = show
		_reticle.queue_redraw()


func _refresh_device_texts(force: bool) -> void:
	var d: StringName = _device()
	if d == _shown_device and not force:
		return
	_shown_device = d
	var help_bind: String = UiKit.action_binds(&"help", d)
	if help_bind.is_empty():
		help_bind = "L3" if d == &"gamepad" else "F1"
	_hint_label.text = "%s  controls" % help_bind
	if _overlay.visible:
		_rebuild_overlay(d)


func _rebuild_overlay(device: StringName) -> void:
	for child: Node in _overlay_rows.get_children():
		_overlay_rows.remove_child(child)
		child.queue_free()
	_overlay_title.text = "Controls  -  %s" % ("Gamepad" if device == &"gamepad" else "Keyboard & mouse")
	for row: Dictionary in ControlsTable.ROWS:
		if row.has("title"):
			var t: Label = UiKit.label(String(row["title"]).to_upper(), 17, UiKit.ACCENT, true)
			t.custom_minimum_size = Vector2(0.0, 34.0)
			t.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
			_overlay_rows.add_child(t)
			continue
		var h := HBoxContainer.new()
		h.add_theme_constant_override(&"separation", 18)
		var name_l: Label = UiKit.label(String(row["name"]), 20, UiKit.TEXT, true)
		name_l.custom_minimum_size = Vector2(200.0, 0.0)
		h.add_child(name_l)
		var bind_l: Label = UiKit.label(ControlsTable.bind_text(row, device), 20, UiKit.ACCENT, true)
		bind_l.custom_minimum_size = Vector2(300.0, 0.0)
		h.add_child(bind_l)
		var desc_l: Label = UiKit.label(String(row.get("desc", "")), 18, UiKit.TEXT_DIM)
		desc_l.custom_minimum_size = Vector2(800.0, 0.0)
		desc_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		h.add_child(desc_l)
		_overlay_rows.add_child(h)
