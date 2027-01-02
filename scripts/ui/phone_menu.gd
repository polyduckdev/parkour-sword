extends Node
## The menu lives on the flip phone in the player's hand (docs/ARCHITECTURE.md, "Phone menu"; why it
## is built like this: docs/MENU_DESIGN.md).
##
## One SubViewport holds the whole menu and is shown in one of three ways:
##   phone   on the `PhoneScreen` material of the phone; the camera flies there
##   panel   the same phone page flat in the window, if he has no hand free (in the air, hanging,
##           in a strike ...): the game stops where it is and goes on exactly there
##   full    "Normal menu" (Settings.normal_menu): laid out for the whole window, see-through over the
##           blurred game; also used if the player has no phone
##
## The menu takes input from the first frame; the flight and the page transitions only decorate.
##
## Input while open: arrows / WASD / D-pad / left stick = move, Enter / Space / A = select,
## Esc / B / Start = back, mouse = point and click, 1-9 = entry with that number.
##
## Helpers: wallpapers.gd, trick_book.gd (landed tricks, stats), menu_preview.gd, phone_icon.gd.

signal menu_opened(page: StringName)
signal menu_closed

enum State { CLOSED, OPEN, CLOSING }


## Choice between a few things: one field each, the chosen one is lit.
class Steps extends ProgressBar:
	func _draw() -> void:
		var n: int = maxi(roundi(max_value - min_value), 1)
		var w: float = (size.x + 6.0) / n
		for i: int in n:
			draw_rect(Rect2(i * w, 0.0, w - 6.0, size.y), get_theme_color(&"lit") if i == roundi(value - min_value) - 1 else get_theme_color(&"dark"))


const VP_SIZE: Vector2i = Vector2i(600, 800)
const FALLBACK_SCREEN_SIZE: Vector2 = Vector2(0.045, 0.06)
## Everything that differs between the two layouts. Phone: pixels of the 600 x 800 screen.
## Fullscreen: units of a 1080 high window (UiKit.scale_for).
const STYLE_PHONE: Dictionary = {"item": 46, "item_h": 88.0, "name": 38, "row_h": 100.0, "head": 28,
	"head_h": 58.0, "ctl_name": 36, "ctl_desc": 30, "hint": 28, "pad": 24, "soft": 30, "title": 48,
	"tile": 28, "tile_h": 160.0, "tile_icon": 72.0, "icon": 44.0, "preview": 262.0, "gap": 10}
const STYLE_FULL: Dictionary = {"item": 50, "item_h": 88.0, "name": 38, "row_h": 78.0, "head": 28,
	"head_h": 68.0, "ctl_name": 36, "ctl_desc": 30, "hint": 28, "pad": 30, "soft": 32, "title": 76,
	"tile": 30, "tile_h": 176.0, "tile_icon": 76.0, "icon": 46.0, "preview": 400.0, "gap": 12}
## Fullscreen: widest useful line per page.
const PAGE_WIDTH: Dictionary = {&"start": 760.0, &"pause": 760.0, &"quit": 760.0, &"settings": 1000.0, &"character": 1100.0,
	&"settings_camera": 940.0, &"settings_video": 940.0,
	&"stats": 1200.0, &"tricks": 1200.0, &"controls": 1728.0}
const HOME: Array[StringName] = [&"start", &"pause"]
## Pages that explain buttons: built again when the device changes, left / right = next group.
const LISTS: Array[StringName] = [&"tricks", &"controls"]
## Keys of the section "Video" that belong to the window, not to the picture.
const SCREEN_KEYS: Array[StringName] = [&"fullscreen", &"vsync", &"max_fps", &"show_fps"]
## Settings pages in order: page, title, META sections, what is in there. "Video" is two pages: Screen with
## SCREEN_KEYS and Graphics with everything else, so that no page has to be scrolled on the phone.
const SETTINGS_PAGES: Array = [
	[&"settings_controls", "Mouse & stick", ["Controls"], "Sensitivity, deadzone, invert"],
	[&"settings_camera", "Camera", ["Camera"], "Field of view, distance"],
	[&"settings_video", "Graphics", ["Video"], "Quality, light, resolution"],
	[&"settings_screen", "Screen", ["Video"], "Fullscreen, V-Sync, FPS"],
	[&"settings_audio", "Sound", ["Audio"], "Volumes"],
	[&"settings_menu", "Menu & display", ["Menu", "HUD"], "Phone or large menu, wallpaper"],
]
const TrickBook := preload("res://scripts/ui/trick_book.gd")
const MenuPreview := preload("res://scripts/ui/menu_preview.gd")
const PhoneIcon := preload("res://scripts/ui/phone_icon.gd")
## What the menu does -> [volume in dB, sounds: the first one that Sfx has is played] (docs/SOUNDS.md).
## Phone and fullscreen menu sound the same. No sounds of reward here.
const SOUNDS: Dictionary = {
	&"move": [-15.0, &"phone_move", &"phone_key"],
	&"select": [-12.0, &"phone_select", &"phone_ok"],
	&"back": [-13.0, &"phone_back"],
	&"page": [-12.0, &"phone_page", &"phone_ok"],
	&"toggle": [-12.0, &"phone_toggle", &"phone_ok"],
	&"tick": [-15.0, &"phone_tick", &"phone_key"],
	&"error": [-13.0, &"phone_error", &"phone_back"],
	&"boot": [-12.0, &"phone_boot", &"phone_ok"],
	&"off": [-12.0, &"phone_off", &"phone_back"],
	&"lid_open": [-8.0, &"phone_lid_open"],
	&"lid_close": [-7.0, &"phone_lid_close"],
}
## Longest time the game stays open for the switch-off sound.
const OFF_TIME: float = 0.45
const PANEL_BEZEL: int = 22
const FULL_MARGIN: float = 96.0
const Wallpapers := preload("res://scripts/ui/wallpapers.gd")
const BACKDROP_SHADER: String = """
shader_type canvas_item;
uniform sampler2D screen : hint_screen_texture, repeat_disable, filter_linear_mipmap;
uniform float clear : hint_range(0.0, 1.0) = 0.0;  // 1 = show the game as it is (view settings)
uniform float edge = 0.55;  // where the column of text ends; the clear game starts right of it
uniform vec4 tint : source_color = vec4(0.015, 0.03, 0.07, 1.0);
void fragment() {
	vec2 px = SCREEN_PIXEL_SIZE * (1.0 / SCREEN_PIXEL_SIZE.y) / 1080.0;
	vec3 c = textureLod(screen, SCREEN_UV, 1.5).rgb * 2.0;
	for (int i = 0; i < 8; i++) {
		float a = float(i) * 0.7853982;
		c += textureLod(screen, SCREEN_UV + vec2(cos(a), sin(a)) * px * 6.0, 1.5).rgb;
	}
	// a little darker on the left, where the text starts
	vec3 soft = mix(c / 10.0, tint.rgb, mix(0.72, 0.52, smoothstep(0.1, 0.95, UV.x)));
	vec3 open = mix(textureLod(screen, SCREEN_UV, 0.0).rgb, tint.rgb, mix(0.72, 0.0, smoothstep(edge, edge + 0.16, UV.x)));
	COLOR = vec4(mix(soft, open, clear), 1.0);
}
"""
const NAV_ACTIONS: Array[StringName] = [&"ui_accept", &"ui_up", &"ui_down", &"ui_left", &"ui_right"]

const COL_BG_TOP: Color = Color(0.06, 0.13, 0.30)
const COL_BG_BOTTOM: Color = Color(0.02, 0.04, 0.12)
const COL_BAR: Color = Color(0.03, 0.05, 0.12)
const COL_TEXT: Color = Color(0.93, 0.96, 1.0)
const COL_DIM: Color = Color(0.60, 0.70, 0.86)
const COL_DIM_FULL: Color = Color(0.80, 0.87, 0.97)  # over the game picture
const COL_HI: Color = Color(0.22, 0.77, 1.0)      # = UiKit.ACCENT
const COL_HI_TEXT: Color = Color(0.01, 0.05, 0.12)

## Show the start page on the phone when the scene starts.
@export var start_with_menu: bool = true
## Pause the SceneTree while the PAUSE page is open (after the phone is up and the camera is
## in). The start page never pauses. Turn off to let the world run behind the phone.
@export var pause_world: bool = true
@export var fly_in_time: float = 0.5
@export var fly_out_time: float = 0.6
## The camera starts towards the phone when he has it out of the pocket: progress of the movement, 0..1.
const FLY_AT: float = 0.42
## The world runs this long after the phone is up, so that the hand comes to rest, then it stops.
const PAUSE_AFTER: float = 0.25
## Closing: he can move again when the phone is in the pocket: progress of that movement, 0..1.
const POCKET_AT: float = 0.7
## Shutting the phone: after this time the player has the controls back.
const PUT_AWAY_TIME: float = 0.63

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
var _full: bool = false             # the page is shown fullscreen, not on the phone
var _full_forced: bool = false      # fullscreen because there is no usable phone
var _full_layer: CanvasLayer = null
var _full_column: Control = null
var _units: Vector2 = Vector2(VP_SIZE)
var _style: Dictionary = STYLE_PHONE
var _panel: bool = false            # phone page flat in the window
var _panel_layer: CanvasLayer = null
var _panel_rect: TextureRect = null
var _backdrop: ShaderMaterial = null
var _title_box: Control = null
var _home_box: Control = null
var _big_clock: Label = null
var _date: Label = null
var _mail: Control = null
var _mail_count: Label = null
var _numbers: Array[Label] = []
var _sections: PackedInt32Array = []  # first row of every group
var _slide_tween: Tween = null
var _rising: bool = false           # he is taking the phone out
var _rise_time: float = 0.0
var _preview: MenuPreview = null
var _rig_woken: bool = false
var _new_tricks: PackedStringArray = []
var _pause_in: float = -1.0
var _settle_in: float = -1.0
var _cut: bool = false
var _reopen: bool = false
var book: TrickBook = null
var _hold: bool = false             # the player gets no input, without a phone in his hand
var _wallpapers: Wallpapers = null
var _wall_rect: TextureRect = null
var _scrim_rect: ColorRect = null
var _wall_texture: Texture2D = null
var _wall_scrim: float = 0.0
var _wall_problem: String = ""
var _nav_echo: bool = false
var _lid_sound: StringName = &""   # waits until the lid hits its stop
var _lid_wait: float = 0.0
var _mouse_at: Vector2 = Vector2.INF
var _cover: CanvasLayer = null      # dark while the arm swings up at game start: the camera sits on the phone already
var _cover_time: float = 0.0
var _cover_seen: Transform3D = Transform3D()

