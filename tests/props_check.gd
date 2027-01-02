extends SceneTree
## Looks for floating, sunk and overlapping props and for holes in models of the skyscraper level:
##   godot --headless --path . -s res://tests/props_check.gd
## 1. Every prop is set on the real triangles of everything else: its lowest points must touch something (or its back, for things on walls).
## 2. Rays from all round hit every model: the first triangle hit must face the ray, otherwise one looks into it.
const TOUCH := 0.03
## hang on purpose: cables between two walls or poles, the plank in the railing gap
const HUNG := ["Crew_Shoes", "Plank", "Jib_Sticker"]
var map: Node3D
var bad := 0
var tri := {}      # node -> PackedVector3Array of world triangles
var box := {}


func _initialize() -> void:
	map = (load("res://scenes/rooftops.tscn") as PackedScene).instantiate()
	for n in ["Player", "CameraRig", "HUD"]:
		if map.has_node(n):
			map.get_node(n).free()
	root.add_child.call_deferred(map)


func _process(_dt: float) -> bool:
	if not map.is_inside_tree():
		return false
	var things: Array[Node3D] = []
	for n in map.get_node("Props").get_children():
		things.append(n)
	for n in map.get_node("SwingBars").get_children():
		things.append(n)
	for n in map.get_node("Dummies").get_children():
		things.append(n)
	for n in things + [map.get_node("Towers")]:
		tri[n] = _triangles(n)
		box[n] = _bounds(tri[n])
	var boxes: int = tri[map.get_node("Towers")].size() / 3
	print("triangles of the towers: %d, things: %d" % [boxes, things.size()])
	for n in things:
		_stands(n, things)
	for i in things.size():
		for j in range(i + 1, things.size()):
			_apart(things[i], things[j])
	var seen := {}
	for n in things:
		if n.scene_file_path != "" and not seen.has(n.scene_file_path) and n.get_parent().name == "Props":
			seen[n.scene_file_path] = true
			_closed(n)
	print("%d problems" % bad)
	quit(1 if bad > 0 else 0)
	return true


func _triangles(n: Node) -> PackedVector3Array:
	var out := PackedVector3Array()
	for m: MeshInstance3D in n.find_children("*", "MeshInstance3D", true, false) + ([n] if n is MeshInstance3D else []):
		if m.mesh == null or not m.visible:
			continue
		for p in m.mesh.get_faces():
			out.append(m.global_transform * p)
	return out


func _bounds(t: PackedVector3Array) -> AABB:
	if t.is_empty():
		return AABB()
	var b := AABB(t[0], Vector3.ZERO)
	for p in t:
		b = b.expand(p)
	return b


## nearest hit of a ray on the triangles of `n`, as distance; INF = none. back = also give hits from behind (negative sign)
func _ray(t: PackedVector3Array, a: Vector3, d: Vector3, far: float) -> float:
	var best := INF
	for i in range(0, t.size(), 3):
		var h: Variant = Geometry3D.ray_intersects_triangle(a, d, t[i], t[i + 1], t[i + 2])
		if h != null:
			best = minf(best, a.distance_to(h))
	return best if best <= far else INF


func _near(t: PackedVector3Array, b: AABB) -> PackedVector3Array:
	var out := PackedVector3Array()
	for i in range(0, t.size(), 3):
		if AABB(t[i], Vector3.ZERO).expand(t[i + 1]).expand(t[i + 2]).intersects(b):
			out.append(t[i]); out.append(t[i + 1]); out.append(t[i + 2])
	return out


func _stands(n: Node3D, things: Array[Node3D]) -> void:
	var t: PackedVector3Array = tri[n]
	if t.is_empty():
		return
	var b: AABB = box[n]
	if String(n.name) in HUNG:
		return
	var low := b.position.y
	var feet := PackedVector3Array()
	var got := {}
	for p in t:
		var k := Vector3i((p * 12.0).floor())
		if p.y < low + 0.02 and not got.has(k):
			got[k] = true
			feet.append(p)
	while feet.size() > 40:
		feet.remove_at(randi() % feet.size())
	var area := b.grow(0.25)
	var around := _near(tri[map.get_node("Towers")], area)
	for o in things:
		if o != n and (box[o] as AABB).intersects(area):
			around.append_array(_near(tri[o], area))
	var on := PackedVector3Array()
	var gap := INF
	for p in feet:
		var h := _ray(around, p + Vector3.UP * 0.15, Vector3.DOWN, 0.6)
		if h != INF:
			gap = minf(gap, h - 0.15)
			if absf(h - 0.15) < TOUCH:
				on.append(p)
	var where := "%s (%s) at %.2v" % [n.name, n.scene_file_path.get_file(), n.global_position]
	if on.size() > 0:
		# the middle must lie over the feet that touch, otherwise it would tip over
		var f := _bounds(on).grow(0.12)
		var c := b.get_center()
		if b.size.y > 0.3 and (c.x < f.position.x - 0.15 or c.x > f.end.x + 0.15 or c.z < f.position.z - 0.15 or c.z > f.end.z + 0.15):
			bad += 1
			print("TIPS     %s stands only on %.2v .. %.2v" % [where, f.position, f.end])
		return
	# on a wall: something solid right behind, left, right or above
	for d: Vector3 in [Vector3.LEFT, Vector3.RIGHT, Vector3.FORWARD, Vector3.BACK]:
		for h: float in [0.25, 0.5, 0.75]:
			var a := b.get_center()
			a.y = b.position.y + b.size.y * h
			if _ray(around, a, d, absf(d.dot(b.size)) * 0.5 + TOUCH) != INF:
				return
	# a string of lights, a chain: both ends at something
	if b.size.x > 3.0 or b.size.z > 3.0:
		for o in things:
			if o != n and (box[o] as AABB).grow(0.15).intersects(b):
				return
	bad += 1
	print("FLOATS   %s, lowest point %.3f, nearest ground %.3f m below" % [where, low, gap])


