// Ground, walls, wood, stone, plaster, roof and metal of the world. Textures and numbers: blender/surface_tex.py,
// materials are made by scripts/world/surface_depth.gd. All lengths are metres on the surface.
// QUALITY 0 = no relief, 1 = relief (parallax occlusion), 2 = relief that also throws shadows on itself.

uniform sampler2D color_map : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_map : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D orm_map : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D height_map : filter_linear_mipmap, repeat_enable;
uniform sampler2D detail_map : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D macro_map : filter_linear_mipmap, repeat_enable;
uniform vec3 tint = vec3(1.0);              // linear factor on the texture, or the paint colour
uniform float vertex_tint = 0.0;           // 1 = the corner colours of the mesh carry dirt and wear (skyscraper roofs)
uniform vec3 mean_color = vec3(0.4);        // average of color_map (linear)
uniform vec2 uv_metres = vec2(1.0);         // size of one UV unit of the model
uniform vec2 tile = vec2(1.0);              // size of the texture
uniform float depth = 0.006;                // from the highest to the lowest point of height_map
uniform float detail_tile = 0.25;
uniform float detail_strength = 1.0;        // 0 = no detail layer
uniform float detail_variance = 0.1;
uniform float paint = 0.0;                  // 1 = coat of paint in the colour of tint over the bare texture
uniform float edge_wear = 0.0;
uniform float ground_dirt = 0.35;
uniform float macro_strength = 1.0;
uniform int grid = 0;                       // 1 = floor slabs, 2 = cast wall panels with anchor holes, joints every 1 m / 5 m
uniform float bare_tint = 1.1;
uniform vec2 rough_metal = vec2(1.0);       // factors on the ORM texture
uniform float normal_scale = 1.0;
uniform float min_steps = 8.0;
uniform float max_steps = 28.0;
uniform float shadow_steps = 8.0;
uniform float relief_distance = 12.0;

varying vec3 world_pos;
varying vec3 world_normal;
varying vec2 rect_pos;                      // position on a rectangular face from its centre, and half its size (0 = not a rectangle)
varying vec2 rect_half;
varying flat vec2 piece;
#if QUALITY > 1
varying vec3 s_light_t;
varying vec3 s_light_b;
varying vec3 s_light_n;
varying vec4 s_hit;                         // where the eye ray met the relief: xy, depth, mip level
varying float s_fade;
varying float s_pixel;                      // long side of the pixel on the surface: shadows thinner than that get soft
#endif

const float JOINT_DEPTH = 0.013;

vec2 hash2(vec2 p) {
	vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	q += dot(q, q.yzx + 33.33);
	return fract((q.xx + q.yz) * q.zy);
}

// every slab / panel shows another part of the texture, so the tiling never lines up
vec2 tex_pos(vec2 p) {
	return grid > 0 ? p + hash2(floor(p) + piece) * tile : p;
}

// x = distance to the edge of the joint (negative inside), y = distance to the edge of an anchor hole
vec2 form_dist(vec2 p) {
	vec2 a = abs(fract(p + 0.5) - 0.5);
	vec2 b = abs(fract(p * 0.2 + 0.5) - 0.5) * 5.0;
	float d = min(min(a.x, a.y) - 0.0045, min(b.x, b.y) - 0.010);
	float hole = 1.0;
	if (grid == 2) hole = length(vec2((fract(p.x * 2.0) - 0.5) * 0.5, fract(p.y) - 0.5)) - 0.0125;
	return vec2(d, hole);
}

// share of a pixel (wide "w" across the line) that a line of half width "h" covers, "a" = distance to its middle
vec2 line_cover(vec2 a, float h, vec2 w) {
	return clamp((min(a + w * 0.5, vec2(h)) - max(a - w * 0.5, vec2(-h))) / w, 0.0, 1.0);
}

// depth below the surface in metres. "px" = size of a pixel along both axes: joints narrower than that flatten out
float sink(vec2 p, float lod, vec2 px) {
	float d = (1.0 - textureLod(height_map, tex_pos(p) / tile, lod).r) * depth;
	if (grid > 0) {
		vec2 a = abs(fract(p + 0.5) - 0.5) - 0.0045;
		vec2 b = abs(fract(p * 0.2 + 0.5) - 0.5) * 5.0 - 0.010;
		vec2 c = px * 0.5;
		vec2 j = (1.0 - smoothstep(-0.0015 - c, 0.0035 + c, min(a, b) + d * 0.5)) * clamp(0.008 / (px + 1e-5), 0.0, 1.0);
		float k = max(j.x, j.y);
		if (grid == 2) k = max(k, 0.25 - 0.25 * smoothstep(-0.0015 - c.x, 0.0035 + c.x, form_dist(p).y + d * 0.5));
		d = max(d, k * JOINT_DEPTH);
	}
	return d;
}

