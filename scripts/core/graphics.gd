extends Node
## Autoload "Graphics": applies Settings.graphics_quality / render_scale / max_fps / dynamic_resolution to the running game,
## gives every level its reflection probes (scripts/world/reflections.gd), starts the benchmark ("--benchmark") and
## owns the FPS display. Must be registered after Settings and SurfaceDepth.
##
## "High" is the look the game was authored with: everything returns to the values found in the
## scene and in project.godot. The other levels are written relative to that, so changing the
## map's sun or environment does not need a change here.

enum Level { LOW, MEDIUM, HIGH, ULTRA }

const FPS_DISPLAY := preload("res://scripts/ui/fps_display.gd")
const DYNAMIC := preload("res://scripts/core/dynamic_resolution.gd")
const REFLECTIONS := preload("res://scripts/world/reflections.gd")
const BENCHMARK := preload("res://scripts/core/benchmark.gd")
const BASE_META := &"graphics_base"

## Missing keys keep the authored value. Shadow filter and SSAO numbers are the engine's enums.
## "lod" above 1.5 makes the painted height signs on the walls unreadable.
const LEVELS: Array[Dictionary] = [
	{  # Low
		"msaa": Viewport.MSAA_DISABLED, "fxaa": true, "lod": 1.5, "aniso": Viewport.ANISOTROPY_2X,
		"shadow_atlas": 2048, "shadow_filter": 1, "shadow_distance": 60.0, "shadow_splits": 1, "shadow_blend": false,
		"ssao": false, "glow": false, "heavy_effects": false,
		"parallax": false, "probes": false,
	},
	{  # Medium
		"msaa": Viewport.MSAA_2X,
		"shadow_atlas": 2048, "shadow_filter": 1, "shadow_distance": 90.0, "shadow_blend": false,
		"ssao_quality": 0, "heavy_effects": false,
		"parallax_min": 4, "parallax_max": 12,
	},
	{},  # High
	{  # Ultra
		"msaa": Viewport.MSAA_4X, "lod": 0.5, "aniso": Viewport.ANISOTROPY_16X,
		"shadow_atlas": 8192, "shadow_filter": 4,
		"ssao_quality": 3, "ssao_half": false,
		"parallax_min": 16, "parallax_max": 48, "ssr": true,
	},
]

## Environment effects that Low and Medium switch off if a scene uses them.
const HEAVY_EFFECTS: Array[StringName] = [
	&"volumetric_fog_enabled", &"ssr_enabled", &"ssil_enabled", &"sdfgi_enabled",
]

## Smallest share of the resolution that the automatic may choose.
const MIN_SCALE := 0.5

var dynamic := DYNAMIC.new()
## Off while the benchmark measures.
var dynamic_allowed := true
## Set by the menu while it is read on the phone, which is part of the 3D picture: full resolution, or small text blurs.
var sharp := false:
	set(v):
		if v != sharp:
			sharp = v
			dynamic.reset()
			apply_scale()
var _last_frame := 0
var _root_base := {}
var _level: Dictionary = LEVELS[Level.HIGH]


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	var root := get_tree().root
	for p: StringName in [&"msaa_3d", &"screen_space_aa", &"use_taa", &"mesh_lod_threshold", &"anisotropic_filtering_level"]:
		_root_base[p] = root.get(p)
	add_child(FPS_DISPLAY.new())
	get_tree().node_added.connect(_on_node)
	var settings: Node = UiKit.settings()
	if settings != null:
		settings.connect(&"changed", _on_setting_changed)
	apply_frame_limit()
	apply_dynamic()
	apply_level()
	if BENCHMARK.wanted():
		add_child(BENCHMARK.new())


func _on_setting_changed(key: StringName) -> void:
	if key == &"graphics_quality":
		apply_level()
	elif key == &"render_scale":
		apply_scale()
	elif key == &"max_fps":
		apply_frame_limit()
	elif key == &"dynamic_resolution":
		apply_dynamic()


func apply_frame_limit() -> void:
	if DisplayServer.get_name() != "headless":  # tests run as fast as they can
		Engine.max_fps = Settings.MAX_FPS[int(UiKit.setting(&"max_fps", 4))]


## Headless or drawn by the processor (tests, pictures): no automatic resolution and no reflection probes, they would only
## make the pictures blurry and slow. "-- --full-graphics" keeps them.
func _has_gpu() -> bool:
	if "--full-graphics" in OS.get_cmdline_user_args():
		return true
	return DisplayServer.get_name() != "headless" and RenderingServer.get_video_adapter_type() != RenderingDevice.DEVICE_TYPE_CPU


func apply_dynamic() -> void:
	dynamic.target_fps = Settings.DYNAMIC_FPS[int(UiKit.setting(&"dynamic_resolution", 1))] if dynamic_allowed else 0
	dynamic.reset()
	var on := dynamic.target_fps > 0 and _has_gpu() and not "--full-graphics" in OS.get_cmdline_user_args()
	RenderingServer.viewport_set_measure_render_time(get_tree().root.get_viewport_rid(), on)
	set_process(on)
	_last_frame = 0
	apply_scale()


func _process(_delta: float) -> void:
	var now := Time.get_ticks_usec()
	var ms := (now - _last_frame) / 1000.0 if _last_frame > 0 else 0.0
	_last_frame = now
	if not sharp and dynamic.step(ms, RenderingServer.viewport_get_measured_render_time_gpu(get_tree().root.get_viewport_rid())):
		apply_scale()