var _page: StringName = &""
var _root_page: StringName = &"start"
var _stack: Array[StringName] = []
var _remember: Dictionary = {}      # page -> index of the row that had the focus
var _rows: Array[Control] = []
var _setting_rows: Dictionary = {}  # key -> {row, value, meta}
var _controls_device: StringName = &"kbm"
var _soft_device: StringName = &"kbm"  # device named in the footer of the fullscreen menu
var _own_device: StringName = &"kbm"

var _screen_size: Vector2 = FALLBACK_SCREEN_SIZE
var _screen_material: StandardMaterial3D = null
var _material_target: MeshInstance3D = null
var _timer: float = 0.0
var _step: int = 0
var _after_close: Callable = Callable()
var _paused_by_me: bool = false
var _clock_timer: float = 0.0
var _repeat_time: float = 0.0
var _repeat_tick: float = 0.0
var _nav_down: Dictionary = {}
var _axis_warned: bool = false


func _exit_tree() -> void:
	_sharp(false)


func _ready() -> void:
	add_to_group(&"phone_menu")
	process_mode = Node.PROCESS_MODE_ALWAYS
	_build()
	_wallpapers = Wallpapers.new()
	_wallpapers.loaded.connect(_on_wallpaper_loaded)
	add_child(_wallpapers)
	book = TrickBook.new()
	book.name = &"TrickBook"
	add_child(book)
	Wallpapers.ensure_folder()
	_request_wallpaper()
	var settings: Node = UiKit.settings()
	if settings != null and settings.has_signal(&"changed"):
		settings.connect(&"changed", _on_setting_changed)
	if start_with_menu:
		_show_cover()
		_start_deferred()


func _start_deferred() -> void:
	# Give the player / camera rig two frames to enter the tree and run their _ready.
	await get_tree().process_frame
	await get_tree().process_frame
	if state == State.CLOSED and is_inside_tree():
		_find_nodes()
		_apply_weapon()
		open_menu(&"start", true)
	else:
		_drop_cover()


func _show_cover() -> void:
	_cover_time = 0.0
	_cover_seen = Transform3D()
	if _cover != null:
		return
	_cover = CanvasLayer.new()
	_cover.layer = 90
	add_child(_cover)
	var dark := ColorRect.new()
	dark.color = COL_BG_BOTTOM
	dark.mouse_filter = Control.MOUSE_FILTER_IGNORE
	dark.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_cover.add_child(dark)


func _drop_cover() -> void:
	if _cover != null:
		_cover.queue_free()
		_cover = null


## Lifts the cover as soon as the phone rests in front of him; after 0.7 s in any case.
func _update_cover(real_dt: float) -> void:
	if _cover == null or state == State.CLOSED:
		return
	_cover_time += real_dt
	var now: Transform3D = _screen_transform() if not _full and not _panel else _cover_seen
	var still: bool = _full or _panel or (now.origin.distance_to(_cover_seen.origin) < 0.002
			and now.basis.z.normalized().distance_to(_cover_seen.basis.z.normalized()) < 0.01)
	_cover_seen = now
	if state != State.OPEN or _cover_time > 0.7 or (still and (_full or _panel or _cover_time > 0.1)):
		_drop_cover()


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
	_reopen = false
	_pause_in = -1.0
	_settle_in = -1.0
	_full = _wants_full() or not _prepare_phone()
	_full_forced = _full and not _wants_full()
	_panel = not _full and not instant and not _hand_free()
	_build_chrome()
	_viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	_show_page(page)
	if instant:
		_sound(&"boot")
		_show_cover()
	if _full or _panel:
		_enter_flat()
		if not instant:
			_sound(&"lid_open")
	else:
		_take_phone(instant)
	state = State.OPEN
	_nav_down.clear()
	_focus_row_default()
	menu_opened.emit(_page)


## Closes the menu and gives the controls back after PUT_AWAY_TIME, while the camera is still on its
## way; then `after` runs. cut = no flight, for actions that move the player somewhere else.
func close_menu(after: Callable = Callable(), cut: bool = false) -> void:
	if state != State.OPEN:
		return
	_after_close = after
	_cut = cut
	state = State.CLOSING
	_sharp(false)
	_timer = 0.0
	_step = 0
	var settings: Node = UiKit.settings()
	if settings != null and settings.has_method(&"save_now"):
		settings.call(&"save_now")
	_drop_preview()
	_wake_rig(false)
	_full_layer.visible = false
	_panel_layer.visible = false
	if _full or _panel:
		_sound(&"lid_close")
		return
	_pause_tree(false)
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	if _rig != null and is_instance_valid(_rig):
		_rig.call(&"focus_release", 0.0 if cut else fly_out_time)
	_put_phone_away(cut)


# ---------------------------------------------------------------------------------------
# The phone in his hand
# ---------------------------------------------------------------------------------------

## Can he take the phone out right now? Otherwise the page is shown flat in the window.
func _hand_free() -> bool:
	return (UiKit.prop(_player, &"state_name", &"ground") == &"ground"
			and float(UiKit.prop(_player, &"blade_time", -1.0)) < 0.0
			and float(UiKit.prop(_player, &"kick_time", -1.0)) < 0.0)


## The phone is in the hand at once, the lid springs open while the camera comes closer.
func _take_phone(instant: bool) -> void:
	_sharp(true)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	if instant and _player.has_method(&"set_phone_immediately"):
		_player.call(&"set_phone_immediately")
	elif _phone_state() != _ph("HOLD"):
		# the whole movement: hand into the pocket, phone out, lid flicked open; the camera follows (_update_rise)
		if &"weapon_drawn" in _player:
			_player.set(&"weapon_drawn", false)
		var visual: Variant = _player.get(&"visual")
		if visual is Object and is_instance_valid(visual) and (&"_one_shot_left" in visual):
			visual.set(&"_one_shot_left", 0.0)  # the end of a landing or a get-up would keep the arm busy
		_player.call(&"set_phone", true)
		_rising = true
		_rise_time = 0.0
		return
	_phone_is_up(instant)


func _phone_is_up(instant: bool) -> void:
	_focus_camera(0.0 if instant else fly_in_time)
	_pause_in = PAUSE_AFTER if _root_page == &"pause" and pause_world else -1.0


## While he takes the phone out: lid sound with the lid, camera flight once the phone is in sight, pause when he holds it.
func _update_rise(real_dt: float) -> void:
	if not _rising:
		return
	_rise_time += real_dt
	var now: int = _phone_state()
	var at: float = float(UiKit.prop(_player, &"phone_time", 0.0)) / _phone_length()
	var held: bool = now == _ph("HOLD")
	if (held or (now == _ph("OUT") and at > FLY_AT)) and _rig != null and is_instance_valid(_rig) and not bool(_rig.call(&"is_focused")):
		_focus_camera(fly_in_time)
		_sound_with_lid(&"lid_open")
	if held or now == -1 or _rise_time > 2.5:
		_rising = false
		if now != -1 and not held:
			_player.call(&"set_phone_immediately")  # something kept him busy: do not leave the player without a menu
			_focus_camera(fly_in_time)
		_pause_in = PAUSE_AFTER if _root_page == &"pause" and pause_world else -1.0


func _phone_length() -> float:
	return float((_player.get_script() as Script).get_script_constant_map().get("PHONE_TIME", 0.9))


func _sharp(on: bool) -> void:
	var graphics: Node = get_node_or_null(^"/root/Graphics")
	if graphics != null and &"sharp" in graphics:
		graphics.set(&"sharp", on)


## Lid shut, arm down. He can move again as soon as the state is AWAY (_finish_close).
func _put_phone_away(at_once: bool) -> void:
	_sound_with_lid(&"lid_close")
	if _phone_state() == -1:
		_player.call(&"set_phone", false)
	elif _phone_state() == _ph("WAIT"):
		_player.call(&"set_phone", false)
	elif _phone_state() != _ph("AWAY"):
		var early: bool = _phone_state() == _ph("OUT") and float(_player.get(&"phone_time")) < 0.5 * _phone_length()
		if _phone_state() != _ph("IN"):
			_player.call(&"set_phone", false)
		if at_once or early:
			_set_phone_state("IN", 0.75)
	_rising = false


## at = progress of that state, 0..1
func _set_phone_state(phase: String, at: float) -> void:
	_player.set(&"phone_state", _ph(phase))
	_player.set(&"phone_time", at * _phone_length())


# ---------------------------------------------------------------------------------------
# Flat in the window: fullscreen menu and panel
# ---------------------------------------------------------------------------------------

func _wants_full() -> bool:
	return UiKit.setting(&"normal_menu", false)


func _enter_flat() -> void:
	_sharp(false)
	_full_layer.visible = _full
	_panel_layer.visible = _panel
	if _screen_material != null:
		# the phone on its way to the pocket must not show this page
		_screen_material.albedo_texture = null
		_screen_material.albedo_color = COL_BG_BOTTOM
	_settle_world()


