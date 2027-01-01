class_name ComboMeter
extends CanvasLayer
## Chains tricks into a line, like in a skate game: every clean move within the time window adds to it,
## different moves are worth more than repeating one, sketchy landings cost time, a bail ends the line.

## A line of two or more tricks was finished without a bail.
signal line_finished(total: int, tricks: Array)

const WINDOW := 3.2
const MAX_NAMES := 5
const WORTH := {
	"Speed vault": 100, "Kong vault": 180, "Vault up": 80, "Step vault": 40, "Drop vault": 40, "Step up": 30, "Hurdle": 90, "Box slide": 130, "High vault": 200, "360 vault": 260, "Flip vault": 300, "Wall sprint": 120, "Wall flip": 250, "Pop-up": 90, "Cat grab": 60, "Bar catch": 60, "Flip to bar": 500, "Lache": 180, "Giant": 250, "Bar kick": 260, "Wall step": 90,
	"Tic-tac": 120, "Wall run": 150, "Wall kick-off": 140, "Roll": 80, "Precision": 120, "Slide sweep": 200, "Kick": 80,
	"Running kick": 120, "Roundhouse": 110, "Spin kick": 180, "Slide kick": 180, "Dive kick": 220, "Flip kick": 400, "Flip slash": 420, "Cleaver flip": 450, "Back flip cut": 450, "Windmill": 450, "Cork slash": 600, "Lunge cut": 180, "Wall-kick slash": 340, "Vault slash": 280, "Box slide slash": 260, "Bar slash": 340, "Roll slash": 220, "Switch cut": 300, "Full chain": 400, "Spin slash": 200, "Twist slash": 380, "Air slash": 180,
	"Death from above": 600, "Silent drop": 650, "Heel drop": 550, "Head stomp": 350, "Stomp chain": 500,
	"Wall-run slash": 320, "Slide slash": 200,
}
var points := 0
var best := 0
var names: Array[String] = []
var _left := 0.0
var _show := 0.0
var _player: Player
var _title: Label
var _sub: Label
var _bar: ColorRect


func _ready() -> void:
	add_to_group(&"hud")
	layer = 6
	var box := VBoxContainer.new()
	box.set_anchors_and_offsets_preset(Control.PRESET_CENTER_TOP)
	box.grow_horizontal = Control.GROW_DIRECTION_BOTH
	box.position.y = 46
	box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(box)
	_title = _label(box, 40)
	_sub = _label(box, 20)
	_bar = ColorRect.new()
	_bar.custom_minimum_size = Vector2(0, 4)
	_bar.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	_bar.color = Color(0.25, 0.77, 1.0)
	box.add_child(_bar)
	box.modulate.a = 0.0
	box.visible = false                # no score display on screen; the best line only shows in the phone's stats


func _label(parent: Control, size: int) -> Label:
	var l := Label.new()
	l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	l.add_theme_font_size_override(&"font_size", size)
	l.add_theme_color_override(&"font_outline_color", Color(0.03, 0.05, 0.08, 0.85))
	l.add_theme_constant_override(&"outline_size", 7)
	parent.add_child(l)
	return l


func multiplier() -> int:
	var kinds := {}
	for n in names:
		kinds[n] = true
	return maxi(kinds.size(), 1)


func add_trick(text: String, quality: int) -> void:
	if quality == Player.Q_BAIL:
		_finish(false)
		return
	var key := text.trim_suffix(" - sketchy").trim_suffix(" to roll").trim_suffix(" to precision")
	var flip := key.contains("lip") or key in ["Barani", "Rudi"] or key.contains("full") or key.contains("half") or key.contains("Cork")
	if not WORTH.has(key) and not flip and not key.ends_with("spin"):
		return
	var worth: int = WORTH.get(key, 300 if flip else 80)
	if flip and not WORTH.has(key):
		if key.begins_with("Double") or key.contains("full") or key.contains("Cork") or key == "Rudi": worth = 600
		elif key.begins_with("Triple"): worth = 1200
	if quality == Player.Q_SKETCHY:
		worth /= 2
	if text.ends_with("to roll") or text.ends_with("to precision"):
		worth += 100
	# repeating the same move is worth less every time
	worth = int(worth / float(1 + names.count(key)))
	points += worth
	names.append(key)
	_left = WINDOW * (0.6 if quality == Player.Q_SKETCHY else 1.0)
	_show = 1.0
	_refresh()


func _refresh() -> void:
	_title.text = "%d  x%d" % [points, multiplier()]
	var last := names.slice(maxi(names.size() - MAX_NAMES, 0))
	_sub.text = ("... + " if names.size() > MAX_NAMES else "") + " + ".join(last)


func _finish(ok: bool) -> void:
	if names.is_empty():
		return
	var total := points * multiplier()
	if ok and names.size() > 1:
		_title.text = "%d" % total
		_sub.text = "New best line!" if total > best else "Line of %d" % names.size()
		best = maxi(best, total)
		line_finished.emit(total, names.duplicate())
		_show = 2.0
	elif not ok:
		_title.text = "Line lost"
		_sub.text = ""
		_show = 1.4
	else:
		_show = 0.0
	points = 0
	names.clear()
	_left = 0.0


func _process(dt: float) -> void:
	if _player == null or not is_instance_valid(_player):
		_player = get_tree().get_first_node_in_group(&"player") as Player
		if _player == null:
			return
		_player.trick_event.connect(add_trick)
		_player.respawned.connect(func() -> void: _finish(false))
	if _left > 0.0:
		# the clock runs only on the ground: nobody loses a line in mid-air
		if _player.state in [Player.St.GROUND, Player.St.HANG, Player.St.SWING]:
			_left -= dt
		if _left <= 0.0:
			_finish(true)
	elif _show > 0.0:
		_show -= dt
	var box := _title.get_parent() as Control
	box.modulate.a = move_toward(box.modulate.a, 1.0 if _show > 0.0 else 0.0, dt * 5.0)
	_bar.custom_minimum_size.x = 220.0 * clampf(_left / WINDOW, 0.0, 1.0)