void vertex() {
	world_pos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	world_normal = normalize(MODEL_NORMAL_MATRIX * NORMAL);
	rect_pos = UV2;
	rect_half = CUSTOM0.xy;
	piece = floor(MODEL_MATRIX[3].xz * 0.2 + 0.5) * 7.0 + floor(MODEL_MATRIX[3].yy);
}

void fragment() {
	vec2 p0 = UV * uv_metres;
	vec2 gx = dFdx(p0);
	vec2 gy = dFdy(p0);
	float foot = sqrt(length(gx) * length(gy)) + 1e-6;        // size of a pixel on the surface
	vec2 px = vec2(length(vec2(gx.x, gy.x)), length(vec2(gx.y, gy.y))) + 1e-6;
	float dist = length(VERTEX);
	vec2 p = p0;
	float hit = 0.0;
#if QUALITY > 0
	float res = float(textureSize(height_map, 0).x);
	// the long side of the pixel counts: at flat angles a narrow gap would otherwise be hit by every other pixel only and
	// break up into dark dashes that crawl
	float lod = max(log2(max(length(gx), length(gy)) * 0.8 * res / tile.x), 0.0);
	float fade = 1.0 - smoothstep(relief_distance * 0.6, relief_distance, dist);
	// a pixel longer than the whole relief can shift: every other pixel would jump into the gap between two boards
	float longest = max(length(gx), length(gy));
	fade *= 1.0 - smoothstep(1.5, 4.0, longest / (grid > 0 ? max(depth, JOINT_DEPTH) : depth));
	if (fade > 0.0) {
		vec3 v = normalize(-VERTEX) * mat3(TANGENT, -BINORMAL, NORMAL);
		float full = grid > 0 ? max(depth, JOINT_DEPTH) : depth;
		vec2 run = -v.xy / max(v.z, 0.24) * full * fade;       // flat angles are limited, otherwise the surface smears
		// far away a pixel is larger than the sideways shift: fewer steps are enough
		float steps = ceil(clamp(mix(max_steps, min_steps, clamp(v.z, 0.0, 1.0)), 2.0, 2.0 + length(run) / foot));
		float inv = 1.0 / steps;
		float t = 0.0;
		float t0 = 0.0;
		float h0 = 0.0;
		float h1 = sink(p0, lod, px) / full;
		float first = h1;
		for (float i = 0.0; i < steps && t < h1; i += 1.0) {
			t0 = t;
			h0 = h1;
			t += inv;
			h1 = sink(p0 + run * t, lod, px) / full;
		}
		if (first > 0.0) {
			for (int i = 0; i < 3; i++) {                     // regula falsi on the last interval
				float a = h0 - t0;
				float b = t - h1;
				float m = mix(t0, t, clamp(a / max(a + b, 1e-5), 0.05, 0.95));
				float hm = sink(p0 + run * m, lod, px) / full;
				if (m < hm) { t0 = m; h0 = hm; } else { t = m; h1 = hm; }
			}
			float a = h0 - t0;
			t = mix(t0, t, clamp(a / max(a + t - h1, 1e-5), 0.0, 1.0));
		}
		p = p0 + run * t;
		hit = t * full;
	}
#endif
	vec2 q = tex_pos(p) / tile;
	gx /= tile;
	gy /= tile;
	vec3 albedo = textureGrad(color_map, q, gx, gy).rgb;
	vec3 orm = textureGrad(orm_map, q, gx, gy).rgb;
	vec2 nxy = textureGrad(normal_map, q, gx, gy).rg * 2.0 - 1.0;
	vec2 slope = nxy / sqrt(max(1.0 - dot(nxy, nxy), 0.05));
	float height = textureGrad(height_map, q, gx, gy).r;
	float rough = orm.g * rough_metal.x;
	slope *= normal_scale;
	float cavity = 1.0 - orm.r;

	// colour change over metres, in the world so that neighbouring pieces continue each other
	vec3 an = abs(world_normal);
	vec2 wp = an.y > 0.6 ? world_pos.xz : vec2(world_pos.x + world_pos.z, world_pos.y);
	vec3 big = (texture(macro_map, wp / 9.7).rgb - 0.5) * 2.0;
	vec3 mid = (texture(macro_map, wp / 1.9 + 0.37).rgb - 0.5) * 2.0;
	float spots = (texture(macro_map, wp / 0.43 + 0.11).b - 0.5) * 2.0;

	float variance = 0.0;
#if QUALITY > 0
	// second, much finer layer
	float seen = detail_strength * (1.0 - smoothstep(7.0, 12.0, dist));
	if (seen > 0.0) {
		vec2 dq = q * tile / detail_tile;
		float k = 1.0 / detail_tile;
		vec4 d = textureGrad(detail_map, dq, gx * tile * k, gy * tile * k);
		vec2 dn = (d.rg * 2.0 - 1.0);
		slope += dn / sqrt(max(1.0 - dot(dn, dn), 0.1)) * seen;
		albedo *= 1.0 + (d.a - 0.5) * 0.75 * seen;
		rough += (0.5 - d.a) * 0.16 * seen;
		cavity = max(cavity, (1.0 - smoothstep(0.0, 0.55, d.b)) * 0.55 * seen);
	}
	// detail that is smaller than a pixel can not be drawn, it makes the surface rougher instead of sparkling
	variance = detail_variance * detail_strength * smoothstep(0.0005, 0.004, foot);
#endif

	float edge = 0.0;
	if (edge_wear > 0.0 && rect_half.x > 0.0) {
		vec2 e2 = rect_half - abs(rect_pos);
		float e = min(e2.x, e2.y);
		float w = 0.010 + 0.016 * clamp(spots + mid.b * 0.6, 0.0, 1.5);
		edge = edge_wear * (1.0 - smoothstep(0.0, max(w, foot), e + (height - 0.7) * 0.012)) * clamp(0.62 + spots * 0.7, 0.0, 1.0) * clamp(0.012 / foot, 0.0, 1.0);
	}

	vec3 tex = albedo;
	if (paint > 0.0) {
		float chips = smoothstep(0.64, 0.74, spots * 0.55 + big.g * 0.35 + mid.b * 0.45 + (1.0 - height) * 0.35);
		chips = max(chips, smoothstep(0.30, 0.55, edge));
		vec3 coat = tint * mix(vec3(1.0), tex / mean_color, 0.55);
		albedo = mix(coat, tex * bare_tint, chips);
		rough = mix(rough * 0.72, rough, chips);
		slope *= mix(0.72, 1.0, chips);
	} else {
		albedo *= tint;
		albedo = mix(albedo, albedo * 1.28 + 0.012, edge * 0.8);
		rough = mix(rough, orm.b > 0.5 ? rough * 0.7 : min(rough + 0.05, 1.0), edge);
	}
	albedo *= 1.0 + macro_strength * (0.20 * big.r + 0.13 * mid.r);
	albedo *= vec3(1.0) + macro_strength * 0.05 * big.g * vec3(1.0, 0.1, -1.0);
	rough += macro_strength * (0.06 * big.b + 0.05 * mid.g);
	albedo *= mix(vec3(1.0), COLOR.rgb, vertex_tint);

	if (grid > 0) {
		vec2 f = form_dist(p) + (1.0 - height) * depth * 0.5;
		vec2 tone = hash2(floor(p) + piece + 3.7);
		albedo *= 0.94 + 0.12 * tone.x;                       // every slab was cast on another day
		float wide = max(foot, 0.0);
		vec2 w1 = max(px, vec2(0.003));
		vec2 a1 = abs(fract(p + 0.5) - 0.5);
		vec2 a5 = abs(fract(p * 0.2 + 0.5) - 0.5) * 5.0;
		vec2 cover = max(line_cover(a1, 0.005, w1), line_cover(a5, 0.0105, w1));
		float joint = 1.0 - (1.0 - cover.x) * (1.0 - cover.y);
		vec2 spread = max(vec2(0.030), px);
		vec2 g1 = exp(-max(min(a1, a5), vec2(0.0)) / spread) * 0.030 / spread;
		float grime = max(g1.x, g1.y) * clamp(0.75 + 0.6 * mid.b, 0.1, 1.0);
		float hole = 1.0 - smoothstep(-0.002 - wide * 0.5, 0.002 + wide * 0.5, f.y);
		float ring = exp(-max(f.y, 0.0) / 0.012);
		albedo *= 1.0 - 0.34 * grime;
		albedo *= 1.0 - 0.62 * joint;
		albedo *= 1.0 - 0.16 * hole - 0.08 * ring;             // plugged with mortar: open ones read as black dots
		rough = mix(rough, 0.95, max(joint, hole * 0.5));
		// relief of the joint: slope from its own shape
		float e = max(foot, 0.0008);
		float coarse = foot * 0.5;
		vec2 c = form_dist(p);
		vec2 dx = form_dist(p + vec2(e, 0.0)) - c;
		vec2 dy = form_dist(p + vec2(0.0, e)) - c;
		float m = min(f.x, f.y);
		float w = 0.005 + 2.0 * coarse;
		float lip = smoothstep(-0.0015 - coarse, 0.0, m + 0.0008) * (1.0 - smoothstep(0.0, 0.0035 + coarse, m));
		float gain = clamp(JOINT_DEPTH * (f.x < f.y ? 1.0 : 0.25) / w, 0.0, 1.5) * lip * clamp(0.008 / max(px.x, px.y), 0.0, 1.0);
		slope += (f.x < f.y ? vec2(dx.x, -dy.x) : vec2(dx.y, -dy.y)) / e * -gain;
		cavity = max(cavity, max(joint, hole * 0.2) * 0.8);
	}

	// dust and splashes where walls meet the ground, dirt in the low places
	if (an.y < 0.5) {
		float low = 1.0 - smoothstep(0.0, 0.45, world_pos.y + 0.16 * spots + 0.22 * mid.r);
		albedo = mix(albedo, vec3(0.15, 0.125, 0.10), low * ground_dirt * 0.75);
		rough = mix(rough, 0.95, low * ground_dirt);
	}
	albedo *= mix(vec3(1.0), vec3(0.50, 0.46, 0.42), clamp(cavity, 0.0, 1.0) * 0.7);

	rough = clamp(rough, 0.05, 1.0);
	float a2 = rough * rough;
	rough = sqrt(sqrt(a2 * a2 + min(2.0 * variance, 0.18)));

	ALBEDO = clamp(albedo, vec3(0.0), vec3(0.95));
	ROUGHNESS = rough;
	METALLIC = orm.b * rough_metal.y;
	AO = clamp(1.0 - cavity, 0.0, 1.0);
	AO_LIGHT_AFFECT = 0.25;
	SPECULAR = 0.5 * (1.0 - 0.7 * clamp(cavity, 0.0, 1.0));
	NORMAL = normalize(TANGENT * slope.x + BINORMAL * slope.y + NORMAL);
#if QUALITY > 1
	s_light_t = TANGENT;
	s_light_b = -BINORMAL;
	s_light_n = normalize(cross(dFdy(VERTEX), dFdx(VERTEX)));
	s_hit = vec4(p, hit, lod);
	s_fade = fade;
	s_pixel = longest;
#endif
}

