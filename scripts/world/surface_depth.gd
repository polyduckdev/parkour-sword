extends Node
## Autoload "SurfaceDepth": gives every world surface its real material (relief, fine detail layer, wear).
## The models only carry flat colours; their materials are found by name in surfaces.json, which
## blender/surface_tex.py writes together with the textures. Materials with the same name are shared.

const LIST := "res://assets/textures/surfaces.json"
## Sets of the skyscraper level and of its props. Their materials (*.tres or glTF) keep their own textures, colour and scale;
## the set is recognised by the file name of the texture, so new materials need no entry anywhere.
const LIST_TOWER := "res://assets/textures/surfaces_tower.json"
const LIST_ROOF := "res://assets/textures/roof/sets.json"
const ROOF_DIR := "res://assets/textures/roof/"
## set -> [fine layer, its strength, edge-free colour variation]. Sets that are missing here or that have no height map
## (fences, plants, sheets of small parts) stay ordinary materials.
const FINE := {
	"tw_gravel": ["rock", 0.5, 0.6], "tw_bitumen": ["grit", 0.9, 0.8], "tw_panel": ["grit", 0.8, 0.7], "tw_paver": ["grit", 0.8, 0.7],
	"tw_deck": ["fibre", 0.8, 0.5], "tw_render": ["grit", 0.7, 0.6], "tw_sheet": ["steel", 0.5, 0.25], "tw_louver": ["grit", 0.15, 0.3],
	"tw_cassette": ["grit", 0.15, 0.35],
	"rt_galv": ["steel", 0.6, 0.3], "rt_paint": ["grit", 0.2, 0.3], "rt_rusty": ["rock", 0.5, 0.5], "rt_wood": ["fibre", 0.8, 0.4],
	"rt_brick": ["grit", 0.8, 0.5], "rt_concrete": ["grit", 0.8, 0.6], "rt_sack": ["", 0.0, 0.3], "rt_soil": ["rock", 0.5, 0.4],
	"rt_plastic": ["grit", 0.15, 0.2], "rt_insul": ["steel", 0.4, 0.2], "rt_tarp": ["weave", 0.35, 0.3], "rt_solar": ["", 0.0, 0.0],
}
const DIR := "res://assets/textures/world/"
const DETAIL_DIR := "res://assets/textures/detail/"
const SHADERS: Array[Shader] = [
	preload("res://assets/shaders/surface_low.gdshader"),
	preload("res://assets/shaders/surface_medium.gdshader"),
	preload("res://assets/shaders/surface_high.gdshader"),
]
const MIN_LAYERS := 8
const MAX_LAYERS := 28
var _info := {}
var _enabled := true
var _min_layers := MIN_LAYERS
var _max_layers := MAX_LAYERS
var _shared := {}


func _enter_tree() -> void:
	if FileAccess.file_exists(LIST):
		var j: Variant = JSON.parse_string(FileAccess.get_file_as_string(LIST))
		if j is Dictionary:
			_info = j
	_add_sets(LIST_TOWER, DIR)
	_add_sets(LIST_ROOF, ROOF_DIR)
	get_tree().node_added.connect(_on_node)


func _add_sets(list: String, dir: String) -> void:
	if not FileAccess.file_exists(list) or not _info.has("sets"):
		return
	var j: Variant = JSON.parse_string(FileAccess.get_file_as_string(list))
	if not j is Dictionary:
		return
	var sets: Dictionary = j.get("sets", j)
	for k: String in sets:
		if not FINE.has(k):
			continue
		var s: Dictionary = sets[k]
		var height := dir + k + "_height.png"
		if ResourceLoader.exists(height):
			_info.sets[k] = {"tile": s.get("tile", [s.get("uv_m", 1.0), s.get("uv_y", 1.0)]), "depth": s.get("depth", s.get("depth_m", 0.0)), "height": height}


## Called by Graphics; also changes the materials that are already in the scene.
## Off = flat, below MAX_LAYERS = relief only, from MAX_LAYERS on the relief also shadows itself.
func set_quality(enabled: bool, min_layers: int, max_layers: int) -> void:
	_enabled = enabled
	_min_layers = min_layers
	_max_layers = max_layers
	for m: ShaderMaterial in _shared.values():
		_apply_quality(m)


## 0 = flat, 1 = relief, 2 = relief with its own shadows
func level() -> int:
	return 0 if not _enabled else (1 if _max_layers < MAX_LAYERS else 2)


func _apply_quality(m: ShaderMaterial) -> void:
	m.shader = SHADERS[level()]
	m.set_shader_parameter(&"min_steps", float(_min_layers))
	m.set_shader_parameter(&"max_steps", float(_max_layers))
	m.set_shader_parameter(&"shadow_steps", 7.0 if _max_layers <= MAX_LAYERS else 14.0)
	m.set_shader_parameter(&"relief_distance", 9.0 if level() == 1 else (12.0 if _max_layers <= MAX_LAYERS else 18.0))


func _on_node(n: Node) -> void:
	if n is MeshInstance3D:
		_apply(n)


func _apply(mi: MeshInstance3D) -> void:
	if mi.mesh == null or not (mi.mesh is ArrayMesh) or not _info.has("materials"):
		return
	for i in mi.mesh.get_surface_count():
		var m := mi.mesh.surface_get_material(i) as BaseMaterial3D
		if m == null or mi.get_surface_override_material(i) != null:
			continue
		var made := material_for(m)
		if made != null:
			mi.set_surface_override_material(i, made)


