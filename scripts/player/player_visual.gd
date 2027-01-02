class_name PlayerVisual
extends Node3D
## Turns the physical state of the Player into a pose: clip selection, synced run cycle, physically derived lean,
## whole-body flip and twist rotation, weapons, cloth. Never influences the movement.

const MODELS := ["res://assets/models/player_hoodie.glb", "res://assets/models/player.glb"]
## Clips that play as a layer over the movement (upper body while moving, whole body when standing).
const STRIKE_CLIPS := ["attack_1", "attack_2", "attack_3", "air_attack", "combo_1", "combo_2", "combo_3", "combo_4", "combo_5", "combo_6", "combo_air_1", "combo_air_2", "draw_back", "return_back", "run_combo_1", "run_combo_2", "run_combo_3", "flip_front_slash", "flip_back_slash", "flip_side_slash", "cork_slash", "dive_slash", "walljump_slash", "vault_slash", "box_slide_slash", "slide_slash", "wallrun_slash", "wallrun_slash_right", "bar_slash", "roll_slash", "fakie_slash"]
## These replace the whole body, the others leave the legs to the movement.
const FULL_BODY := ["run_combo_3", "flip_front_slash", "flip_back_slash", "flip_side_slash", "cork_slash", "dive_slash", "walljump_slash", "roll_slash"]
const COM := Vector3(0, 1.0, 0)
const LOOPED := ["run_sword", "shimmy_left", "shimmy_right", "twist_slash", "twist_slash_ground", "drop_stab", "drop_stomp", "drop_axe", "idle", "walk", "run", "sprint", "skid", "fall", "slide", "box_slide", "wall_run_up", "air_tuck", "air_layout", "air_kick", "dive_kick", "wallrun_left", "wallrun_right", "ledge_hang", "combat_idle", "block", "phone_hold"]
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
var ragdoll: Ragdoll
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
var _model: Node3D
## The sword while it floats behind his back (world space, follows with a spring).
var _float: Node3D
var _float_nodes := {}
var _scabbards := {}
var _float_vel := Vector3.ZERO
var _float_blend := 1.0              # 0 = in the hand, 1 = at its place behind the back
var _float_time := 0.0
var _between_last := Quaternion.IDENTITY
var _float_frame := -1
const FLOAT_SLANT := deg_to_rad(16.0)
var _slant := 1.0
var _bounce := 0.0
var _bounce_ph := 0.0
var _float_pos := Vector3.ZERO
var _float_q := Quaternion.IDENTITY
var _chest_i := -1
## Part of the draw clip at which the hand closes around the floating grip.
const DRAW_GRAB := 0.40
var _sheath: BoneAttachment3D
## Scabbard and sheathed hilt hang here; it swings around the scabbard mouth, out of the way of legs and floor.
var _sheath_swing: Node3D
var _swing_q := Quaternion.IDENTITY
var _hip_blend := 1.0                # 0 = in the hand, 1 = in the scabbard
const MOUTH := 0.10                  # distance grip - scabbard mouth
const HIP_DRAW := 0.10
const HIP_RETURN := 0.32
## Leg thickness with clothes (thigh, shin) for [hoodie, knight].
const LEG_R := [[0.114, 0.104], [0.100, 0.080]]
var _leg_bones := PackedInt32Array()
var _step_phase := 0.0
var _hang_lag := 0.0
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
	_load_model()
	var st := get_node_or_null(^"/root/Settings")
	if st != null:
		st.connect(&"changed", func(k: StringName) -> void:
			if k == &"player_model":
				_load_model.call_deferred())


