class_name PlayerVisual
extends Node3D
## Turns the physical state of the Player into a pose: clip selection, synced run cycle, physically derived lean,
## whole-body flip and twist rotation, weapons, cloth. Never influences the movement.

const MODEL := "res://assets/models/player.glb"
const COM := Vector3(0, 1.0, 0)
const LOOPED := ["drop_stab", "drop_stomp", "drop_axe", "idle", "walk", "run", "sprint", "skid", "fall", "slide", "air_tuck", "air_layout", "air_kick", "dive_kick", "wallrun_left", "wallrun_right", "ledge_hang", "combat_idle", "block", "phone_hold"]
const LOWER := ["Root", "Hips", "UpperLeg", "LowerLeg", "Foot", "Toes"]
## weapon -> [model path, blade tip distance from the grip]
const WEAPONS := {
	&"sword": ["res://assets/models/sword.glb", 0.92],
	&"longsword": ["res://assets/models/weapons/longsword.glb", 0.905],
	&"katana": ["res://assets/models/weapons/katana.glb", 0.87],
	&"falchion": ["res://assets/models/weapons/falchion.glb", 0.817],
	&"rapier": ["res://assets/models/weapons/rapier.glb", 1.0],
	&"gladius": ["res://assets/models/weapons/gladius.glb", 0.597],
	&"knife": ["res://assets/models/knife.glb", 0.22],
}

var player: Player
var skeleton: Skeleton3D
var anim: AnimationPlayer
var tree: AnimationTree
var cloth: ClothSim
var polish: PosePolish
var pivot: Node3D

var _clips := {}
var _full := ""
var _one_shot := ""
var _one_shot_left := 0.0
var _phase_rate := 1.0
var _yaw := 0.0
var _lean := Vector2.ZERO
var _prev_vel := Vector3.ZERO
var _settle := Quaternion.IDENTITY
var _last_air_q := Quaternion.IDENTITY
var _was_air := false
var _weapon_nodes := {}
var _sheathed_nodes := {}
var _hand: BoneAttachment3D
var _sheath: BoneAttachment3D
var _step_phase := 0.0
var _swing_pose := 0.0
var phone: Node3D
var _lid: Node3D
var _screen: Node3D
var _lid_open := 0.0
var _bar_q := Quaternion.IDENTITY
var _was_bar := false
var _blade_node: AnimationNodeOneShot
const LID_CLOSED := deg_to_rad(179.0)
var _foot_l := -1
var _foot_r := -1


func _ready() -> void:
	player = get_parent() as Player
	pivot = Node3D.new()
	pivot.name = "Pivot"
	add_child(pivot)
	var ring := DropMarker.new()
	ring.player = player
	add_child(ring)
	if ResourceLoader.exists(MODEL):
		var m := (load(MODEL) as PackedScene).instantiate() as Node3D
		pivot.add_child(m)
		skeleton = _find(m, "Skeleton3D") as Skeleton3D
		anim = _find(m, "AnimationPlayer") as AnimationPlayer
	if skeleton == null or anim == null:
		_fallback()
		return
	_foot_l = ClothSim.find_bone(skeleton, "Foot.L")
	_foot_r = ClothSim.find_bone(skeleton, "Foot.R")
	_build_tree()
	_build_weapons()
	_build_phone()
	polish = PosePolish.new()
	polish.name = "PosePolish"
	skeleton.add_child(polish)
	polish.setup(player)
	cloth = ClothSim.new()
	cloth.name = "ClothSim"
	skeleton.add_child(cloth)
	_yaw = _heading_yaw()


func _find(n: Node, cls: String) -> Node:
	if n.is_class(cls):
		return n
	for c in n.get_children():
		var r := _find(c, cls)
		if r != null:
			return r
	return null


func _fallback() -> void:
	var mi := MeshInstance3D.new()
	var cm := CapsuleMesh.new()
	cm.radius = 0.3
	cm.height = 1.8
	mi.mesh = cm
	mi.position.y = 0.9
	pivot.add_child(mi)


