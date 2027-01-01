extends SceneTree
## Rebuilds scenes/dummy.tscn, scenes/hit_fx.tscn and scenes/dust_puff.tscn from code (they are normal text scenes and can
## also simply be edited in the editor). Run from the project root, after the project has been imported once:
##     godot --headless --path . --script res://tools/build_world_scenes.gd

func _init() -> void:
	var ok := true
	ok = _save(_build_dummy(), "res://scenes/dummy.tscn") and ok
	ok = _save(_build_hit_fx(), "res://scenes/hit_fx.tscn") and ok
	ok = _save(_build_dust_puff(), "res://scenes/dust_puff.tscn") and ok
	print("build_world_scenes: ", "OK" if ok else "FAILED")
	quit(0 if ok else 1)


func _save(root: Node, path: String) -> bool:
	_own(root, root)
	var packed := PackedScene.new()
	var err := packed.pack(root)
	if err == OK:
		err = ResourceSaver.save(packed, path)
	root.free()
	if err != OK:
		push_error("could not save %s (error %d)" % [path, err])
	return err == OK


func _own(node: Node, root: Node) -> void:
	for c in node.get_children():
		c.owner = root
		_own(c, root)


# ------------------------------------------------------------------------------------------------------------- dummy
func _build_dummy() -> Node:
	var root := StaticBody3D.new()
	root.name = "Dummy"
	root.collision_layer = 1        # world: blocks the player
	root.collision_mask = 0
	root.add_to_group(&"enemy", true)
	root.set_script(load("res://scripts/world/dummy.gd"))

	var body := CollisionShape3D.new()
	body.name = "BodyShape"
	var capsule := CapsuleShape3D.new()
	capsule.radius = 0.42           # the stand of dummy.glb is wider than the player capsule
	capsule.height = 1.8
	body.shape = capsule
	body.position = Vector3(0, 0.9, 0)
	root.add_child(body)

	var pivot := Node3D.new()
	pivot.name = "Pivot"            # the model (dummy.glb or the fallback) is added here at runtime and wobbles around the base
	root.add_child(pivot)

	var hurt := Area3D.new()
	hurt.name = "Hurtbox"
	hurt.collision_layer = 4        # layer 3 = hurtboxes
	hurt.collision_mask = 0
	hurt.monitoring = false
	hurt.monitorable = true
	hurt.set_script(load("res://scripts/world/hurtbox.gd"))
	root.add_child(hurt)
	var hurt_shape := CollisionShape3D.new()
	hurt_shape.name = "Shape"
	var hcap := CapsuleShape3D.new()
	hcap.radius = 0.5
	hcap.height = 1.6               # covers 0.35 m .. 1.95 m: post, torso, arms, head
	hurt_shape.shape = hcap
	hurt_shape.position = Vector3(0, 1.15, 0)
	hurt.add_child(hurt_shape)
	return root


# ------------------------------------------------------------------------------------------------------------ helpers
func _radial_texture(offsets: PackedFloat32Array, colors: PackedColorArray) -> GradientTexture2D:
	var g := Gradient.new()
	g.offsets = offsets
	g.colors = colors
	var tex := GradientTexture2D.new()
	tex.gradient = g
	tex.width = 64
	tex.height = 64
	tex.fill = GradientTexture2D.FILL_RADIAL
	tex.fill_from = Vector2(0.5, 0.5)
	tex.fill_to = Vector2(1.0, 0.5)
	return tex


func _soft_dot() -> GradientTexture2D:
	return _radial_texture(PackedFloat32Array([0.0, 0.45, 1.0]),
			PackedColorArray([Color(1, 1, 1, 1), Color(1, 1, 1, 0.45), Color(1, 1, 1, 0)]))


func _curve(points: Array) -> Curve:
	var c := Curve.new()
	for p in points:
		c.add_point(p)
	return c


