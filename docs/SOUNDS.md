# Sounds: names and when they play

Files: `assets/audio/<name>_<take>.wav`, loops `<name>.ogg`. Play with `Sfx.play(&"name", position)`. How they are made: `SOUND_DESIGN.md`.

## Phone and menu

The same on the phone and in the fullscreen menu; the effects slider sets their level. Called through `SOUNDS` in `scripts/ui/phone_menu.gd`.

| Name | When | Sound |
|---|---|---|
| `phone_hinge` | the lid leaves its catch (`_lid_open` starts to move; played by `player_foley.gd`) | two tiny clicks |
| `phone_lid_open` | the lid reaches its stop | bright plastic snap, loudest at its very start |
| `phone_lid_close` | both halves meet | lower, firmer clack with a short after-knock |
| `phone_pocket` | phone out of / into the pocket | cloth |
| `phone_move` | selection moves | key click + 40 ms two-tone |
| `phone_select` | entry chosen | key click + 75 ms two-tone |
| `phone_page` | page opens | two short tones up |
| `phone_back` | back | two short tones down |
| `phone_toggle` | switch or choice changes | double blip |
| `phone_tick` | slider step | click + 16 ms blip |
| `phone_error` | nothing there / end of a slider | two low rough tones |
| `phone_boot`, `phone_off` | game start, quit | four / three notes, below 0.6 s / 0.4 s |

## Feet and body

| Name | When |
|---|---|
| `footstep_walk`, `footstep`, `footstep_sprint` | below 2.8 m/s, in between, above 7 m/s; also `_wood`, `_gravel`; `footstep_metal` |
| `scuff`, `skid`, `stumble` | hard turn or turning round, braking, bad landing |
| `jump`, `land_soft`, `land_stick`, `land_hard` | take-off, landings; landings also `_wood`, soft and hard also `_gravel`, `_metal` |
| `roll`, `bail`, `body_thud`, `get_up` | roll, first crash, every limb that hits something, standing up |
| `slide_start`, `slide_loop`, `slide_box_loop` | slide, slide on a box; `slide_metal_loop`, `slide_gravel_loop` by ground |
| `breath_in`, `breath_out`, `effort_*` | breathing by exertion, jump / climb / landing |

## Hands, walls, bar

`vault_slap`, `grab` (also `_wood` for the vault, `_metal`), `climb`, `shimmy`, `step_up`, `wall_step` (wall run, wall sprint), `wall_kick`, `bar_catch`, `bar_swing`.

## Air and cloth

`whoosh_flip` (every half turn), `whoosh_twist`, `cloth_whip`, loops `wind_loop`, `cloth_loop`.

## Sword and kicks

`sword_draw`, `sword_return`, `swing_light`, `swing_heavy`, `swing_spin`, `blade_hit` (straw dummy), `blade_wood`, `blade_stone`, `blade_metal`, `kick_whoosh`
(roundhouse adds `cloth_whip`, spin kick also `whoosh_twist`), `kick_hit`, `stomp_hit`, `plunge_hit`, `drop_impact`, `dummy_break`.

## Places

Test map: `ambience_loop`. Skyscraper level: `city_loop` (far city) and `roof_wind_loop` (gusts).
