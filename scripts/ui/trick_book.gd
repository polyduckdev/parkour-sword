extends Node
## Remembers what the player has landed: counts per trick, best line, a few totals. Listens to
## Player.trick_event and ComboMeter.line_finished, keeps everything in user://tricks.cfg and shows a
## small message when a trick is landed for the first time. Read by the phone menu (Tricks, Stats).

signal new_trick(trick: String)

const PATH: String = "user://tricks.cfg"
const SAVE_DELAY: float = 2.0
const SUFFIXES: PackedStringArray = [" - bail", " - sketchy", " to switch", " to precision", " to roll"]
const COUNTERS: PackedStringArray = ["landed", "clean", "bails", "streak", "best_streak"]

## Every trick with a name of its own: [name, how]. {action} = the button on the device in use,
## {fwd} {back} {left} {right} = move direction, {twist} = twist control.
## Names must be the texts Player.trick_event sends (tests/menu_test.gd compares with ComboMeter.WORTH).
const CATALOGUE: Array = [
	{"title": "Vaults", "rows": [
		["Speed vault", "{hands} at something hip-high, at a run"],
		["Step vault", "{hands} at something low, or slowly"],
		["Hurdle", "{hands} at a thin, low obstacle, at a sprint"],
		["Kong vault", "{hands} + {jump} at the obstacle"],
		["360 vault", "{hands} + {twist} at the obstacle"],
		["Flip vault", "{hands} + {flip} at the obstacle"],
		["High vault", "Sprint at a wall up to 1.7 m, hold {hands}"],
		["Box slide", "Keep {hands} held on a long surface"],
		["Vault up", "Let go of {hands} on top: he stands up"],
		["Step up", "Walk or jump against a low ledge"],
		["Climb up", "{hands} while standing at a ledge"],
		["Drop vault", "{hands} while standing at a drop"]]},
	{"title": "Walls & ledges", "rows": [
		["Wall run", "{sprint} + {jump} along a wall, hold {hands}"],
		["Wall kick-off", "{jump} during a wall run"],
		["Wall step", "{jump} in the air, close to a wall"],
		["Tic-tac", "{jump} off a wall you pass at an angle"],
		["Wall sprint", "{sprint} straight at a high wall, no {hands}"],
		["Wall flip", "{flip} while sprinting up a wall"],
		["Cat grab", "Jump at an edge, hold {hands}"],
		["Pop-up", "Jump at an edge just out of a climb: {hands}"]]},
	{"title": "Flips", "rows": [
		["Front flip", "{flip} + {fwd}"],
		["Back flip", "{flip} + {back}, or no direction"],
		["Side flip left", "{flip} + {left}"],
		["Side flip right", "{flip} + {right}"],
		["Double front flip", "Front flip from high up, keep {flip} held"],
		["Double back flip", "Back flip from high up, keep {flip} held"]]},
	{"title": "Twists", "rows": [
		["180 spin", "{twist} in a jump, half a turn"],
		["360 spin", "{twist} in a jump, a full turn"],
		["Barani", "Front flip + half a {twist}"],
		["Front full", "Front flip + a full {twist}"],
		["Rudi", "Front flip + one and a half {twist}"],
		["Front double full", "Front flip + two full turns"],
		["Back half", "Back flip + half a {twist}"],
		["Back full", "Back flip + a full {twist}"],
		["Back full and a half", "Back flip + one and a half turns"],
		["Double full", "Back flip + two full turns"],
		["Side half left", "Side flip left + half a {twist}"],
		["Side half right", "Side flip right + half a {twist}"],
		["Cork left", "Side flip left + a full {twist}"],
		["Cork right", "Side flip right + a full {twist}"]]},
	{"title": "Landings", "rows": [
		["Roll", "{slide} just before a hard landing"],
		["Precision", "{hands} and no direction at touchdown"]]},
	{"title": "Swing bar", "rows": [
		["Bar catch", "Hold {hands} near a bar"],
		["Lache", "{jump} while swinging forward"],
		["Flyaway", "{flip} while swinging"],
		["Giant", "Swing all the way round"],
		["Flip to bar", "Flyaway, then {hands} at the next bar"],
		["Bar kick", "{kick} while swinging at an enemy"]]},
	{"title": "Kicks", "rows": [
		["Kick", "{kick}"],
		["Roundhouse", "{kick}, {kick}"],
		["Spin kick", "{kick}, {kick}, {kick}"],
		["Running kick", "{kick} while running"],
		["Slide kick", "{kick} in a slide"],
		["Slide sweep", "Slide into an enemy's legs"],
		["Dive kick", "{kick} in the air"],
		["Flip kick", "{kick} in a flip"]]},
	{"title": "Blade", "rows": [
		["Full chain", "{blade} again and again, every strike hits"],
		["Air slash", "{blade} in the air"],
		["Slide slash", "{blade} in a slide"],
		["Wall-run slash", "{blade} on a wall run"],
		["Flip slash", "{blade} in a flip"],
		["Cleaver flip", "{blade} in a front flip"],
		["Back flip cut", "{blade} in a back flip"],
		["Windmill", "{blade} in a side flip"],
		["Cork slash", "{blade} in a flip with a {twist}"],
		["Lunge cut", "{blade} in a jump"],
		["Wall-kick slash", "{blade} right after a wall kick-off"],
		["Vault slash", "{blade} during a vault"],
		["Box slide slash", "{blade} during a box slide"],
		["Bar slash", "{blade} while swinging on a bar"],
		["Roll slash", "{blade} during a roll"],
		["Switch cut", "{blade} while running backwards"],
		["Spin slash", "{twist} on the ground, next to an enemy"],
		["Twist slash", "{twist} in the air, next to an enemy"]]},
	{"title": "Drop attacks", "rows": [
		["Death from above", "{blade} while above an enemy"],
		["Silent drop", "The same with the knife"],
		["Head stomp", "{kick} while above an enemy"],
		["Stomp chain", "{kick} above the next enemy, too"],
		["Heel drop", "{kick} in a flip above an enemy"]]},
]
const TOKENS: Dictionary = {
	"twist": ["LB + stick", "Q / E"], "fwd": ["stick up", "W"], "back": ["stick down", "S"],
	"left": ["stick left", "A"], "right": ["stick right", "D"]}