## The finished material for `m`, or null if it should stay as it is.
func material_for(m: BaseMaterial3D) -> ShaderMaterial:
	if _info.materials.has(m.resource_name):
		if not _shared.has(m.resource_name):
			_shared[m.resource_name] = _build(m, _info.materials[m.resource_name])
		return _shared[m.resource_name]
	var set_name := _set_of(m)
	if set_name == "":
		return null
	# the same colour on the same texture is the same material, whatever file it comes from
	var key := "%s %s %s %s %.2f %.2f %.2f" % [set_name, m.vertex_color_use_as_albedo, m.albedo_color, m.uv1_scale, m.roughness, m.metallic, m.normal_scale]
	if not _shared.has(key):
		_shared[key] = _convert(m, set_name)
	return _shared[key]


func _set_of(m: BaseMaterial3D) -> String:
	if m.normal_texture == null or m.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED or m.emission_enabled \
			or m.cull_mode != BaseMaterial3D.CULL_BACK or m.uv1_triplanar \
			or m.resource_name.begins_with("tw_city"):
		return ""
	var s := m.normal_texture.resource_path.get_file().get_slice("_normal", 0)
	return s if _info.sets.has(s) and FINE.has(s) else ""


## Takes over textures, colour and scale of an ordinary material.
func _convert(src: BaseMaterial3D, set_name: String) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.resource_name = src.resource_name
	var tex: Dictionary = _info.sets[set_name]
	var fine: Array = FINE[set_name]
	var orm: Texture2D = src.orm_texture if src is ORMMaterial3D else src.roughness_texture
	var size := Vector2(tex.tile[0], tex.tile[1])
	m.set_shader_parameter(&"color_map", src.albedo_texture)
	m.set_shader_parameter(&"normal_map", src.normal_texture)
	m.set_shader_parameter(&"orm_map", orm)
	m.set_shader_parameter(&"height_map", load(tex.height))
	m.set_shader_parameter(&"macro_map", load(DIR + "macro.png"))
	var c := src.albedo_color.srgb_to_linear()
	m.set_shader_parameter(&"tint", Vector3(c.r, c.g, c.b))
	m.set_shader_parameter(&"vertex_tint", 1.0 if src.vertex_color_use_as_albedo else 0.0)
	m.set_shader_parameter(&"rough_metal", Vector2(1.0, 1.0) if src is ORMMaterial3D else Vector2(src.roughness, src.metallic))
	m.set_shader_parameter(&"normal_scale", src.normal_scale)
	m.set_shader_parameter(&"uv_metres", size * Vector2(src.uv1_scale.x, src.uv1_scale.y))
	m.set_shader_parameter(&"tile", size)
	m.set_shader_parameter(&"depth", float(tex.depth))
	m.set_shader_parameter(&"ground_dirt", 0.0)
	m.set_shader_parameter(&"macro_strength", fine[2])
	_set_detail(m, fine[0], fine[1])
	_apply_quality(m)
	return m


func _set_detail(m: ShaderMaterial, detail: String, strength: float) -> void:
	if detail == "":
		m.set_shader_parameter(&"detail_strength", 0.0)
		return
	var d: Dictionary = _info.details[detail]
	m.set_shader_parameter(&"detail_map", load("%s%s.png" % [DETAIL_DIR, detail]))
	m.set_shader_parameter(&"detail_tile", float(d.tile))
	m.set_shader_parameter(&"detail_variance", float(d.variance))
	m.set_shader_parameter(&"detail_strength", strength)


func _build(src: StandardMaterial3D, info: Dictionary) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.resource_name = src.resource_name
	var tex: Dictionary = _info.sets[info.set]
	for k: String in ["color", "normal", "orm"]:
		m.set_shader_parameter(k + "_map", load("%s%s_%s.png" % [DIR, info.set, k]))
	m.set_shader_parameter(&"height_map", load("%s%s_height.png" % [DIR, info.set]))
	m.set_shader_parameter(&"macro_map", load(DIR + "macro.png"))
	var t := float(info.get("tint", 1.0))
	var c := src.albedo_color.srgb_to_linear()
	m.set_shader_parameter(&"tint", Vector3(c.r, c.g, c.b) * t)
	m.set_shader_parameter(&"mean_color", Vector3(tex.mean[0], tex.mean[1], tex.mean[2]))
	var uv: Variant = info.uv
	m.set_shader_parameter(&"uv_metres", Vector2(uv[0], uv[1]) if uv is Array else Vector2(uv, uv))
	m.set_shader_parameter(&"tile", Vector2(tex.tile[0], tex.tile[1]))
	m.set_shader_parameter(&"depth", float(tex.depth) * float(info.get("depth", 1.0)))
	m.set_shader_parameter(&"paint", float(info.get("paint", 0.0)))
	m.set_shader_parameter(&"edge_wear", float(info.get("edge", 0.0)))
	m.set_shader_parameter(&"grid", int(info.get("grid", 0)))
	m.set_shader_parameter(&"macro_strength", float(info.get("macro", 1.0)))
	m.set_shader_parameter(&"ground_dirt", float(info.get("dirt", 0.35)))
	_set_detail(m, info.get("detail", ""), float(info.get("detail_strength", 0.8)))
	_apply_quality(m)
	return m
