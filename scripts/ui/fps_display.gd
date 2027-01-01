extends CanvasLayer
## Small "60 FPS  16.7 ms" line in the top right corner (Settings.show_fps).
## Not in group "hud": it stays visible on the phone menu, where the graphics settings are changed.

const INTERVAL_USEC := 250_000

var label: Label
var _root: Control
var _since := 0
var _frames := 0


func _ready() -> void:
	name = &"FpsDisplay"
	layer = 4  # below the HUD
	process_mode = Node.PROCESS_MODE_ALWAYS
	_root = Control.new()
	_root.theme = UiKit.theme()
	_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_root)
	label = UiKit.label("", 18, UiKit.TEXT, true)
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	label.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	label.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	# above the slow-motion badge, which starts 36 units from the top
	label.offset_left = -40.0
	label.offset_right = -40.0
	label.offset_top = 6.0
	label.offset_bottom = 6.0
	_root.add_child(label)
	get_viewport().size_changed.connect(_refit)
	_refit()
	var settings: Node = UiKit.settings()
	if settings != null:
		settings.connect(&"changed", _on_setting_changed)
	_on_setting_changed(&"show_fps")


func _refit() -> void:
	UiKit.fit(_root, get_viewport())


func _on_setting_changed(key: StringName) -> void:
	if key != &"show_fps":
		return
	visible = UiKit.setting(&"show_fps", false)
	set_process(visible)
	label.text = ""
	_since = Time.get_ticks_usec()
	_frames = 0


## Counts real time, so slow motion and pausing do not change the numbers.
func _process(_delta: float) -> void:
	_frames += 1
	var span := Time.get_ticks_usec() - _since
	if span < INTERVAL_USEC:
		return
	label.text = "%d FPS   %.1f ms" % [roundi(_frames * 1e6 / span), span / 1000.0 / _frames]
	_since += span
	_frames = 0
