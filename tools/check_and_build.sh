#!/bin/bash
# tools/check_and_build.sh vX.Y  - import, all tests, Windows build, zip. Stops on the first problem.
cd /home/claude/game; G=/home/claude/tools/godot
python3 tools/share_textures.py | tail -3
timeout 900 $G --headless --path . --import > /dev/null 2>&1; python3 tools/fix_texture_imports.py
timeout 400 $G --headless --path . --import > /tmp/imp.log 2>&1; grep -E "SCRIPT ERROR|Parse Error" /tmp/imp.log && exit 1
for t in move_test zone_test combo_test visual_test quality_test game_test graphics_test; do
  timeout 250 $G --headless --fixed-fps 60 --path . -s res://tests/$t.gd > /tmp/$t.log 2>&1 || { echo "FAILED $t"; tail -5 /tmp/$t.log; exit 1; }
  grep -E "SCRIPT ERROR" /tmp/$t.log && exit 1; echo "ok $t"
done
grep -cE "^END" /tmp/move_test.log; grep -E "WORST|cloth ms" /tmp/visual_test.log; grep -E "slide|joint" /tmp/quality_test.log
mkdir -p build; rm -f build/ParkourSword.exe
timeout 400 $G --headless --path . --export-release Windows build/ParkourSword.exe > /tmp/exp.log 2>&1
[ -s build/ParkourSword.exe ] || { echo "EXPORT FAILED"; tail /tmp/exp.log; exit 1; }
(cd build && rm -f ParkourSword_$1_Windows.zip && zip -q -6 ParkourSword_$1_Windows.zip ParkourSword.exe && ls -la ParkourSword_$1_Windows.zip)
