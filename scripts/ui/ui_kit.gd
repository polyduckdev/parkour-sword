class_name UiKit
extends RefCounted
## Shared look + helpers for HUD and menus: colours, one Theme, window scaling, safe access
## to the Settings autoload and human readable bind names generated from the InputMap.

const ACCENT: Color = Color(0.22, 0.77, 1.0)        # the one accent colour
const TEXT: Color = Color(0.94, 0.96, 0.98)
const TEXT_DIM: Color = Color(0.66, 0.71, 0.77)
const PANEL: Color = Color(0.05, 0.065, 0.085, 0.62)
const PANEL_SOLID: Color = Color(0.055, 0.07, 0.09, 0.94)
const TRACK: Color = Color(1.0, 1.0, 1.0, 0.13)
const GOOD: Color = Color(0.42, 0.93, 0.48)
const WARN: Color = Color(1.0, 0.85, 0.28)
const BAD: Color = Color(1.0, 0.36, 0.32)

## All layouts are authored for a 1080 px high window and scaled from there.
const BASE_HEIGHT: float = 1080.0
const BASE_MIN_WIDTH: float = 1500.0

static var _theme: Theme = null
static var _bold: Font = null


# ---------------------------------------------------------------------------------------
# Autoload access that never fails to compile / run when the autoload is not registered.
# ---------------------------------------------------------------------------------------

static func settings() -> Node:
	var loop: MainLoop = Engine.get_main_loop()
	if loop is SceneTree:
		var root: Window = (loop as SceneTree).root
		if root != null:
			return root.get_node_or_null(^"Settings")
	return null


static func setting(key: StringName, fallback: Variant) -> Variant:
	var s: Node = settings()
	if s == null or not (key in s):
		return fallback
	var v: Variant = s.get(key)
	if v == null or typeof(v) != typeof(fallback):
		if typeof(fallback) == TYPE_FLOAT and typeof(v) == TYPE_INT:
			return float(v)
		return fallback
	return v


## Reads a property from a duck-typed node (the player is written by someone else).
static func prop(node: Object, key: StringName, fallback: Variant) -> Variant:
	if node == null or not is_instance_valid(node) or not (key in node):
		return fallback
	var v: Variant = node.get(key)
	if v == null:
		return fallback
	var tf: int = typeof(fallback)
	var tv: int = typeof(v)
	if tf == tv:
		return v
	if tf == TYPE_FLOAT and tv == TYPE_INT:
		return float(v)
	if tf == TYPE_STRING_NAME and tv == TYPE_STRING:
		return StringName(v as String)
	if tf == TYPE_STRING and tv == TYPE_STRING_NAME:
		return String(v as StringName)
	return fallback


# ---------------------------------------------------------------------------------------
# Scaling
# ---------------------------------------------------------------------------------------

static func scale_for(viewport_size: Vector2) -> float:
	if viewport_size.x <= 1.0 or viewport_size.y <= 1.0:
		return 1.0
	var s: float = minf(viewport_size.y / BASE_HEIGHT, viewport_size.x / BASE_MIN_WIDTH)
	return clampf(s, 0.35, 4.0)


## Sizes `root` so it covers the whole viewport after being scaled; returns the scale.
## Children of `root` can then be laid out in "1080p units" with normal anchors.
static func fit(root: Control, viewport: Viewport) -> float:
	if root == null or viewport == null:
		return 1.0
	var vp: Vector2 = viewport.get_visible_rect().size
	var s: float = scale_for(vp)
	root.set_anchors_preset(Control.PRESET_TOP_LEFT)
	root.position = Vector2.ZERO
	root.scale = Vector2(s, s)
	root.size = vp / s
	return s


# ---------------------------------------------------------------------------------------
# Look
# ---------------------------------------------------------------------------------------

static func bold_font() -> Font:
	if _bold == null:
		var fv := FontVariation.new()
		fv.base_font = ThemeDB.fallback_font
		fv.variation_embolden = 0.75
		_bold = fv
	return _bold