## Builds everything that depends on the character model; called again when another character is chosen.
func _load_model() -> void:
	if _model != null:
		pivot.remove_child(_model)
		_model.queue_free()
		_model = null
		ragdoll = null
		_weapon_nodes.clear()
		_sheathed_nodes.clear()
		_scabbards.clear()
		_clips.clear()
		_chest_i = -1
		_full = ""
		_one_shot_left = 0.0
		tree = null
		skeleton = null
		anim = null
		if _float != null:
			_float.queue_free()
			_float = null
	var path: String = MODELS[int(player.setting(&"player_model", 0))]
	if not ResourceLoader.exists(path):
		path = MODELS[1]
	if ResourceLoader.exists(path):
		var m := (load(path) as PackedScene).instantiate() as Node3D
		_model = m
		_sharpen(m)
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
	ragdoll = Ragdoll.new()
	ragdoll.name = "Ragdoll"
	skeleton.add_child(ragdoll)
	ragdoll.setup(player, pivot, anim.get_animation(_clips["get_up"].path) if _clips.has("get_up") else null)
	cloth = ClothSim.new()
	cloth.name = "ClothSim"
	skeleton.add_child(cloth)
	_yaw = _heading_yaw()


## Textures seen at a flat angle stay sharp instead of smearing or flickering; cloth, leather and steel get their fine layer.
func _sharpen(root: Node) -> void:
	for mi: MeshInstance3D in root.find_children("*", "MeshInstance3D", true, false) + ([root] if root is MeshInstance3D else []):
		for i in mi.mesh.get_surface_count():
			var mat := mi.mesh.surface_get_material(i) as BaseMaterial3D
			if mat != null:
				mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	DetailMaterials.apply_to(root)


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
	if _clips.has("mantle") and not _clips.has("mantle_down"):
		var own := AnimationLibrary.new()
		own.add_animation(&"mantle_down", _reversed(anim.get_animation(_clips["mantle"].path)))
		anim.add_animation_library(&"own", own)
		_clips["mantle_down"] = {"path": "own/mantle_down", "len": own.get_animation(&"mantle_down").length}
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
	if _clips.has("run_sword"):
		# with the sword in hand the arms carry it low behind the hip; the legs stay with the normal run
		bt.add_node(&"carry", AnimationNodeBlend2.new())
		bt.add_node(&"c_run_sword", _clip_node("run_sword"))
		bt.add_node(&"s_run_sword", AnimationNodeTimeSeek.new())
		bt.connect_node(&"s_run_sword", 0, &"c_run_sword")
		var cb := bt.get_node(&"carry") as AnimationNodeBlend2
		cb.filter_enabled = true
		var ra := anim.get_animation(_clips["run_sword"].path)
		for t in ra.get_track_count():
			var tp := ra.track_get_path(t)
			var tb := String(tp.get_concatenated_subnames())
			if tb.contains("Arm") or tb.contains("Hand") or tb.contains("Shoulder") or tb.contains("Weapon"):
				cb.set_filter_path(tp, true)
		bt.connect_node(&"carry", 0, &"cycle_ts")
		bt.connect_node(&"carry", 1, &"s_run_sword")
		bt.connect_node(&"loco", 1, &"carry")
	else:
		bt.connect_node(&"loco", 1, &"cycle_ts")
	# every other clip is one input of a cross-fading switch
	var names: Array = _clips.keys().filter(func(c: String) -> bool: return not c in ["idle", "walk", "run", "sprint", "run_sword"] and not c in STRIKE_CLIPS)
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
	var atk: Array = STRIKE_CLIPS.filter(func(c: String) -> bool: return _clips.has(c))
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
			ragdoll.reset()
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
		&"get_up": _shot("get_up", player._getup_dur, 0.05)
		&"roll": _shot("roll", 0.6, 0.06)
		&"wall_step": _shot("wall_step", 0.4, 0.05)
		&"wall_jump": _shot("wall_jump_right" if player.kick_side < 0 and _clips.has("wall_jump_right") else "wall_jump", 0.35, 0.05)
		&"kick_front", &"kick_round", &"kick_spin": _shot(String(event) if _clips.has(String(event)) else "kick_front", player.kick_dur, 0.05)
		&"drop_stab_hit", &"drop_axe_hit", &"drop_stomp_hit": _shot(String(event), 0.0, 0.05)
		&"mantle": _shot("mantle", player._move_dur, 0.08)
		&"vault":
			_one_shot_left = 0.0
			_play("box_slide" if _clips.has("box_slide") else "slide", 0.07)
		&"vault_spin": _shot("vault_spin" if spin_in_clip() else "vault", player._move_dur, 0.07)
		&"vault_stand", &"vault_drop": _shot("vault", player._move_dur, 0.1)
		&"lower": _shot("mantle_down", player._move_dur, 0.12)
		&"vault_flip": _shot("vault_kong", player._move_dur * 2.2, 0.06)
		&"box_up": _shot("box_slide_up", Player.RISE_TIME + 0.04, 0.06)
		&"box_up_run": _shot("box_slide_run" if _clips.has("box_slide_run") else "box_slide_up", Player.RISE_TIME + 0.02, 0.06)
		&"step_up": _shot("step_up" if _clips.has("step_up") else "jump", player._move_dur, 0.05)
		&"vault_kong": _shot("vault_kong", player._move_dur, 0.07)
		&"vault_step": _shot("vault_step", player._move_dur, 0.08)
		&"slide": _one_shot_left = 0.0
		&"phone_out": _shot("phone_out", Player.PHONE_TIME, 0.15)
		&"phone_away": _shot("phone_away", Player.PHONE_TIME, 0.1)


