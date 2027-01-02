#!/bin/bash
# tools/ci/test.sh NAME...   runs tests/NAME.gd; NAME:ARGS passes arguments (commas become spaces). Runs all, then reports.
cd /home/claude/game; G=/home/claude/tools/godot; bad=0; mkdir -p /tmp/logs
[ -n "$GITHUB_ACTIONS" ] && [ ! -f ci_imported.txt ] && [ -f .godot/import_files.tar ] && tar xf .godot/import_files.tar
for e in "$@"; do
  t=${e%%:*}; a=""; [ "$t" != "$e" ] && a="-- ${e#*:}"; l=/tmp/logs/${e//[:,]/_}.log; s=$SECONDS
  timeout 900 $G --headless --fixed-fps 60 --path . -s res://tests/$t.gd ${a//,/ } > $l 2>&1; r=$?
  if [ $r != 0 ] || grep -qE "SCRIPT ERROR|Parse Error" $l; then bad=1; echo "::error::FAILED $e (exit $r)"; grep -E "FAIL|ERROR" $l | head -20; tail -15 $l
  else echo "ok $e $((SECONDS-s))s"; fi
done
exit $bad