## World behind a flat page: the pause page stops it, the start page lets it run while the player
## stands still. A phone that is still in the hand is put away first.
func _settle_world() -> void:
	var pausing: bool = _root_page == &"pause" and pause_world
	_pause_in = -1.0
	if not _hold and _phone_state() != -1 and _phone_state() != _ph("AWAY"):
		_pause_tree(false)
		_put_phone_away(false)
		_settle_in = PUT_AWAY_TIME  # then again
	elif pausing:
		_release_player()
		_pause_tree(true)
	elif _pin_player():
		_hold = true
		_pause_tree(false)
	else:
		_pause_tree(true)
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE


func _phone_state() -> int:
	return int(UiKit.prop(_player, &"phone_state", -1)) if _ph("IN") != -1 else -1


## Value of the player's phone state `phase`, -1 if this player has none.
func _ph(phase: String) -> int:
	if _player == null or not is_instance_valid(_player) or _player.get_script() == null:
		return -1
	var states: Variant = (_player.get_script() as Script).get_script_constant_map().get("Ph")
	return int((states as Dictionary).get(phase, -1)) if states is Dictionary else -1


## Takes the controls away without a phone: the player reads no input while the phone is going back
## into the pocket, so he is kept at the end of that, where the phone is already out of sight.
func _pin_player() -> bool:
	if _phone_state() == -1:
		return false
	_set_phone_state("IN", 0.75)
	return true


func _release_player() -> void:
	if _phone_state() != -1 and _phone_state() != _ph("AWAY"):
		_player.set(&"phone_state", _ph("AWAY"))
		var phone: Variant = _player.get(&"phone_node")
		if phone is Node3D and is_instance_valid(phone):
			(phone as Node3D).visible = false  # the tree may stop before the player gets to it
	_hold = false


## The setting was changed while the menu is open: same page and row on the other display.
func _switch_display() -> void:
	var page: StringName = _page
	var row: int = _focused_index()
	if _full and not _prepare_phone():
		_full_forced = true
		return
	var was_phone: bool = not _full and not _panel
	_full = not _full
	_panel = not _full and not _hand_free()
	_page = &""
	_build_chrome()
	_show_page(page)
	_remember[page] = maxi(row, 0)
	_focus_row_default()
	if was_phone:
		_rig.call(&"focus_release", fly_out_time)
	if _full or _panel:
		_enter_flat()
		return
	_full_layer.visible = false
	_hold = false
	_pause_tree(false)
	_take_phone(false)


# ---------------------------------------------------------------------------------------
# State machine
# ---------------------------------------------------------------------------------------

func _process(delta: float) -> void:
	var real_dt: float = minf(delta / maxf(Engine.time_scale, 0.05), 0.1)
	_update_lid_sound(real_dt)
	_update_cover(real_dt)
	match state:
		State.CLOSING:
			# at least three frames: the press that closed the menu must not reach the player
			_timer += real_dt
			_step += 1
			if _step > 3 and (_full or _panel or _cut or _pocketed() or _timer > 1.5):
				_finish_close()
		State.OPEN:
			_update_open(real_dt)


func _pocketed() -> bool:
	return _phone_state() != _ph("IN") or float(_player.get(&"phone_time")) >= POCKET_AT * _phone_length()


func _on_phone_closed() -> void:
	if _hold:
		_pin_player()


func _finish_close() -> void:
	state = State.CLOSED
	_release_player()
	_pause_tree(false)
	_viewport.render_target_update_mode = SubViewport.UPDATE_DISABLED
	Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	_set_hud_visible(true)
	var after: Callable = _after_close
	_after_close = Callable()
	if after.is_valid():
		after.call()
	menu_closed.emit()
	if _reopen:
		open_menu(&"pause")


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
	if not _full_forced and _wants_full() != _full:
		_switch_display()
		return
	_update_rise(real_dt)
	if _pause_in > 0.0:
		_pause_in -= real_dt
		if _pause_in <= 0.0:
			_pause_tree(true)
	if _settle_in > 0.0:
		_settle_in -= real_dt
		if _settle_in <= 0.0:
			_release_player()
			_settle_world()
	_clock_timer -= real_dt
	if _clock_timer <= 0.0:
		_clock_timer = 1.0
		_update_clock()
	if _full:
		if get_window().size != _viewport.size:
			_fit_full()
	elif _viewport.size != _phone_pixels():
		_viewport.size = _phone_pixels()
	if _hold and _phone_state() == _ph("AWAY"):
		_pin_player()
	if Input.mouse_mode != Input.MOUSE_MODE_VISIBLE:
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE  # the camera rig takes the mouse when the tree resumes
	# The phone may have been rebuilt (other character): keep the screen texture on it.
	if not _full and not _panel and (_material_target == null or not is_instance_valid(_material_target)):
		_prepare_phone()
	if _page in LISTS and _device() != _controls_device:
		_remember[_page] = _focused_index()
		var page: StringName = _page
		_page = &""
		_show_page(page)
		_focus_row_default()
	elif _device() != _soft_device:
		_refresh_soft_keys()
	_repeat(real_dt)


## Keys repeat by themselves, sticks and the D-pad do not: holding them moves on through lists and
## keeps a number running.
func _repeat(real_dt: float) -> void:
	var held: StringName = &""
	for action: StringName in [&"ui_up", &"ui_down", &"ui_left", &"ui_right"]:
		if bool(_nav_down.get(action, false)) and Input.is_action_pressed(action):
			held = action
	for k: Key in [KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_W, KEY_A, KEY_S, KEY_D]:
		if Input.is_physical_key_pressed(k) or Input.is_key_pressed(k):
			held = &""
	if held == &"" or _page in HOME:
		_repeat_time = 0.0
		_repeat_tick = 0.0
		return
	_repeat_time += real_dt
	if _repeat_time < 0.35:
		return
	_repeat_tick += real_dt
	while _repeat_tick >= 0.07:
		_repeat_tick -= 0.07
		_nav_echo = true
		_push_nav(held, false)
		_push_nav(held, true)
		_nav_echo = false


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
		# a fifth of a second: swallow input, but remember that he wants the menu back
		if InputMap.has_action(&"pause") and event.is_action_pressed(&"pause"):
			_reopen = true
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
			var number: int = k.physical_keycode - KEY_1
			if k.pressed and not k.echo and number >= 0 and number < _numbers.size():
				_rows[number].grab_focus()
				_activate(_rows[number].get_meta(&"action"))
				return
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
		_nav_echo = echo
		_push_nav(nav, pressed)
		_nav_echo = false


func _push_nav(action: StringName, pressed: bool) -> void:
	_nav_down[action] = pressed
	var at: int = _focused_index()
	if pressed:
		var dir: int = int(action in [&"ui_right", &"ui_down"]) * 2 - 1
		if action in [&"ui_left", &"ui_right"] and _page in LISTS:
			_jump_group(dir)
			return
		# lists go round, grids and held keys stop at the end
		if action in [&"ui_up", &"ui_down"] and not _page in HOME and not _rows.is_empty() and at == (0 if dir < 0 else _rows.size() - 1):
			if not _nav_echo:
				_rows[-1 if dir < 0 else 0].grab_focus()
				_sound(&"move")
			return
	var a := InputEventAction.new()
	a.action = action
	a.pressed = pressed
	a.strength = 1.0 if pressed else 0.0
	_viewport.push_input(a, true)
	if pressed and action != &"ui_accept" and _focused_index() != at:
		_sound(&"move")


## Lists: to the first row of the next / this or the previous group.
func _jump_group(dir: int) -> void:
	var at: int = maxi(_focused_index(), 0)
	var to: int = at
	for first: int in _sections:
		if dir > 0 and first > at:
			to = first
			break
		if dir < 0 and first < at:
			to = first
	if to != at:
		_rows[to].grab_focus()
		# heading and group to the top, not just into view
		_scroll.set_deferred(&"scroll_vertical", int(_rows[to].position.y - float(_style["head_h"]) - 6.0))
		_sound(&"move")


func _sound(action: StringName) -> void:
	var sfx: Node = get_node_or_null(^"/root/Sfx")
	if sfx != null and sfx.has_method(&"play"):
		sfx.call(&"play", sound_for(action), null, SOUNDS[action][0])


## Name of the sound that an action of the menu plays.
func sound_for(action: StringName) -> StringName:
	var names: Array = SOUNDS[action].slice(1)
	var sfx: Node = get_node_or_null(^"/root/Sfx")
	if sfx != null and sfx.has_method(&"has_sound"):
		for n: StringName in names:
			if sfx.call(&"has_sound", n):
				return n
	return names[-1]  # an older name that Sfx translates


## The clack belongs to the moment in which the lid hits its stop, not to the key press.
func _sound_with_lid(action: StringName) -> void:
	_lid_sound = action
	_lid_wait = 0.0


func _update_lid_sound(real_dt: float) -> void:
	if _lid_sound == &"":
		return
	_lid_wait += real_dt
	var opening: bool = _lid_sound == &"lid_open"
	var visual: Variant = _player.get(&"visual") if _player != null and is_instance_valid(_player) else null
	var lid: float = float(UiKit.prop(visual, &"_lid_open", 0.5)) if visual is Object and is_instance_valid(visual) else 0.5
	# not later than half a second, even if this phone has no lid that can be asked
	if _lid_wait > 0.5 or (lid > 0.93 if opening else lid < 0.07):
		_sound(_lid_sound)
		_lid_sound = &""


