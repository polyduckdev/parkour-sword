# Sound design

How the movement and combat audio is meant to work, what it is based on, and what is actually in the repo today.

**Status:** every movement and combat sound is cut and layered from real recordings (CC0, listed in `docs/CREDITS.md`) by
`tools/make_sounds.py`; only the key tones of the phone are synthesised. Names and when they play: `docs/SOUNDS.md`. The files
were checked by measurement (tone, ringing, level, clicks), not by ear in the build environment.

## 1. What other movement games do (research)

| Source | What they do | What we take from it |
|---|---|---|
| Mirror's Edge Catalyst - DICE audio director James Slavin, [MCV/Develop](https://mcvuk.com/development-news/heard-about-mirrors-edge-catalyst/) and [GamesBeat](https://gamesbeat.com/mirrors-edge-catalyst-brings-the-sounds-of-the-future/) | Sound is told "from the feet up": surfaces give the runner friction, physicality and weight when she runs, scrapes, slides, lands and rolls. Footsteps and landing thumps are the feedback for how well you are moving. Breathing is treated as the runner's engine - steady and rhythmic, strong at full speed. Footfalls were recorded with the microphone at ear height. Music layers come in the longer you keep your flow. | Feet carry the mix. Landings are graded (stick / soft / hard). Breathing follows effort and is a *gameplay read-out*, not decoration. |
| Mirror's Edge (2008) - analysis "The Sound Design of Mirror's Edge", [summary](https://videohighlight.com/v/1u1hXoo_Brw) | Movement sounds are fired from animation keyframes: foot plant, foot lift, and a cloth sound when the legs pass. Sneak / walk / run have their own sets. Every move (vault, wall run, pipe) has its own sound. Breathing shortens with speed and changes from nose to mouth; wind is added as velocity builds; soft / medium / hard landings with several takes in random rotation. | Separate takes per gait, cloth as its own layer, wind tied to velocity, several takes per sound and never the same one twice in a row. |
| Dying Light 2 - Techland audio team, [A Sound Effect interview](https://www.asoundeffect.com/dying-light-2-gameaudio/) | Parkour was recorded on a real person (mics on the shoes and at the ears). Over 150 player movement events, all continuously modulated: step volume, pitch and EQ follow the movement speed. Breaths and efforts exist at three fatigue levels and are recorded as sequences (breath, jump, breath); the breath system is driven by the player state. Combat hits are organic recordings plus added layers that make the hit satisfying, and layers vary in volume, pitch and timing to avoid repetition. | Steps levelled / pitched by speed. Efforts belong to the breathing (an effort is an exhale, the next breath is an inhale). Hits = realistic body + a sweetener for weight; random pitch / level per play. |
| Titanfall 2 - Respawn audio team, [A Sound Effect interview](https://asoundeffect.com/titanfall-2-sound/) | Little on pilot foley; the relevant part is the mix: a priority system decides what is heard and attenuates / filters the rest. | Keep a fixed, documented level per sound (the `MIX` table) so combat hits and landings always sit above steps, wind and breath. |
| Footstep synthesis research (Aalborg University, e.g. [DAFx-10 paper](https://core.ac.uk/download/60450592.pdf)) | A step is modelled as an exciter (shoe) hitting a resonator (floor), shaped by the ground reaction force with separate heel and toe phases. | Our steps are built exactly like that: heel thump + sole knock, then the toe roll-off as a friction scuff. |

Not found: nothing usable was published about the audio of Rooftops & Alleys, STORROR Parkour Pro, Session or EA's
skate. (only soundtrack / gameplay articles). Their common, audible principle - the surface contact sound *is* the
reward, and a clean landing sounds tighter than a sketchy one - is covered by the landing grades below.

## 2. Design

**Layers of one sound:** contact (a shoe, a palm) - body (weight) - grit or rubber - cloth. Every take uses other events.

**No notes.** No chimes, struck bars, beeps or sounds of reward; a trick, good or bad, is silent apart from what the body does.
Whatever rings in a recording is damped or lowered into its surroundings. Exception: the small speaker of the phone.

**Mix** (`MIX` in `scripts/core/sfx.gd`): all one-shots have the same loudness (loudest 50 ms at -16 dB, peaks below -1 dBFS), loops about
-23 dB RMS; the balance lives in the table: falls and hits, landings, hands and swings, steps, cloth, breath / wind / ambience. Each one-shot
varies by 3.5 % in pitch and 1.3 dB in level and never repeats the last take. Slow motion lowers pitches halfway. A limiter ends the `SFX` bus.

**Who plays what:** `player.gd` plays single actions, `player_foley.gd` adds what follows from the body (skid, air around flips and blades,
cloth, limbs of the ragdoll by their real contacts, ground under the feet, catch of the phone lid), `phone_menu.gd` the menu.

## 3. API

```gdscript
Sfx.play(&"grab", position)                       # name, optional Vector3, optional volume_db, pitch
Sfx.footstep(position, horizontal_speed)          # walk / run / sprint takes, levelled by speed
Sfx.loop_start(&"slide_loop", self)               # one loop per owner key; optional pos, volume_db, pitch
Sfx.loop_set(self, volume_db, pitch)              # follow the slide speed
Sfx.loop_stop(self)                               # 0.09 s fade, no click
Sfx.set_wind(velocity.length(), spin_speed)       # every frame
Sfx.set_exertion(x)                               # every frame, 0..1
Sfx.has_sound(name) / get_sound_names() / loop_is_playing(key) / get_debug_state()
```

Unknown names are ignored. Takes are files `<name>_<n>.wav`; drop more files into `assets/audio/` and they are
picked up at start without code changes. `*_loop.wav` files are looped automatically.

## 4. Build and check

```
python3 tools/make_sounds.py --fetch --src /tmp/sound_src
python3 tools/make_sounds.py --src /tmp/sound_src [--only footstep]
python3 tools/measure_sounds.py assets/audio --check
godot --headless --fixed-fps 60 --path . -s res://tests/sfx_test.gd
```

`--check` reports any line that stays more than 12 dB above its neighbourhood for more than 80 ms (phone tones excepted), ringing, clicks at
the ends, clipping and peaks above -0.95 dBFS.