func apply_level() -> void:
	_level = LEVELS[clampi(int(UiKit.setting(&"graphics_quality", Level.HIGH)), 0, LEVELS.size() - 1)]
	_apply_viewport()
	_apply_renderer()
	var depth := get_node_or_null(^"/root/SurfaceDepth")
	if depth != null:
		depth.set_quality(_level.get("parallax", true), _level.get("parallax_min", depth.MIN_LAYERS), _level.get("parallax_max", depth.MAX_LAYERS))
	DetailMaterials.set_enabled(_level.get("parallax", true))
	var root := get_tree().root
	for type: String in ["WorldEnvironment", "DirectionalLight3D", "ReflectionProbe"]:
		for n: Node in root.find_children("*", type, true, false):
			_on_node(n)


func apply_scale() -> void:
	var full: float = UiKit.setting(&"render_scale", 1.0)
	var s := maxf(full * dynamic.scale, minf(full, MIN_SCALE))
	if sharp:
		s = 1.0
	var root := get_tree().root
	# FSR needs the RenderingDevice renderer; the OpenGL fallback only has bilinear scaling
	var fsr := s < 0.999 and RenderingServer.get_current_rendering_method() == "forward_plus"
	root.scaling_3d_mode = Viewport.SCALING_3D_MODE_FSR if fsr else Viewport.SCALING_3D_MODE_BILINEAR
	root.scaling_3d_scale = s


func _apply_viewport() -> void:
	var root := get_tree().root
	root.msaa_3d = _level.get("msaa", _root_base[&"msaa_3d"])
	root.screen_space_aa = Viewport.SCREEN_SPACE_AA_FXAA if _level.get("fxaa", false) else _root_base[&"screen_space_aa"]
	root.use_taa = _root_base[&"use_taa"] and _level.get("heavy_effects", true)
	root.mesh_lod_threshold = _level.get("lod", _root_base[&"mesh_lod_threshold"])
	root.anisotropic_filtering_level = _level.get("aniso", _root_base[&"anisotropic_filtering_level"])


func _apply_renderer() -> void:
	RenderingServer.directional_shadow_atlas_set_size(
			_level.get("shadow_atlas", _project("rendering/lights_and_shadows/directional_shadow/size")),
			_project("rendering/lights_and_shadows/directional_shadow/16_bits"))
	RenderingServer.directional_soft_shadow_filter_set_quality(
			_level.get("shadow_filter", _project("rendering/lights_and_shadows/directional_shadow/soft_shadow_filter_quality")))
	var ssao := "rendering/environment/ssao/"
	RenderingServer.environment_set_ssao_quality(
			_level.get("ssao_quality", _project(ssao + "quality")),
			_level.get("ssao_half", _project(ssao + "half_size")),
			_project(ssao + "adaptive_target"), _project(ssao + "blur_passes"),
			_project(ssao + "fadeout_from"), _project(ssao + "fadeout_to"))


func _project(path: String) -> Variant:
	return ProjectSettings.get_setting_with_override(path)


func _on_node(n: Node) -> void:
	if n is WorldEnvironment:
		if n.environment != null:
			_apply_environment(n.environment)
		_add_reflections.call_deferred(n)
	elif n is ReflectionProbe:
		n.visible = _level.get("probes", true)
	elif n is DirectionalLight3D:
		_apply_sun(n)


func _add_reflections(env: Node) -> void:
	if is_instance_valid(env) and env.get_viewport() == get_tree().root and env.get_parent() is Node3D and _has_gpu():
		REFLECTIONS.build(env.get_parent())


func _apply_environment(env: Environment) -> void:
	var props: Array[StringName] = [&"ssao_enabled", &"glow_enabled"]
	props.append_array(HEAVY_EFFECTS)
	var base := _base_of(env, props)
	env.ssao_enabled = base[&"ssao_enabled"] and _level.get("ssao", true)
	env.glow_enabled = base[&"glow_enabled"] and _level.get("glow", true)
	for p: StringName in HEAVY_EFFECTS:
		env.set(p, base[p] and _level.get("heavy_effects", true))
	if _level.get("ssr", false):
		env.ssr_enabled = true
		env.ssr_max_steps = 64
		env.ssr_fade_in = 0.15
		env.ssr_fade_out = 2.0


func _apply_sun(sun: DirectionalLight3D) -> void:
	var base := _base_of(sun, [&"directional_shadow_mode", &"directional_shadow_blend_splits", &"directional_shadow_max_distance"])
	sun.directional_shadow_mode = mini(base[&"directional_shadow_mode"], _level.get("shadow_splits", 2)) as DirectionalLight3D.ShadowMode
	sun.directional_shadow_blend_splits = base[&"directional_shadow_blend_splits"] and _level.get("shadow_blend", true)
	sun.directional_shadow_max_distance = minf(base[&"directional_shadow_max_distance"], _level.get("shadow_distance", INF))


## The authored values of `o`, remembered on the object itself the first time it is seen.
func _base_of(o: Object, props: Array[StringName]) -> Dictionary:
	if not o.has_meta(BASE_META):
		var base := {}
		for p in props:
			base[p] = o.get(p)
		o.set_meta(BASE_META, base)
	return o.get_meta(BASE_META)
