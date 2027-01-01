class_name DynamicResolution
extends RefCounted
## Decides the 3D resolution (share of the full one) from the measured frame times. No engine access, so it can be tested:
## call step() once per frame. It lowers the resolution only when the graphics card is the reason that the wanted frame
## rate is missed, in steps of 5 %, and raises it again when there has been spare time for a while.

const MIN_SCALE := 0.55
const STEP := 0.05
## Above this share of the frame budget the resolution goes down, below the other one it may go up again. Between them
## nothing happens, so it does not swing back and forth.
const HIGH_LOAD := 0.95
const LOW_LOAD := 0.72
const WAIT_DOWN := 0.30
const WAIT_UP := 2.0
## A longer frame is loading, a shader being built or a moved window: not counted.
const HITCH_MS := 200.0

var scale := 1.0
var target_fps := 0
var _gpu := 0.0
var _frame := 0.0
var _wait := 0.0
var _calm := 0.0


func reset() -> void:
	scale = 1.0
	_gpu = 0.0
	_frame = 0.0
	_wait = 0.0
	_calm = 0.0


## frame_ms = real time between two frames, gpu_ms = time the graphics card worked on it (0 = unknown).
## Returns true if `scale` changed.
func step(frame_ms: float, gpu_ms: float) -> bool:
	if target_fps <= 0:
		var was := scale
		reset()
		return was != 1.0
	if frame_ms > HITCH_MS or frame_ms <= 0.0:
		return false
	var k := clampf(frame_ms / 120.0, 0.05, 0.5)  # average over about 0.12 s
	_frame = frame_ms if _frame == 0.0 else lerpf(_frame, frame_ms, k)
	_gpu = gpu_ms if _gpu == 0.0 else lerpf(_gpu, gpu_ms, k)
	_wait -= frame_ms / 1000.0
	var budget := 1000.0 / target_fps
	# without a GPU timer the whole frame counts
	var load := (_gpu if gpu_ms > 0.0 else _frame) / budget
	_calm = _calm + frame_ms / 1000.0 if load < LOW_LOAD else 0.0
	if _wait > 0.0:
		return false
	var next := scale
	if load > HIGH_LOAD and _frame > budget * 1.003:
		# the cost follows the number of pixels; about a third does not depend on the resolution
		next = minf(scale - STEP, snappedf(scale * sqrt(clampf(0.85 / load, 0.3, 1.0)), STEP))
		next = maxf(next, scale - 0.15)
	elif _calm > WAIT_UP and scale < 1.0:
		# only if the larger picture would still fit
		if load * pow((scale + STEP) / scale, 2.0) < HIGH_LOAD * 0.92:
			next = scale + STEP
	next = clampf(snappedf(next, STEP), MIN_SCALE, 1.0)
	if is_equal_approx(next, scale):
		return false
	_wait = WAIT_DOWN if next < scale else WAIT_UP * 0.5
	scale = next
	_gpu = 0.0
	_frame = 0.0
	return true