#if QUALITY > 1
void light() {
	float shade = ATTENUATION;
	float nl = clamp(dot(NORMAL, LIGHT), 0.0, 1.0);
	if (LIGHT_IS_DIRECTIONAL && s_fade > 0.0 && nl * shade > 0.001 && s_hit.z > 0.0002) {
		vec3 l = vec3(dot(LIGHT, s_light_t), dot(LIGHT, s_light_b), dot(LIGHT, s_light_n));
		vec2 run = l.xy / max(l.z, 0.16) * s_hit.z;
		float n = shadow_steps;
		float block = 0.0;
		for (float i = 1.0; i <= n; i += 1.0) {
			float t = i / (n + 1.0);
			t *= t;                                           // small steps first: thin edges close by
			float d = sink(s_hit.xy + run * t, s_hit.w, vec2(0.0));
			block = max(block, (s_hit.z * (1.0 - t) - d) / (0.0005 + 0.0045 * t + s_pixel * 0.25));
		}
		shade *= 1.0 - clamp(block, 0.0, 1.0) * s_fade * 0.92;
	}
	vec3 h = normalize(LIGHT + VIEW);
	float nh = clamp(dot(NORMAL, h), 0.0, 1.0);
	float nv = max(dot(NORMAL, VIEW), 1e-3);
	float vh = clamp(dot(VIEW, h), 0.0, 1.0);
	float a = ROUGHNESS * ROUGHNESS;
	float k = nh * nh * (a * a - 1.0) + 1.0;
	float dist = a * a / (PI * k * k + 1e-7);
	float vis = 0.5 / max(mix(2.0 * nl * nv, nl + nv, a), 1e-4);
	vec3 f0 = mix(vec3(0.04), ALBEDO, METALLIC);
	vec3 fr = f0 + (1.0 - f0) * pow(1.0 - vh, 5.0);
	DIFFUSE_LIGHT += nl * shade * LIGHT_COLOR / PI;
	SPECULAR_LIGHT += dist * vis * nl * fr * shade * LIGHT_COLOR * SPECULAR_AMOUNT;
}
#endif