static func box(color: Color, radius: int = 8, margin: int = 0, border: Color = Color(0, 0, 0, 0),
		border_width: int = 0) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = color
	sb.set_corner_radius_all(radius)
	sb.set_content_margin_all(float(margin))
	if border_width > 0:
		sb.border_color = border
		sb.set_border_width_all(border_width)
	sb.anti_aliasing = true
	return sb


static func panel_box(margin: int = 18, solid: bool = false) -> StyleBoxFlat:
	return box(PANEL_SOLID if solid else PANEL, 10, margin, Color(1, 1, 1, 0.07), 1)


static func theme() -> Theme:
	if _theme != null:
		return _theme
	var t := Theme.new()
	t.default_font_size = 22

	# Label
	t.set_color(&"font_color", &"Label", TEXT)
	t.set_color(&"font_shadow_color", &"Label", Color(0, 0, 0, 0.55))
	t.set_constant(&"shadow_offset_x", &"Label", 0)
	t.set_constant(&"shadow_offset_y", &"Label", 2)
	t.set_constant(&"shadow_outline_size", &"Label", 4)

	# Panels
	t.set_stylebox(&"panel", &"PanelContainer", panel_box())
	t.set_stylebox(&"panel", &"Panel", panel_box(0))

	# Buttons
	var btn_normal: StyleBoxFlat = box(Color(1, 1, 1, 0.06), 8, 0, Color(1, 1, 1, 0.10), 1)
	var btn_hover: StyleBoxFlat = box(Color(1, 1, 1, 0.13), 8, 0, Color(1, 1, 1, 0.22), 1)
	var btn_pressed: StyleBoxFlat = box(Color(ACCENT, 0.35), 8, 0, ACCENT, 2)
	var btn_focus: StyleBoxFlat = box(Color(ACCENT, 0.16), 8, 0, ACCENT, 2)
	var btn_disabled: StyleBoxFlat = box(Color(1, 1, 1, 0.03), 8)
	for sb: StyleBoxFlat in [btn_normal, btn_hover, btn_pressed, btn_focus, btn_disabled]:
		sb.content_margin_left = 22.0
		sb.content_margin_right = 22.0
		sb.content_margin_top = 11.0
		sb.content_margin_bottom = 11.0
	for cls: StringName in [&"Button", &"CheckButton"]:
		t.set_stylebox(&"normal", cls, btn_normal)
		t.set_stylebox(&"hover", cls, btn_hover)
		t.set_stylebox(&"pressed", cls, btn_pressed)
		t.set_stylebox(&"hover_pressed", cls, btn_pressed)
		t.set_stylebox(&"focus", cls, btn_focus)
		t.set_stylebox(&"disabled", cls, btn_disabled)
		t.set_color(&"font_color", cls, TEXT)
		t.set_color(&"font_hover_color", cls, Color.WHITE)
		t.set_color(&"font_focus_color", cls, Color.WHITE)
		t.set_color(&"font_pressed_color", cls, Color.WHITE)
		t.set_color(&"font_hover_pressed_color", cls, Color.WHITE)
		t.set_color(&"font_disabled_color", cls, Color(TEXT_DIM, 0.5))
	# Toggles keep a flat look when "pressed" (= on); only focus / hover highlight the row.
	t.set_stylebox(&"pressed", &"CheckButton", btn_normal)
	t.set_stylebox(&"hover_pressed", &"CheckButton", btn_hover)

	# Sliders
	var track: StyleBoxFlat = box(TRACK, 4)
	track.content_margin_top = 4.0
	track.content_margin_bottom = 4.0
	var fill: StyleBoxFlat = box(ACCENT, 4)
	fill.content_margin_top = 4.0
	fill.content_margin_bottom = 4.0
	t.set_stylebox(&"slider", &"HSlider", track)
	t.set_stylebox(&"grabber_area", &"HSlider", fill)
	t.set_stylebox(&"grabber_area_highlight", &"HSlider", fill)
	var knob: Texture2D = _circle_texture(22, Color.WHITE)
	var knob_hi: Texture2D = _circle_texture(26, ACCENT.lightened(0.45))
	t.set_icon(&"grabber", &"HSlider", knob)
	t.set_icon(&"grabber_highlight", &"HSlider", knob_hi)
	t.set_icon(&"grabber_disabled", &"HSlider", knob)

	# Progress bars (health, tuck, flip timing)
	t.set_stylebox(&"background", &"ProgressBar", box(TRACK, 4))
	t.set_stylebox(&"fill", &"ProgressBar", box(ACCENT, 4))

	# Scroll bars (settings page)
	var sb_track: StyleBoxFlat = box(Color(1, 1, 1, 0.05), 4)
	sb_track.content_margin_left = 4.0
	sb_track.content_margin_right = 4.0
	t.set_stylebox(&"scroll", &"VScrollBar", sb_track)
	t.set_stylebox(&"grabber", &"VScrollBar", box(Color(1, 1, 1, 0.25), 4))
	t.set_stylebox(&"grabber_highlight", &"VScrollBar", box(Color(1, 1, 1, 0.4), 4))
	t.set_stylebox(&"grabber_pressed", &"VScrollBar", box(ACCENT, 4))

	t.set_constant(&"separation", &"VBoxContainer", 10)
	t.set_constant(&"separation", &"HBoxContainer", 14)
	_theme = t
	return t


