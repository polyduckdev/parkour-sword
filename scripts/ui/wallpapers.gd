extends Node
## Custom wallpapers for the phone: finds the pictures, loads them on a worker thread and hands the
## finished texture to the phone menu.
##
## Folders: `wallpapers` next to the game's .exe (in the editor res://wallpapers) and
## user://wallpapers. The files are read at runtime, never through the import system, so players can
## add pictures to the finished game. Anything that can not be read ends in the default wallpaper.

## The requested wallpaper is ready. `texture` = null: default background. `scrim` = how dark the
## layer between picture and text has to be (0..1). `problem` = text for the player, "" if fine.
signal loaded(texture: Texture2D, scrim: float, problem: String)

const SCREEN: Vector2i = Vector2i(600, 800)
const EXTENSIONS: PackedStringArray = ["png", "jpg", "jpeg", "webp", "bmp"]
const MAX_BYTES: int = 100 * 1024 * 1024
## More than any phone camera takes; an unpacked picture of this size needs about 500 MB for a moment.
const MAX_PIXELS: int = 120 * 1000 * 1000
const MAX_SIDE: int = 16384  # limit of Image
const CACHE_SIZE: int = 6

const README: String = """PHONE WALLPAPERS
================
Put your own pictures into this folder (png, jpg, jpeg, webp or bmp).
In the game open  Settings > Phone wallpaper  and choose one with left / right.
The list is read again every time the settings are opened, so the game can keep running.
Pictures are cropped to the phone's screen (3:4, 600 x 800). Upright pictures work best.


HANDY-HINTERGRÜNDE
==================
Lege eigene Bilder in diesen Ordner (png, jpg, jpeg, webp oder bmp).
Im Spiel  Settings > Phone wallpaper  öffnen und mit links / rechts ein Bild auswählen.
Die Liste wird bei jedem Öffnen der Einstellungen neu gelesen, das Spiel kann also weiterlaufen.
Bilder werden auf den Handybildschirm zugeschnitten (3:4, 600 x 800). Hochformat passt am besten.
"""

## Tests put their own folders here.
static var folders_override: PackedStringArray = []
static var _paths: Dictionary = {}   # file name -> full path
static var _names: PackedStringArray = []
static var _scanned: bool = false

var _cache: Dictionary = {}          # cache key -> result of _load_picture
var _wanted: String = ""             # file name asked for last
var _task: int = -1
var _task_key: String = ""


# ---------------------------------------------------------------------------------------
# Folders and files
# ---------------------------------------------------------------------------------------

static func game_folder() -> String:
	if OS.has_feature("editor"):
		return ProjectSettings.globalize_path("res://wallpapers")
	return OS.get_executable_path().get_base_dir().path_join("wallpapers")


static func user_folder() -> String:
	return ProjectSettings.globalize_path("user://wallpapers")


static func folders() -> PackedStringArray:
	return folders_override if not folders_override.is_empty() else PackedStringArray([game_folder(), user_folder()])


## Creates the folder with its readme next to the game, or in the user folder if that place can not
## be written to. Returns the folder that exists now ("" if none could be made).
static func ensure_folder() -> String:
	for dir: String in folders():
		if DirAccess.dir_exists_absolute(dir) or _create_folder(dir):
			return dir
	return ""


static func _create_folder(dir: String) -> bool:
	if DirAccess.make_dir_recursive_absolute(dir) != OK:
		return false
	var f: FileAccess = FileAccess.open(dir.path_join("README.txt"), FileAccess.WRITE)
	if f == null:
		return false
	f.store_string(README.replace("\n", "\r\n"))
	f.close()
	if OS.has_feature("editor"):
		# keeps Godot from importing the pictures into the project
		var ignore: FileAccess = FileAccess.open(dir.path_join(".gdignore"), FileAccess.WRITE)
		if ignore != null:
			ignore.close()
	return true


## Reads the folders again. The first folder wins if both hold a file of the same name.
static func rescan() -> void:
	_scanned = true
	_paths.clear()
	for dir: String in folders():
		if not DirAccess.dir_exists_absolute(dir):
			continue
		for file: String in DirAccess.get_files_at(dir):
			if file.begins_with(".") or not file.get_extension().to_lower() in EXTENSIONS or _paths.has(file):
				continue
			_paths[file] = dir.path_join(file)
	var sorted: Array = _paths.keys()
	sorted.sort_custom(func(a: String, b: String) -> bool: return a.naturalnocasecmp_to(b) < 0)
	_names = PackedStringArray(sorted)


static func names() -> PackedStringArray:
	if not _scanned:
		rescan()
	return _names


static func path_of(file: String) -> String:
	names()
	return _paths.get(file, "")


# ---------------------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------------------

