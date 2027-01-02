extends Node
## Autoload singleton "Settings" (register as  Settings="*res://scripts/core/settings.gd").
##
## Loads / saves user://settings.cfg. Every property has a setter that clamps the value,
## emits `changed(key)` and schedules a (debounced) save, so UI can simply assign:
##     Settings.fov = 90.0
## Generic access for data-driven UI:  Settings.get_value(&"fov"), Settings.set_value(&"fov", 90.0)
## The META table describes every setting (label, kind, range) in display order.

signal changed(key: StringName)

const PATH: String = "user://settings.cfg"
const SECTION: String = "settings"

## Radians of camera rotation per pixel of mouse travel at mouse_sensitivity == 1.0.
const MOUSE_RAD_PER_PIXEL: float = 0.0025
## Right-stick camera speed (rad/s) at full deflection at stick_sensitivity == 1.0.
const STICK_YAW_SPEED: float = 3.3
const STICK_PITCH_SPEED: float = 2.1

## Display order + metadata for the settings page.
## kind: "float" (slider), "bool" (toggle) or "enum" (index into "options").
## An enum with "options_from" gets its options at runtime from that method of this node; it stores
## the option's text instead of an index ("" = the first option). Use get_options / get_option /
## set_option to read and change any enum by index.
## fmt: how the value label of a float is written.  hint: small line below the setting.
const META: Array[Dictionary] = [
	{"section": "Menu"},
	{"key": &"normal_menu", "label": "Normal menu", "kind": "bool", "default": false,
		"hint": "Large see-through menu instead of the phone"},
	{"key": &"phone_wallpaper", "label": "Phone wallpaper", "kind": "enum", "options_from": &"wallpaper_options", "default": "",
		"hint": "Put pictures in the folder \"wallpapers\""},
	{"section": "Controls"},
	{"key": &"mouse_sensitivity", "label": "Mouse sensitivity", "kind": "float", "min": 0.1, "max": 3.0, "step": 0.05, "fmt": "x", "default": 1.0},
	{"key": &"stick_sensitivity", "label": "Stick sensitivity", "kind": "float", "min": 0.2, "max": 3.0, "step": 0.05, "fmt": "x", "default": 1.0},
	{"key": &"stick_deadzone", "label": "Stick deadzone", "kind": "float", "min": 0.02, "max": 0.4, "step": 0.01, "fmt": "2", "default": 0.12},
	{"key": &"invert_y", "label": "Invert camera Y", "kind": "bool", "default": false},
	{"section": "Camera"},
	{"key": &"fov", "label": "Field of view", "kind": "float", "min": 55.0, "max": 105.0, "step": 1.0, "fmt": "deg", "default": 75.0},
	{"key": &"camera_distance", "label": "Camera distance", "kind": "float", "min": 2.0, "max": 6.0, "step": 0.1, "fmt": "m", "default": 3.6},
	{"key": &"camera_auto_follow", "label": "Camera auto-follow", "kind": "bool", "default": true},
	{"section": "Audio"},
	{"key": &"master_volume", "label": "Master volume", "kind": "float", "min": 0.0, "max": 1.0, "step": 0.05, "fmt": "%", "default": 0.8},
	{"key": &"sfx_volume", "label": "Effects volume", "kind": "float", "min": 0.0, "max": 1.0, "step": 0.05, "fmt": "%", "default": 1.0},
	{"section": "Video"},
	{"key": &"fullscreen", "label": "Fullscreen", "kind": "bool", "default": false},
	{"key": &"vsync", "label": "V-Sync", "kind": "bool", "default": true},
	{"key": &"natural_light", "label": "Natural light", "kind": "bool", "default": true},
	{"key": &"max_fps", "label": "Max FPS", "kind": "enum", "options": ["30", "60", "90", "120", "144", "165", "240", "Unlimited"], "min": 0, "max": 7, "step": 1, "default": 4,
		"hint": "V-Sync limits to the rate of the monitor as well"},
	{"key": &"graphics_quality", "label": "Graphics quality", "kind": "enum", "options": ["Low", "Medium", "High", "Ultra"], "min": 0, "max": 3, "step": 1, "default": 2},
	{"key": &"render_scale", "label": "Render scale", "kind": "float", "min": 0.5, "max": 1.0, "step": 0.05, "fmt": "%", "default": 1.0},
	{"key": &"dynamic_resolution", "label": "Dynamic resolution", "kind": "enum", "options": ["Off", "60 FPS", "90 FPS", "120 FPS", "144 FPS"], "min": 0, "max": 4, "step": 1, "default": 1,
		"hint": "Lowers the resolution only while the game would be slower than this"},
	{"key": &"show_fps", "label": "Show FPS", "kind": "bool", "default": false},
	{"section": "Player"},
	{"key": &"player_model", "label": "Character", "kind": "enum", "options": ["Hoodie", "Knight"], "min": 0, "max": 1, "step": 1, "default": 0},
	{"key": &"weapon", "label": "Weapon", "kind": "enum", "options_from": &"weapon_options", "default": ""},
	{"key": &"sword_carry", "label": "Sword carried", "kind": "enum", "options": ["Floating", "On the hip"], "min": 0, "max": 1, "step": 1, "default": 0},
	{"section": "HUD"},
	{"key": &"show_trick_log", "label": "Trick log", "kind": "bool", "default": true},
]