func _forward_mouse(event: InputEventMouse) -> void:
	var hit: Variant = _screen_point(event.position)
	if hit == null:
		return  # cursor is not on the screen: nothing happens
	var ev: InputEventMouse = event.duplicate() as InputEventMouse
	ev.position = hit
	ev.global_position = hit
	if ev is InputEventMouseMotion:
		# keep the motion in screen pixels of the phone
		(ev as InputEventMouseMotion).relative = Vector2.ZERO
	_viewport.push_input(ev, true)
	# Only a mouse that really moves takes the selection: neither a resting cursor nor the release of a
	# click may pull it to what happens to lie there on the new page.
	var moved: bool = event is InputEventMouseMotion and not event.position.is_equal_approx(_mouse_at)
	_mouse_at = event.position
	if not moved:
		return
	var c: Control = _viewport.gui_get_hovered_control()
	while c != null and not c in _rows:
		c = c.get_parent() as Control
	if c != null and not c.has_focus():
		c.grab_focus()
		_sound(&"move")


## Window position -> point in the menu's own layout, or null if the phone screen is not hit.
func _screen_point(window_pos: Vector2) -> Variant:
	if _full:
		var window: Vector2 = get_viewport().get_visible_rect().size
		if window.x < 1.0 or window.y < 1.0 or not Rect2(Vector2.ZERO, window).has_point(window_pos):
			return null
		return window_pos / window * _units
	if _panel:
		var rect: Rect2 = _panel_rect.get_global_rect()
		return (window_pos - rect.position) / rect.size * _units if rect.has_point(window_pos) else null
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


## Puts the SubViewport texture on the phone's screen. False = no usable phone (fullscreen menu).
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
		_screen_material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR
	_screen_material.albedo_texture = _viewport.get_texture()
	_screen_material.albedo_color = Color.WHITE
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
	# Screen size in metres from the mesh itself (the two long sides of its box): independent of the pose, which
	# may still change in this frame.
	var box: Vector3 = mesh.mesh.get_aabb().size * mesh.global_transform.basis.get_scale().abs()
	var sides: Array[float] = [box.x, box.y, box.z]
	sides.sort()
	_screen_size = Vector2(sides[1], sides[2]) if sides[1] > 0.001 and is_finite(sides[2]) else FALLBACK_SCREEN_SIZE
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


## The player node does not see input while the tree is paused, so the menu keeps track itself.
func _device() -> StringName:
	return _own_device


# ---------------------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------------------

func _build() -> void:
	_viewport = SubViewport.new()
	_viewport.name = &"Screen"
	_viewport.disable_3d = true
	_viewport.size_2d_override_stretch = true
	_viewport.render_target_update_mode = SubViewport.UPDATE_DISABLED
	_viewport.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(_viewport)

	# --- fullscreen display: blurred, darkened game and the page on top of it ---
	_full_layer = CanvasLayer.new()
	_full_layer.name = &"Fullscreen"
	_full_layer.layer = 3  # below the FPS display, which stays readable
	_full_layer.visible = false
	add_child(_full_layer)
	var back := ColorRect.new()
	var shader := Shader.new()
	shader.code = BACKDROP_SHADER
	var back_mat := ShaderMaterial.new()
	back_mat.shader = shader
	back.material = back_mat
	_backdrop = back_mat
	back.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	back.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_full_layer.add_child(back)
	var page_rect := TextureRect.new()
	page_rect.texture = _viewport.get_texture()
	page_rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	page_rect.stretch_mode = TextureRect.STRETCH_SCALE
	page_rect.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	page_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var premult := CanvasItemMaterial.new()
	premult.blend_mode = CanvasItemMaterial.BLEND_MODE_PREMULT_ALPHA  # what a transparent viewport holds
	page_rect.material = premult
	_full_layer.add_child(page_rect)

	# --- phone page flat in the window ---
	_panel_layer = CanvasLayer.new()
	_panel_layer.name = &"Panel"
	_panel_layer.layer = 3
	_panel_layer.visible = false
	add_child(_panel_layer)
	var dim := ColorRect.new()
	dim.color = Color(0.01, 0.02, 0.05, 0.45)
	dim.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	dim.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_panel_layer.add_child(dim)
	var aspect := AspectRatioContainer.new()
	aspect.ratio = (0.75 * (828.0 - 2.0 * PANEL_BEZEL) + 2.0 * PANEL_BEZEL) / 828.0
	aspect.anchor_right = 1.0
	aspect.anchor_top = 0.04
	aspect.anchor_bottom = 0.96
	aspect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_panel_layer.add_child(aspect)
	var bezel := PanelContainer.new()
	bezel.add_theme_stylebox_override(&"panel", UiKit.box(Color(0.035, 0.045, 0.07), 26, PANEL_BEZEL, Color(0.30, 0.34, 0.42), 2))
	bezel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	aspect.add_child(bezel)
	_panel_rect = TextureRect.new()
	_panel_rect.texture = _viewport.get_texture()
	_panel_rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_panel_rect.stretch_mode = TextureRect.STRETCH_SCALE
	_panel_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	bezel.add_child(_panel_rect)


## Everything around the list (title, soft keys ...) for the display in use; empties the list.
func _build_chrome() -> void:
	if _ui != null:
		_viewport.remove_child(_ui)
		_ui.queue_free()
	_rows.clear()
	_setting_rows.clear()
	_numbers.clear()
	_clock = null
	_title_box = null
	_home_box = null
	_big_clock = null
	_date = null
	_mail = null
	_wall_rect = null
	_scrim_rect = null
	_full_column = null
	_style = STYLE_FULL if _full else STYLE_PHONE
	_ui = Control.new()
	_ui.name = &"UI"
	_ui.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_viewport.add_child(_ui)
	_viewport.transparent_bg = _full
	if _full:
		_fit_full()
		_build_full_chrome()
	else:
		_viewport.size = _phone_pixels()
		_viewport.size_2d_override = VP_SIZE
		_units = Vector2(VP_SIZE)
		_build_phone_chrome()


## The phone page is rendered as large as it appears in the window, so small print stays sharp.
func _phone_pixels() -> Vector2i:
	var k: float = clampf(float(get_window().size.y) * 0.9 / float(VP_SIZE.y), 1.0, 2.7)
	return Vector2i((Vector2(VP_SIZE) * k).round())


## Renders the page in real window pixels (sharp text), laid out in units of a 1080 high window.
func _fit_full() -> void:
	var px: Vector2i = get_window().size.max(Vector2i(16, 16))
	_viewport.size = px
	_viewport.size_2d_override = Vector2i((Vector2(px) / UiKit.scale_for(Vector2(px))).round())
	_units = Vector2(_viewport.size_2d_override)
	_fit_column()


func _fit_column() -> void:
	if _full_column != null:
		_full_column.custom_minimum_size.x = minf(float(PAGE_WIDTH.get(_page, 1200.0)), _units.x - 2.0 * FULL_MARGIN)
		_backdrop.set_shader_parameter(&"edge", (FULL_MARGIN + _full_column.custom_minimum_size.x) / _units.x)


func _build_full_chrome() -> void:
	_ui.theme = UiKit.theme()
	var margin := MarginContainer.new()
	margin.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	margin.add_theme_constant_override(&"margin_left", int(FULL_MARGIN))
	margin.add_theme_constant_override(&"margin_right", int(FULL_MARGIN))
	margin.add_theme_constant_override(&"margin_top", 56)
	margin.add_theme_constant_override(&"margin_bottom", 44)
	_ui.add_child(margin)
	var col := VBoxContainer.new()
	col.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
	col.add_theme_constant_override(&"separation", 24)
	margin.add_child(col)
	_full_column = col
	_title = _label("", _style["title"], COL_TEXT, true)
	col.add_child(_title)
	var line := ColorRect.new()
	line.color = COL_HI
	line.custom_minimum_size = Vector2(0.0, 4.0)
	line.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(line)
	_build_list(col, ScrollContainer.SCROLL_MODE_AUTO)
	var soft_h := HBoxContainer.new()
	soft_h.add_theme_constant_override(&"separation", 20)
	col.add_child(soft_h)
	_add_soft_keys(soft_h)
	for b: Button in [_soft_left, _soft_right]:
		b.size_flags_horizontal = Control.SIZE_SHRINK_BEGIN
		b.add_theme_stylebox_override(&"normal", UiKit.box(Color(1, 1, 1, 0.10), 8, 14))
		b.add_theme_stylebox_override(&"hover", UiKit.box(Color(1, 1, 1, 0.20), 8, 14))
		b.add_theme_stylebox_override(&"pressed", UiKit.box(Color(1, 1, 1, 0.28), 8, 14))


func _build_list(parent: Control, bar: ScrollContainer.ScrollMode) -> void:
	_scroll = ScrollContainer.new()
	_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	_scroll.vertical_scroll_mode = bar
	_scroll.follow_focus = true
	# plain Control in between: the page can slide in without fighting the containers
	var window := Control.new()
	window.size_flags_vertical = Control.SIZE_EXPAND_FILL
	window.clip_contents = true
	window.mouse_filter = Control.MOUSE_FILTER_IGNORE
	parent.add_child(window)
	_scroll.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	window.add_child(_scroll)
	_list = VBoxContainer.new()
	_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_list.add_theme_constant_override(&"separation", 0)
	_scroll.add_child(_list)


func _add_soft_keys(parent: Control) -> void:
	_soft_left = _soft_button("Select", HORIZONTAL_ALIGNMENT_LEFT)
	_soft_left.pressed.connect(_soft_select)
	parent.add_child(_soft_left)
	_soft_right = _soft_button("Back", HORIZONTAL_ALIGNMENT_RIGHT)
	_soft_right.pressed.connect(_go_back)
	parent.add_child(_soft_right)


