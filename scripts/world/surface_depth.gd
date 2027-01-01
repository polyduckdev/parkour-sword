extends Node
## Autoload "SurfaceDepth": gives every surface listed in height_maps.json real parallax depth.
## glTF cannot store height maps, so they are attached by material name when a model enters the scene.
## Materials with the same name are shared, which also saves memory and draw calls.

const LIST := "res://assets/textures/height_maps.json"
## Brightness of the grey test pieces, so sunlit floors are not blown out.
const TINT := {"proto_floor": 0.72, "proto_grid": 0.85}
var _info := {}
var _shared := {}


func _enter_tree() -> void:
	if FileAccess.file_exists(LIST):
		var j: Variant = JSON.parse_string(FileAccess.get_file_as_string(LIST))
		if j is Dictionary:
			_info = j
	get_tree().node_added.connect(_on_node)


func _on_node(n: Node) -> void:
	if n is MeshInstance3D:
		_apply(n)


func _apply(mi: MeshInstance3D) -> void:
	if mi.mesh == null or not (mi.mesh is ArrayMesh):
		return
	for i in mi.mesh.get_surface_count():
		var m := mi.mesh.surface_get_material(i) as StandardMaterial3D
		if m == null or not _info.has(m.resource_name) or mi.get_surface_override_material(i) != null:
			continue
		if not _shared.has(m.resource_name):
			_shared[m.resource_name] = _deepen(m, _info[m.resource_name])
		mi.set_surface_override_material(i, _shared[m.resource_name])


func _deepen(src: StandardMaterial3D, info: Dictionary) -> StandardMaterial3D:
	var m := src.duplicate() as StandardMaterial3D
	var path := String(info.get("height", ""))
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	if TINT.has(src.resource_name):
		var t: float = TINT[src.resource_name]
		m.albedo_color = Color(src.albedo_color.r * t, src.albedo_color.g * t, src.albedo_color.b * t)
	if not ResourceLoader.exists(path):
		return m
	m.heightmap_enabled = true
	m.heightmap_texture = load(path)
	# Godot: scale 1.0 = 1 % of a UV unit
	m.heightmap_scale = clampf(100.0 * float(info.get("depth_m", 0.01)) / maxf(float(info.get("uv_metres", 1.0)), 0.01), 0.1, 6.0)
	m.heightmap_deep_parallax = true
	m.heightmap_min_layers = 8
	m.heightmap_max_layers = 28
	return m
