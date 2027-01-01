extends SceneTree
## Writes every gameplay input action of docs/ARCHITECTURE.md into project.godot.
##
##   godot --headless --path <project> -s res://tools/write_input_map.gd
##
## Safe to run again at any time: it only (re)writes the "input/<action>" entries listed in
## ACTIONS below and removes the entries listed in REMOVED (actions of older control schemes).
## Of Godot's built-in ui_* actions only ui_accept (+ gamepad A) and ui_cancel (+ gamepad B) are
## overridden; the built-in ui_up / down / left / right already contain D-pad and left stick.
##
## Keys are PHYSICAL keycodes (layout independent: "W" is the key above "S" on every layout).

const STICK_DEADZONE: float = 0.12    # analog stick directions
const TRIGGER_DEADZONE: float = 0.05  # LT / RT, read analog with Input.get_action_strength()
const BUTTON_DEADZONE: float = 0.5    # digital buttons / keys (Godot default)

# Joypad buttons (SDL layout, Xbox names).
const PAD_A: int = 0
const PAD_B: int = 1
const PAD_X: int = 2
const PAD_Y: int = 3
const PAD_BACK: int = 4
const PAD_START: int = 6
const PAD_L3: int = 7
const PAD_R3: int = 8
const PAD_LB: int = 9
const PAD_RB: int = 10
const PAD_DPAD_UP: int = 11
const PAD_DPAD_DOWN: int = 12
const PAD_DPAD_LEFT: int = 13
const PAD_DPAD_RIGHT: int = 14

# Joypad axes.
const AXIS_LX: int = 0
const AXIS_LY: int = 1
const AXIS_RX: int = 2
const AXIS_RY: int = 3
const AXIS_LT: int = 4
const AXIS_RT: int = 5

## Actions of earlier control schemes that must not linger in project.godot.
const REMOVED: PackedStringArray = [
	"trick_left", "trick_right", "trick_up", "trick_down", "brace",
]

