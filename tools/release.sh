#!/bin/bash
# tools/release.sh <vX.Y or -> "message"  - commits, tags and pushes this project folder
set -e
export GIT_DIR=/home/claude/parkour-sword/.git GIT_WORK_TREE=/home/claude/game
cd "$GIT_WORK_TREE"
git add -A
if git diff --cached --name-only | while read -r f; do [ -f "$f" ] && [ "$(stat -c %s "$f")" -gt 95000000 ] && echo "$f"; done | grep .; then echo "too large for GitHub"; exit 1; fi
git commit -qm "$2"
[ "$1" = "-" ] || git tag -a "$1" -m "$2"
git push -q -u origin HEAD --follow-tags
git log --oneline -1