## Tests point this to a file of their own.
static var file_path: String = PATH

var tricks: Dictionary = {}          # name -> {landed, clean, bails, streak, best_streak}
var unread: PackedStringArray = []   # landed for the first time, not seen in the menu yet
var bails: int = 0
var best_line: int = 0
var best_line_names: PackedStringArray = []
var lines: int = 0
var top_speed: float = 0.0
var play_time: float = 0.0

var _known: Dictionary = {}
var _player: Node = null
var _dirty: bool = false
var _save_in: float = 0.0
var _layer: CanvasLayer = null
var _box: PanelContainer = null
var _text: Label = null
var _queue: PackedStringArray = []
var _shown_for: float = 0.0


func _ready() -> void:
	for group: Dictionary in CATALOGUE:
		for row: Array in group["rows"]:
			_known[row[0]] = row[1]
	load_book()
	_build_message()


func _exit_tree() -> void:
	if _dirty:
		save_book()


# ---------------------------------------------------------------------------------------
# Counting
# ---------------------------------------------------------------------------------------

## "Back flip to roll - sketchy" -> "Back flip"
static func base_name(text: String) -> String:
	var again: bool = true
	while again:
		again = false
		for s: String in SUFFIXES:
			if text.ends_with(s):
				text = text.trim_suffix(s)
				again = true
	return text


## Flips and spins are put together from parts, so there are more of them than the catalogue lists.
static func is_made_up(trick: String) -> bool:
	var t: String = trick.to_lower()
	return (" flip" in t and (t.begins_with("double") or t.begins_with("triple") or t.right(1).is_valid_int())) \
			or (t.ends_with(" spin") and t.trim_suffix(" spin").is_valid_int())


func is_trick(trick: String) -> bool:
	return _known.has(trick) or is_made_up(trick)


