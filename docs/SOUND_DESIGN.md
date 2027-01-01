# Sound design

How the movement and combat audio is meant to work, what it is based on, and what is actually in the repo today.

**Honest status:** every sound in `assets/audio/` is *synthesised* by `tools/make_sounds.py` (no recordings could be
downloaded in the build environment, and nobody has listened to them yet - they were only checked by measurement:
loudness, spectrum, clicks, loop seams). They are built like foley (layered transients, resonant thumps, filtered
noise, friction grains, a short slap reverb) and should read as footsteps / slaps / thuds rather than beeps, but they
will not pass for recorded foley. The *system* (names, layering, speed / exertion behaviour, mix) is the part meant to
last; the files are placeholders to be replaced take by take (see "Replace with recordings").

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

**Layers of one movement sound** (each generated separately, then mixed): contact transient (a few ms) - resonant
body (thump that drops in pitch, or a "modal" knock: a noise burst ringing two to four resonances) - friction
(band noise broken into grains = grit under rubber / a palm dragging) - cloth swish - a very short slap reverb (early
reflections, about 0.2 s) so the sound sits outdoors instead of inside the speaker.

| Group | Sounds (takes) | Behaviour |
|---|---|---|
| Steps | `footstep` (6, heel + toe scuff), `footstep_sprint` (5, hard forefoot strike + push-off scrape), `footstep_walk` (4, soft heel ... toe), `scuff` (3) | `Sfx.footstep(pos, speed)` picks walk < 2.8 m/s, run, sprint > 7 m/s and raises level (-9 .. +1 dB) and pitch (0.95 .. 1.06) with speed. A plain `Sfx.play(&"footstep", pos, vol)` picks the take set from the speed last given to `set_wind()`. |
| Take-off / landing | `jump` (3), `land_stick` (3: both feet together, tight and dry = precision landing), `land_soft` (3: two feet a few ms apart), `land_hard` (3: low body impact + foot slaps + grit), `roll` (2: hands-shoulder-back-hip-feet thump sequence over a cloth drag), `stumble` (2), `bail` (2: body fall, limbs, slide-out) | Three clearly different weights; the controller chooses by impact speed / landing quality. |
| Hands / walls | `grab` (3: two palms + finger grit + feet meeting the wall), `vault_slap` (3), `wall_step` (3: knock + upward rubber scrape), `climb` (2) | |
| Sliding | `slide_loop` (seamless gritty scrape), `skid` (2) | Loop per owner: `loop_start / loop_set / loop_stop`; `loop_set` can follow the slide speed. |
| Air | `wind_loop` (low roar + gusting mid air), `cloth_loop` (irregular fabric flaps), `cloth_whip` (3, for flips), `whoosh_light` (3), `whoosh_heavy` (3) | `Sfx.set_wind(speed, spin)`: silent below 4 m/s, light rush at a 9 m/s sprint, full at 22 m/s (long falls, fast flips); volume and pitch glide (0.2 s up, 0.4 s down). Cloth flutter also rises with `spin`. Fades out by itself when the calls stop or the game is paused. |
| Breath | `breath_in` (4), `breath_out` (4), `effort_jump` (4), `effort_climb` (3, strained), `effort_land` (3) | `Sfx.set_exertion(x)`: inaudible below 0.12, then one breath every 3 s (nose-like, quiet) up to panting every 0.85 s at 1.0, louder and slightly higher. An effort interrupts the breathing and the next breath is an inhale. Efforts have a 0.35 s cooldown and `effort_jump` is only voiced on about half of the jumps when rested, on every jump when exhausted. Breath only - no voiced grunts (those cannot be faked). |
| Combat | `blade_hit` (4: crack + wooden "thock" + straw crunch + low weight layer + a hint of blade ring), `kick_hit` (4: deep thud + post knock + packing crunch), `dummy_break` | Dummies play their own hit sound; the same sound requested twice within 25 ms is played once. |
| UI / feedback | `ui_move`, `ui_accept`, `ui_back`, `trick_clean` (two soft struck-bar notes a fifth apart), `trick_sketchy` (dull wooden clunk) | Struck wood / bar models with a mallet onset and a detuned twin, no bare sine beeps. Never pitch-randomised. |

**Mix rules** (in `scripts/core/sfx.gd`): all files are normalised to the same loudness (loudest 50 ms window at
-15 dB, loops at -23 dB RMS, peaks under -1 dBFS, faded at both ends); the balance lives in the `MIX` table (hard
landing, bail, hits on top; steps and hands in the middle; wind, cloth and breath underneath). Every one-shot gets
+-5.5 % pitch and +-1.3 dB level variation and never repeats the previous take. Slow motion lowers all pitches
halfway toward the time scale. Positional sounds use a generous `unit_size` (third-person camera) and no distance
low-pass. If an audio bus named `SFX` exists it is used, otherwise `Master`.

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

## 4. Replace with recordings (in this order)

1. **Footsteps** (run / sprint / walk, 6-8 takes each on concrete, mic at ear height, plus a separate scuff set) -
   heard hundreds of times per minute, so this is where synthesis is most obvious.
2. **Breaths and efforts** - synthetic breath is only shaped noise; record real inhale / exhale / short exhale efforts at
   two or three fatigue levels.
3. **Landings, roll, bail** - record body falls on a mat over concrete and layer them with the step recordings.
4. **Hands**: palm slaps and finger drags on stone / wood for `grab`, `vault_slap`, `climb`; shoe on wall for `wall_step`.
5. **Cloth**: a real scarf / jacket swished and shaken for `cloth_whip`, `cloth_loop`.
6. **Blade and kick hits**: blade into a straw bale / wooden post, kicks into a heavy bag; keep a synthetic low layer
   under them for weight.
7. `wind_loop`, `slide_loop`, the whooshes and the UI sounds are the most convincing synthetic ones (they *are* noise
   in reality) and can stay longest.

Later, when there is more than one floor material: per-surface step / landing / slide sets (`footstep_wood_1...`),
chosen by the collider's material, as Mirror's Edge and Dying Light do.