func _build_tree() -> void:
	for lib in anim.get_animation_library_list():
		for a in anim.get_animation_library(lib).get_animation_list():
			var full := String(a) if lib == &"" else "%s/%s" % [lib, a]
			var res := anim.get_animation(full)
			res.loop_mode = Animation.LOOP_LINEAR if String(a) in LOOPED else Animation.LOOP_NONE
			# cloth bones belong to the solver
			for t in range(res.get_track_count() - 1, -1, -1):
				var parts := String(res.track_get_path(t).get_concatenated_subnames()).replace("_", ".").split(".")
				if parts.size() == 3 and parts[1].is_valid_int():
					res.remove_track(t)
			_clips[String(a)] = {"path": full, "len": res.length}
	var bt := AnimationNodeBlendTree.new()
	# run cycle: walk, run and sprint stay in phase while they blend
	var bs := AnimationNodeBlendSpace1D.new()
	bs.min_space = 0.0
	bs.max_space = 9.0
	bs.sync_mode = AnimationNodeBlendSpace1D.SYNC_MODE_CYCLIC_CONSTANT
	bs.cyclic_length = 1.0
	for e: Array in [["walk", 1.4], ["run", 4.2], ["sprint", 6.9]]:
		if _clips.has(e[0]):
			bs.add_blend_point(_clip_node(e[0]), e[1], -1, e[0])
	bt.add_node(&"cycle", bs)
	bt.add_node(&"cycle_ts", AnimationNodeTimeScale.new())
	bt.connect_node(&"cycle_ts", 0, &"cycle")
	bt.add_node(&"idle", _clip_node("idle"))
	bt.add_node(&"loco", AnimationNodeBlend2.new())
	bt.connect_node(&"loco", 0, &"idle")
	bt.connect_node(&"loco", 1, &"cycle_ts")
	# every other clip is one input of a cross-fading switch
	var names: Array = _clips.keys().filter(func(c: String) -> bool: return not c in ["idle", "walk", "run", "sprint"] and not c.begins_with("attack") and c != "air_attack")
	var sw := AnimationNodeTransition.new()
	sw.xfade_time = 0.12
	sw.allow_transition_to_self = true
	sw.input_count = names.size() + 1
	sw.set_input_name(0, "loco")
	sw.set_input_reset(0, false)
	bt.add_node(&"full", sw)
	bt.connect_node(&"full", 0, &"loco")
	for i in names.size():
		var nm: String = names[i]
		sw.set_input_name(i + 1, nm)
		sw.set_input_reset(i + 1, true)
		bt.add_node(StringName("c_" + nm), _clip_node(nm))
		bt.add_node(StringName("t_" + nm), AnimationNodeTimeScale.new())
		if nm == "bar_swing":
			bt.add_node(&"s_bar_swing", AnimationNodeTimeSeek.new())
			bt.connect_node(&"s_bar_swing", 0, &"c_bar_swing")
			bt.connect_node(&"t_bar_swing", 0, &"s_bar_swing")
		else:
			bt.connect_node(StringName("t_" + nm), 0, StringName("c_" + nm))
		bt.connect_node(&"full", i + 1, StringName("t_" + nm))
	# blade strikes: upper body only, on top of whatever the legs are doing
	var atk: Array = ["attack_1", "attack_2", "attack_3", "air_attack"].filter(func(c: String) -> bool: return _clips.has(c))
	bt.add_node(&"blade", AnimationNodeOneShot.new())
	bt.connect_node(&"blade", 0, &"full")
	if not atk.is_empty():
		var at := AnimationNodeTransition.new()
		at.xfade_time = 0.06
		at.allow_transition_to_self = true
		at.input_count = atk.size()
		bt.add_node(&"atk", at)
		for i in atk.size():
			at.set_input_name(i, atk[i])
			at.set_input_reset(i, true)
			bt.add_node(StringName("c_" + atk[i]), _clip_node(atk[i]))
			bt.connect_node(&"atk", i, StringName("c_" + atk[i]))
		bt.add_node(&"atk_ts", AnimationNodeTimeScale.new())
		bt.connect_node(&"atk_ts", 0, &"atk")
		var os := bt.get_node(&"blade") as AnimationNodeOneShot
		_blade_node = os
		os.fadein_time = 0.06
		os.fadeout_time = 0.18
		os.filter_enabled = true
		var ref := anim.get_animation(_clips[atk[0]].path)
		for t in ref.get_track_count():
			var path := ref.track_get_path(t)
			var bone := String(path.get_concatenated_subnames())
			if not LOWER.any(func(l: String) -> bool: return bone.begins_with(l)):
				os.set_filter_path(path, true)
		bt.connect_node(&"blade", 1, &"atk_ts")
	bt.connect_node(&"output", 0, &"blade")
	tree = AnimationTree.new()
	tree.name = "AnimationTree"
	tree.tree_root = bt
	anim.get_parent().add_child(tree)
	tree.anim_player = tree.get_path_to(anim)
	tree.active = true
	if _clips.has("bar_swing"):
		tree.set("parameters/t_bar_swing/scale", 0.0)
	_play("loco", 0.0)


