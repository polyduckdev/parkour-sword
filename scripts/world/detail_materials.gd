class_name DetailMaterials
## Fine detail for characters and weapons: DetailMaterials.apply_to(model) replaces the plain glTF materials of a model by
## assets/shaders/detail_model.gdshader, which adds weave, leather grain or ground steel in its real size on top of the
## model's own textures. Works for any model; what a material is made of is read from its name (KIND).
## Call it once after the model was created (also after meshes were exchanged). Calling it again is harmless.

const SHADER := preload("res://assets/shaders/detail_model.gdshader")
const SHADER_DOUBLE := preload("res://assets/shaders/detail_model_double.gdshader")
const DIR := "res://assets/textures/detail/"
const LIST := "res://assets/textures/surfaces.json"
## part of the material name (lower case) -> fine layer, its strength, relief of the model's own normal map.
## The first match counts. "" = leave the material alone. Names that match nothing: cloth on a character (the mesh has a
## skeleton), leather on anything else.
const KIND: Array[Array] = [
	["hair", "", 0.0, 1.0], ["beard", "", 0.0, 1.0], ["brow", "", 0.0, 1.0], ["lash", "", 0.0, 1.0], ["eyes", "", 0.0, 1.0],
	["teeth", "", 0.0, 1.0], ["screen", "", 0.0, 1.0], ["glass", "", 0.0, 1.0],
	["skin", "skin", 0.35, 1.0], ["hands", "skin", 0.4, 1.0], ["face", "skin", 0.35, 1.0], ["head", "skin", 0.35, 1.0],
	["hood", "knit", 0.45, 1.0], ["sweat", "knit", 0.45, 1.0], ["sock", "knit", 0.4, 1.0], ["shirt", "weave", 0.35, 1.0],
	["trousers", "denim", 0.45, 1.0], ["pants", "denim", 0.45, 1.0], ["jeans", "denim", 0.45, 1.0],
	["shoe", "leather", 0.3, 1.05], ["sole", "leather", 0.3, 1.0], ["boot", "leather", 0.35, 1.05], ["belt", "leather", 0.35, 1.0],
	["silk", "weave", 0.15, 1.0], ["tabard", "weave", 0.4, 1.1], ["wool", "weave", 0.45, 1.1], ["cloth", "weave", 0.4, 1.05],
	["leather", "leather", 0.35, 1.0], ["glove", "leather", 0.35, 1.05], ["metal", "leather", 0.3, 1.0],
	["phone", "grit", 0.0, 1.0],
]
const ON_CHARACTER: Array = ["", "weave", 0.35, 1.0]
const ON_THING: Array = ["", "leather", 0.35, 1.1]  # weapons: grips and straps; their metal gets ground steel anyway
static var _details := {}
static var _made := {}                              # material -> finished material, so that equal models share it
static var _on := true


static func apply_to(model: Node) -> void:
	if model == null or not _load_list():
		return
	var all: Array[Node] = model.find_children("*", "MeshInstance3D", true, false)
	if model is MeshInstance3D:
		all.append(model)
	for mi: MeshInstance3D in all:
		if mi.mesh == null or mi.mesh is PrimitiveMesh:
			continue
		for i in mi.mesh.get_surface_count():
			var mat := _convert(mi.get_active_material(i) as StandardMaterial3D, mi, i)
			if mat != null:
				mi.set_surface_override_material(i, mat)


## Called by Graphics: without the fine layer the models show just their own textures (quality "Low").
static func set_enabled(on: bool) -> void:
	_on = on
	for m: ShaderMaterial in _made.values():
		m.set_shader_parameter(&"enabled", 1.0 if on else 0.0)


static func _load_list() -> bool:
	if _details.is_empty() and FileAccess.file_exists(LIST):
		var j: Variant = JSON.parse_string(FileAccess.get_file_as_string(LIST))
		if j is Dictionary:
			_details = j.get("details", {})
	return not _details.is_empty()