func _build_phone_chrome() -> void:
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
	_wall_rect = TextureRect.new()
	_wall_rect.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	_wall_rect.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_COVERED
	_wall_rect.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_wall_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui.add_child(_wall_rect)
	_scrim_rect = ColorRect.new()
	_scrim_rect.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	_scrim_rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_ui.add_child(_scrim_rect)
	_show_wallpaper()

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
	sh.add_child(_icon(&"signal", 34.0, COL_TEXT))
	var carrier: Label = _label("PKR-NET", 26, COL_DIM)
	carrier.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sh.add_child(carrier)
	var mail := HBoxContainer.new()
	mail.mouse_filter = Control.MOUSE_FILTER_IGNORE
	sh.add_child(mail)
	mail.add_child(_icon(&"message", 32.0, UiKit.WARN))
	_mail_count = _label("", 26, UiKit.WARN, true)
	mail.add_child(_mail_count)
	_mail = mail
	_clock = _label("12:00", 28, COL_TEXT, true)
	sh.add_child(_clock)
	sh.add_child(_icon(&"battery", 40.0, COL_TEXT))

	# --- home page: large clock instead of a title, the wallpaper shows behind it ---
	var home := VBoxContainer.new()
	home.custom_minimum_size = Vector2(0.0, 132.0)
	home.alignment = BoxContainer.ALIGNMENT_CENTER
	home.add_theme_constant_override(&"separation", -8)
	home.mouse_filter = Control.MOUSE_FILTER_IGNORE
	col.add_child(home)
	_home_box = home
	_big_clock = _label("12:00", 84, COL_TEXT, true)
	_big_clock.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	home.add_child(_big_clock)
	_date = _label("", 28, COL_TEXT)
	_date.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	home.add_child(_date)

	# --- title ---
	var title_box := PanelContainer.new()
	title_box.custom_minimum_size = Vector2(0.0, 84.0)
	var tsb: StyleBoxFlat = _flat(Color(0, 0, 0, 0.0), 22, 10)
	tsb.border_color = COL_HI
	tsb.border_width_bottom = 4
	title_box.add_theme_stylebox_override(&"panel", tsb)
	col.add_child(title_box)
	_title_box = title_box
	_title = _label("Parkour Sword", _style["title"], COL_TEXT, true)
	_title.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	_title.clip_text = true
	title_box.add_child(_title)

	# --- list ---
	_build_list(col, ScrollContainer.SCROLL_MODE_SHOW_NEVER)

	var mark := ColorRect.new()  # where he is in a long list
	mark.color = Color(COL_TEXT, 0.55)
	mark.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_scroll.get_parent().add_child(mark)
	var bar: VScrollBar = _scroll.get_v_scroll_bar()
	var place := func() -> void:
		var high: float = _scroll.size.y
		mark.visible = bar.max_value > high + 1.0
		mark.size = Vector2(6.0, maxf(high * high / maxf(bar.max_value, 1.0), 36.0))
		mark.position = Vector2(_scroll.size.x - 8.0, (high - mark.size.y) * bar.value / maxf(bar.max_value - high, 1.0))
	bar.changed.connect(place)
	bar.value_changed.connect(func(_v: float) -> void: place.call())

	# --- soft keys ---
	var soft := PanelContainer.new()
	soft.custom_minimum_size = Vector2(0.0, 70.0)
	soft.add_theme_stylebox_override(&"panel", _flat(COL_BAR, 0, 0))
	col.add_child(soft)
	var soft_h := HBoxContainer.new()
	soft_h.add_theme_constant_override(&"separation", 0)
	soft.add_child(soft_h)
	_add_soft_keys(soft_h)
	_update_clock()


func _update_clock() -> void:
	if _clock == null:
		return
	var t: Dictionary = Time.get_datetime_dict_from_system()
	_clock.text = "%02d:%02d" % [int(t["hour"]), int(t["minute"])]
	_big_clock.text = _clock.text
	_date.text = "%s, %d %s" % [["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"][int(t["weekday"])],
			int(t["day"]), ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"][int(t["month"]) - 1]]
	_mail.visible = book != null and not book.unread.is_empty()
	_mail_count.text = str(book.unread.size()) if book != null else ""


func _icon(kind: StringName, px: float, color: Color) -> Control:
	var i := PhoneIcon.new()
	i.kind = kind
	i.color = color
	i.custom_minimum_size = Vector2(px, px)
	i.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	i.set_meta(&"base_color", color)
	return i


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
	if bold:
		l.add_theme_font_override(&"font", UiKit.bold_font())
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
	b.add_theme_font_override(&"font", UiKit.bold_font())
	b.add_theme_font_size_override(&"font_size", _style["soft"])
	b.add_theme_color_override(&"font_color", COL_TEXT)
	b.add_theme_color_override(&"font_hover_color", COL_HI)
	b.add_theme_color_override(&"font_pressed_color", COL_HI)
	for st: StringName in [&"normal", &"hover", &"pressed", &"focus", &"disabled"]:
		b.add_theme_stylebox_override(st, _flat(Color(0, 0, 0, 0), 22, 8))
	return b


## One focusable line of the list. `on_event(event)` gets its gui input.
func _row(min_height: float, parent: Control = null, margin_v: int = 8) -> PanelContainer:
	var row := PanelContainer.new()
	row.focus_mode = Control.FOCUS_ALL
	row.mouse_filter = Control.MOUSE_FILTER_STOP
	row.custom_minimum_size = Vector2(0.0, min_height)
	var normal: StyleBoxFlat = _flat(Color(0, 0, 0, 0), _style["pad"], margin_v)
	normal.border_color = Color(1, 1, 1, 0.07)
	normal.border_width_bottom = 2
	var focused: StyleBoxFlat = _flat(COL_HI, _style["pad"], margin_v)
	if parent != null:  # a key of the home page: a field of its own
		normal = UiKit.box(Color(0.10, 0.16, 0.30, 0.72) if not _full else Color(1, 1, 1, 0.09), 10, 8, Color(1, 1, 1, 0.14), 2)
		focused = UiKit.box(COL_HI, 10, 8)
	# not only another colour: a white frame, too
	focused.border_color = Color.WHITE
	focused.set_border_width_all(4)
	if parent != null:
		for side: String in ["left", "right"]:
			normal.set("content_margin_" + side, 18.0)
			focused.set("content_margin_" + side, 18.0)
	row.add_theme_stylebox_override(&"panel", normal)
	row.focus_entered.connect(func() -> void:
		row.add_theme_stylebox_override(&"panel", focused)
		_tint_row(row, true)
		if not _rows.is_empty() and row == _rows[0]:
			_scroll.set_deferred(&"scroll_vertical", 0)  # show the heading above it, too
		_refresh_soft_keys())
	row.focus_exited.connect(func() -> void:
		row.add_theme_stylebox_override(&"panel", normal)
		_tint_row(row, false))
	(parent if parent != null else _list).add_child(row)
	_rows.append(row)
	return row


func _tint_row(row: Control, focused: bool) -> void:
	for i: Node in row.find_children("*", "Control", true, false):
		if i is PhoneIcon:
			(i as PhoneIcon).color = COL_HI_TEXT if focused else i.get_meta(&"base_color", COL_TEXT)
	for b: Node in row.find_children("*", "ProgressBar", true, false):
		_tint_bar(b as ProgressBar, focused)
	for l: Node in row.find_children("*", "Label", true, false):
		var lab := l as Label
		var base: Color = lab.get_meta(&"base_color", COL_TEXT)
		lab.add_theme_color_override(&"font_color", COL_HI_TEXT if focused else base)
		if focused:
			lab.add_theme_color_override(&"font_shadow_color", Color.TRANSPARENT)  # dark on dark blurs
		else:
			lab.remove_theme_color_override(&"font_shadow_color")


## On the bright bar of the selection the slider is dark, like the text.
func _tint_bar(bar: ProgressBar, focused: bool) -> void:
	var lit: Color = COL_HI_TEXT if focused else COL_TEXT
	var dark: Color = Color(COL_HI_TEXT, 0.28) if focused else Color(1, 1, 1, 0.2)
	if bar is Steps:
		bar.add_theme_color_override(&"lit", lit)
		bar.add_theme_color_override(&"dark", dark)
		bar.queue_redraw()
		return
	bar.add_theme_stylebox_override(&"background", _flat(dark, 0, 0))
	bar.add_theme_stylebox_override(&"fill", _flat(lit, 0, 0))


func _row_label(text: String, size: int, color: Color, bold: bool = false) -> Label:
	if _full and color == COL_DIM:
		color = COL_DIM_FULL
	var l: Label = _label(text, size, color, bold)
	l.set_meta(&"base_color", color)
	return l


## One entry: icon, text, a small remark on the right.
func _add_item(text: String, action: Callable, icon: StringName = &"", remark: String = "", parent: Control = null, more: String = "") -> PanelContainer:
	var row: PanelContainer = _row(_style["item_h"], parent, 8 if more == "" else 4)
	row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var h := HBoxContainer.new()
	h.add_theme_constant_override(&"separation", 16)
	h.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(h)
	if icon != &"":
		h.add_child(_icon(icon, _style["icon"], COL_TEXT))
	var v := VBoxContainer.new()
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	v.add_theme_constant_override(&"separation", -6)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	h.add_child(v)
	var l: Label = _row_label(text, _style["name"] if more != "" or parent is HBoxContainer else _style["item"], COL_TEXT, true)
	l.clip_text = true
	v.add_child(l)
	if more != "":
		var m: Label = _row_label(more, _style["hint"], COL_DIM)
		m.clip_text = true
		v.add_child(m)
	if remark != "":
		h.add_child(_row_label(remark, _style["hint"], COL_DIM))
	_make_action(row, h, action)
	return row


## One key of the icon grid. badge = number in the corner, "" = none.
func _add_tile(text: String, icon: StringName, action: Callable, grid: Control, badge: String = "") -> void:
	var row: PanelContainer = _row(_style["tile_h"], grid)
	row.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var v := VBoxContainer.new()
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.add_theme_constant_override(&"separation", 6)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(v)
	var i: Control = _icon(icon, _style["tile_icon"], COL_TEXT)
	i.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	v.add_child(i)
	var l: Label = _row_label(text, _style["tile"], COL_TEXT, true)
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	v.add_child(l)
	var top := HBoxContainer.new()
	top.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	top.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(top)
	if badge != "":
		var b: Label = _label(badge, 26, Color(0.10, 0.07, 0.0), true)
		b.add_theme_stylebox_override(&"normal", UiKit.box(UiKit.WARN, 14, 0))
		b.add_theme_color_override(&"font_shadow_color", Color.TRANSPARENT)
		b.custom_minimum_size = Vector2(36, 36)
		b.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
		b.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
		b.set_meta(&"base_color", Color(0.10, 0.07, 0.0))
		top.add_child(b)
	var gap := Control.new()
	gap.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	gap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	top.add_child(gap)
	_make_action(row, top, action)


## Click / Enter, and the number key that does the same.
func _make_action(row: Control, number_in: Control, action: Callable) -> void:
	row.set_meta(&"action", action)
	if _numbers.size() == _rows.size() - 1 and _rows.size() <= 9:
		var n: Label = _row_label(str(_rows.size()), 24, COL_DIM)
		n.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		number_in.add_child(n)
		_numbers.append(n)
	row.gui_input.connect(func(event: InputEvent) -> void:
		if _is_accept(event):
			_viewport.set_input_as_handled()
			_activate(action))


func _activate(action: Callable) -> void:
	if not action.get_method() in [&"_push_page", &"_go_back", &"_on_quit"]:  # these have a sound of their own
		_sound(&"select")
	action.call()


func _is_accept(event: InputEvent) -> bool:
	if event.is_action_pressed(&"ui_accept"):
		return true
	var mb := event as InputEventMouseButton
	return mb != null and mb.pressed and mb.button_index == MOUSE_BUTTON_LEFT


func _add_heading(text: String) -> void:
	_sections.append(_rows.size())
	var l: Label = _label(text.to_upper(), _style["head"], COL_HI, true)
	l.custom_minimum_size = Vector2(0.0, _style["head_h"])
	l.vertical_alignment = VERTICAL_ALIGNMENT_BOTTOM
	var m := MarginContainer.new()
	m.add_theme_constant_override(&"margin_left", _style["pad"])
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
	_numbers.clear()
	_sections.clear()
	_drop_preview()
	_page = page
	_list.add_theme_constant_override(&"separation", 0)
	match page:
		&"start", &"pause": _build_home()
		&"settings":
			_title.text = "Settings"
			for p: Array in SETTINGS_PAGES:
				_add_item(p[1], _push_page.bind(p[0]), &"", "", null, p[3])
		&"character": _build_character()
		&"tricks": _build_tricks()
		&"stats": _build_stats()
		&"quit": _build_quit()
		&"benchmark": _build_benchmark()
		&"controls":
			_controls_device = _device()
			_title.text = "Controls: " + ("Gamepad" if _controls_device == &"gamepad" else "Keys")
			_build_controls()
		_:
			for p: Array in SETTINGS_PAGES:
				if p[0] == page:
					_title.text = p[1]
					_build_settings(p[2])
					if page == &"settings_video":
						_add_item("Benchmark", _push_page.bind(&"benchmark"), &"", "", null, "Which quality runs best here?")
	if _home_box != null:
		_home_box.visible = page in HOME
		_title_box.visible = not page in HOME
	# the view settings show what they do: the game itself behind the fullscreen menu
	var look: bool = _full and page in [&"settings_camera", &"settings_video"]
	_backdrop.set_shader_parameter(&"clear", 1.0 if look else 0.0)
	_wake_rig(look)
	_fit_column()
	_update_clock()
	_scroll.scroll_vertical = 0
	_refresh_soft_keys()


## The new page comes in from the side it lies on. It is complete and usable from the first frame.
func _slide_in(dir: int) -> void:
	if _slide_tween != null:
		_slide_tween.kill()
	# both offsets, not the position: that would also freeze the width of this moment
	var shift := func(x: float) -> void:
		_scroll.offset_left = x
		_scroll.offset_right = x
	shift.call(70.0 * dir)
	_scroll.modulate.a = 0.35
	_slide_tween = create_tween().set_parallel().set_ignore_time_scale()
	_slide_tween.tween_method(shift, 70.0 * dir, 0.0, 0.11).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_QUAD)
	_slide_tween.tween_property(_scroll, ^"modulate:a", 1.0, 0.11)


