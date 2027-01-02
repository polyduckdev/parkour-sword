extends Node3D
## The skyscraper level. Only render settings that a glb cannot carry; the scene itself is made by tools/build_rooftops.py.

## Small things are not drawn beyond this distance (m).
const SMALL_RANGE := 75.0
const TINY_RANGE := 40.0


func _ready() -> void:
	for n: Node in find_children("*", "MeshInstance3D", true, false):
		var m := n as MeshInstance3D
		if String(m.name).contains("glass"):
			m.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for n: Node in get_node(^"Props").find_children("*", "MeshInstance3D", true, false):
		var m := n as MeshInstance3D
		var s := m.get_aabb().get_longest_axis_size()
		if s < 3.0:
			m.visibility_range_end = TINY_RANGE if s < 0.8 else SMALL_RANGE
			m.visibility_range_end_margin = 6.0
	for path: NodePath in [^"Backdrop/City"]:
		var b := get_node_or_null(path)
		if b != null:
			for n: Node in b.find_children("*", "GeometryInstance3D", true, false):
				(n as GeometryInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
