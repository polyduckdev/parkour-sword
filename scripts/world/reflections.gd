class_name Reflections
extends Node3D
## Places the reflection probes of a level by itself, so that metal, glass, puddles and polished stone mirror what is
## really around them. Reflections.build(level) is called by the "Graphics" autoload for every scene with a
## WorldEnvironment; a level needs no probes of its own (if it has some, nothing is done).
##
## How: rays from above find every place one can stand on. Connected places of about the same height become areas, large
## ones are cut into tiles, and the most interesting tiles get a box-projected probe as large as the area or the room.
## One more probe without a box holds the whole city for facades and balustrades (FACADE_LAYER).
## Every probe is drawn once, spread over the first frames; after that it costs next to nothing.

const PITCH := 3.0             ## distance between the rays (m)
const REACH := 102.0           ## searched square around the spawn: half its side
const TILE := 30.0             ## largest side of an outdoor probe
const MAX_PROBES := 15         ## including the one for the facades; project.godot reserves 16
const STEP_HEIGHT := 1.7       ## more than that is another area
## Big glass is mirrored by the city probe only, see _mark_facades().
const FACADE_LAYER := 1 << 17
## Player and dummies: not in the probes, otherwise their picture would stay behind when they walk away.
const MOVING_LAYER := 1 << 18
const MOVING_GROUPS: Array[StringName] = [&"player", &"enemy"]

var _space: PhysicsDirectSpaceState3D
var _origin := Vector3.ZERO


static func build(level: Node3D) -> Node3D:
	if level == null or not level.find_children("*", "ReflectionProbe", true, false).is_empty():
		return null
	var r: Node3D = new()
	r.name = &"Reflections"
	level.add_child(r)
	return r


func _ready() -> void:
	top_level = true
	global_transform = Transform3D.IDENTITY
	get_tree().node_added.connect(_on_node)
	for g in MOVING_GROUPS:
		for n in get_tree().get_nodes_in_group(g):
			for v: Node in n.find_children("*", "GeometryInstance3D", true, false):
				_set_moving(v)
	# the collision shapes are in the physics world after one step
	await get_tree().physics_frame
	await get_tree().physics_frame
	if is_inside_tree():
		_place()


func _on_node(n: Node) -> void:
	if not n is GeometryInstance3D:
		return
	var p := n.get_parent()
	while p != null:
		if p.is_in_group(&"player") or p.is_in_group(&"enemy"):
			_set_moving(n)
			return
		p = p.get_parent()


func _set_moving(g: GeometryInstance3D) -> void:
	if g.layers == 1:
		g.layers = MOVING_LAYER


func _place() -> void:
	_space = get_world_3d().direct_space_state
	var spawn := get_parent().get_node_or_null(^"SpawnPoint") as Node3D
	_origin = spawn.global_position if spawn != null else Vector3.ZERO
	var tiles: Array[Dictionary] = []
	for area in _areas():
		tiles.append_array(_split(area))
	tiles.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return a.score > b.score)
	var n := 0
	for t in tiles:
		if n < MAX_PROBES - 1 and _add_probe(t):
			n += 1
	if _mark_facades() > 0:
		_add_city_probe()


# ---------------------------------------------------------------------------------------------- where can one stand

func _ray(from: Vector3, to: Vector3) -> Dictionary:
	return _space.intersect_ray(PhysicsRayQueryParameters3D.create(from, to, 1))


func _free(p: Vector3, radius: float) -> bool:
	var q := PhysicsShapeQueryParameters3D.new()
	var s := SphereShape3D.new()
	s.radius = radius
	q.shape = s
	q.transform.origin = p
	q.collision_mask = 1
	return _space.intersect_shape(q, 1).is_empty()


## Array of areas; an area is a Dictionary Vector2i cell -> Vector3 floor point, plus "roofed" under &"roofed".
func _areas() -> Array[Dictionary]:
	var n := int(REACH / PITCH)
	var floors := {}  # Vector3i(cell x, cell z, storey) -> [point, roofed]
	for x in range(-n, n + 1):
		for z in range(-n, n + 1):
			var top := Vector3(_origin.x + x * PITCH, _origin.y + 60.0, _origin.z + z * PITCH)
			var bottom := top.y - 75.0
			var storey := 0
			var roofed := false
			while storey < 3:
				var hit := _ray(top, Vector3(top.x, bottom, top.z))
				if hit.is_empty():
					break
				var p: Vector3 = hit.position
				if hit.normal.y > 0.7 and _free(p + Vector3.UP * 1.0, 0.35):
					floors[Vector3i(x, z, storey)] = [p, roofed]
				storey += 1
				roofed = true
				# look for a room below: the first free spot under this surface
				top = p
				var found := false
				for i in 12:
					top.y -= 0.6
					if top.y > bottom and _free(top, 0.3):
						found = true
						break
				if not found:
					break
	var areas: Array[Dictionary] = []
	while not floors.is_empty():
		var first: Vector3i = floors.keys()[0]
		var roofed: bool = floors[first][1]
		var area := {&"roofed": roofed}
		var todo: Array[Vector3i] = [first]
		var at := {first: floors[first][0]}
		floors.erase(first)
		while not todo.is_empty():
			var c: Vector3i = todo.pop_back()
			area[Vector2i(c.x, c.y)] = at[c]
			for d: Vector2i in [Vector2i.LEFT, Vector2i.RIGHT, Vector2i.UP, Vector2i.DOWN]:
				for storey in 3:
					var o := Vector3i(c.x + d.x, c.y + d.y, storey)
					if floors.has(o) and floors[o][1] == roofed and absf(floors[o][0].y - at[c].y) < STEP_HEIGHT:
						at[o] = floors[o][0]
						floors.erase(o)
						todo.append(o)
		areas.append(area)
	return areas