## The spin vault clip turns to the left by itself; to the right the body is turned here.
func spin_in_clip() -> bool:
	return _clips.has("vault_spin") and player._over_side > 0.0


## Climbing down is the climb played backwards.
func _reversed(src: Animation) -> Animation:
	var out := src.duplicate(true) as Animation
	for t in out.get_track_count():
		for k in range(out.track_get_key_count(t) - 1, -1, -1):
			out.track_remove_key(t, k)
		for k in src.track_get_key_count(t):
			out.track_insert_key(t, src.length - src.track_get_key_time(t, k), src.track_get_key_value(t, k))
	return out


func on_blade(clip_name: StringName, dur: float) -> void:
	if tree == null:
		return
	var clip := String(clip_name)
	if not _clips.has(clip):
		clip = "air_attack" if player.state == Player.St.AIR else "attack_%d" % (posmod(player.blade_index, 3) + 1)
	if not _clips.has(clip):
		return
	# standing still the whole body strikes (lunge, hip drive); while moving only the upper body does
	_blade_node.filter_enabled = not clip in FULL_BODY and (player.state != Player.St.GROUND or player.hspeed > 1.0)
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
		# getting up at an edge: the legs still hang down beside it, there is no floor under the cloth
		if ragdoll != null and ragdoll.is_on() and ragdoll.hips_position().y < cloth.floor_y + 0.04:
			cloth.floor_y = -INF
	_update_weapons()
	_update_phone(dt)
	_update_sounds(dt)