## Props inside each other: triangles of one cross those of the other by more than 3 cm
func _apart(a: Node3D, b: Node3D) -> void:
	var ba: AABB = box[a]
	var bb: AABB = box[b]
	var c := ba.intersection(bb)
	if c.size.x < 0.04 or c.size.y < 0.04 or c.size.z < 0.04:
		return
	var ta := _near(tri[a], c)
	var tb := _near(tri[b], c)
	var hits := 0
	for s: Array in [[ta, tb], [tb, ta]]:
		for i in range(0, s[0].size(), 3):
			for k in 3:
				var p: Vector3 = s[0][i + k]
				var q: Vector3 = s[0][i + (k + 1) % 3]
				if p.distance_to(q) < 0.05:
					continue
				var h := _ray(s[1], p, (q - p).normalized(), p.distance_to(q))
				if h != INF and h > 0.03 and h < p.distance_to(q) - 0.03:
					hits += 1
			if hits > 6:
				bad += 1
				print("CROSSES  %s (%s) and %s (%s) at %.2v" % [a.name, a.scene_file_path.get_file(), b.name, b.scene_file_path.get_file(), c.get_center()])
				return


func _closed(n: Node3D) -> void:
	# only solid materials; nets, leaves and glass may be seen from behind
	var t := PackedVector3Array()
	for m: MeshInstance3D in n.find_children("*", "MeshInstance3D", true, false):
		if m.mesh == null or not m.visible:
			continue
		for i in m.mesh.get_surface_count():
			var mat := m.get_active_material(i)
			var open := mat is BaseMaterial3D and ((mat as BaseMaterial3D).cull_mode != BaseMaterial3D.CULL_BACK or (mat as BaseMaterial3D).transparency != BaseMaterial3D.TRANSPARENCY_DISABLED)
			if open:
				continue
			var arr := m.mesh.surface_get_arrays(i)
			var v: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
			var ix: Variant = arr[Mesh.ARRAY_INDEX]
			var order: PackedInt32Array = ix if ix != null and ix.size() > 0 else PackedInt32Array(range(v.size()))
			for k in order:
				t.append(m.global_transform * v[k])
	if t.is_empty():
		return
	var b := _bounds(t)
	var holes := 0
	var rays := 0
	var example := Vector3.ZERO
	var dirs: Array[Vector3] = []
	for y: float in [0.35, 0.0, -0.45, -0.95]:       # rays going up a little, level, down
		for k in 6:
			dirs.append(Vector3(cos(k * TAU / 6 + y), y, sin(k * TAU / 6 + y)).normalized())
	var r := b.size.length() * 0.5 + 0.5
	for d in dirs:
		var u := d.cross(Vector3.UP).normalized() if absf(d.y) < 0.99 else Vector3.RIGHT
		var w := u.cross(d)
		for i in 14:
			for j in 14:
				var a := b.get_center() - d * r + u * ((i + 0.5 + randf() * 0.2) / 14.0 - 0.5) * b.size.length() + w * ((j + 0.5 + randf() * 0.2) / 14.0 - 0.5) * b.size.length()
				var first := INF
				var front := true
				for q in range(0, t.size(), 3):
					var h: Variant = Geometry3D.ray_intersects_triangle(a, d, t[q], t[q + 1], t[q + 2])
					if h != null:
						var l := a.distance_to(h)
						if l < first - 0.0005:
							first = l
							front = (t[q + 1] - t[q]).cross(t[q + 2] - t[q]).dot(d) > 0.0      # Godot: front faces are clockwise
				if first != INF and (a + d * first).y > b.position.y + 0.02:
					rays += 1
					if not front:
						holes += 1
						example = (a + d * first) - n.global_position
	if rays > 0 and float(holes) / rays > 0.004:
		bad += 1
		print("OPEN     %s: %.1f %% of the looks end on a back side, e.g. at %.2v" % [n.scene_file_path.get_file(), 100.0 * holes / rays, example])