## Asks for a wallpaper by file name ("" = default); the answer comes with `loaded`. Only the last
## request counts, and only one picture is unpacked at a time.
func request(file: String) -> void:
	_wanted = file
	_next()


func is_busy() -> bool:
	return _task != -1


func _next() -> void:
	if _task != -1:
		return  # _process continues with the newest request
	if _wanted == "":
		loaded.emit(null, 0.0, "")
		return
	var path: String = path_of(_wanted)
	if path == "" or not FileAccess.file_exists(path):
		loaded.emit(null, 0.0, "")  # file is gone: default, the choice itself is kept
		return
	var key: String = "%s|%d" % [path, FileAccess.get_modified_time(path)]
	if _cache.has(key):
		var r: Dictionary = _cache[key]
		loaded.emit(r["texture"], r["scrim"], r["problem"])
		return
	_task_key = key
	_result = {}
	_task = WorkerThreadPool.add_task(_work.bind(path), false, "phone wallpaper")
	set_process(true)


var _result: Dictionary = {}


func _work(path: String) -> void:
	_result = _load_picture(path)


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	set_process(_task != -1)


func _process(_delta: float) -> void:
	if _task == -1:
		set_process(false)
		return
	if not WorkerThreadPool.is_task_completed(_task):
		return
	_finish_task()
	var img: Image = _result.get("image")
	_cache[_task_key] = {"texture": ImageTexture.create_from_image(img) if img != null else null,
			"scrim": _result.get("scrim", 0.0), "problem": _result.get("problem", "")}
	_result = {}
	if _cache.size() > CACHE_SIZE:
		_cache.erase(_cache.keys()[0])
	_next()  # now in the cache, or the player has already moved on


func _exit_tree() -> void:
	_finish_task()


func _finish_task() -> void:
	if _task != -1:
		WorkerThreadPool.wait_for_task_completion(_task)
		_task = -1


## Runs on a worker thread: picture file -> {image (600 x 800) or null, scrim, problem}.
static func _load_picture(path: String) -> Dictionary:
	var bad: Dictionary = {"image": null, "scrim": 0.0, "problem": "This picture can not be read."}
	var head: Dictionary = read_header(path)
	if head.is_empty():
		return bad
	var w: int = head["width"]
	var h: int = head["height"]
	if w < 1 or h < 1:
		return bad
	if int(head["bytes"]) > MAX_BYTES or w > MAX_SIDE or h > MAX_SIDE or w * h > MAX_PIXELS:
		bad["problem"] = "This picture is too large."
		return bad
	var img: Image = null
	var ext: String = path.get_extension().to_lower()
	if String(head["type"]) == ("jpg" if ext == "jpeg" else ext):
		img = Image.load_from_file(path)
	else:
		# wrong ending, e.g. a jpg saved as .png
		img = Image.new()
		var data: PackedByteArray = FileAccess.get_file_as_bytes(path)
		match String(head["type"]):
			"png": img.load_png_from_buffer(data)
			"jpg": img.load_jpg_from_buffer(data)
			"webp": img.load_webp_from_buffer(data)
			"bmp": img.load_bmp_from_buffer(data)
	if img == null or img.is_empty():
		return bad
	img.clear_mipmaps()
	img.convert(Image.FORMAT_RGBA8 if img.detect_alpha() != Image.ALPHA_NONE else Image.FORMAT_RGB8)
	# crop to the shape of the screen (orientation 5..8 = stored lying on its side)
	var turn: int = head.get("orientation", 1)
	var shape: Vector2i = Vector2i(SCREEN.y, SCREEN.x) if turn >= 5 else SCREEN
	var size: Vector2i = img.get_size()
	var f: float = minf(float(size.x) / shape.x, float(size.y) / shape.y)
	var crop: Vector2i = Vector2i(Vector2(shape) * f).clamp(Vector2i.ONE, size)
	if crop != size:
		img = img.get_region(Rect2i((size - crop) / 2, crop))
	while img.get_width() >= shape.x * 2 and img.get_height() >= shape.y * 2:
		img.shrink_x2()  # fast and smooth for the big steps
	if img.get_size() != shape:
		img.resize(shape.x, shape.y, Image.INTERPOLATE_LANCZOS if img.get_width() > shape.x else Image.INTERPOLATE_CUBIC)
	_turn_upright(img, turn)
	return {"image": img, "scrim": _scrim_for(img), "problem": ""}


## Cameras store photos as the sensor sees them and only note how to hold them (EXIF).
static func _turn_upright(img: Image, orientation: int) -> void:
	match orientation:
		2: img.flip_x()
		3: img.rotate_180()
		4: img.flip_y()
		5:
			img.rotate_90(CLOCKWISE)
			img.flip_x()
		6: img.rotate_90(CLOCKWISE)
		7:
			img.rotate_90(COUNTERCLOCKWISE)
			img.flip_x()
		8: img.rotate_90(COUNTERCLOCKWISE)