func _clip_node(clip: String) -> AnimationNodeAnimation:
	var n := AnimationNodeAnimation.new()
	if _clips.has(clip):
		n.animation = _clips[clip].path
	return n


func _play(clip: String, fade := 0.12, restart := false) -> void:
	if tree == null or (clip == _full and not restart) or (clip != "loco" and not _clips.has(clip)):
		return
	_full = clip
	if fade > 0.0 and polish != null:
		polish.transition()
	((tree.tree_root as AnimationNodeBlendTree).get_node(&"full") as AnimationNodeTransition).xfade_time = 0.0
	tree.set("parameters/full/transition_request", clip)


func _shot(clip: String, dur := 0.0, fade := 0.08) -> void:
	if not _clips.has(clip):
		return
	var length: float = _clips[clip].len
	var d := dur if dur > 0.0 else length
	tree.set("parameters/t_%s/scale" % clip, length / d)
	_play(clip, fade, true)
	_one_shot = clip
	_one_shot_left = d


## Called by the Player at the moment something happens.
func on_event(event: StringName) -> void:
	if event == &"phone_hold":
		_lid_open = 1.0
	if event == &"teleport":
		_settle = Quaternion.IDENTITY
		_was_air = false
		_yaw = _heading_yaw()
		_one_shot_left = 0.0
		if cloth != null:
			cloth.reset()
			polish.reset()
		return
	if tree == null:
		return
	match event:
		&"jump": _shot("jump", 0.35, 0.05)
		&"land": _shot("land", 0.3, 0.06)
		&"land_light": _shot("land", 0.18, 0.08)
		&"land_precision": _shot("land_precision", 0.45, 0.06)
		&"stumble": _shot("stumble", 0.6, 0.06)
		&"bail": _shot("bail", 0.8, 0.05)
		&"get_up": _shot("get_up", 0.9, 0.05)
		&"roll": _shot("roll", 0.6, 0.06)
		&"wall_step": _shot("wall_step", 0.4, 0.05)
		&"wall_jump": _shot("wall_jump_right" if player.kick_side < 0 and _clips.has("wall_jump_right") else "wall_jump", 0.35, 0.05)
		&"kick_front": _shot("kick_front", 0.45, 0.05)
		&"drop_stab_hit", &"drop_axe_hit", &"drop_stomp_hit": _shot(String(event), 0.0, 0.05)
		&"mantle": _shot("mantle", player._move_dur, 0.08)
		&"vault", &"vault_onto": _shot("vault", player._move_dur, 0.07)
		&"vault_kong": _shot("vault_kong", player._move_dur, 0.07)
		&"vault_step": _shot("vault_step", player._move_dur, 0.08)
		&"slide": _one_shot_left = 0.0
		&"phone_out": _shot("phone_out", Player.PHONE_TIME, 0.15)
		&"phone_away": _shot("phone_away", Player.PHONE_TIME, 0.1)


func on_blade(index: int, dur: float, in_air: bool) -> void:
	if tree == null:
		return
	var clip := "attack_%d" % (index + 1)
	if in_air and index == 0 and _clips.has("air_attack"):
		clip = "air_attack"
	if not _clips.has(clip):
		return
	# standing still the whole body strikes (lunge, hip drive); while moving only the upper body does
	_blade_node.filter_enabled = player.state != Player.St.GROUND or player.hspeed > 1.0
	tree.set("parameters/atk_ts/scale", float(_clips[clip].len) / dur)
	tree.set("parameters/atk/transition_request", clip)
	tree.set("parameters/blade/request", AnimationNodeOneShot.ONE_SHOT_REQUEST_FIRE)