func _update_body(dt: float) -> void:
	if ragdoll != null and ragdoll.is_on():
		if player.state == Player.St.BAIL or player.state == Player.St.GETUP:
			# the physics has the body; the model node only follows the pelvis
			_yaw = _heading_yaw()
			_lean = Vector2.ZERO
			_prev_vel = player.velocity
			_settle = Quaternion.IDENTITY
			_bar_q = Quaternion.IDENTITY
			_was_air = false
			_was_bar = false
			global_transform = Transform3D(Basis(Vector3.UP, _yaw), player.global_position)
			pivot.transform = ragdoll.pivot_transform(global_transform, dt)
			return
		ragdoll.reset()
	# --- heading (fast, but never a snap) ---
	var target := _heading_yaw()
	_yaw = lerp_angle(_yaw, target, 1.0 - exp(-26.0 * dt))
	var hb := Basis(Vector3.UP, _yaw)
	# --- lean: the body line points against the felt acceleration, like a real runner ---
	var acc := (player.velocity - _prev_vel) / dt
	_prev_vel = player.velocity
	var lean_t := Vector2.ZERO
	if player.state == Player.St.GROUND and player._coyote > 0.0:
		var la := hb.inverse() * acc
		lean_t.x = clampf(atan2(la.z, 9.81) * 0.28, -0.15, 0.15)
		lean_t.y = clampf(atan2(la.x, 9.81) * 0.06, -0.07, 0.07)     # just a hint (4 degrees at most)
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
		q = _settle * q * Quaternion(Vector3.UP, player.spin_turn + (0.0 if _one_shot == "vault_spin" else player.vault_turn))
	# hanging: the hips trail a little behind the hands
	_hang_lag = lerpf(_hang_lag, clampf(player.shimmy * 0.09, -0.16, 0.16) if player.state == Player.St.HANG else 0.0, 1.0 - exp(-7.0 * dt))
	if absf(_hang_lag) > 0.0005 and player.state == Player.St.HANG:
		q = Quaternion(Vector3.BACK, _hang_lag) * q
	var around := Vector3(0, Player.HANG_DROP, Player.HANG_BACK) if player.state == Player.St.HANG and _settle.get_angle() < 0.02 else COM if player.airborne or _settle.get_angle() > 0.02 else Vector3.ZERO
	pivot_pos = around - q * around
	# wall run: the body tilts away from the wall is part of the clip; scripted moves follow the heading
	global_transform = Transform3D(hb, player.global_position)
	pivot.transform = Transform3D(Basis(q), pivot_pos)
	if ragdoll != null:
		ragdoll.track()


func _choose_clip() -> void:
	var s := player.state
	if _one_shot_left > 0.0:
		# a running one-shot is only cut short when it no longer fits the state
		var air_only := _one_shot in ["jump", "wall_step", "wall_jump", "wall_jump_right", "drop_stomp_hit"]
		if s == Player.St.FINISH or (s == Player.St.AIR and player.drop_move != &"" and player.drop_done):
			return
		if not (air_only and s != Player.St.AIR) and not (s == Player.St.AIR and (player.flip_active or player.dive_kick > 0.0 or player.spinning or not air_only)) and s != Player.St.WALLRUN and s != Player.St.HANG and s != Player.St.SWING and s != Player.St.SLIDE and (s != Player.St.BOXSLIDE or player.box_up) and s != Player.St.WALLUP:
			return
		_one_shot_left = 0.0
	match s:
		Player.St.GROUND when player.phone_state == Player.Ph.HOLD or player.phone_state == Player.Ph.OUT:
			_play("phone_hold", 0.1)
		Player.St.GROUND:
			if player.spinning and _clips.has("twist_slash_ground"):
				_play("twist_slash_ground", 0.07)
			elif player.skidding:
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
			elif player.spinning and _clips.has("twist_slash") and (not player.flip_active or player.tuck < 0.45):
				_play("twist_slash", 0.09)
			elif player.flip_active:
				_play("air_tuck" if player.tuck > 0.45 else "air_layout", 0.14)
			elif player.tuck > 0.45:
				_play("air_tuck", 0.16)
			else:
				_play("fall", 0.25)
		Player.St.SLIDE: _play("slide", 0.12)
		Player.St.BOXSLIDE when player.box_up: pass
		Player.St.BOXSLIDE: _play("box_slide" if _clips.has("box_slide") else "slide", 0.1)
		Player.St.WALLUP:
			var up := "wall_run_up" if _clips.has("wall_run_up") else "wallrun_left"
			_play(up, 0.08)
			# one cycle = two steps = about 1.25 m of wall
			tree.set("parameters/t_%s/scale" % up, clampf(player.velocity.y / 1.25, 0.6, 3.6) * float(_clips[up].len))
		Player.St.WALLRUN: _play("wallrun_left" if player.wall_side > 0 else "wallrun_right", 0.1)
		Player.St.HANG:
			var go := "shimmy_left" if player.shimmy > 0.0 else "shimmy_right"
			if absf(player.shimmy) > 0.2 and _clips.has(go):
				_play(go, 0.12)
				tree.set("parameters/t_%s/scale" % go, absf(player.shimmy) / Player.SHIMMY)
			else:
				_play("ledge_hang", 0.15)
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
	_phase_rate = v / stride * (-1.0 if player.fakie > 0.0 else 1.0)
	tree.set("parameters/cycle_ts/scale", _phase_rate)
	if _clips.has("run_sword"):
		var len_run: float = tree.get("parameters/cycle/run/current_length")
		if len_run > 0.0:
			var ph: float = tree.get("parameters/cycle/run/current_position") / len_run
			tree.set("parameters/s_run_sword/seek_request", ph * float(_clips["run_sword"].len))
		var ca: float = tree.get("parameters/carry/blend_amount")
		tree.set("parameters/carry/blend_amount", move_toward(ca, 1.0 if player.weapon_drawn else 0.0, 7.0 * dt))
	# full steps from a slow walk on: mixed with the idle the feet would shuffle over the ground
	var cur: float = tree.get("parameters/loco/blend_amount")
	tree.set("parameters/loco/blend_amount", move_toward(cur, clampf(v / 0.6, 0.0, 1.0), 6.0 * dt))