## One row per action: [name, deadzone, [event specs]].
## Event specs: ["key", physical KEY_*] · ["keycode", KEY_*] · ["mouse", MOUSE_BUTTON_*] ·
##              ["pad", button] · ["axis", axis, +1.0 / -1.0]
const ACTIONS: Array = [
	# --- movement: left stick / W A S D -------------------------------------------------
	["move_left", STICK_DEADZONE, [["key", KEY_A], ["axis", AXIS_LX, -1.0]]],
	["move_right", STICK_DEADZONE, [["key", KEY_D], ["axis", AXIS_LX, 1.0]]],
	["move_forward", STICK_DEADZONE, [["key", KEY_W], ["axis", AXIS_LY, -1.0]]],
	["move_back", STICK_DEADZONE, [["key", KEY_S], ["axis", AXIS_LY, 1.0]]],
	# --- camera: right stick (mouse motion is handled in camera_rig.gd) ----------------
	["look_left", STICK_DEADZONE, [["axis", AXIS_RX, -1.0]]],
	["look_right", STICK_DEADZONE, [["axis", AXIS_RX, 1.0]]],
	["look_up", STICK_DEADZONE, [["axis", AXIS_RY, -1.0]]],
	["look_down", STICK_DEADZONE, [["axis", AXIS_RY, 1.0]]],
	# --- parkour -----------------------------------------------------------------------
	["jump", BUTTON_DEADZONE, [["key", KEY_SPACE], ["pad", PAD_A]]],
	["sprint", TRIGGER_DEADZONE, [["key", KEY_SHIFT], ["axis", AXIS_RT, 1.0]]],
	["hands", TRIGGER_DEADZONE, [["mouse", MOUSE_BUTTON_RIGHT], ["axis", AXIS_LT, 1.0]]],
	["slide", BUTTON_DEADZONE, [["key", KEY_CTRL], ["key", KEY_C], ["pad", PAD_B]]],
	# --- tricks: flip button + move direction ------------------------------------------
	["flip", BUTTON_DEADZONE, [["key", KEY_F], ["pad", PAD_Y]]],
	["twist_left", BUTTON_DEADZONE, [["key", KEY_Q]]],
	["twist_right", BUTTON_DEADZONE, [["key", KEY_E]]],
	["twist_mod", BUTTON_DEADZONE, [["pad", PAD_LB]]],
	# --- combat ------------------------------------------------------------------------
	["kick", BUTTON_DEADZONE, [["key", KEY_R], ["mouse", MOUSE_BUTTON_MIDDLE], ["pad", PAD_X]]],
	["blade", BUTTON_DEADZONE, [["mouse", MOUSE_BUTTON_LEFT], ["pad", PAD_RB]]],
	["weapon_swap", BUTTON_DEADZONE, [["key", KEY_X], ["pad", PAD_DPAD_RIGHT]]],
	["lock_on", BUTTON_DEADZONE, [["key", KEY_TAB], ["pad", PAD_R3]]],
	# --- practice / system -------------------------------------------------------------
	["marker_set", BUTTON_DEADZONE, [["key", KEY_G], ["pad", PAD_DPAD_DOWN]]],
	["marker_go", BUTTON_DEADZONE, [["key", KEY_T], ["pad", PAD_DPAD_UP]]],
	["slowmo", BUTTON_DEADZONE, [["key", KEY_V], ["pad", PAD_DPAD_LEFT]]],
	["help", BUTTON_DEADZONE, [["key", KEY_F1], ["pad", PAD_L3]]],
	["respawn", BUTTON_DEADZONE, [["key", KEY_BACKSPACE], ["pad", PAD_BACK]]],
	["pause", BUTTON_DEADZONE, [["key", KEY_ESCAPE], ["pad", PAD_START]]],
	# --- menus: Godot's built-in ui_accept / ui_cancel have NO gamepad button, so add A / B.
	#     (ui_up / down / left / right already contain D-pad + left stick and stay untouched.)
	["ui_accept", BUTTON_DEADZONE, [["keycode", KEY_ENTER], ["keycode", KEY_KP_ENTER], ["keycode", KEY_SPACE], ["pad", PAD_A]]],
	["ui_cancel", BUTTON_DEADZONE, [["keycode", KEY_ESCAPE], ["pad", PAD_B]]],
]


func _init() -> void:
	var written: int = 0
	for row: Array in ACTIONS:
		var action: String = row[0]
		var deadzone: float = row[1]
		var events: Array[InputEvent] = []
		for spec: Array in row[2]:
			var ev: InputEvent = _make_event(spec)
			if ev != null:
				events.append(ev)
		ProjectSettings.set_setting("input/" + action, {"deadzone": deadzone, "events": events})
		written += 1

	var removed: int = 0
	for old: String in REMOVED:
		if ProjectSettings.has_setting("input/" + old):
			ProjectSettings.set_setting("input/" + old, null)
			removed += 1

	var err: Error = ProjectSettings.save()
	if err != OK:
		printerr("write_input_map: ProjectSettings.save() failed with error %d" % err)
		quit(1)
		return
	print("write_input_map: wrote %d actions, removed %d stale actions -> %s"
			% [written, removed, ProjectSettings.globalize_path("res://project.godot")])
	quit(0)


func _make_event(spec: Array) -> InputEvent:
	match String(spec[0]):
		"key":
			var k := InputEventKey.new()
			k.device = -1
			k.physical_keycode = spec[1] as Key
			return k
		"keycode":
			var kc := InputEventKey.new()
			kc.device = -1
			kc.keycode = spec[1] as Key
			return kc
		"mouse":
			var m := InputEventMouseButton.new()
			m.device = -1
			m.button_index = spec[1] as MouseButton
			return m
		"pad":
			var b := InputEventJoypadButton.new()
			b.device = -1
			b.button_index = spec[1] as JoyButton
			return b
		"axis":
			var a := InputEventJoypadMotion.new()
			a.device = -1
			a.axis = spec[1] as JoyAxis
			a.axis_value = float(spec[2])
			return a
	printerr("write_input_map: unknown event spec %s" % str(spec))
	return null