func _heading_yaw() -> float:
	return atan2(player.heading.x, player.heading.z)


func _physics_process(dt: float) -> void:
	if player == null:
		return
	_update_body(dt)
	if tree != null:
		_one_shot_left = maxf(_one_shot_left - dt, 0.0)
		_choose_clip()
		_update_cycle(dt)
	if cloth != null:
		cloth.floor_y = player.global_position.y if player.is_on_floor() else -INF
	_update_weapons()
	_update_phone(dt)
	_update_sounds(dt)


func _update_body(dt: float) -> void:
	# --- heading (fast, but never a snap) ---
	var target := _heading_yaw()
	_yaw = lerp_angle(_yaw, target, 1.0 - exp(-18.0 * dt))
	var hb := Basis(Vector3.UP, _yaw)
	# --- lean: the body line points against the felt acceleration, like a real runner ---
	var acc := (player.velocity - _prev_vel) / dt
	_prev_vel = player.velocity
	var lean_t := Vector2.ZERO
	if player.state == Player.St.GROUND and player._coyote > 0.0:
		var la := hb.inverse() * acc
		lean_t.x = clampf(atan2(la.z, 9.81) * 0.35, -0.22, 0.20)
		lean_t.y = clampf(atan2(la.x, 9.81) * 0.75, -0.45, 0.45)
	_lean = _lean.lerp(lean_t, 1.0 - exp(-9.0 * dt))
	# --- hanging on a bar: the body points from the hands to the centre of mass ---
	if player.state == Player.St.SWING:
		_bar_q = _bar_q.slerp(Quaternion(Vector3.LEFT, player.swing_angle), 1.0 - exp(-26.0 * dt))
	elif player.flip_active:
		_bar_q = Quaternion.IDENTITY
	else:
		if _was_bar:
			_bar_q = Quaternion(Vector3.LEFT, player.release_angle)
		_bar_q = _bar_q.slerp(Quaternion.IDENTITY, 1.0 - exp(-(5.0 if player.airborne else 16.0) * dt))
	_was_bar = player.state == Player.St.SWING
	var q := _bar_q * Quaternion(Vector3.RIGHT, _lean.x) * Quaternion(Vector3.BACK, -_lean.y)
	# --- flips and twists rotate the whole body around its centre of mass ---
	var pivot_pos := Vector3.ZERO
	if player.state == Player.St.AIR:
		var flip := Quaternion(player.flip_axis_local, player.flip_angle) if player.flip_active else Quaternion.IDENTITY
		_last_air_q = flip * Quaternion(Vector3.UP, player.twist_angle)
		_settle = Quaternion.IDENTITY
		_was_air = true
		q = _last_air_q * q
	else:
		if _was_air:
			_was_air = false
			# what is left of the rotation at touchdown is blended out instead of popping
			_settle = Quaternion(Vector3.UP, wrapf(_yaw + player.twist_angle - target, -PI, PI))
			if player.flip_angle != 0.0:
				_settle = Quaternion(player.flip_axis_local, wrapf(player.flip_angle, -PI, PI)) * _settle
			_yaw = target
			hb = Basis(Vector3.UP, _yaw)
		_settle = _settle.slerp(Quaternion.IDENTITY, 1.0 - exp(-14.0 * dt))
		q = _settle * q
	var around := COM if player.airborne or _settle.get_angle() > 0.02 else Vector3.ZERO
	pivot_pos = around - q * around
	# wall run: the body tilts away from the wall is part of the clip; scripted moves follow the heading
	global_transform = Transform3D(hb, player.global_position)
	pivot.transform = Transform3D(Basis(q), pivot_pos)


