class_name ControlsTable
extends RefCounted
## The one table behind the in-game controls overlay (HUD, `help` action), the "Controls" page
## of the main menu and docs/CONTROLS.md. Edit the rows here.
##
## Row keys:
##   title    section header row (no other keys)
##   name     what the bind is called
##   desc     what it does (from docs/ARCHITECTURE.md)
##   actions  input actions; their binds are read from the InputMap, so the overlay follows
##            project.godot automatically. Several actions are joined with " / ".
##   pad/kbm  fixed text instead of (or as fallback for) the generated bind names
##   fixed    true = always show pad/kbm text, never generate (stick groups etc.)

const ROWS: Array[Dictionary] = [
	{"title": "Move"},
	{"name": "Move / steer", "pad": "Left stick", "kbm": "W A S D", "fixed": true,
		"desc": "Run and steer. Also gives the direction of a flip."},
	{"name": "Camera", "pad": "Right stick", "kbm": "Mouse", "fixed": true,
		"desc": "Look around - always the camera, also in the air."},
	{"name": "Jump", "actions": [&"jump"], "pad": "A", "kbm": "Space",
		"desc": "Jump on press (full power, buffered). Wall kick / tic-tac near a wall. Climb up from a hang."},
	{"name": "Sprint / Tuck", "actions": [&"sprint"], "pad": "RT", "kbm": "Shift",
		"desc": "Sprint effort on the ground (analog on RT). In a flip it also tucks."},
	{"name": "Hands", "actions": [&"hands"], "pad": "LT", "kbm": "Right mouse",
		"desc": "Vault, slide over things, ledge grab, wall run. Run at an obstacle and HOLD: he slides over it on his hip for as long as you hold and there is surface; let go and he stands up on it. Low things are taken with one step. Standing still, a fresh press climbs up what is in front, jumps to a high edge and hangs, or lowers him over a drop. Held with the move stick / keys RELEASED at touchdown = precision (stick) landing."},
	{"name": "Choose the vault", "pad": "LT + A / LB + stick / Y", "kbm": "Right mouse + Space / Q, E / F", "fixed": true,
		"desc": "Hands plus one more button at the obstacle: Jump = Kong (dive over, also over two things), Twist = 360 spin, Flip = front flip off the hands. Walls up to 1.7 m are vaulted from a sprint."},
	{"name": "Sprint up a wall", "pad": "RT, without LT", "kbm": "Shift, without right mouse", "fixed": true,
		"desc": "Sprint straight into a high wall. Hands grabs the edge, Jump kicks off, Flip = wall flip."},
	{"name": "Along a ledge", "pad": "Left stick left / right", "kbm": "A / D", "fixed": true,
		"desc": "While hanging: move sideways along the edge, also around corners. Sprint is faster, Jump climbs up, Slide lets go."},
	{"name": "Slide / Roll", "actions": [&"slide"], "pad": "B", "kbm": "Ctrl, C",
		"desc": "Slide (fast) or roll (slow). Pressed just before touchdown = roll landing. Drops from a ledge."},

	{"title": "Tricks  -  trick button + move direction"},
	{"name": "Flip", "actions": [&"flip"], "pad": "Y", "kbm": "F",
		"desc": "Flip in the move direction: forward = front flip, back = back flip, left / right = side flip, neutral = back flip. On the ground it jumps and flips in one press. HOLD to stay tucked (fast spin), RELEASE to open up and land."},
	{"name": "Twist", "pad": "LB + Left stick left / right", "kbm": "Q / E", "fixed": true,
		"desc": "Spin around the body axis while airborne. Combine with a flip and a tuck for bigger tricks."},
	{"name": "Tuck", "pad": "Hold Y  (or RT)", "kbm": "Hold F  (or Shift)", "fixed": true,
		"desc": "Keep Flip held to stay tucked and spin fast; release to open up, slow the rotation and land. Sprint in the air tucks too."},
	{"name": "Precision landing", "pad": "LT + stick released", "kbm": "Right mouse + no move keys", "fixed": true,
		"desc": "Hold Hands AND let go of the move direction at touchdown to stick the landing. Holding Hands while still moving keeps your speed, so vault lines flow."},
	{"name": "Roll landing", "actions": [&"slide"], "pad": "B", "kbm": "Ctrl, C",
		"desc": "Press Slide just before touchdown to roll out of a hard drop."},

	{"title": "Combat  -  works in every state"},
	{"name": "Blade", "actions": [&"blade"], "pad": "RB", "kbm": "Left mouse",
		"desc": "Blade strike: running, on a wall run, mid-flip."},
	{"name": "Drop attack", "pad": "RB / X while above an enemy", "kbm": "Left mouse / R while above", "fixed": true,
		"desc": "Only when you drop or jump from something higher than the enemy; a ring over his head shows it is ready. Blade = plunge, Kick = head stomp that springs you to the next one (higher with Jump), Kick during a flip = heel drop."},
	{"name": "Swing bar", "pad": "LT to grab, stick to pump, A / Y to let go", "kbm": "Right mouse, W / S, Space / F", "fixed": true,
		"desc": "Hold Hands near a bar to catch it. Push forward while swinging forward and back while swinging back to build height. Jump lets go, Flip lets go into a back flip."},
	{"name": "Kick", "actions": [&"kick"], "pad": "X", "kbm": "R, Middle mouse",
		"desc": "Run kick, dive kick in the air, kick-out in a flip, sweep in a slide."},
	{"name": "Weapon swap", "actions": [&"weapon_swap"], "pad": "D-pad Right", "kbm": "X",
		"desc": "Sword <-> knife."},
	{"name": "Lock-on", "actions": [&"lock_on"], "pad": "R3", "kbm": "Tab",
		"desc": "Lock the camera on the nearest enemy / recentre the camera."},

	{"title": "Practice & system"},
	{"name": "Marker set / go", "actions": [&"marker_set", &"marker_go"], "pad": "D-pad Down / D-pad Up", "kbm": "G / T",
		"desc": "Session marker: set it / teleport back to it."},
	{"name": "Slow motion", "actions": [&"slowmo"], "pad": "D-pad Left", "kbm": "V",
		"desc": "Toggle 0.4x practice slow motion."},
	{"name": "Respawn", "actions": [&"respawn"], "pad": "Back", "kbm": "Backspace",
		"desc": "Respawn at the spawn point."},
	{"name": "Controls", "actions": [&"help"], "pad": "L3", "kbm": "F1",
		"desc": "Show / hide this overlay."},
	{"name": "Pause", "actions": [&"pause"], "pad": "Start", "kbm": "Esc",
		"desc": "Pause menu (releases the mouse)."},
]


## Bind text of one row for `device` ("gamepad" or "kbm").
static func bind_text(row: Dictionary, device: StringName) -> String:
	var fallback: String = String(row.get("pad" if device == &"gamepad" else "kbm", ""))
	if bool(row.get("fixed", false)) or not row.has("actions"):
		return fallback
	var parts: PackedStringArray = []
	for action: StringName in row["actions"]:
		var s: String = UiKit.action_binds(action, device)
		if s.is_empty():
			return fallback  # action missing in this project: show the documented default
		parts.append(s)
	return " / ".join(parts)


## The table as Markdown (used to generate docs/CONTROLS.md).
static func to_markdown() -> String:
	var out: String = ""
	for row: Dictionary in ROWS:
		if row.has("title"):
			out += "\n### %s\n\n| Move | Gamepad | Keyboard / mouse | What it does |\n|---|---|---|---|\n" % String(row["title"])
			continue
		out += "| **%s** | %s | %s | %s |\n" % [
			String(row["name"]), String(row.get("pad", "")), String(row.get("kbm", "")),
			String(row.get("desc", ""))]
	return out