## Dark pictures stay almost untouched, bright ones are darkened until light text is readable on
## their brightest parts.
static func _scrim_for(img: Image) -> float:
	var small: Image = img.duplicate()
	small.resize(12, 16, Image.INTERPOLATE_TRILINEAR)
	var levels: PackedFloat32Array = []
	for y: int in 16:
		for x: int in 12:
			var c: Color = small.get_pixel(x, y)
			levels.append(maxf(c.get_luminance(), maxf(c.g, maxf(c.r, c.b) * 0.7)) * c.a)
	levels.sort()
	var bright: float = levels[int(levels.size() * 0.95)]
	return clampf(1.0 - 0.36 / maxf(bright, 0.01), 0.15, 0.66)


## Type and size from the first bytes of the file, without unpacking it. {} = not a picture.
## Keys: type ("png", "jpg", "webp", "bmp"), width, height, bytes, orientation (jpg only).
static func read_header(path: String) -> Dictionary:
	var f: FileAccess = FileAccess.open(path, FileAccess.READ)
	if f == null or f.get_length() < 26:
		return {}
	var b: PackedByteArray = f.get_buffer(32)
	b.resize(32)
	var out: Dictionary = {"bytes": f.get_length()}
	if b.slice(0, 8) == PackedByteArray([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]):
		out.merge({"type": "png", "width": _be(b, 16, 4), "height": _be(b, 20, 4)})
	elif b[0] == 0x42 and b[1] == 0x4D:
		out.merge({"type": "bmp", "width": absi(b.decode_s32(18)), "height": absi(b.decode_s32(22))})
	elif b.slice(0, 4).get_string_from_ascii() == "RIFF" and b.slice(8, 12).get_string_from_ascii() == "WEBP":
		out["type"] = "webp"
		match b.slice(12, 16).get_string_from_ascii():
			"VP8 ": out.merge({"width": b.decode_u16(26) & 0x3FFF, "height": b.decode_u16(28) & 0x3FFF})
			"VP8L":
				var bits: int = b.decode_u32(21)
				out.merge({"width": (bits & 0x3FFF) + 1, "height": ((bits >> 14) & 0x3FFF) + 1})
			"VP8X": out.merge({"width": (b.decode_u32(24) & 0xFFFFFF) + 1, "height": ((b.decode_u32(26) >> 8) & 0xFFFFFF) + 1})
			_: return {}
	elif b[0] == 0xFF and b[1] == 0xD8:
		out["type"] = "jpg"
		if not _read_jpg(f, out):
			return {}
	else:
		return {}
	return out


static func _read_jpg(f: FileAccess, out: Dictionary) -> bool:
	f.seek(2)
	for i: int in 500:
		var m: PackedByteArray = f.get_buffer(4)
		if m.size() < 4 or m[0] != 0xFF:
			return false
		if m[1] == 0xFF:  # fill byte
			f.seek(f.get_position() - 3)
			continue
		var next: int = f.get_position() - 2 + _be(m, 2, 2)
		if m[1] == 0xE1:
			out["orientation"] = _exif_orientation(f.get_buffer(mini(_be(m, 2, 2) - 2, 4096)))
		elif m[1] >= 0xC0 and m[1] <= 0xCF and not m[1] in [0xC4, 0xC8, 0xCC]:
			var s: PackedByteArray = f.get_buffer(5)
			if s.size() < 5:
				return false
			out["height"] = _be(s, 1, 2)
			out["width"] = _be(s, 3, 2)
			return true
		elif m[1] == 0xDA or m[1] == 0xD9:
			return false
		f.seek(next)
	return false


static func _exif_orientation(d: PackedByteArray) -> int:
	if d.size() < 22 or d.slice(0, 4).get_string_from_ascii() != "Exif":
		return 1
	var little: bool = d[6] == 0x49
	var ifd: int = 6 + _num(d, 10, 4, little)
	for i: int in _num(d, ifd, 2, little):
		var at: int = ifd + 2 + i * 12
		if at + 12 > d.size():
			break
		if _num(d, at, 2, little) == 0x0112:
			var v: int = _num(d, at + 8, 2, little)
			return v if v >= 1 and v <= 8 else 1
	return 1


static func _be(d: PackedByteArray, at: int, count: int) -> int:
	return _num(d, at, count, false)


static func _num(d: PackedByteArray, at: int, count: int, little: bool) -> int:
	var v: int = 0
	if at < 0 or at + count > d.size():
		return 0
	for i: int in count:
		v = (v << 8) | d[at + (count - 1 - i if little else i)]
	return v
