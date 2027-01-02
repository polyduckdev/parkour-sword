extends Control
## Small line icons for the phone menu, drawn in code (sharp at every size, tinted with `color`).

var kind: StringName = &"":
	set(v):
		kind = v
		queue_redraw()
var color: Color = Color(0.93, 0.96, 1.0):
	set(v):
		color = v
		queue_redraw()


func _init() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE


func _draw() -> void:
	var s: float = minf(size.x, size.y)
	# everything below is written for a field of 24 x 24
	draw_set_transform((size - Vector2(s, s)) * 0.5, 0.0, Vector2(s, s) / 24.0)
	match kind:
		&"play": draw_colored_polygon([Vector2(6, 3.5), Vector2(20, 12), Vector2(6, 20.5)], color)
		&"restart":
			draw_arc(Vector2(12, 12.5), 7.5, -0.2, 4.4, 24, color, 2.4, true)
			draw_colored_polygon([Vector2(7.2, 0.8), Vector2(14.4, 4.4), Vector2(7.6, 9.2)], color)
		&"marker":
			draw_arc(Vector2(12, 9), 5.6, PI * 0.9, PI * 2.1, 20, color, 2.4, true)
			_line([Vector2(6.7, 10.8), Vector2(12, 21.5), Vector2(17.3, 10.8)])
			draw_circle(Vector2(12, 9), 2.1, color)
		&"tricks":  # somebody upside down in the air
			draw_circle(Vector2(8.4, 17.2), 2.6, color)
			_line([Vector2(10.2, 14.6), Vector2(14.6, 9.4), Vector2(10.6, 5.6), Vector2(13.4, 2.4)])
			_line([Vector2(14.6, 9.4), Vector2(18.6, 5.4), Vector2(21.4, 7.4)])
			_line([Vector2(11.4, 13.4), Vector2(16.2, 16.6)])
			draw_arc(Vector2(12, 12), 10.4, 0.35, 1.6, 12, color, 1.6, true)
		&"stats":
			for i: int in 3:
				var h: float = [8.0, 17.0, 12.5][i]
				draw_rect(Rect2(3.5 + i * 6.3, 21.0 - h, 4.4, h), color)
		&"character":
			draw_circle(Vector2(12, 7.2), 4.4, color)
			draw_colored_polygon([Vector2(3.6, 21.5), Vector2(4.6, 16.2), Vector2(8.4, 13.4), Vector2(15.6, 13.4), Vector2(19.4, 16.2), Vector2(20.4, 21.5)], color)
		&"controls":
			draw_rect(Rect2(2, 7, 20, 11), color, false, 2.2)
			draw_rect(Rect2(6, 11.4, 5, 2.0), color)
			draw_rect(Rect2(7.5, 9.9, 2.0, 5), color)
			draw_circle(Vector2(15, 14), 1.5, color)
			draw_circle(Vector2(18.2, 11), 1.5, color)
		&"settings":
			for i: int in 3:
				var y: float = 5.5 + i * 6.5
				draw_line(Vector2(2.5, y), Vector2(21.5, y), color, 2.0)
				draw_circle(Vector2([16.0, 7.5, 13.5][i], y), 3.0, color)
		&"quit":
			draw_arc(Vector2(12, 13), 8.2, -PI * 0.5 + 0.65, PI * 1.5 - 0.65, 28, color, 2.4, true)
			draw_line(Vector2(12, 2.5), Vector2(12, 11.5), color, 2.4)
		&"message":
			draw_rect(Rect2(2, 5, 20, 14), color, false, 2.2)
			_line([Vector2(2.6, 6), Vector2(12, 13.4), Vector2(21.4, 6)])
		&"landed": _line([Vector2(4, 13), Vector2(9.8, 18.6), Vector2(20.4, 6)], 3.0)
		&"open": draw_arc(Vector2(12, 12), 6.5, 0.0, TAU, 24, color, 2.0, true)
		&"more": _line([Vector2(8.5, 4.5), Vector2(16, 12), Vector2(8.5, 19.5)], 2.8)
		&"signal":
			for i: int in 4:
				draw_rect(Rect2(1.5 + i * 5.6, 20.0 - (5.0 + i * 4.2), 3.8, 5.0 + i * 4.2), color)
		&"battery":
			draw_rect(Rect2(1, 7, 19, 10), color, false, 1.8)
			draw_rect(Rect2(20.6, 10, 2.2, 4), color)
			draw_rect(Rect2(3.4, 9.4, 11.5, 5.2), Color(0.42, 0.93, 0.48))


func _line(points: PackedVector2Array, width: float = 2.4) -> void:
	draw_polyline(points, color, width, true)
	for p: Vector2 in points:
		draw_circle(p, width * 0.5, color)
