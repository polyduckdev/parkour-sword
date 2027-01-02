# Parkour Sword - Controls

One scheme for both devices: **tricks are a trick button plus the move direction** - no stick flicks, no
holding jump. The right stick / mouse is always the camera. Every bind below is an input action in
`project.godot` (written by `tools/write_input_map.gd`); the in-game overlay (**F1 / L3**) and the
Controls page on the phone read the same table (`scripts/ui/controls_table.gd`) and show the binds of the
device you are currently using.

### Move

| Move | Gamepad | Keyboard / mouse | What it does |
|---|---|---|---|
| **Move / steer** | Left stick | W A S D | Run and steer. Also gives the direction of a flip. |
| **Camera** | Right stick | Mouse | Look around - always the camera, also in the air. |
| **Jump** | A | Space | Jump on press (full power, buffered). Wall kick / tic-tac near a wall. Climb up from a hang. |
| **Sprint / Tuck** | RT | Shift | Sprint effort on the ground (analog on RT). In a flip it also tucks. |
| **Hands** | LT | Right mouse | Vault, slide over things, ledge grab, wall run. Run at an obstacle and HOLD: he slides over it on his hip for as long as you hold and there is surface; let go and he stands up on it. Low things are taken with one step. Standing still, a fresh press climbs up what is in front, jumps to a high edge and hangs, or lowers him over a drop. Held with the move stick / keys RELEASED at touchdown = precision (stick) landing. |
| **Choose the vault** | LT + A / LB + stick / Y | Right mouse + Space / Q, E / F | Hands plus one more button at the obstacle: Jump = Kong (dive over, also over two things), Twist = 360 spin, Flip = front flip off the hands. Walls up to 1.7 m are vaulted from a sprint. |
| **Sprint up a wall** | RT, without LT | Shift, without right mouse | Sprint straight into a high wall. Hands grabs the edge, Jump kicks off, Flip = wall flip. |
| **Along a ledge** | Left stick left / right | A / D | While hanging: move sideways along the edge, also around corners. Sprint is faster, Jump or pushing forward (towards the wall) climbs up, Slide lets go. |
| **Slide / Roll** | B | Ctrl, C | Slide (fast) or roll (slow). Pressed just before touchdown = roll landing. Drops from a ledge. |

### Tricks  -  trick button + move direction

| Move | Gamepad | Keyboard / mouse | What it does |
|---|---|---|---|
| **Flip** | Y | F | Flip in the move direction: forward = front flip, back = back flip, left / right = side flip, neutral = back flip. On the ground it jumps and flips in one press. HOLD to stay tucked (fast spin), RELEASE to open up and land. |
| **Twist** | LB + Left stick left / right | Q / E | Spin around the body axis while airborne. Combine with a flip and a tuck for bigger tricks. |
| **Tuck** | Hold Y  (or RT) | Hold F  (or Shift) | Keep Flip held to stay tucked and spin fast; release to open up, slow the rotation and land. Sprint in the air tucks too. |
| **Precision landing** | LT + stick released | Right mouse + no move keys | Hold Hands AND let go of the move direction at touchdown to stick the landing. Holding Hands while still moving keeps your speed, so vault lines flow. |
| **Roll landing** | B | Ctrl, C | Press Slide just before touchdown to roll out of a hard drop. |

### Combat  -  works in every state

| Move | Gamepad | Keyboard / mouse | What it does |
|---|---|---|---|
| **Blade** | RB | Left mouse | Blade strike: running, on a wall run, mid-flip. |
| **Kick** | X | R, Middle mouse | Run kick, dive kick in the air, kick-out in a flip, sweep in a slide. |
| **Drop attack** | RB / X while above an enemy | Left mouse / R while above | Only when you drop or jump from something at least 0.9 m higher than where the enemy stands; an orange ring over his head shows it is ready. Blade = plunge, Kick = head stomp (springs you on to the next enemy, higher with Jump), Kick during a flip = heel drop. |
| **Swing bar** | LT to catch, stick to pump, A / Y to let go | Right mouse, W / S, Space / F | Push forward while swinging forward, back while swinging back. Jump lets go, Flip lets go into a back flip. |
| **Weapon swap** | D-pad Right | X | Sword <-> knife. |
| **Lock-on** | R3 | Tab | Lock the camera on the nearest enemy / recentre the camera. |

### Practice & system