## Actions whose InputMap deadzone follows `stick_deadzone`.
const STICK_ACTIONS: PackedStringArray = [
	"move_left", "move_right", "move_forward", "move_back",
	"look_left", "look_right", "look_up", "look_down",
]

const SAVE_DELAY: float = 0.35

const Wallpapers := preload("res://scripts/ui/wallpapers.gd")

## true = large transparent fullscreen menu, false = menu on the flip phone
var normal_menu: bool = false:
	set(v):
		if v != normal_menu:
			normal_menu = v
			_touch(&"normal_menu")

## File name of the picture, "" = default. Kept even while the file is missing.
var phone_wallpaper: String = "":
	set(v):
		v = v.get_file()
		if v != phone_wallpaper:
			phone_wallpaper = v
			_touch(&"phone_wallpaper")

var mouse_sensitivity: float = 1.0:
	set(v):
		v = clampf(v, 0.1, 3.0)
		if not is_equal_approx(v, mouse_sensitivity):
			mouse_sensitivity = v
			_touch(&"mouse_sensitivity")

var stick_sensitivity: float = 1.0:
	set(v):
		v = clampf(v, 0.2, 3.0)
		if not is_equal_approx(v, stick_sensitivity):
			stick_sensitivity = v
			_touch(&"stick_sensitivity")

var stick_deadzone: float = 0.12:
	set(v):
		v = clampf(v, 0.02, 0.4)
		if not is_equal_approx(v, stick_deadzone):
			stick_deadzone = v
			_apply_deadzone()
			_touch(&"stick_deadzone")

var invert_y: bool = false:
	set(v):
		if v != invert_y:
			invert_y = v
			_touch(&"invert_y")

var fov: float = 75.0:
	set(v):
		v = clampf(v, 55.0, 105.0)
		if not is_equal_approx(v, fov):
			fov = v
			_touch(&"fov")

var camera_distance: float = 3.6:
	set(v):
		v = clampf(v, 2.0, 6.0)
		if not is_equal_approx(v, camera_distance):
			camera_distance = v
			_touch(&"camera_distance")

var camera_auto_follow: bool = true:
	set(v):
		if v != camera_auto_follow:
			camera_auto_follow = v
			_touch(&"camera_auto_follow")

var master_volume: float = 0.8:
	set(v):
		v = clampf(v, 0.0, 1.0)
		if not is_equal_approx(v, master_volume):
			master_volume = v
			_apply_audio()
			_touch(&"master_volume")

var sfx_volume: float = 1.0:
	set(v):
		v = clampf(v, 0.0, 1.0)
		if not is_equal_approx(v, sfx_volume):
			sfx_volume = v
			_apply_audio()
			_touch(&"sfx_volume")

var fullscreen: bool = false:
	set(v):
		if v != fullscreen:
			fullscreen = v
			_apply_window()
			_touch(&"fullscreen")

## 0 = hoodie, 1 = knight
var player_model: int = 0:
	set(v):
		v = clampi(v, 0, 1)
		if v != player_model:
			player_model = v
			_touch(&"player_model")

## Name of the weapon as in PlayerVisual.WEAPONS, "" = the first one. Applied by the menu.
var weapon: String = "":
	set(v):
		if v != weapon:
			weapon = v
			_touch(&"weapon")

## 0 = the sword floats behind the back, 1 = on the hip
var sword_carry: int = 0:
	set(v):
		v = clampi(v, 0, 1)
		if v != sword_carry:
			sword_carry = v
			_touch(&"sword_carry")

var vsync: bool = true:
	set(v):
		if v != vsync:
			vsync = v
			_apply_vsync()
			_touch(&"vsync")