func _build_weapons() -> void:
	_hand = BoneAttachment3D.new()
	skeleton.add_child(_hand)
	_hand.bone_idx = ClothSim.find_bone(skeleton, "Weapon.R")
	_sheath = BoneAttachment3D.new()
	skeleton.add_child(_sheath)
	_sheath.bone_idx = ClothSim.find_bone(skeleton, "Sheath.L")
	_sheath_swing = Node3D.new()
	_sheath.add_child(_sheath_swing)
	_swing_q = Quaternion.IDENTITY
	_hip_blend = 1.0
	_leg_bones.clear()
	for b: String in ["UpperLeg.L", "LowerLeg.L", "Foot.L", "UpperLeg.R", "LowerLeg.R", "Foot.R"]:
		_leg_bones.append(ClothSim.find_bone(skeleton, b))
	skeleton.skeleton_updated.connect(_hang_scabbard)
	skeleton.skeleton_updated.connect(_move_float)
	_float = Node3D.new()
	_float.top_level = true
	_float.physics_interpolation_mode = Node.PHYSICS_INTERPOLATION_MODE_OFF
	add_child(_float)
	_float_nodes.clear()
	_float_blend = 1.0
	for w: StringName in WEAPONS:
		if ResourceLoader.exists(WEAPONS[w][0]):
			var n := (load(WEAPONS[w][0]) as PackedScene).instantiate() as Node3D
			_hand.add_child(n)
			_sharpen(n)
			n.visible = false
			_weapon_nodes[w] = n
			var inside: Node3D = _without_blade(n)
			# every blade has its own scabbard; it only shows while the sword is carried on the hip
			var sp := "res://assets/models/scabbard_%s.glb" % w
			if ResourceLoader.exists(sp):
				var sc := (load(sp) as PackedScene).instantiate() as Node3D
				_sharpen(sc)
				_sheath_swing.add_child(sc)
				sc.visible = false
				_scabbards[w] = sc
			var fl := n.duplicate() as Node3D
			_float.add_child(fl)
			_float_nodes[w] = fl
			_sheath_swing.add_child(inside)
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
	var back := player.draws_from_back()
	var on_hip := int(player.setting(&"sword_carry", 0)) == 1
	for w: StringName in _weapon_nodes:
		var current := w == player.weapon_name
		# the hand has it once it has reached the grip, or once the sword has come out of the scabbard
		var in_hand := player.weapon_drawn and (_float_blend if back else _hip_blend) <= 0.001
		var in_sheath := not back and not player.weapon_drawn and _hip_blend >= 0.999
		(_weapon_nodes[w] as Node3D).visible = current and in_hand
		(_float_nodes[w] as Node3D).visible = current and not in_hand and not in_sheath
		(_sheathed_nodes[w] as Node3D).visible = current and in_sheath
		if _scabbards.has(w):
			(_scabbards[w] as Node3D).visible = current and on_hip