static func _convert(src: StandardMaterial3D, mi: MeshInstance3D, surface: int) -> ShaderMaterial:
	# only plain opaque materials on surfaces with UVs and tangents: everything else keeps what it has
	if src == null or src.emission_enabled or src.vertex_color_use_as_albedo or src.uv1_triplanar \
			or src.shading_mode == BaseMaterial3D.SHADING_MODE_UNSHADED \
			or src.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED or src.cull_mode == BaseMaterial3D.CULL_FRONT:
		return null
	if mi.mesh is ArrayMesh:
		var has := (mi.mesh as ArrayMesh).surface_get_format(surface)
		if not (has & Mesh.ARRAY_FORMAT_TEX_UV) or not (has & Mesh.ARRAY_FORMAT_TANGENT):
			return null
	if _made.has(src):
		return _made[src]
	var kind: Array = ON_CHARACTER if mi.skin != null else ON_THING
	for k in KIND:
		if src.resource_name.to_lower().contains(k[0]):
			kind = k
			break
	if kind[1] == "":
		return null
	var per_uv := _metres_per_uv(mi.mesh, surface)
	var d: Dictionary = _details[kind[1]]
	var steel: Dictionary = _details["steel"]
	var m := ShaderMaterial.new()
	m.resource_name = src.resource_name
	m.shader = SHADER if src.cull_mode == BaseMaterial3D.CULL_BACK else SHADER_DOUBLE
	m.set_shader_parameter(&"color_map", src.albedo_texture)
	if src.normal_enabled:
		m.set_shader_parameter(&"normal_map", src.normal_texture)
	m.set_shader_parameter(&"orm_map", src.roughness_texture if src.roughness_texture != null else src.orm_texture)
	m.set_shader_parameter(&"tint", src.albedo_color)
	m.set_shader_parameter(&"roughness_factor", src.roughness)
	m.set_shader_parameter(&"metallic_factor", src.metallic)
	m.set_shader_parameter(&"detail_map", load(DIR + String(kind[1]) + ".png"))
	m.set_shader_parameter(&"detail_metal_map", load(DIR + "steel.png"))
	m.set_shader_parameter(&"detail_scale", Vector2(per_uv / float(d.tile), per_uv / float(steel.tile)))
	m.set_shader_parameter(&"detail_strength", Vector2(kind[2], 0.8 if kind[2] > 0.0 else 0.0))
	m.set_shader_parameter(&"detail_variance", Vector2(d.variance, steel.variance))
	m.set_shader_parameter(&"relief", kind[3] * src.normal_scale)
	m.set_shader_parameter(&"enabled", 1.0 if _on else 0.0)
	_made[src] = m
	return m


## Size of the 0..1 texture square on the surface, from a sample of the triangles.
static func _metres_per_uv(mesh: Mesh, surface: int) -> float:
	var arr := mesh.surface_get_arrays(surface)
	var v: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
	var uv: PackedVector2Array = arr[Mesh.ARRAY_TEX_UV]
	var idx: PackedInt32Array = arr[Mesh.ARRAY_INDEX] if arr[Mesh.ARRAY_INDEX] != null else PackedInt32Array()
	var n := (idx.size() if idx.size() > 0 else v.size()) / 3
	var r := PackedFloat32Array()
	for s in mini(n, 700):
		var t := s * n / mini(n, 700) * 3
		var a := idx[t] if idx.size() > 0 else t
		var b := idx[t + 1] if idx.size() > 0 else t + 1
		var c := idx[t + 2] if idx.size() > 0 else t + 2
		var area := (v[b] - v[a]).cross(v[c] - v[a]).length()
		var flat := absf((uv[b] - uv[a]).cross(uv[c] - uv[a]))
		if area > 1e-9 and flat > 1e-12:
			r.append(sqrt(area / flat))
	if r.is_empty():
		return 1.0
	r.sort()
	return clampf(r[r.size() / 2], 0.05, 20.0)
