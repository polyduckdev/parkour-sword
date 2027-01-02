shader_type spatial;
// Spray paint, paper and stains as thin sheets on a wall. Colour and coverage come from the picture, relief, dirt in the joints
// and part of the roughness from the wall below (sampled with the wall's own world-space UVs), so the paint lies IN the surface.
render_mode blend_mix, depth_draw_never, cull_back, shadows_disabled;
uniform sampler2D art : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform sampler2D wall_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D wall_orm : filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec4 region = vec4(0.0, 0.0, 1.0, 1.0);   // part of a sheet: offset, size
uniform vec2 wall_scale = vec2(0.4);              // 1 / tile size of the wall texture in metres
uniform float relief = 1.0;
uniform float gaps = 0.0;                         // 1 = no paint in the deep gaps (louvres, joints)
uniform float gloss = 0.62;                       // roughness of the paint
uniform float metal = 0.0;
varying vec2 wall_uv;

void vertex() {
	vec3 p = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 n = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
	vec3 a = abs(n);
	vec2 q = a.y > a.x && a.y > a.z ? vec2(p.x, -p.z) : (a.x > a.z ? vec2(-p.z * sign(n.x), p.y) : vec2(p.x * sign(n.z), p.y));
	wall_uv = vec2(q.x, 1.0 - q.y) * wall_scale;
}

void fragment() {
	vec4 c = texture(art, region.xy + UV * region.zw);
	vec3 o = texture(wall_orm, wall_uv).rgb;
	ALBEDO = c.rgb * mix(1.0, o.r, 0.55 * min(relief, 1.0));
	ALPHA = c.a * mix(1.0, smoothstep(0.30, 0.62, o.r), gaps);
	NORMAL_MAP = texture(wall_normal, wall_uv).rgb;
	NORMAL_MAP_DEPTH = relief;
	ROUGHNESS = mix(gloss, o.g, 0.35);
	METALLIC = metal;
	AO = o.r;
}
