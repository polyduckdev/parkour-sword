# Movement model

| What | Value | Where it comes from |
|---|---|---|
| Acceleration | a = 10.5 * (1 - v / v_target) m/s^2 | mono-exponential sprint model; the `shorts` R package example profile has max. speed 8.6 m/s and max. acceleration 10.6 m/s^2 |
| Top speed | 9 m/s sprint, 5.6 m/s run | close to measured athletes |
| Turning | turn rate = 10.5 / speed | limited sideways grip (about 1 g) |
| Jump | 3.25 m/s upwards, 0.5 m | real gravity, no floaty jump |
| Wall step | up to 0.75 m extra, best at medium approach speed | thesis "Biomechanics of Parkour: The Vertical Wall-Run Technique" (wall share 0.73 m); Croft et al. 2019 (medium run-up is best) |
| Flip | spin x 3.5 tucked, x 1.5 open | moment of inertia about 14 kg m^2 straight, 4 kg m^2 tucked |
| Landing | normal up to 7.8 m/s, roll up to 11 m/s | rolls reduce landing force (Puddle & Maulder 2013); limits are tuned for play |

Comfort helpers that are not physical: 0.10 s coyote time, 0.13 s jump buffer, slight air steering, small upright assist at the end of a flip.
All values are exported on the Player node and can be changed in the inspector.