static func _circle_texture(diameter: int, color: Color) -> Texture2D:
	var img: Image = Image.create(diameter, diameter, false, Image.FORMAT_RGBA8)
	var c: float = (float(diameter) - 1.0) * 0.5
	var r: float = float(diameter) * 0.5 - 1.0
	for y: int in diameter:
		for x: int in diameter:
			var d: float = Vector2(float(x) - c, float(y) - c).length()
			var a: float = clampf(r - d + 0.5, 0.0, 1.0)
			img.set_pixel(x, y, Color(color.r, color.g, color.b, a))
	return ImageTexture.create_from_image(img)


static func label(text: String, size: int = 22, color: Color = TEXT, bold: bool = false) -> Label:
	var l := Label.new()
	l.text = text
	l.add_theme_font_size_override(&"font_size", size)
	l.add_theme_color_override(&"font_color", color)
	if bold:
		l.add_theme_font_override(&"font", bold_font())
	l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	return l


static func button(text: String, min_width: float = 320.0) -> Button:
	var b := Button.new()
	b.text = text
	b.custom_minimum_size = Vector2(min_width, 54.0)
	b.focus_mode = Control.FOCUS_ALL
	b.alignment = HORIZONTAL_ALIGNMENT_LEFT
	b.add_theme_font_size_override(&"font_size", 26)
	# Hovering with the mouse moves the focus, so mouse and gamepad share one highlight.
	b.mouse_entered.connect(func() -> void:
		if not b.disabled and b.is_visible_in_tree():
			b.grab_focus())
	return b


## Links the focus of `controls` (top to bottom) into a closed vertical loop.
static func chain_focus_vertical(controls: Array[Control]) -> void:
	var n: int = controls.size()
	for i: int in n:
		var c: Control = controls[i]
		var prev: Control = controls[(i - 1 + n) % n]
		var next: Control = controls[(i + 1) % n]
		c.focus_neighbor_top = c.get_path_to(prev)
		c.focus_neighbor_bottom = c.get_path_to(next)
		c.focus_previous = c.get_path_to(prev)
		c.focus_next = c.get_path_to(next)


# ---------------------------------------------------------------------------------------
# Bind names generated from the InputMap
# ---------------------------------------------------------------------------------------

const PAD_BUTTON_NAMES: Dictionary = {
	0: "A", 1: "B", 2: "X", 3: "Y", 4: "Back", 5: "Guide", 6: "Start", 7: "L3", 8: "R3",
	9: "LB", 10: "RB", 11: "D-pad Up", 12: "D-pad Down", 13: "D-pad Left", 14: "D-pad Right",
}

const PAD_AXIS_NAMES: Dictionary = {
	"0-": "L-stick Left", "0+": "L-stick Right", "1-": "L-stick Up", "1+": "L-stick Down",
	"2-": "R-stick Left", "2+": "R-stick Right", "3-": "R-stick Up", "3+": "R-stick Down",
	"4+": "LT", "5+": "RT",
}