## quality: Player.Q_INFO 0, Q_CLEAN 1, Q_SKETCHY 2, Q_BAIL 3
func add(text: String, quality: int) -> void:
	if quality == 3:
		bails += 1
		_touch()
	var trick: String = base_name(text)
	if not is_trick(trick):
		return
	var t: Dictionary = entry(trick)
	if quality == 3:
		t["bails"] += 1
		t["streak"] = 0
	else:
		t["landed"] += 1
		if quality == 2:
			t["streak"] = 0
		else:
			t["clean"] += 1
			t["streak"] += 1
			t["best_streak"] = maxi(t["best_streak"], t["streak"])
		if t["landed"] == 1:
			unread.append(trick)
			_queue.append(trick)
			new_trick.emit(trick)
	tricks[trick] = t
	_touch()


func entry(trick: String) -> Dictionary:
	if tricks.has(trick):
		return tricks[trick]
	var t: Dictionary = {}
	for c: String in COUNTERS:
		t[c] = 0
	return t


func _on_line(total: int, names: Array) -> void:
	lines += 1
	if total > best_line:
		best_line = total
		best_line_names = PackedStringArray(names)
	_touch()


func mark_read() -> void:
	if not unread.is_empty():
		unread = []
		_touch()


func total_count() -> int:
	return _known.size()


## Landed tricks of the catalogue.
func found_count() -> int:
	return tricks.keys().filter(func(t: String) -> bool: return _known.has(t) and tricks[t]["landed"] > 0).size()


## Landed flips and spins that are not in the catalogue, best known first.
func extra_names() -> Array:
	var out: Array = tricks.keys().filter(func(t: String) -> bool: return not _known.has(t) and tricks[t]["landed"] > 0)
	out.sort_custom(func(a: String, b: String) -> bool: return tricks[a]["landed"] > tricks[b]["landed"])
	return out


func sum(counter: String) -> int:
	var n: int = 0
	for t: String in tricks:
		n += int(tricks[t][counter])
	return n


## The trick with the highest value of a counter, "" if there is none.
func top(counter: String) -> String:
	var best: String = ""
	for t: String in tricks:
		if tricks[t][counter] > 0 and (best == "" or tricks[t][counter] > tricks[best][counter]):
			best = t
	return best


## How a trick is done, with the buttons of `device`.
static func how(text: String, device: StringName) -> String:
	var pad: bool = device == &"gamepad"
	for token: String in TOKENS:
		text = text.replace("{%s}" % token, TOKENS[token][0 if pad else 1])
	for action: StringName in [&"jump", &"flip", &"hands", &"slide", &"sprint", &"blade", &"kick"]:
		if "{%s}" % action in text:
			text = text.replace("{%s}" % action, UiKit.action_binds(action, device).get_slice(",", 0))
	return text


# ---------------------------------------------------------------------------------------
# File
# ---------------------------------------------------------------------------------------

func _touch() -> void:
	if not _dirty:
		_save_in = SAVE_DELAY
	_dirty = true


func save_book() -> void:
	_dirty = false
	var cfg := ConfigFile.new()
	for key: String in ["bails", "best_line", "best_line_names", "lines", "top_speed", "play_time", "unread"]:
		cfg.set_value("total", key, get(key))
	for t: String in tricks:
		cfg.set_value("tricks", t, _pack(tricks[t]))
	# first a second file: a crash while writing must not cost the old one
	var tmp: String = file_path + ".new"
	if cfg.save(tmp) != OK or DirAccess.rename_absolute(ProjectSettings.globalize_path(tmp), ProjectSettings.globalize_path(file_path)) != OK:
		push_warning("TrickBook: could not save %s" % file_path)