## Runs on the finished pose of every frame. The scabbard hangs on two straps: it gives way to the legs and never goes
## into the floor. Also moves the sword between scabbard and hand.
func _hang_scabbard() -> void:
	if _sheath_swing == null or player == null or player.draws_from_back():
		_hip_blend = 0.0 if player != null and player.weapon_drawn else 1.0
		return
	var dt := get_process_delta_time()
	var bone := skeleton.get_bone_global_pose(_sheath.bone_idx).orthonormalized()
	var mouth := bone * Vector3(0, MOUTH, 0)
	var length := float(WEAPONS[player.weapon_name][1]) + 0.025 - MOUTH
	var dir := bone.basis.y
	# away from the body, to his left
	var side := skeleton.get_bone_global_pose(ClothSim.find_bone(skeleton, "Hips")).basis.x.normalized()
	if side.dot(mouth - skeleton.get_bone_global_pose(_leg_bones[3]).origin) < 0.0:
		side = -side
	var to_sk := skeleton.get_global_transform_interpolated().affine_inverse()
	var up := (to_sk.basis * Vector3.UP).normalized()
	var ground := (to_sk * player.get_global_transform_interpolated().origin).dot(up) + 0.045
	var radii: Array = LEG_R[int(player.setting(&"player_model", 0))]
	for pass_i in 4:
		for leg in 2:
			for part in 2:
				var a := skeleton.get_bone_global_pose(_leg_bones[leg * 3 + part]).origin
				var b := skeleton.get_bone_global_pose(_leg_bones[leg * 3 + part + 1]).origin
				var c := Geometry3D.get_closest_points_between_segments(mouth + dir * minf(0.12, length * 0.5), mouth + dir * length, a, b)
				var need := float(radii[part]) + 0.018
				var gap := c[0] - c[1]
				# past the middle of the leg the way out is still outwards, never through to the other side
				var depth := need - gap.length() if gap.dot(side) > 0.0 else need + gap.length()
				if depth > 0.0:
					var n := (gap.normalized() * maxf(signf(gap.dot(side)), 0.0) + side * 0.8).normalized()
					dir = (c[0] + n * depth * 1.05 - mouth).normalized()
		if player.is_on_floor():
			dir = _above(dir, up, (ground - mouth.dot(up)) / length)
	var inv := bone.basis.inverse()
	_swing_q = _swing_q.slerp(Quaternion(Vector3.UP, (inv * dir).normalized()), 1.0 - exp(-30.0 * dt))
	if player.is_on_floor():
		# the floor does not wait for the smoothing
		var now := bone.basis * (_swing_q * Vector3.UP)
		var free := _above(now, up, (ground - mouth.dot(up)) / length)
		if not free.is_equal_approx(now):
			_swing_q = Quaternion((inv * now).normalized(), (inv * free).normalized()) * _swing_q
	var at := Vector3(0, MOUTH, 0)
	_sheath_swing.transform = Transform3D(Basis(_swing_q), at - _swing_q * at)
	# out along the blade first, then over into the hand; the same way back
	var goal := 0.0 if player.weapon_drawn else 1.0
	_hip_blend = move_toward(_hip_blend, goal, dt / (HIP_DRAW if goal == 0.0 else HIP_RETURN))
	if _hip_blend < 0.999 or player.weapon_drawn:
		var sk := skeleton.get_global_transform_interpolated()
		var sheath := sk * bone * _sheath_swing.transform
		var out := clampf((1.0 - _hip_blend) / 0.55, 0.0, 1.0)
		sheath.origin -= sheath.basis.y.normalized() * (length + 0.02) * out
		var hand := sk * skeleton.get_bone_global_pose(_hand.bone_idx)
		var k := smoothstep(0.0, 1.0, clampf((0.45 - _hip_blend) / 0.45, 0.0, 1.0))
		_float.global_transform = Transform3D(Basis(_between(hand.basis.get_rotation_quaternion(), sheath.basis.get_rotation_quaternion(), 1.0 - k)), sheath.origin.lerp(hand.origin, k))