func _choose_clip() -> void:
	var s := player.state
	if _one_shot_left > 0.0:
		# a running one-shot is only cut short when it no longer fits the state
		var air_only := _one_shot in ["jump", "wall_step", "wall_jump", "wall_jump_right", "drop_stomp_hit"]
		if s == Player.St.FINISH or (s == Player.St.AIR and player.drop_move != &"" and player.drop_done):
			return
		if not (air_only and s != Player.St.AIR) and not (s == Player.St.AIR and (player.flip_active or player.dive_kick > 0.0 or not air_only)) and s != Player.St.WALLRUN and s != Player.St.HANG and s != Player.St.SWING and s != Player.St.SLIDE:
			return
		_one_shot_left = 0.0
	match s:
		Player.St.GROUND when player.phone_state == Player.Ph.HOLD or player.phone_state == Player.Ph.OUT:
			_play("phone_hold", 0.1)
		Player.St.GROUND:
			if player.skidding:
				_play("skid", 0.14)
			elif player.weapon_drawn and player.hspeed < 0.3 and _clips.has("combat_idle"):
				_play("combat_idle", 0.2)
			else:
				_play("loco", 0.14)
		Player.St.AIR:
			if player.drop_move != &"":
				_play(String("drop_" + player.drop_move), 0.1)
			elif player.kick_out > 0.0:
				_play("air_kick", 0.07)
			elif player.dive_kick > 0.0:
				_play("dive_kick", 0.08)
			elif player.flip_active:
				_play("air_tuck" if player.tuck > 0.45 else "air_layout", 0.14)
			elif player.tuck > 0.45:
				_play("air_tuck", 0.16)
			else:
				_play("fall", 0.25)
		Player.St.SLIDE: _play("slide", 0.12)
		Player.St.WALLRUN: _play("wallrun_left" if player.wall_side > 0 else "wallrun_right", 0.1)
		Player.St.HANG: _play("ledge_hang", 0.12)
		Player.St.SWING:
			_play("bar_swing", 0.1)
			# legs trail on the way back and whip up on the way to the front
			var w := clampf(sin(player.swing_angle) * 0.9 + player.swing_vel * 0.09, -1.0, 1.0)
			_swing_pose = lerpf(_swing_pose, w, 1.0 - exp(-12.0 * get_physics_process_delta_time()))
			tree.set("parameters/s_bar_swing/seek_request", (0.5 + 0.5 * _swing_pose) * 0.999)
		_: pass


func _update_cycle(dt: float) -> void:
	var v := player.hspeed
	tree.set("parameters/cycle/blend_position", clampf(v, 1.4, 6.9))
	# metres covered per cycle by the clips at their natural speed; above it the flight phase gets longer
	var stride := lerpf(1.4, 2.8, clampf((v - 1.4) / 2.8, 0.0, 1.0))
	if v > 4.2:
		stride = lerpf(2.8, 3.45, clampf((v - 4.2) / 2.7, 0.0, 1.0)) + maxf(v - 6.9, 0.0) * 0.25
	_phase_rate = v / stride
	tree.set("parameters/cycle_ts/scale", _phase_rate)
	var cur: float = tree.get("parameters/loco/blend_amount")
	tree.set("parameters/loco/blend_amount", move_toward(cur, clampf(v / 1.2, 0.0, 1.0), 6.0 * dt))


func _build_weapons() -> void:
	_hand = BoneAttachment3D.new()
	skeleton.add_child(_hand)
	_hand.bone_idx = ClothSim.find_bone(skeleton, "Weapon.R")
	_sheath = BoneAttachment3D.new()
	skeleton.add_child(_sheath)
	_sheath.bone_idx = ClothSim.find_bone(skeleton, "Sheath.L")
	for w: StringName in WEAPONS:
		if ResourceLoader.exists(WEAPONS[w][0]):
			var n := (load(WEAPONS[w][0]) as PackedScene).instantiate() as Node3D
			_hand.add_child(n)
			n.visible = false
			_weapon_nodes[w] = n
			var inside := _without_blade(n)
			_sheath.add_child(inside)
			inside.visible = false
			_sheathed_nodes[w] = inside


func _build_phone() -> void:
	var path := "res://assets/models/phone.glb"
	var b := ClothSim.find_bone(skeleton, "Phone.L")
	if b < 0 or not ResourceLoader.exists(path):
		return
	var at := BoneAttachment3D.new()
	skeleton.add_child(at)
	at.bone_idx = b
	phone = (load(path) as PackedScene).instantiate() as Node3D
	at.add_child(phone)
	_lid = phone.find_child("Lid", true, false) as Node3D
	_screen = phone.find_child("Screen", true, false) as Node3D
	phone.visible = false


