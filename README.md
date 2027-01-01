# Parkour Sword
Third-person parkour with sword and kick combat. Godot 4.7, all models generated with Blender.

**Play:** download `ParkourSword.exe` from the chat, or open this folder in [Godot 4.7](https://godotengine.org/download/windows/) and press F5.
**Older versions:** every bigger change is one commit named `vX.Y` (GitHub: *Commits* > pick one > *Browse files* > *Code* > *Download ZIP*). See [CHANGELOG.md](CHANGELOG.md).

- Controls: [docs/CONTROLS.md](docs/CONTROLS.md) (in the game: F1 or L3)
- Movement: [docs/MOVEMENT.md](docs/MOVEMENT.md) · Animation: [docs/ANIMATION.md](docs/ANIMATION.md) · Cloth: [docs/CLOTH.md](docs/CLOTH.md) · Sound: [docs/SOUND_DESIGN.md](docs/SOUND_DESIGN.md) · Map: [docs/MAP.md](docs/MAP.md)
- Tests: `godot --headless --fixed-fps 60 --path . -s res://tests/move_test.gd` (also `visual_test.gd`, `game_test.gd`)
- Rebuild the character: `python3 blender/build_player.py` (needs `pip install bpy`)
