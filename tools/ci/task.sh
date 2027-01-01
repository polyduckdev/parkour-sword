TAG=v0.10-preview; TITLE="v0.10 preview"; PRE=--prerelease
NOTES="Unfinished state for trying out. Skyscraper level, floating sword, attack chain with swings, own attacks for tricks, faster turns and spins, ragdoll, new sounds. The hoodie character is an old version."
# Builds the Windows version on GitHub, tests it and publishes it as a release. TAG, TITLE, PRE and NOTES come from the lines sent before it.
cd /home/claude/game; G=/home/claude/tools/godot
tools/ci/import.sh || exit 1
T=~/.local/share/godot/export_templates/4.7.stable; mkdir -p $T
curl -fsSL -o /tmp/t.tpz https://github.com/godotengine/godot/releases/download/4.7-stable/Godot_v4.7-stable_export_templates.tpz
unzip -qj /tmp/t.tpz 'templates/windows_release_x86_64.exe' 'templates/windows_debug_x86_64.exe' 'templates/version.txt' -d $T; rm /tmp/t.tpz
tools/ci/test.sh move_test zone_test combo_test box_slide_test visual_test quality_test graphics_test game_test menu_test ragdoll_test rooftop_test fuzz_test:1 2>&1 | tee out/tests.txt; r=${PIPESTATUS[0]}
mkdir -p build; timeout 900 $G --headless --path . --export-release Windows build/ParkourSword.exe > out/export.log 2>&1
[ -s build/ParkourSword.exe ] || { tail -20 out/export.log; exit 1; }
mkdir -p /tmp/run; cd /tmp/run; timeout 300 $G --headless --main-pack /home/claude/game/build/ParkourSword.exe --quit-after 600 > /home/claude/game/out/start.log 2>&1; echo "start of the finished game: exit $?, errors: $(grep -cE 'ERROR' /home/claude/game/out/start.log)" | tee -a /home/claude/game/out/tests.txt
cd /home/claude/game/build; zip -q -6 ParkourSword_${TAG}_Windows.zip ParkourSword.exe; ls -la | tee -a ../out/tests.txt
if [ $r != 0 ] && [ -z "$FORCE" ]; then echo "tests failed, not published"; exit 1; fi
gh release create "$TAG" "ParkourSword_${TAG}_Windows.zip" --repo "$GITHUB_REPOSITORY" --target "$GITHUB_SHA" --title "$TITLE" --notes "$NOTES" $PRE | tee -a ../out/tests.txt