func load_book() -> void:
	var cfg := ConfigFile.new()
	if not FileAccess.file_exists(file_path) or cfg.load(file_path) != OK:
		return
	for key: String in ["bails", "best_line", "lines", "top_speed", "play_time"]:
		var v: Variant = cfg.get_value("total", key, 0)
		if (v is int or v is float) and is_finite(v) and v >= 0:
			set(key, v)
	for key: String in ["best_line_names", "unread"]:
		var v: Variant = cfg.get_value("total", key, PackedStringArray())
		if v is PackedStringArray:
			set(key, v)
	if not cfg.has_section("tricks"):
		return
	for t: String in cfg.get_section_keys("tricks"):
		var v: Variant = cfg.get_value("tricks", t)
		if not is_trick(t) or not v is PackedInt32Array or v.size() != COUNTERS.size():
			continue
		tricks[t] = {}
		for i: int in COUNTERS.size():
			tricks[t][COUNTERS[i]] = maxi(v[i], 0)


static func _pack(t: Dictionary) -> PackedInt32Array:
	var out: PackedInt32Array = []
	for c: String in COUNTERS:
		out.append(t[c])
	return out


# ---------------------------------------------------------------------------------------
# Per frame, message
# ---------------------------------------------------------------------------------------

func _process(dt: float) -> void:
	if _player == null or not is_instance_valid(_player):
		_player = get_tree().get_first_node_in_group(&"player")
		if _player != null and _player.has_signal(&"trick_event"):
			_player.connect(&"trick_event", add)
	for n: Node in get_tree().get_nodes_in_group(&"hud"):
		if n is ComboMeter and not n.is_connected(&"line_finished", _on_line):
			n.connect(&"line_finished", _on_line)
			(n as ComboMeter).best = maxi((n as ComboMeter).best, best_line)
	if not get_tree().paused:
		play_time += dt / maxf(Engine.time_scale, 0.05)
		# falls do not count as running
		if UiKit.prop(_player, &"state_name", &"") == &"ground":
			var v: float = UiKit.prop(_player, &"hspeed", 0.0)
			if is_finite(v) and v > top_speed + 0.05:
				top_speed = v
				_touch()
	if _dirty:
		_save_in -= dt
		if _save_in <= 0.0:
			save_book()
	_update_message(dt)


func _build_message() -> void:
	_layer = CanvasLayer.new()
	_layer.layer = 6
	_layer.add_to_group(&"hud")  # hidden while the menu is open
	add_child(_layer)
	_box = PanelContainer.new()
	_box.theme = UiKit.theme()
	_box.add_theme_stylebox_override(&"panel", UiKit.box(Color(0.03, 0.05, 0.12, 0.88), 10, 14, Color(UiKit.ACCENT, 0.7), 2))
	_box.set_anchors_preset(Control.PRESET_CENTER_RIGHT)
	_box.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	_box.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_box.visible = false
	_layer.add_child(_box)
	var h := HBoxContainer.new()
	h.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_box.add_child(h)
	var icon := preload("res://scripts/ui/phone_icon.gd").new()
	icon.kind = &"message"
	icon.custom_minimum_size = Vector2(34, 34)
	icon.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	h.add_child(icon)
	var v := VBoxContainer.new()
	v.add_theme_constant_override(&"separation", 0)
	h.add_child(v)
	v.add_child(UiKit.label("New trick", 17, UiKit.ACCENT, true))
	_text = UiKit.label("", 24, UiKit.TEXT, true)
	v.add_child(_text)


func _update_message(dt: float) -> void:
	if get_tree().paused:
		return
	if _shown_for > 0.0:
		_shown_for -= dt / maxf(Engine.time_scale, 0.05)
		_box.modulate.a = clampf(_shown_for / 0.25, 0.0, 1.0)
		_box.visible = _shown_for > 0.0
	elif not _queue.is_empty():
		# several at once (the first minutes of a new player) share one message
		_text.text = _queue[0] if _queue.size() == 1 else "%s  +%d" % [_queue[-1], _queue.size() - 1]
		_queue.clear()
		_shown_for = 2.4
		_box.modulate.a = 1.0
		_box.visible = true
		_box.reset_size()
		var w: float = _layer.get_viewport().get_visible_rect().size.x
		_box.position = Vector2(w - _box.size.x - 24.0, _layer.get_viewport().get_visible_rect().size.y * 0.35 - _box.size.y)  # above the trick log
