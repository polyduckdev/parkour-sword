# Architecture / shared contracts (Godot 4.7, GDScript)

Project root: `res://` = repo root. Jolt physics, 60 physics ticks/s, **3D physics interpolation ON**
(anything moved in `_process` must be `top_level` and have `physics_interpolation_mode = OFF`, and read the
player with `get_global_transform_interpolated()`).

## Coordinates, scale
Metres, Y up. Models exported from Blender face **+Z**; the player's visual is turned so gameplay forward is the
direction returned by `Player.get_facing_dir()`. Player capsule: radius 0.30, height 1.80, origin at the FEET.

## Collision layers
1 = world (static geometry, also enemy blocking bodies) · 2 = player body · 3 = hurtboxes (things that can be hit)

## Groups
`player` (the Player node) · `camera_rig` (the CameraRig node) · `enemy` (anything with `take_hit(info)`) · `hud`

## Input actions (defined in project.godot by the input agent; gamepad / keyboard+mouse)
Tricks use the SAME logic on both devices: a trick button plus the MOVE direction. No flicking, no holding jump.
| action | gamepad | keyboard / mouse | meaning |
|---|---|---|---|
| move_left/right/forward/back | left stick | A D W S | move / steer; also the direction for flips |
| look_left/right/up/down | right stick | (mouse motion handled in code) | camera, always |
| jump | A | Space | jump on press (full power, buffered); wall kick / tic-tac near a wall; climb up from a hang |
| sprint | RT (analog) | Shift | sprint effort on the ground; in a flip also tucks |
| hands | LT | right mouse button | use hands: vault, ledge grab, wall run; held with the move stick RELEASED at touchdown = precision (stick) landing |
| slide | B | Ctrl, C | slide (fast) / roll (slow); pressed just before touchdown = roll landing; drop from a ledge |
| flip | Y | F | flip in the move direction: forward = front flip, back = back flip, left/right = side flip, neutral = back flip. On the ground it jumps and flips in one press. HOLD to stay tucked (fast spin), RELEASE to open up and land |
| twist_left / twist_right | (none) | Q / E | twist (spin around the body axis) while airborne |
| twist_mod | LB | (none) | gamepad: hold + left stick left/right = twist while airborne |
| kick | X | R, middle mouse button | kick (run kick, dive kick in the air, kick-out in a flip, sweep in a slide) |
| blade | RB | left mouse button | blade strike, works in every state (running, wall run, mid-flip) |
| weapon_swap | D-pad right | X | sword <-> knife |
| lock_on | R3 | Tab | lock camera on nearest enemy / recentre camera |
| marker_set / marker_go | D-pad down / up | G / T | session marker (set / teleport back) |
| slowmo | D-pad left | V | toggle 0.4x practice slow motion |
| help | L3 | F1 | toggle controls overlay |
| respawn | Back | Backspace | respawn at spawn point |
| pause | Start | Esc | pause menu, release mouse |

## Player (`res://scripts/player/player.gd`, `class_name Player`, scene `res://scenes/player.tscn`, CharacterBody3D)
Signals: `state_changed(state: StringName)`, `trick_event(text: String, quality: int)` (0 info, 1 clean, 2 sketchy, 3 bail),
`landed(impact_speed: float, kind: StringName)`, `hit_landed(target: Node, info: Dictionary)`,
`took_damage(amount: float, health: float)`, `respawned()`, `marker_changed(pos: Vector3)`.
Read-only properties: `velocity`, `hspeed: float`, `state_name: StringName`, `health`, `max_health`,
`tuck: float` (0..1), `spin_speed: float` (rad/s), `flip_window: float` (1 = perfect flip timing right after takeoff, falls to 0), `airborne: bool`,
`slowmo: bool`, `weapon_name: StringName`, `last_input_device: StringName` ("gamepad" or "kbm").
Methods: `get_facing_dir() -> Vector3`, `get_com_position() -> Vector3` (about 1 m above the feet), `respawn()`.
State names: ground, air, slide, roll, wallrun, hang, climb, vault, bail, getup, swing, finish, boxslide, wallup.

## CameraRig (`res://scripts/camera/camera_rig.gd`, `class_name CameraRig`, scene `res://scenes/camera_rig.tscn`)
`get_flat_basis() -> Basis` yaw-only basis (its -Z is camera forward on the ground plane) used for camera-relative movement,
`shake(amount: float, duration: float)`, `kick_fov(amount: float)`, `lock_target: Node3D` (null = free), `recenter()`.
Finds the player via group `player`; the player finds it via group `camera_rig`.

## Enemies (group `enemy`)
`func take_hit(info: Dictionary) -> void` with keys `damage: float`, `dir: Vector3` (world push direction),
`kind: StringName` (blade, kick, slide, stomp), `pos: Vector3` (world contact point), `attacker: Node`.
`func get_aim_point() -> Vector3`. Hurtbox = Area3D or body on layer 3. Blocking body on layer 1.

## Scenes
`res://scenes/rooftops.tscn` (main scene, see MAP.md; `test_map.tscn` is only for automatic tests) instances `player.tscn`, `camera_rig.tscn`, `hud.tscn`, has a `SpawnPoint` Marker3D.
Models: `res://assets/models/*.glb` (see blender/ for the generator scripts and .blend files).

## Phone menu (start menu, pause menu and settings live on a flip phone in the player's left hand)
Model `res://assets/models/phone.glb`: node `Phone` (lower half, origin at its centre) with child `Lid` (origin ON the hinge axis;
rotation about local X: 0 deg = fully open and flat with the lower half, closed = 165 deg folded onto the keypad).
The lid's inner display is its own mesh `Screen` with material `PhoneScreen`, UV 0..1 upright, aspect 3:4.
Player (lead): `set_phone(open: bool)` takes input away / gives it back and plays `phone_out`, `phone_hold`, `phone_away`;
signals `phone_opened()` (phone is up and the lid is open) and `phone_closed()` (phone is in the pocket); `phone_active: bool`;
`get_phone_screen_transform() -> Transform3D` (origin = screen centre, +Z = out of the screen, +Y = up); `phone_node: Node3D`.
CameraRig (UI agent): `focus_on(get_xform: Callable, size: Vector2, time: float)` flies smoothly until the screen fills most of the
view height, `focus_release(time: float)` flies back behind the player. Collision avoidance is off while focused.
PhoneMenu (UI agent, `res://scenes/phone_menu.tscn`, group `phone_menu`): SubViewport 600x800 shown on `PhoneScreen`. With `Settings.normal_menu` the same SubViewport is laid out for the whole window and shown see-through over the game (no phone). Wallpapers: `scripts/ui/wallpapers.gd`.
Flow: game start = camera already at the phone with the start menu -> Play = camera pulls out while the player snaps the phone
shut and pockets it -> control. `pause` = the player gets the phone out, it flips open, camera zooms in, menu is usable.
