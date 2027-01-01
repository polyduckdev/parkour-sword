shader_type sky;
// Clear day with soft drifting clouds. Cheap: two layers of value noise, no textures.
uniform vec3 top : source_color = vec3(0.16, 0.33, 0.62);
uniform vec3 horizon : source_color = vec3(0.74, 0.80, 0.85);
uniform vec3 ground : source_color = vec3(0.52, 0.54, 0.56);
uniform float cover = 0.50;
uniform float speed = 0.006;

float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) {
	vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x), mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0)), f.x), f.y);
}
float fbm(vec2 p) {
	float v = 0.0; float a = 0.5;
	for (int i = 0; i < 5; i++) { v += a * noise(p); p = mat2(vec2(1.6, 1.2), vec2(-1.2, 1.6)) * p; a *= 0.5; }
	return v;
}
void sky() {
	float h = EYEDIR.y;
	vec3 col = mix(horizon, top, pow(clamp(h, 0.0, 1.0), 0.45));
	float s = max(dot(EYEDIR, LIGHT0_DIRECTION), 0.0);
	col += LIGHT0_COLOR * (pow(s, 6.0) * 0.10 + pow(s, 60.0) * 0.25);
	if (h > 0.015) {
		vec2 uv = EYEDIR.xz / (h + 0.12) * 1.1 + TIME * speed;
		float d = smoothstep(cover, cover + 0.28, fbm(uv));
		float lit = clamp(fbm(uv + LIGHT0_DIRECTION.xz * 0.12) - 0.35, 0.0, 1.0);
		vec3 cloud = mix(vec3(0.98, 0.97, 0.95), vec3(0.66, 0.70, 0.75), lit);
		col = mix(col, cloud, d * smoothstep(0.015, 0.16, h) * 0.88);
	}
	if (!AT_CUBEMAP_PASS) { col += LIGHT0_COLOR * smoothstep(0.99985, 0.99996, s) * 12.0; }
	COLOR = mix(ground, col, smoothstep(-0.06, 0.004, h));
}