func _update_phone(dt: float) -> void:
	if phone == null:
		return
	var st := player.phone_state
	var t := player.phone_time / Player.PHONE_TIME
	# in the pocket until the hand comes out with it, and again once it slides back in
	phone.visible = st == Player.Ph.HOLD or (st == Player.Ph.OUT and t > 0.3) or (st == Player.Ph.IN and t < 0.68)
	var open := 1.0 if st == Player.Ph.HOLD or (st == Player.Ph.OUT and t > 0.72) else 0.0
	if st == Player.Ph.IN and t < 0.18:
		open = 1.0
	_lid_open = move_toward(_lid_open, open, dt / 0.13)
	if _lid != null:
		_lid.rotation.x = LID_CLOSED * (1.0 - _lid_open)


func get_phone_screen_transform() -> Transform3D:
	if _screen is MeshInstance3D:
		var box := (_screen as MeshInstance3D).get_aabb()
		var xf := _screen.get_global_transform_interpolated() if is_inside_tree() else _screen.global_transform
		return Transform3D(xf.basis.orthonormalized(), xf * box.get_center())
	return Transform3D(global_basis * Basis(Vector3.UP, PI), player.global_position + Vector3(0, 1.5, 0) + player.heading * 0.33)


func available_weapons() -> Array[StringName]:
	var out: Array[StringName] = []
	for w: StringName in WEAPONS:
		if _weapon_nodes.has(w):
			out.append(w)
	return out


func _update_weapons() -> void:
	for w: StringName in _weapon_nodes:
		var n: Node3D = _weapon_nodes[w]
		var current := w == player.weapon_name
		n.visible = current and player.weapon_drawn
		# the knife has no place in the long scabbard, so it only shows while it is drawn
		(_sheathed_nodes[w] as Node3D).visible = current and not player.weapon_drawn and w != &"knife"


## Copy of a weapon whose blade ends at the scabbard mouth, so curved or wide blades never stick out of it.
func _without_blade(src: Node3D) -> Node3D:
	var out := Node3D.new()
	for mi: MeshInstance3D in src.find_children("*", "MeshInstance3D", true, false) + ([src] if src is MeshInstance3D else []):
		var cut := ArrayMesh.new()
		for i in mi.mesh.get_surface_count():
			var arr := mi.mesh.surface_get_arrays(i)
			var v: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
			var idx: PackedInt32Array = arr[Mesh.ARRAY_INDEX]
			var keep := PackedInt32Array()
			for t in range(0, idx.size(), 3):
				if maxf(v[idx[t]].y, maxf(v[idx[t + 1]].y, v[idx[t + 2]].y)) < 0.155:
					keep.append_array([idx[t], idx[t + 1], idx[t + 2]])
			if keep.is_empty():
				continue
			arr[Mesh.ARRAY_INDEX] = keep
			cut.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
			cut.surface_set_material(cut.get_surface_count() - 1, mi.get_active_material(i))
		var m := MeshInstance3D.new()
		m.mesh = cut
		m.transform = mi.transform if mi != src else Transform3D.IDENTITY
		out.add_child(m)
	return out


func get_blade_tip() -> Variant:
	if _hand == null or not player.weapon_drawn:
		return null
	return _hand.global_transform * Vector3(0, WEAPONS[player.weapon_name][1], 0)


func get_feet_point() -> Variant:
	if skeleton == null or _foot_l < 0:
		return null
	var a := skeleton.get_bone_global_pose(_foot_l).origin
	var b := skeleton.get_bone_global_pose(_foot_r).origin
	return skeleton.global_transform * ((a + b) * 0.5)


func _update_sounds(dt: float) -> void:
	var s := get_node_or_null(^"/root/Sfx")
	if s == null:
		return
	if s.has_method(&"set_wind"):
		s.call(&"set_wind", player.velocity.length(), absf(player.spin_speed))
	if s.has_method(&"set_exertion"):
		s.call(&"set_exertion", player.exertion)
	# two foot contacts per cycle, at the same phase as the clips
	if (player.state == Player.St.GROUND and player.hspeed > 0.6 and not player.skidding) or player.state == Player.St.WALLRUN:
		var before := floorf(_step_phase * 2.0)
		_step_phase += dt * maxf(_phase_rate, 1.9 if player.state == Player.St.WALLRUN else 0.0)
		if floorf(_step_phase * 2.0) != before:
			s.call(&"footstep", player.global_position, player.hspeed)
	else:
		_step_phase = 0.0