## The most used things first: back into the game, then again from the start, then the rest.
func _build_home() -> void:
	var gap: int = _style["gap"]
	_title.text = "Parkour Sword" if _page == &"start" else "Paused"
	var margin := MarginContainer.new()
	for side: String in ["left", "right"]:
		margin.add_theme_constant_override("margin_" + side, 0 if _full else 16)
	margin.add_theme_constant_override(&"margin_top", 0 if _full else 6)
	margin.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_list.add_child(margin)
	var box := VBoxContainer.new()
	box.add_theme_constant_override(&"separation", gap)
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	margin.add_child(box)
	if _page == &"start":
		_add_item("Play", _on_play, &"play", "", box)
	else:
		_add_item("Resume", _on_resume, &"play", "", box)
		if bool(UiKit.prop(_player, &"has_marker", false)):
			var h := HBoxContainer.new()
			h.add_theme_constant_override(&"separation", gap)
			h.mouse_filter = Control.MOUSE_FILTER_IGNORE
			box.add_child(h)
			_add_item("Marker", _on_restart.bind(true), &"marker", "", h)
			_add_item("Start", _on_restart.bind(false), &"restart", "", h)
		else:
			_add_item("Restart", _on_restart.bind(false), &"restart", "", box)
	var grid := GridContainer.new()
	grid.columns = 3
	grid.add_theme_constant_override(&"h_separation", gap)
	grid.add_theme_constant_override(&"v_separation", gap)
	grid.mouse_filter = Control.MOUSE_FILTER_IGNORE
	box.add_child(grid)
	_add_tile("Tricks", &"tricks", _push_page.bind(&"tricks"), grid, str(book.unread.size()) if not book.unread.is_empty() else "")
	_add_tile("Character", &"character", _push_page.bind(&"character"), grid)
	_add_tile("Stats", &"stats", _push_page.bind(&"stats"), grid)
	_add_tile("Controls", &"controls", _push_page.bind(&"controls"), grid)
	_add_tile("Settings", &"settings", _push_page.bind(&"settings"), grid)
	_add_tile("Quit", &"quit", _push_page.bind(&"quit"), grid)


func _build_quit() -> void:
	_title.text = "Quit?"
	_add_item("Keep playing" if _root_page == &"pause" else "Back", _go_back)
	if _root_page == &"pause":
		_add_item("Start page", _on_start_page)
	_add_item("Quit game", _on_quit)


func _build_benchmark() -> void:
	_title.text = "Benchmark"
	var m := MarginContainer.new()
	for side: String in ["left", "right", "top", "bottom"]:
		m.add_theme_constant_override("margin_" + side, _style["pad"])
	m.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var l: Label = _row_label("Flies through the level once per graphics quality and measures the frame rate. Takes about two minutes, Esc stops it. The running game ends; it starts again afterwards.", _style["ctl_desc"], COL_TEXT)
	l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	l.custom_minimum_size.x = 400.0
	m.add_child(l)
	_list.add_child(m)
	_add_item("Back", _go_back)
	_add_item("Start benchmark", _on_benchmark)


## The benchmark needs a fresh game of its own: scripts/core/benchmark.gd starts the normal one again.
func _on_benchmark() -> void:
	OS.set_restart_on_exit(true, OS.get_cmdline_args() + PackedStringArray(["--", "--benchmark", "--benchmark-return"]))
	_on_quit()


func _build_character() -> void:
	_title.text = "Character"
	_sync_weapon()
	_add_preview(MenuPreview.Kind.CHARACTER)
	_build_settings(["Player"])
	_update_character_preview()


func _add_preview(kind: MenuPreview.Kind) -> void:
	var high: float = _style["preview"]
	var wide: float = float(VP_SIZE.x) if not _full else minf(float(PAGE_WIDTH.get(_page, 1200.0)), _units.x - 2.0 * FULL_MARGIN)
	var k: float = float(_viewport.size.y) / _units.y
	_preview = MenuPreview.new()
	add_child(_preview)
	_preview.setup(kind, Vector2i(Vector2(wide, high) * k).max(Vector2i(16, 16)), _player, _rig)
	var t := TextureRect.new()
	t.texture = _preview.get_texture()
	t.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	t.stretch_mode = TextureRect.STRETCH_KEEP_ASPECT_CENTERED
	t.custom_minimum_size = Vector2(0.0, high)
	t.mouse_filter = Control.MOUSE_FILTER_IGNORE
	if kind == MenuPreview.Kind.CHARACTER:
		var premult := CanvasItemMaterial.new()
		premult.blend_mode = CanvasItemMaterial.BLEND_MODE_PREMULT_ALPHA
		t.material = premult
	_list.add_child(t)


func _drop_preview() -> void:
	if _preview != null:
		_preview.queue_free()
		_preview = null


func _update_character_preview() -> void:
	if _preview == null or _preview.kind != MenuPreview.Kind.CHARACTER:
		return
	var carry: int = UiKit.setting(&"sword_carry", 0)
	var f: Control = _viewport.gui_get_focus_owner()
	if f != null and f.has_meta(&"setting") and f.get_meta(&"setting") == &"weapon":
		carry = 2
	_preview.show_character(UiKit.setting(&"player_model", 0), _weapon(), carry)


## While the game is stopped the camera rig sleeps, too; the view settings need it awake.
func _wake_rig(on: bool) -> void:
	if on == _rig_woken or _rig == null or not is_instance_valid(_rig):
		return
	_rig_woken = on
	if on:
		_rig.process_mode = Node.PROCESS_MODE_ALWAYS
	elif not bool(_rig.call(&"is_focused")):
		_rig.process_mode = Node.PROCESS_MODE_INHERIT


