shader_type canvas_item;
render_mode unshaded;
// Natural picture: a light shutter blur in fast turns (the player stays sharp) and gentle sharpening. No lens effects.
uniform sampler2D screen : hint_screen_texture, filter_linear, repeat_disable;
uniform float sharpen = 0.2;
uniform float saturation = 0.95;
uniform vec2 pan = vec2(0.0);                    // movement of the picture while the shutter is open (UV)
uniform vec4 keep = vec4(0.5, 0.55, 0.10, 0.34); // the player on screen: centre, half size

float hash(vec2 p) {
	vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
	q += dot(q, q.yzx + 33.33);
	return fract((q.x + q.y) * q.z);
}

void fragment() {
	vec2 px = SCREEN_PIXEL_SIZE;
	vec2 v = pan * smoothstep(0.7, 1.6, length((UV - keep.xy) / keep.zw));
	vec3 col = textureLod(screen, UV, 0.0).rgb;
	if (length(v / px) > 1.5) {
		float jitter = hash(FRAGCOORD.xy) - 0.5;
		col = vec3(0.0);
		for (int i = 0; i < 7; i++) {
			col += textureLod(screen, UV + v * ((float(i) + jitter) / 6.0 - 0.5), 0.0).rgb;
		}
		col /= 7.0;
	} else {
		vec3 around = (textureLod(screen, UV + vec2(px.x, 0.0), 0.0).rgb + textureLod(screen, UV - vec2(px.x, 0.0), 0.0).rgb
				+ textureLod(screen, UV + vec2(0.0, px.y), 0.0).rgb + textureLod(screen, UV - vec2(0.0, px.y), 0.0).rgb) * 0.25;
		col += clamp((col - around) * sharpen, vec3(-0.05), vec3(0.05));
	}
	col = mix(vec3(dot(col, vec3(0.2126, 0.7152, 0.0722))), col, saturation);
	COLOR = vec4(max(col, vec3(0.0)), 1.0);
}
