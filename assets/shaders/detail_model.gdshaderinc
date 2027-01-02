// Characters and weapons: their own textures plus a fine tiling layer (weave, leather grain, ground steel), so that
// close-ups stay crisp. Metal parts are found by the metal channel of the ORM texture. Set up by
// scripts/world/detail_materials.gd; detail_model.gdshader and detail_model_double.gdshader (both sides visible) use it.
// "detail" = R,G normal, B height, A brightness/roughness (0.5 = no change).

uniform sampler2D color_map : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_map : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm_map : hint_default_white, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D detail_map : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D detail_metal_map : filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec4 tint : source_color = vec4(1.0);
uniform float roughness_factor = 1.0;
uniform float metallic_factor = 1.0;
uniform vec2 detail_scale = vec2(40.0);             // repeats per UV unit: cloth/leather, metal
uniform vec2 detail_strength = vec2(0.6, 0.6);
uniform vec2 detail_variance = vec2(0.1, 0.01);
uniform float relief = 1.25;                        // strength of the model's own normal map
uniform float roughness_contrast = 1.25;
uniform vec2 detail_color = vec2(0.5, 0.25);        // how much the fine layer changes the brightness
uniform float enabled = 1.0;

void fragment() {
	vec3 albedo = texture(color_map, UV).rgb * tint.rgb;
	vec3 orm = texture(orm_map, UV).rgb;
	float metal = orm.b * metallic_factor;
	float rough = clamp((orm.g * roughness_factor - 0.55) * roughness_contrast + 0.55, 0.06, 1.0);
	vec2 n = texture(normal_map, UV).rg * 2.0 - 1.0;
	vec2 slope = n / sqrt(max(1.0 - dot(n, n), 0.06)) * relief;
	float ao = orm.r;

	float is_metal = smoothstep(0.35, 0.65, metal);
	float scale = mix(detail_scale.x, detail_scale.y, step(0.5, is_metal));
	float strength = mix(detail_strength.x, detail_strength.y, is_metal) * enabled;
	float variance = mix(detail_variance.x, detail_variance.y, is_metal) * strength * strength;
	vec2 gx = dFdx(UV);
	vec2 gy = dFdy(UV);
	float foot = sqrt(length(gx) * length(gy)) * scale;      // pixel size in repeats of the fine layer
	float seen = 1.0 - smoothstep(0.03, 0.12, foot);
	if (seen > 0.0 && strength > 0.0) {
		vec4 d = is_metal > 0.5 ? textureGrad(detail_metal_map, UV * scale, gx * scale, gy * scale) : textureGrad(detail_map, UV * scale, gx * scale, gy * scale);
		vec2 dn = d.rg * 2.0 - 1.0;
		float blend = seen * strength * abs(is_metal * 2.0 - 1.0);
		slope += dn / sqrt(max(1.0 - dot(dn, dn), 0.1)) * blend;
		albedo *= 1.0 + (d.a - 0.5) * mix(detail_color.x, detail_color.y, is_metal) * 2.0 * blend;
		rough += (0.5 - d.a) * 0.22 * blend;
		ao *= 1.0 - (1.0 - smoothstep(0.0, 0.5, d.b)) * 0.35 * blend;
	}
	// what is too fine to see makes the surface rougher instead of sparkling
	rough = clamp(rough, 0.06, 1.0);
	float a2 = rough * rough;
	rough = sqrt(sqrt(a2 * a2 + min(2.0 * variance * (1.0 - seen), 0.18)));

	ALBEDO = albedo;
	METALLIC = metal;
	ROUGHNESS = rough;
	AO = ao;
	AO_LIGHT_AFFECT = 0.2;
	NORMAL = normalize(TANGENT * slope.x + BINORMAL * slope.y + NORMAL);
}