| Move | Gamepad | Keyboard / mouse | What it does |
|---|---|---|---|
| **Marker set / go** | D-pad Down / D-pad Up | G / T | Session marker: set it / teleport back to it. |
| **Slow motion** | D-pad Left | V | Toggle 0.4x practice slow motion. |
| **Respawn** | Back | Backspace | Respawn at the spawn point. |
| **Controls** | L3 | F1 | Show / hide this overlay. |
| **Pause** | Start | Esc | Pause menu (releases the mouse). |

## How the moves combine

- **Flip**: press Flip with a direction held - forward = front flip, back = back flip, left / right = side
  flip, no direction = back flip. On the ground the same press jumps and flips.
- **Tuck**: keep Flip held (or hold Sprint in the air) to stay tucked and spin fast; release to open up,
  slow the rotation and land. The HUD shows flip timing, tuck and spin rate while you are airborne.
- **Twist**: Q / E on keyboard, LB + left stick left / right on gamepad, any time you are airborne.
- **Precision landing**: hold Hands and let go of the move direction at touchdown. Holding Hands while you
  keep moving keeps your speed instead, so vault lines flow.
- **Roll landing**: press Slide just before touchdown.
- **Ledge at knee height in the air**: jump against an edge up to 0.9 m above his soles (0.75 m with Hands held, above
  that the hands take it) and a foot catches it and steps him up, with his speed. No button needed.
- **Choosing a vault**: the second button may come up to 0.25 s before or after the plain vault would start.
- **Combat never needs a mode switch**: Blade and Kick work while running, wall running and mid-flip.

## Menu (on the phone)

The start menu, pause menu, settings and controls list are on the flip phone. **Esc / Start** takes the
phone out; the camera zooms in on it.

| | Gamepad | Keyboard / mouse |
|---|---|---|
| Move the selection | D-pad / left stick | Arrow keys / W A S D / mouse over a line |
| Select / toggle | A | Enter / Space / left click |
| Change a setting | D-pad left / right (hold to repeat) | Left / Right, A / D, or click along the line |
| Next / previous group (Tricks, Controls) | D-pad left / right | Left / Right, A / D |
| Open an entry directly | - | 1 - 9 |
| Back / resume | B or Start | Esc, or click the right soft key |

### Normal menu (without the phone)

**Settings > Menu & display > Normal menu** swaps the phone for a large, see-through menu across the whole window, for
everybody who finds the phone screen hard to read. Pages and controls are the same; the camera stays where
it is and the game pauses at once. The switch works immediately, also while the menu is open, and applies to
the start menu the next time the game starts.

### Own wallpapers for the phone

1. Put pictures (`png`, `jpg`, `jpeg`, `webp`, `bmp`) into the folder **`wallpapers`** next to
   `ParkourSword.exe`. The game creates the folder with a short readme at the first start.
2. Open **Settings > Menu & display** and choose one under **Phone wallpaper** with left / right, or click the left / right
   half of the name. The list is read again every time Settings opens, so the game can keep running.

If the game's folder is write protected (e.g. `C:\Program Files`), use
`%APPDATA%\Godot\app_userdata\Parkour Sword\wallpapers` instead; both folders are always searched.
Pictures are cropped to the screen (3:4, 600 x 800) and darkened a little if they are bright. Files above
100 MB or 120 megapixels, broken files and deleted files show the default background.

## Input actions (for developers)

| Action | Gamepad | Keyboard / mouse |
|---|---|---|
| move_left / right / forward / back | Left stick (deadzone 0.12) | A D W S |
| look_left / right / up / down | Right stick (deadzone 0.12) | mouse motion, handled in camera_rig.gd |
| jump | A | Space |
| sprint | RT, analog (deadzone 0.05) | Shift |
| hands | LT, analog (deadzone 0.05) | Right mouse |
| slide | B | Ctrl, C |
| flip | Y | F |
| twist_left / twist_right | - | Q / E |
| twist_mod | LB | - |
| kick | X | R, Middle mouse |
| blade | RB | Left mouse |
| weapon_swap | D-pad Right | X |
| lock_on | R3 | Tab |
| marker_set / marker_go | D-pad Down / Up | G / T |
| slowmo | D-pad Left | V |
| help | L3 | F1 |
| respawn | Back | Backspace |
| pause | Start | Esc |
| ui_accept (menu) | A | Enter, Space |
| ui_cancel (menu) | B | Esc |

Keys are physical key positions (the QWERTY names above); on other layouts the game shows the label that
is printed on your keyboard. Stick deadzone, sensitivities, invert Y, FOV, camera distance, camera
auto-follow, volumes, fullscreen, v-sync, graphics quality, render scale, the FPS display and the HUD toggles are in Settings in the menu.