func _ramp(offsets: PackedFloat32Array, colors: PackedColorArray) -> Gradient:
	var g := Gradient.new()
	g.offsets = offsets
	g.colors = colors
	return g


func _dust_material() -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.vertex_color_use_as_albedo = true
	m.albedo_texture = _soft_dot()
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.billboard_keep_scale = true
	m.disable_receive_shadows = true
	return m


func _dust_particles(node_name: String) -> CPUParticles3D:
	var p := CPUParticles3D.new()
	p.name = node_name
	p.emitting = false
	p.one_shot = true
	p.amount = 9
	p.lifetime = 0.75
	p.explosiveness = 0.92
	p.randomness = 0.4
	p.local_coords = false
	p.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var quad := QuadMesh.new()
	quad.size = Vector2(0.55, 0.55)
	quad.material = _dust_material()
	p.mesh = quad
	p.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	p.emission_sphere_radius = 0.12
	p.direction = Vector3.UP
	p.spread = 78.0
	p.gravity = Vector3(0, 0.35, 0)
	p.initial_velocity_min = 0.7
	p.initial_velocity_max = 1.9
	p.damping_min = 2.2
	p.damping_max = 3.2
	p.angle_min = -180.0
	p.angle_max = 180.0
	p.scale_amount_min = 0.55
	p.scale_amount_max = 1.0
	p.scale_amount_curve = _curve([Vector2(0, 0.35), Vector2(0.3, 0.8), Vector2(1, 1.0)])
	p.color = Color(0.78, 0.74, 0.68, 1)
	p.color_ramp = _ramp(PackedFloat32Array([0.0, 0.15, 1.0]),
			PackedColorArray([Color(1, 1, 1, 0.0), Color(1, 1, 1, 0.38), Color(1, 1, 1, 0.0)]))
	return p