## film-like highlights and adapting exposure; applied by scripts/core/camera_look.gd
var natural_light: bool = true:
	set(v):
		if v != natural_light:
			natural_light = v
			_touch(&"natural_light")

## 0 Low, 1 Medium, 2 High, 3 Ultra; applied by scripts/core/graphics.gd
var graphics_quality: int = 2:
	set(v):
		v = clampi(v, 0, 3)
		if v != graphics_quality:
			graphics_quality = v
			_touch(&"graphics_quality")

var render_scale: float = 1.0:
	set(v):
		v = clampf(v, 0.5, 1.0)
		if not is_equal_approx(v, render_scale):
			render_scale = v
			_touch(&"render_scale")

## Index into MAX_FPS, applied by scripts/core/graphics.gd
const MAX_FPS: PackedInt32Array = [30, 60, 90, 120, 144, 165, 240, 0]
var max_fps: int = 4:
	set(v):
		v = clampi(v, 0, MAX_FPS.size() - 1)
		if v != max_fps:
			max_fps = v
			_touch(&"max_fps")

## Index into DYNAMIC_FPS: the frame rate that the automatic resolution defends, 0 = off
const DYNAMIC_FPS: PackedInt32Array = [0, 60, 90, 120, 144]
var dynamic_resolution: int = 1:
	set(v):
		v = clampi(v, 0, DYNAMIC_FPS.size() - 1)
		if v != dynamic_resolution:
			dynamic_resolution = v
			_touch(&"dynamic_resolution")

var show_fps: bool = false:
	set(v):
		if v != show_fps:
			show_fps = v
			_touch(&"show_fps")

var show_trick_log: bool = true:
	set(v):
		if v != show_trick_log:
			show_trick_log = v
			_touch(&"show_trick_log")

## Where the settings are kept. Tests point this to a file of their own.
var file_path: String = PATH

var _loading: bool = false
var _ready_done: bool = false
var _dirty: bool = false
var _save_timer: float = 0.0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS  # keep saving while the game is paused
	load_settings()
	_ready_done = true
	apply()
	set_process(false)


func _process(delta: float) -> void:
	if not _dirty:
		set_process(false)
		return
	_save_timer -= delta
	if _save_timer <= 0.0:
		save_now()


func _notification(what: int) -> void:
	if what == NOTIFICATION_WM_CLOSE_REQUEST or what == NOTIFICATION_PREDELETE:
		if _dirty:
			save_now()


## All setting keys in display order.
func keys() -> Array[StringName]:
	var out: Array[StringName] = []
	for m: Dictionary in META:
		if m.has("key"):
			out.append(m["key"] as StringName)
	return out


func has_key(key: StringName) -> bool:
	return _meta(key).size() > 0


func get_value(key: StringName) -> Variant:
	if not has_key(key):
		return null
	return get(key)


func set_value(key: StringName, value: Variant) -> void:
	var m: Dictionary = _meta(key)
	if m.is_empty():
		push_warning("Settings: unknown key '%s'" % key)
		return
	if m.has("options_from"):
		if value is String or value is StringName:
			set(key, String(value))
	elif String(m["kind"]) == "bool":
		set(key, bool(value))
	else:
		_set_number(m, float(value))


func _set_number(m: Dictionary, f: float) -> void:
	if not is_finite(f):
		return
	if String(m["kind"]) == "enum":
		set(m["key"], roundi(clampf(f, m["min"], m["max"])))
	else:
		set(m["key"], f)


## Labels of an enum setting.
func get_options(key: StringName) -> PackedStringArray:
	var m: Dictionary = _meta(key)
	if m.has("options_from"):
		return call(m["options_from"])
	return PackedStringArray(m.get("options", []))


## Index of the chosen option; 0 if the stored one does not exist (any more).
func get_option(key: StringName) -> int:
	if _meta(key).has("options_from"):
		return maxi(get_options(key).find(String(get(key)), 1), 0)
	return int(get(key))


func set_option(key: StringName, index: int) -> void:
	var options: PackedStringArray = get_options(key)
	if options.is_empty():
		return
	index = clampi(index, 0, options.size() - 1)
	if _meta(key).has("options_from"):
		set(key, "" if index == 0 else options[index])
	else:
		set(key, index)