## Cuts an area into tiles of at most TILE metres and rates them.
func _split(area: Dictionary) -> Array[Dictionary]:
	var roofed: bool = area[&"roofed"]
	var pts: Array[Vector3] = []
	for k: Variant in area:
		if k is Vector2i:
			pts.append(area[k])
	var out: Array[Dictionary] = []
	if pts.size() < 2:
		return out
	var box := AABB(pts[0], Vector3.ZERO)
	for p in pts:
		box = box.expand(p)
	var nx := maxi(1, ceili((box.size.x + PITCH) / TILE))
	var nz := maxi(1, ceili((box.size.z + PITCH) / TILE))
	var step := Vector2((box.size.x + PITCH) / nx, (box.size.z + PITCH) / nz)
	var low := Vector2(box.position.x - PITCH * 0.5, box.position.z - PITCH * 0.5)
	var tiles := {}
	for p in pts:
		var c := Vector2i(mini(int((p.x - low.x) / step.x), nx - 1), mini(int((p.z - low.y) / step.y), nz - 1))
		if not tiles.has(c):
			tiles[c] = [] as Array[Vector3]
		tiles[c].append(p)
	for c: Vector2i in tiles:
		var list: Array[Vector3] = tiles[c]
		if list.size() < 3 and not roofed:
			continue
		var b := AABB(list[0], Vector3.ZERO)
		for p in list:
			b = b.expand(p)
		if not roofed:
			b.position.x = low.x + c.x * step.x
			b.position.z = low.y + c.y * step.y
			b.size.x = step.x
			b.size.z = step.y
		# steps and things standing around make a place worth it, distance from the start makes it less so
		var rough := 0.0
		for p in list:
			rough += minf(absf(p.y - b.get_center().y), 2.0)
		var score := minf(list.size(), 40.0) + rough * 0.5 - b.get_center().distance_to(_origin) * 0.25 + (30.0 if roofed else 0.0)
		out.append({"box": b, "points": list, "roofed": roofed, "score": score})
	return out


# ---------------------------------------------------------------------------------------------------------- probes

func _add_probe(t: Dictionary) -> bool:
	var b: AABB = t.box
	var roofed: bool = t.roofed
	# the picture is taken 1.7 m above the floor point that is closest to the middle and has room around it
	var mid := b.get_center()
	var pts: Array[Vector3] = t.points
	pts.sort_custom(func(p: Vector3, q: Vector3) -> bool: return Vector2(p.x - mid.x, p.z - mid.z).length_squared() < Vector2(q.x - mid.x, q.z - mid.z).length_squared())
	var eye := Vector3.INF
	for p in pts:
		if _free(p + Vector3.UP * 1.7, 0.6 if roofed else 1.2):
			eye = p + Vector3.UP * 1.7
			break
	if eye == Vector3.INF:
		return false
	if roofed:
		# as large as the room: up to the walls and the ceiling around the eye
		var lo := eye
		var hi := eye
		for d: Vector3 in [Vector3.LEFT, Vector3.RIGHT, Vector3.UP, Vector3.DOWN, Vector3.FORWARD, Vector3.BACK]:
			var hit := _ray(eye, eye + d * 14.0)
			var e: Vector3 = hit.position if not hit.is_empty() else eye + d * 5.0
			lo = lo.min(e)
			hi = hi.max(e)
		b = AABB(lo, hi - lo).grow(0.15)
	else:
		b.position.y -= 1.0
		b.size.y += 9.0
		b = b.grow(1.0).expand(eye)
	var r := _probe(b, eye)
	r.box_projection = true
	r.blend_distance = 0.4 if roofed else 2.0
	r.max_distance = 60.0 if roofed else 420.0
	r.reflection_mask = ~FACADE_LAYER
	add_child(r)
	return true


func _probe(b: AABB, eye: Vector3) -> ReflectionProbe:
	var r := ReflectionProbe.new()
	r.update_mode = ReflectionProbe.UPDATE_ONCE
	r.size = b.size
	r.position = b.get_center()
	r.origin_offset = eye - b.get_center()
	r.cull_mask = ~MOVING_LAYER & 0xFFFFF
	r.ambient_mode = ReflectionProbe.AMBIENT_DISABLED  # the light of the scene stays as the environment makes it
	r.enable_shadows = true
	r.mesh_lod_threshold = 3.0
	return r


## Windows of whole buildings are too far from any roof probe. Their meshes ("glass" in the name, larger than a room) go to
## a layer of their own.
func _mark_facades() -> int:
	var n := 0
	for m: MeshInstance3D in get_parent().find_children("*glass*", "MeshInstance3D", true, false):
		if m.layers == 1 and m.get_aabb().get_longest_axis_size() > 8.0:
			m.layers = FACADE_LAYER
			n += 1
	return n


func _add_city_probe() -> void:
	# a free place between the buildings, a little below the roofs
	var eye := Vector3.INF
	for ring in range(0, 14):
		for i in maxi(1, ring * 6):
			var a := TAU * i / maxf(1.0, ring * 6)
			var p := _origin + Vector3(cos(a) * ring * 3.0, -6.0, sin(a) * ring * 3.0)
			if _free(p, 1.5):
				eye = p
				break
		if eye != Vector3.INF:
			break
	if eye == Vector3.INF:
		eye = _origin + Vector3.UP * 25.0
	var r := _probe(AABB(_origin - Vector3(160.0, 200.0, 160.0), Vector3(320.0, 260.0, 320.0)), eye)
	r.max_distance = 1500.0
	r.reflection_mask = FACADE_LAYER
	r.cull_mask &= ~FACADE_LAYER  # glass does not mirror itself
	add_child(r)