const KEY_NAMES: Dictionary = {
	KEY_ESCAPE: "Esc", KEY_CTRL: "Ctrl", KEY_SHIFT: "Shift", KEY_ALT: "Alt", KEY_SPACE: "Space",
	KEY_TAB: "Tab", KEY_BACKSPACE: "Backspace", KEY_ENTER: "Enter", KEY_UP: "Up", KEY_DOWN: "Down",
	KEY_LEFT: "Left", KEY_RIGHT: "Right",
}

const LAYOUT_AWARE_SERVERS: PackedStringArray = ["Windows", "X11", "Wayland", "macOS"]

const MOUSE_NAMES: Dictionary = {
	MOUSE_BUTTON_LEFT: "Left mouse", MOUSE_BUTTON_RIGHT: "Right mouse",
	MOUSE_BUTTON_MIDDLE: "Middle mouse", MOUSE_BUTTON_WHEEL_UP: "Wheel up",
	MOUSE_BUTTON_WHEEL_DOWN: "Wheel down", MOUSE_BUTTON_XBUTTON1: "Mouse 4",
	MOUSE_BUTTON_XBUTTON2: "Mouse 5",
}


## "gamepad" or "kbm" for an input event, "" if it says nothing about the device
## (tiny stick noise, for example).
static func device_of(event: InputEvent) -> StringName:
	if event is InputEventKey or event is InputEventMouseButton:
		return &"kbm"
	if event is InputEventMouseMotion:
		return &"kbm" if (event as InputEventMouseMotion).relative.length_squared() > 4.0 else &""
	if event is InputEventJoypadButton:
		return &"gamepad"
	if event is InputEventJoypadMotion:
		return &"gamepad" if absf((event as InputEventJoypadMotion).axis_value) > 0.35 else &""
	return &""


static func event_name(event: InputEvent) -> String:
	if event is InputEventKey:
		var k := event as InputEventKey
		var code: Key = k.physical_keycode
		if code != KEY_NONE:
			# Show the label printed on the user's keyboard layout (QWERTZ, AZERTY, ...).
			# Only desktop display servers implement the lookup (headless logs an error).
			if DisplayServer.get_name() in LAYOUT_AWARE_SERVERS:
				var mapped: Key = DisplayServer.keyboard_get_keycode_from_physical(code)
				if mapped != KEY_NONE:
					code = mapped
		else:
			code = k.keycode
		if KEY_NAMES.has(code):
			return KEY_NAMES[code]
		var s: String = OS.get_keycode_string(code)
		return s if not s.is_empty() else "?"
	if event is InputEventMouseButton:
		var mb: int = (event as InputEventMouseButton).button_index
		return MOUSE_NAMES.get(mb, "Mouse %d" % mb)
	if event is InputEventJoypadButton:
		var jb: int = (event as InputEventJoypadButton).button_index
		return PAD_BUTTON_NAMES.get(jb, "Button %d" % jb)
	if event is InputEventJoypadMotion:
		var jm := event as InputEventJoypadMotion
		var key: String = "%d%s" % [jm.axis, "+" if jm.axis_value >= 0.0 else "-"]
		return PAD_AXIS_NAMES.get(key, "Axis %d" % jm.axis)
	return ""


## Names of everything bound to `action` on `device` ("gamepad" / "kbm"), e.g. "Ctrl, C".
## Returns "" if the action does not exist or has no bind on that device.
static func action_binds(action: StringName, device: StringName) -> String:
	if not InputMap.has_action(action):
		return ""
	var names: PackedStringArray = []
	for ev: InputEvent in InputMap.action_get_events(action):
		var is_pad: bool = ev is InputEventJoypadButton or ev is InputEventJoypadMotion
		if is_pad != (device == &"gamepad"):
			continue
		var n: String = event_name(ev)
		if not n.is_empty() and not names.has(n):
			names.append(n)
	return ", ".join(names)
