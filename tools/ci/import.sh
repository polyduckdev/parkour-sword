#!/bin/bash
# Imports all pictures, models and sounds. Only what changed since the cached import is done again.
cd /home/claude/game; G=/home/claude/tools/godot
# a fresh checkout has new file times; Godot then compares checksums, which is quick
timeout 2400 $G --headless --path . --import > /tmp/imp1.log 2>&1
timeout 1200 $G --headless --path . --import > /tmp/imp.log 2>&1; r=$?
grep -E "SCRIPT ERROR|Parse Error" /tmp/imp.log && exit 1
[ $r = 0 ] || { tail -20 /tmp/imp.log; exit 1; }
rm -rf .godot/shader_cache; du -sh .godot
# the import also completes the .import files; the test machines get them together with .godot
find . -path ./.godot -prune -o -name '*.import' -print | tar cf .godot/import_files.tar -T -
[ -n "$GITHUB_ACTIONS" ] && date > ci_imported.txt
exit 0
