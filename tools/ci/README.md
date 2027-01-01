# Computing on GitHub

The repository is public, so machines there are free without a limit of minutes: 4 cores and 16 GB each, many at once. The working machine has only 2 cores.
Use GitHub for everything heavy: baking, cloth simulation, renders, full test series, several variants in parallel (one run each).

- `tools/ci/push.sh NAME script.sh` sends the current files and runs `script.sh` there (bash, in the project folder; Python 3.13 with bpy, numpy, pillow,
  scipy, opencv; xvfb; Godot at /home/claude/tools/godot; the project is at /home/claude/game). Prints the run number. What the script puts in `out/` comes back.
  Needs the game imported (tests, in-game pictures)? First line of the script: `tools/ci/import.sh` (quick after the first time). Files in /tmp are not there: put helper scripts inside script.sh.
- `tools/ci/wait.sh RUN DIR` waits up to 9 minutes, shows errors, unpacks the results into DIR. Exit code 2: call again.
- `tools/ci/test.sh move_test zone_test ...` inside a script runs tests. `tools/ci/push.sh test` runs all tests (only the lead).
- Everything sent is visible to everybody: no passwords, no private data.
- Short things (under 2 minutes) are faster here; sending and setting up takes about 3 minutes.