func weapon_options() -> PackedStringArray:
	var player: Node = get_tree().get_first_node_in_group(&"player") if is_inside_tree() else null
	var visual: Variant = player.get(&"visual") if player != null else null
	if visual is Object and is_instance_valid(visual) and visual.has_method(&"available_weapons"):
		return PackedStringArray(visual.call(&"available_weapons"))
	return PackedStringArray(["sword"])


func wallpaper_options() -> PackedStringArray:
	return PackedStringArray(["Default"]) + Wallpapers.names()


func get_default(key: StringName) -> Variant:
	var m: Dictionary = _meta(key)
	return m.get("default")


func reset_to_defaults() -> void:
	for m: Dictionary in META:
		if m.has("key"):
			set_value(m["key"] as StringName, m["default"])
	save_now()


## Applies window mode, v-sync, audio volumes and the stick deadzone.
func apply() -> void:
	_apply_window()
	_apply_vsync()
	_apply_audio()
	_apply_deadzone()


func load_settings(path: String = file_path) -> void:
	var cfg := ConfigFile.new()
	var err: Error = cfg.load(path)
	if err != OK:
		return  # first start (or unreadable file): keep defaults
	_loading = true
	for m: Dictionary in META:
		if not m.has("key"):
			continue
		var key: StringName = m["key"]
		if not cfg.has_section_key(SECTION, String(key)):
			continue
		var v: Variant = cfg.get_value(SECTION, String(key))
		var t: int = typeof(v)
		if m.has("options_from"):
			if t == TYPE_STRING or t == TYPE_STRING_NAME:
				set(key, String(v))
		elif String(m["kind"]) == "bool":
			if t == TYPE_BOOL or t == TYPE_INT or t == TYPE_FLOAT:
				set(key, bool(v))
		elif t == TYPE_FLOAT or t == TYPE_INT:
			_set_number(m, float(v))
	_loading = false
	_dirty = false


func save_now(path: String = file_path) -> bool:
	var cfg := ConfigFile.new()
	for m: Dictionary in META:
		if m.has("key"):
			cfg.set_value(SECTION, String(m["key"]), get(m["key"] as StringName))
	var err: Error = cfg.save(path)
	_dirty = false
	if err != OK:
		push_warning("Settings: could not save %s (error %d)" % [path, err])
		return false
	return true


func _meta(key: StringName) -> Dictionary:
	for m: Dictionary in META:
		if m.has("key") and (m["key"] as StringName) == key:
			return m
	return {}


func _touch(key: StringName) -> void:
	changed.emit(key)
	if _loading:
		return
	_dirty = true
	_save_timer = SAVE_DELAY
	if is_inside_tree():
		set_process(true)


func _is_headless() -> bool:
	return DisplayServer.get_name() == "headless"


func _apply_window() -> void:
	if not _ready_done or _is_headless() or Engine.is_editor_hint():
		return
	var want: DisplayServer.WindowMode = (
			DisplayServer.WINDOW_MODE_FULLSCREEN if fullscreen else DisplayServer.WINDOW_MODE_WINDOWED)
	var cur: DisplayServer.WindowMode = DisplayServer.window_get_mode()
	if fullscreen:
		if cur != DisplayServer.WINDOW_MODE_FULLSCREEN and cur != DisplayServer.WINDOW_MODE_EXCLUSIVE_FULLSCREEN:
			DisplayServer.window_set_mode(want)
	elif cur == DisplayServer.WINDOW_MODE_FULLSCREEN or cur == DisplayServer.WINDOW_MODE_EXCLUSIVE_FULLSCREEN:
		DisplayServer.window_set_mode(want)


func _apply_vsync() -> void:
	if not _ready_done or _is_headless() or Engine.is_editor_hint():
		return
	DisplayServer.window_set_vsync_mode(
			DisplayServer.VSYNC_ENABLED if vsync else DisplayServer.VSYNC_DISABLED)


func _apply_audio() -> void:
	if not _ready_done:
		return
	_set_bus(&"Master", master_volume)
	_set_bus(&"SFX", sfx_volume)


func _set_bus(bus: StringName, linear: float) -> void:
	var idx: int = AudioServer.get_bus_index(bus)
	if idx < 0:
		return  # bus does not exist (yet): nothing to do
	AudioServer.set_bus_mute(idx, linear <= 0.001)
	AudioServer.set_bus_volume_db(idx, linear_to_db(maxf(linear, 0.001)))


func _apply_deadzone() -> void:
	if not _ready_done:
		return
	for action: String in STICK_ACTIONS:
		if InputMap.has_action(action):
			InputMap.action_set_deadzone(action, stick_deadzone)