## Part of the turn from the hand to the resting place. Keeps its way round while both ends move: the shortest way would
## change sides in the middle and flip the sword over in one frame.
func _between(hand: Quaternion, rest: Quaternion, part: float) -> Quaternion:
	var rel := (hand.inverse() * rest).normalized()
	if part < 0.001 or part > 0.999 or player.weapon_drawn:          # the draw is over in three frames: always the short way
		if rel.w < 0.0:
			rel = -rel
	elif rel.dot(_between_last) < 0.0:
		rel = -rel
	_between_last = rel
	if absf(rel.w) > 0.99999:
		return hand if part < 0.5 else rest
	return (hand * Quaternion(rel.get_axis(), rel.get_angle() * part)).normalized()


## Turns a direction up until its rise is at least `rise` (sine of the angle).
static func _above(dir: Vector3, up: Vector3, rise: float) -> Vector3:
	rise = minf(rise, 0.95)
	var flat := dir - up * dir.dot(up)
	if dir.dot(up) >= rise or flat.length() < 0.001:
		return dir
	return flat.normalized() * sqrt(1.0 - rise * rise) + up * rise


## The floating sword hangs behind the right shoulder, point down, lags behind his movement and bobs a little.
## Runs on the finished pose: earlier in the frame the bones still show the raw clip, without its soft transitions.
func _move_float() -> void:
	if _float == null or skeleton == null or player == null or _float_frame == Engine.get_process_frames():
		return
	_float_frame = Engine.get_process_frames()
	var dt := get_process_delta_time()
	_float_time += dt
	var sk := skeleton.get_global_transform_interpolated()
	if _chest_i < 0:
		_chest_i = ClothSim.find_bone(skeleton, "Chest")
	var chest := sk * skeleton.get_bone_global_pose(_chest_i)
	var rest := skeleton.get_bone_global_rest(_chest_i)
	var fallen := ragdoll != null and ragdoll.is_on() and ragdoll.shown
	if fallen:
		chest = ragdoll.chest_shown
	var turn := chest.basis.orthonormalized() * rest.basis.orthonormalized().inverse()
	# model space: +Z = forward, +X = his left
	var want := chest.origin + turn * (Vector3(-0.10, 1.62, -0.24) - rest.origin) + Vector3(0, sin(_float_time * 1.9) * 0.018, 0)
	# running: it bounces after every step, a little late, and sways from side to side
	var run := clampf(player.hspeed / 7.0, 0.0, 1.2) if player.state == Player.St.GROUND else 0.0
	_bounce = lerpf(_bounce, run, 1.0 - exp(-7.0 * dt))
	_bounce_ph += dt * maxf(absf(_phase_rate), 0.6) * TAU
	want += Vector3.UP * (absf(sin(_bounce_ph + 0.6)) - 0.5) * 0.075 * _bounce + turn * Vector3(sin(_bounce_ph) * 0.03 * _bounce, 0, -0.05 * _bounce)
	# spring follow; never further than 25 cm from its place, so it cannot drift through walls or the body
	var h := minf(dt, 0.05)
	_float_vel += ((want - _float_pos) * 260.0 - (_float_vel - player.velocity) * 26.0) * h
	_float_pos += _float_vel * h
	if not _float_pos.is_finite() or _float_pos.distance_to(want) > 3.0:
		_float_pos = want
		_float_vel = player.velocity
	_float_pos = want + (_float_pos - want).limit_length(0.25)
	# lag may carry it away from the back, never into it
	var into := (_float_pos - want).dot(turn * Vector3(0, 0, 1))
	if into > 0.0:
		_float_pos -= turn * Vector3(0, 0, 1) * into
	# blade down, flat side to the back; leans with the lag
	var back_dir := turn * Vector3(0, 0, -1)
	# exactly the grip direction of the draw and return clips, so the hand takes it over without a jump
	var at_back := turn * Basis(Vector3(0.9125, 0, 0.409), Vector3(0, -1, 0), Vector3(0.409, 0, -0.9125))
	var lag := _float_pos - want
	at_back = Basis(Quaternion(-(turn * Vector3.UP), (-(turn * Vector3.UP) + lag * 1.2).normalized())) * at_back
	at_back = Basis(back_dir, sin(_bounce_ph) * 0.10 * _bounce) * Basis(turn.x, (absf(sin(_bounce_ph + 0.2)) - 0.5) * 0.14 * _bounce) * at_back
	# hangs at a slight slant, grip over the right shoulder, point to his left; straight again when the hand reaches for it
	_slant = move_toward(_slant, 0.0 if player.weapon_drawn else 1.0, dt / (0.10 if player.weapon_drawn else 0.35))
	at_back = Basis(back_dir, -FLOAT_SLANT * smoothstep(0.0, 1.0, _slant)) * at_back
	_float_q = _float_q.slerp(at_back.get_rotation_quaternion(), 1.0 - exp(-16.0 * dt))
	if fallen:
		# lying down: beside the body on the floor, not in it
		_float_pos.y = maxf(_float_pos.y, player.global_position.y + 0.06 + maxf(-(_float_q * Vector3.UP).y, 0.0) * float(WEAPONS[player.weapon_name][1]))
	# low moves (slide, roll, crouch): the point gives way backwards, the blade never reaches the floor
	var shown_q := _float_q
	if player.is_on_floor():
		var blade := _float_q * Vector3.UP
		var rise := (player.get_global_transform_interpolated().origin.y + 0.06 - _float_pos.y) / float(WEAPONS[player.weapon_name][1])
		if blade.y < rise:
			var free := _above((blade + back_dir * 0.25 * clampf((rise - blade.y) * 4.0, 0.0, 1.0)).normalized(), Vector3.UP, rise)
			shown_q = Quaternion(blade, free) * _float_q
	# into the hand and back out of it
	var goal := 1.0
	if player.weapon_drawn:
		goal = 0.0
		if player.blade_clip == &"draw_back" and player.blade_time >= 0.0 and player.blade_time < player.blade_dur * DRAW_GRAB:
			goal = 1.0
	_float_blend = move_toward(_float_blend, goal, dt / (0.05 if goal == 0.0 else 0.22))
	if not player.draws_from_back():
		return                                   # on the hip: _hang_scabbard moves it
	var socket := sk * skeleton.get_bone_global_pose(_hand.bone_idx)
	var b := smoothstep(0.0, 1.0, _float_blend)
	_float.global_transform = Transform3D(Basis(_between(socket.basis.get_rotation_quaternion(), shown_q, b)), socket.origin.lerp(_float_pos, b))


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
	if (player.state == Player.St.GROUND and player.hspeed > 0.6 and not player.skidding) or player.state == Player.St.WALLRUN or player.state == Player.St.WALLUP:
		var before := floorf(_step_phase * 2.0)
		_step_phase += dt * maxf(absf(_phase_rate), 1.9 if player.state == Player.St.WALLRUN else (2.6 if player.state == Player.St.WALLUP else 0.0))
		if floorf(_step_phase * 2.0) != before:
			s.call(&"footstep", player.global_position, player.hspeed)
	else:
		_step_phase = 0.0