func _build_tricks() -> void:
	_controls_device = _device()
	if not book.unread.is_empty():
		_new_tricks = book.unread.duplicate()
		book.mark_read()
	_title.text = "Tricks  %d / %d" % [book.found_count(), book.total_count()]
	var groups: Array = TrickBook.CATALOGUE.duplicate()
	var extra: Array = book.extra_names()
	if not extra.is_empty():
		groups.push_front({"title": "Your own combinations", "rows": extra.map(func(t: String) -> Array: return [t, ""])})
	var first_new: int = -1
	for group: Dictionary in groups:
		var rows: Array = group["rows"]
		var found: int = rows.filter(func(x: Array) -> bool: return book.entry(x[0])["landed"] > 0).size()
		_add_heading("%s  %d / %d" % [group["title"], found, rows.size()])
		for x: Array in rows:
			var t: Dictionary = book.entry(x[0])
			var landed: bool = t["landed"] > 0
			var fresh: bool = x[0] in _new_tricks
			if fresh and first_new < 0:
				first_new = _rows.size()
			var row: PanelContainer = _row(0.0)
			var h := HBoxContainer.new()
			h.add_theme_constant_override(&"separation", 16)
			h.mouse_filter = Control.MOUSE_FILTER_IGNORE
			row.add_child(h)
			h.add_child(_icon(&"landed" if landed else &"open", 36.0, UiKit.GOOD if landed else COL_DIM))
			var v := VBoxContainer.new()
			v.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			v.add_theme_constant_override(&"separation", 0)
			v.mouse_filter = Control.MOUSE_FILTER_IGNORE
			h.add_child(v)
			var name_l: Label = _row_label(x[0], _style["ctl_name"], COL_TEXT if landed else COL_DIM, true)
			name_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART  # must not widen the page
			v.add_child(name_l)
			if x[1] != "":
				var how: Label = _row_label(TrickBook.how(x[1], _controls_device), _style["ctl_desc"], COL_DIM)
				how.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
				how.custom_minimum_size.x = 260.0
				v.add_child(how)
			if fresh:
				h.add_child(_row_label("NEW", _style["hint"], UiKit.WARN, true))
			if landed:
				h.add_child(_row_label("x%d" % t["landed"], _style["ctl_name"], COL_TEXT, true))
	if first_new >= 0 and not _remember.has(_page):
		_remember[_page] = first_new


func _build_stats() -> void:
	_title.text = "Stats"
	var landed: int = book.sum("landed")
	var fav: String = book.top("landed")
	var streak: String = book.top("best_streak")
	var line: String = " + ".join(book.best_line_names.slice(-6))
	if book.best_line_names.size() > 6:
		line = "... + " + line
	_add_fact("Best line", str(book.best_line) if book.best_line > 0 else "-", line if line != "" else "Chain tricks without a long break")
	_add_fact("Tricks found", "%d / %d" % [book.found_count(), book.total_count()])
	_add_fact("Tricks landed", str(landed), "%d%% of them clean" % roundi(100.0 * book.sum("clean") / landed) if landed > 0 else "")
	_add_fact("Favourite", "x%d" % book.entry(fav)["landed"] if fav != "" else "-", fav)
	_add_fact("Best streak", "%d in a row" % book.entry(streak)["best_streak"] if streak != "" else "-", streak)
	_add_fact("Top speed", "%.1f m/s" % book.top_speed, "%d km/h on foot" % roundi(book.top_speed * 3.6))
	_add_fact("Crashes", str(book.bails))
	_add_fact("Time played", "%d h %02d min" % [int(book.play_time / 3600.0), int(book.play_time / 60.0) % 60])


func _add_fact(what: String, value: String, more: String = "") -> void:
	var row: PanelContainer = _row(_style["row_h"] * 0.8)
	var v := VBoxContainer.new()
	v.alignment = BoxContainer.ALIGNMENT_CENTER
	v.add_theme_constant_override(&"separation", 0)
	v.mouse_filter = Control.MOUSE_FILTER_IGNORE
	row.add_child(v)
	var h := HBoxContainer.new()
	h.mouse_filter = Control.MOUSE_FILTER_IGNORE
	v.add_child(h)
	var l: Label = _row_label(what, _style["name"], COL_TEXT, true)
	l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	h.add_child(l)
	h.add_child(_row_label(value, _style["name"], COL_HI, true))
	if more != "":
		var m: Label = _row_label(more, _style["hint"], COL_DIM)
		m.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		m.custom_minimum_size.x = 400.0
		v.add_child(m)


func _push_page(page: StringName) -> void:
	_sound(&"page")
	_stack.append(_page)
	_show_page(page)
	_slide_in(1)
	_focus_row_default()


func _go_back() -> void:
	if state != State.OPEN:
		return
	if not _stack.is_empty():
		var prev: StringName = _stack.pop_back()
		_sound(&"back")
		_show_page(prev)
		_slide_in(-1)
		_focus_row_default()
	elif _root_page == &"pause":
		_on_resume()
	else:
		_sound(&"error")  # start page: nothing behind it


func _focused_index() -> int:
	var f: Control = _viewport.gui_get_focus_owner()
	return _rows.find(f) if f != null else -1


func _focus_row_default() -> void:
	if _rows.is_empty():
		return
	var idx: int = clampi(int(_remember.get(_page, 0)), 0, _rows.size() - 1)
	# layout has to settle before follow_focus can scroll to the row
	_grab_row.call_deferred(_rows[idx])


func _grab_row(row: Control) -> void:
	if is_instance_valid(row) and row.is_inside_tree():
		row.grab_focus()


func _refresh_soft_keys() -> void:
	if _soft_left == null:
		return
	var left: String = "Select"
	if _page in LISTS:
		left = "Group"
	elif _page == &"stats":
		left = ""
	elif _focused_index() >= 0 and _rows[_focused_index()].has_meta(&"setting"):
		left = "Change"
	var right: String = "" if (_stack.is_empty() and _root_page == &"start") else (
			"Resume" if _stack.is_empty() else "Back")
	_soft_device = _device()
	# the labels name the real button
	var pad: bool = _soft_device == &"gamepad"
	if left != "":
		left = ("< >   " if _page in LISTS else ("A   " if pad else "Enter   ")) + left
	if right != "":
		right = ("B   " if pad else "Esc   ") + right
	if _full:
		_soft_left.visible = left != ""
		_soft_right.visible = right != ""
	_soft_left.text = left
	_soft_right.text = right
	for n: Label in _numbers:
		n.visible = not pad


func _soft_select() -> void:
	if _page in LISTS:
		_jump_group(1)
		return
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

func _build_settings(sections: Array) -> void:
	if "Menu" in sections:
		Wallpapers.rescan()  # pictures may have been added while the game was running
		_request_wallpaper()
	if "Camera" in sections and not _full:
		_add_preview(MenuPreview.Kind.CAMERA)
	var settings: Node = UiKit.settings()
	if settings == null or not (&"META" in settings):
		var row: PanelContainer = _row(120.0)
		var l: Label = _row_label("Settings autoload is not registered.", 30, COL_TEXT)
		l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		row.add_child(l)
		return
	var meta: Array = settings.get(&"META")
	var inside: bool = false
	for m: Dictionary in meta:
		if m.has("section"):
			inside = String(m["section"]) in sections
			continue
		if not inside:
			continue
		var key: StringName = m["key"]
		if _page in [&"settings_video", &"settings_screen"] and (key in SCREEN_KEYS) != (_page == &"settings_screen"):
			continue
		var kind: String = m["kind"]
		var listed: bool = m.has("options_from")  # options of any length and number: no bar
		var row: PanelContainer = _row(_style["row_h"])
		var v := VBoxContainer.new()
		v.add_theme_constant_override(&"separation", 2)
		v.alignment = BoxContainer.ALIGNMENT_CENTER
		v.mouse_filter = Control.MOUSE_FILTER_IGNORE
		row.add_child(v)
		var h := HBoxContainer.new()
		h.mouse_filter = Control.MOUSE_FILTER_IGNORE
		v.add_child(h)
		var name_l: Label = _row_label(String(m["label"]), _style["name"], COL_TEXT, true)
		h.add_child(name_l)
		var value_l: Label = _row_label("", _style["name"], COL_DIM, true)
		value_l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		if listed:
			value_l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			value_l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			value_l.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
			value_l.clip_text = true
		elif not _full:
			name_l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			name_l.clip_text = true
		var bar: ProgressBar = null
		if kind != "bool" and not listed:
			bar = ProgressBar.new() if kind != "enum" else Steps.new()
			# levels fill the bar in equal parts, so the lowest one is not an empty bar
			bar.min_value = float(m["min"]) - (1.0 if kind == "enum" else 0.0)
			bar.max_value = float(m["max"])
			bar.step = 0.0
			bar.show_percentage = false
			bar.custom_minimum_size = Vector2(0.0, 14.0)
			bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
			if bar is Steps:
				bar.add_theme_stylebox_override(&"background", StyleBoxEmpty.new())
				bar.add_theme_stylebox_override(&"fill", StyleBoxEmpty.new())
			_tint_bar(bar, false)
		if _full:
			# one line: name | bar | value
			name_l.custom_minimum_size.x = 440.0
			if not listed:
				value_l.custom_minimum_size.x = 220.0
				var middle: Control = bar if bar != null else Control.new()
				middle.mouse_filter = Control.MOUSE_FILTER_IGNORE
				middle.size_flags_horizontal = Control.SIZE_EXPAND_FILL
				middle.size_flags_vertical = Control.SIZE_SHRINK_CENTER
				h.add_child(middle)
		elif bar != null:
			v.add_child(bar)
		if listed:
			# < name >, on the phone in a line of its own: file names can be long
			var line: HBoxContainer = h
			if not _full:
				line = HBoxContainer.new()
				line.mouse_filter = Control.MOUSE_FILTER_IGNORE
				v.add_child(line)
			line.add_child(_row_label("<", _style["name"], COL_DIM, true))
			line.add_child(value_l)
			line.add_child(_row_label(">", _style["name"], COL_DIM, true))
		else:
			h.add_child(value_l)
		var hint_l: Label = null
		if m.has("hint"):
			hint_l = _row_label(_hint_text(m), _style["hint"], COL_DIM)
			hint_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
			hint_l.custom_minimum_size.x = 400.0
			v.add_child(hint_l)
		_setting_rows[key] = {"row": row, "value": value_l, "bar": bar, "hint": hint_l, "meta": m}
		row.set_meta(&"setting", key)
		row.gui_input.connect(_on_setting_input.bind(key, row))
		if key in [&"weapon", &"sword_carry"]:
			row.focus_entered.connect(_update_character_preview)
		_sync_setting(key)


