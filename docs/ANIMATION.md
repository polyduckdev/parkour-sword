# Animation (scripts/player/player_visual.gd, pose_polish.gd)
Movement never waits for an animation. The physics reacts first, the pose follows:
- Inertialization (David Bollo, Gears of War 4): the new clip is shown at once, only the leftover pose difference fades out (half-life 55 ms).
- Walk, run and sprint stay in phase; playback speed follows real stride length.
- Foot lock with two-bone IK against sliding feet.
- Lean follows the real acceleration; chest and head swing after it on a damped spring.
- Flips and twists rotate the whole body around its centre of mass, driven by the physics.
- Blade strikes play on the upper body only, on top of any movement.