# ------------------------------------------------------------------------------------------------------------- hit fx
func _build_hit_fx() -> Node:
	var root := Node3D.new()
	root.name = "HitFx"
	root.set_script(load("res://scripts/world/hit_fx.gd"))

	# sharp sparks: thin streaks aligned to their velocity
	var sparks := CPUParticles3D.new()
	sparks.name = "Sparks"
	sparks.emitting = false
	sparks.one_shot = true
	sparks.amount = 16
	sparks.lifetime = 0.3
	sparks.explosiveness = 0.96
	sparks.randomness = 0.5
	sparks.local_coords = false
	sparks.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var streak := BoxMesh.new()
	streak.size = Vector3(0.014, 0.2, 0.014)
	var streak_mat := StandardMaterial3D.new()
	streak_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	streak_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	streak_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	streak_mat.vertex_color_use_as_albedo = true
	streak_mat.disable_receive_shadows = true
	streak.material = streak_mat
	sparks.mesh = streak
	sparks.particle_flag_align_y = true
	sparks.direction = Vector3.UP
	sparks.spread = 42.0
	sparks.gravity = Vector3(0, -13.0, 0)
	sparks.initial_velocity_min = 4.5
	sparks.initial_velocity_max = 11.0
	sparks.damping_min = 2.0
	sparks.damping_max = 4.0
	sparks.scale_amount_min = 0.5
	sparks.scale_amount_max = 1.3
	sparks.scale_amount_curve = _curve([Vector2(0, 1.0), Vector2(0.6, 0.7), Vector2(1, 0.0)])
	sparks.color = Color(2.2, 1.9, 1.3, 1)
	sparks.color_ramp = _ramp(PackedFloat32Array([0.0, 0.35, 1.0]),
			PackedColorArray([Color(1, 1, 1, 1), Color(1, 0.78, 0.35, 1), Color(1, 0.4, 0.1, 0)]))
	root.add_child(sparks)

	# straw / wood chips knocked off the target
	var chips := CPUParticles3D.new()
	chips.name = "Chips"
	chips.emitting = false
	chips.one_shot = true
	chips.amount = 9
	chips.lifetime = 0.65
	chips.explosiveness = 0.95
	chips.randomness = 0.6
	chips.local_coords = false
	chips.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	var chip := BoxMesh.new()
	chip.size = Vector3(0.012, 0.09, 0.02)
	var chip_mat := StandardMaterial3D.new()
	chip_mat.vertex_color_use_as_albedo = true
	chip_mat.roughness = 1.0
	chip.material = chip_mat
	chips.mesh = chip
	chips.particle_flag_align_y = true
	chips.emission_shape = CPUParticles3D.EMISSION_SHAPE_SPHERE
	chips.emission_sphere_radius = 0.06
	chips.direction = Vector3.UP
	chips.spread = 55.0
	chips.gravity = Vector3(0, -9.8, 0)
	chips.initial_velocity_min = 1.5
	chips.initial_velocity_max = 4.5
	chips.damping_min = 0.5
	chips.damping_max = 1.5
	chips.scale_amount_min = 0.6
	chips.scale_amount_max = 1.4
	chips.scale_amount_curve = _curve([Vector2(0, 1.0), Vector2(0.75, 1.0), Vector2(1, 0.0)])
	chips.color = Color(0.82, 0.68, 0.38, 1)
	chips.color_initial_ramp = _ramp(PackedFloat32Array([0.0, 1.0]),
			PackedColorArray([Color(1, 1, 1, 1), Color(0.6, 0.48, 0.36, 1)]))
	root.add_child(chips)

	# dust burst for kicks
	var dust := _dust_particles("Dust")
	dust.amount = 8
	dust.lifetime = 0.55
	dust.spread = 50.0
	dust.initial_velocity_min = 1.2
	dust.initial_velocity_max = 3.0
	(dust.mesh as QuadMesh).size = Vector2(0.4, 0.4)
	root.add_child(dust)

	# small flash
	var flash := MeshInstance3D.new()
	flash.name = "Flash"
	var fq := QuadMesh.new()
	fq.size = Vector2(0.9, 0.9)
	flash.mesh = fq
	var fm := StandardMaterial3D.new()
	fm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	fm.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	fm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	fm.albedo_texture = _soft_dot()
	fm.billboard_mode = BaseMaterial3D.BILLBOARD_ENABLED
	fm.billboard_keep_scale = true
	fm.no_depth_test = true
	fm.disable_receive_shadows = true
	flash.material_override = fm
	flash.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	root.add_child(flash)

	# impact ring for kicks (faces along the hit direction, set in the script)
	var ring := MeshInstance3D.new()
	ring.name = "Ring"
	var rq := QuadMesh.new()
	rq.size = Vector2(1.0, 1.0)
	ring.mesh = rq
	var rm := StandardMaterial3D.new()
	rm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	rm.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	rm.cull_mode = BaseMaterial3D.CULL_DISABLED
	rm.albedo_texture = _radial_texture(PackedFloat32Array([0.0, 0.62, 0.82, 1.0]),
			PackedColorArray([Color(1, 1, 1, 0), Color(1, 1, 1, 0), Color(1, 1, 1, 1), Color(1, 1, 1, 0)]))
	rm.disable_receive_shadows = true
	ring.material_override = rm
	ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	ring.visible = false
	root.add_child(ring)

	var light := OmniLight3D.new()
	light.name = "Light"
	light.light_color = Color(1.0, 0.85, 0.6)
	light.light_energy = 1.6
	light.omni_range = 3.0
	light.shadow_enabled = false
	root.add_child(light)
	return root


# ---------------------------------------------------------------------------------------------------------- dust puff
func _build_dust_puff() -> Node:
	var root := Node3D.new()
	root.name = "DustPuff"
	root.set_script(load("res://scripts/world/dust_puff.gd"))
	var puff := _dust_particles("Puff")
	puff.flatness = 0.55
	root.add_child(puff)
	return root