func _hint_text(m: Dictionary) -> String:
	if StringName(m["key"]) == &"phone_wallpaper":
		if _wall_problem != "":
			return _wall_problem
		if _full:
			return String(m["hint"]) + " next to the game (seen when the menu is on the phone)"
	return String(m["hint"])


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
				var bar: ProgressBar = (_setting_rows[key] as Dictionary)["bar"]
				if m.has("options_from"):
					# left half of  < name >  = previous, right half = next
					var shown: Rect2 = ((_setting_rows[key] as Dictionary)["value"] as Control).get_global_rect()
					dir = -1 if row.global_position.x + mb.position.x < shown.get_center().x else 1
				elif is_bool:
					dir = 2
				elif bar != null and bar.size.x > 1.0:
					# click along the bar sets the value directly, like dragging a slider
					var x: float = (row.global_position.x + mb.position.x - bar.global_position.x) / bar.size.x
					var over: float = 20.0 / bar.size.x
					if _full and (x < -over or x > 1.0 + over):
						dir = 2 if String(m["kind"]) == "enum" else 0  # on the name or the value
					else:
						var frac: float = clampf(x, 0.0, 1.0)
						var target: float = lerpf(float(m["min"]), float(m["max"]), frac)
						if String(m["kind"]) == "enum":
							var count: int = (m["options"] as Array).size()
							target = float(mini(int(frac * count), count - 1))
						_sound(&"toggle" if String(m["kind"]) == "enum" else &"tick")
						_set_setting(key, snappedf(target, float(m["step"])))
						_viewport.set_input_as_handled()
						return
			elif mb.button_index == MOUSE_BUTTON_WHEEL_UP or mb.button_index == MOUSE_BUTTON_WHEEL_DOWN:
				return  # let the list scroll
	if dir == 0:
		return
	_viewport.set_input_as_handled()
	if _nav_echo and (is_bool or m.has("options")):
		return  # a held key runs through numbers and pictures, but does not flicker switches
	_adjust_setting(key, dir)


func _adjust_focused_setting(dir: int) -> void:
	var f: Control = _viewport.gui_get_focus_owner()
	if f != null and f.has_meta(&"setting"):
		var entry: Dictionary = _setting_rows.get(f.get_meta(&"setting"), {})
		if not entry.is_empty() and String((entry["meta"] as Dictionary)["kind"]) != "float":
			return  # levels and switches change once per push, they do not run through while held
		_adjust_setting(f.get_meta(&"setting") as StringName, dir)


func _adjust_setting(key: StringName, dir: int) -> void:
	var settings: Node = UiKit.settings()
	if settings == null or not _setting_rows.has(key):
		return
	var m: Dictionary = (_setting_rows[key] as Dictionary)["meta"]
	if m.has("options_from"):
		var count: int = (settings.call(&"get_options", key) as PackedStringArray).size()
		_sound(&"toggle" if count > 1 else &"error")
		settings.call(&"set_option", key, posmod(int(settings.call(&"get_option", key)) + signi(dir), maxi(count, 1)))
		_sync_setting(key)
		return
	var cur: Variant = settings.call(&"get_value", key)
	if String(m["kind"]) == "bool":
		_sound(&"toggle")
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
	v = clampf(snappedf(v, step), lo, hi)
	if not is_equal_approx(v, float(cur)):
		_sound(&"toggle" if String(m["kind"]) == "enum" else &"tick")
	elif not _nav_echo:
		_sound(&"error")  # at the end of its range
	_set_setting(key, v)


func _set_setting(key: StringName, value: Variant) -> void:
	var settings: Node = UiKit.settings()
	if settings != null and settings.has_method(&"set_value"):
		settings.call(&"set_value", key, value)
	_sync_setting(key)


func _on_setting_changed(key: StringName) -> void:
	if key == &"phone_wallpaper":
		_request_wallpaper()
	elif key == &"weapon":
		_apply_weapon()
	if key in [&"player_model", &"sword_carry", &"weapon"]:
		_update_character_preview()
	if _setting_rows.has(key):
		_sync_setting(key)


## The weapon is chosen in the menu (kept in the settings) or swapped in the game (not kept).
func _apply_weapon() -> void:
	var w: StringName = _setting_weapon()
	if w != &"" and _player != null and is_instance_valid(_player) and (&"weapon_name" in _player):
		_player.set(&"weapon_name", w)


func _sync_weapon() -> void:
	var settings: Node = UiKit.settings()
	var at: int = (settings.call(&"get_options", &"weapon") as PackedStringArray).find(String(_weapon())) if settings != null else -1
	if at >= 0 and at != settings.call(&"get_option", &"weapon"):
		settings.call(&"set_option", &"weapon", at)


func _setting_weapon() -> StringName:
	var settings: Node = UiKit.settings()
	if settings == null:
		return &""
	var options: PackedStringArray = settings.call(&"get_options", &"weapon")
	return StringName(options[settings.call(&"get_option", &"weapon")]) if not options.is_empty() else &""


func _weapon() -> StringName:
	return UiKit.prop(_player, &"weapon_name", &"sword")


func _request_wallpaper() -> void:
	_wallpapers.request(UiKit.setting(&"phone_wallpaper", ""))


func _on_wallpaper_loaded(texture: Texture2D, scrim: float, problem: String) -> void:
	_wall_texture = texture
	_wall_scrim = scrim
	_wall_problem = problem
	_show_wallpaper()
	if _setting_rows.has(&"phone_wallpaper"):
		var entry: Dictionary = _setting_rows[&"phone_wallpaper"]
		if is_instance_valid(entry["hint"]):
			(entry["hint"] as Label).text = _hint_text(entry["meta"])


func _show_wallpaper() -> void:
	if _wall_rect != null:
		_wall_rect.texture = _wall_texture
		_scrim_rect.color = Color(0.01, 0.02, 0.06, _wall_scrim if _wall_texture != null else 0.0)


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
	if m.has("options_from"):
		var options: PackedStringArray = settings.call(&"get_options", key)
		label.text = options[int(settings.call(&"get_option", key))].replace("\n", " ").replace("\t", " ")
		if key == &"weapon":
			label.text = label.text.capitalize()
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
		var name_l: Label = _row_label(String(r["name"]), _style["ctl_name"], COL_TEXT, true)
		h.add_child(name_l)
		var bind_l: Label = _row_label(ControlsTable.bind_text(r, _controls_device), _style["ctl_name"], COL_HI, true)
		bind_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		h.add_child(bind_l)
		var desc: Label = _row_label(String(r.get("desc", "")), _style["ctl_desc"], COL_DIM)
		desc.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		if _full:
			# one line: name | bind | what it does
			name_l.custom_minimum_size.x = 330.0
			bind_l.custom_minimum_size.x = 400.0
			desc.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			for l: Label in [name_l, bind_l, desc]:
				l.size_flags_vertical = Control.SIZE_SHRINK_CENTER
			h.add_child(desc)
		else:
			name_l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
			name_l.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART  # a long name must not widen the page
			bind_l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
			bind_l.custom_minimum_size = Vector2(250.0, 0.0)
			desc.custom_minimum_size = Vector2(540.0, 0.0)
			v.add_child(desc)


# --- actions ---

func _on_play() -> void:
	close_menu()


func _on_resume() -> void:
	close_menu()


## From the marker or from the start of the map, without any flight: this is what one does most.
func _on_restart(marker: bool) -> void:
	close_menu(func() -> void:
		if _player == null or not is_instance_valid(_player):
			return
		Engine.time_scale = 1.0 if not bool(UiKit.prop(_player, &"slowmo", false)) else Engine.time_scale
		if marker and _player.has_method(&"goto_marker"):
			_player.call(&"goto_marker")
		elif _player.has_method(&"respawn"):
			_player.call(&"respawn")
		if _rig != null and is_instance_valid(_rig) and _rig.has_method(&"snap_behind_player"):
			_rig.call(&"snap_behind_player"), true)


func _on_start_page() -> void:
	# back to the "title screen": fresh run, world no longer paused, start page
	Engine.time_scale = 1.0
	_pause_tree(false)
	_pause_in = -1.0
	_root_page = &"start"
	if _player != null and is_instance_valid(_player) and _player.has_method(&"respawn"):
		_player.call(&"respawn")
	if _panel and _hand_free():
		# back on the ground: the phone again
		_panel = false
		_panel_layer.visible = false
		_hold = false
		_prepare_phone()
		_take_phone(true)
	elif _full or _panel:
		_settle_world()
	_stack.clear()
	_remember.clear()
	_show_page(&"start")
	_focus_row_default()


func _on_quit() -> void:
	var settings: Node = UiKit.settings()
	if settings != null and settings.has_method(&"save_now"):
		settings.call(&"save_now")
	# the phone switches off: dark screen and its sound, then the game is gone
	_sound(&"off")
	state = State.CLOSING
	set_process(false)
	_ui.visible = false
	if DisplayServer.get_name() != "headless":
		await get_tree().create_timer(OFF_TIME, true, false, true).timeout
	get_tree().quit()
