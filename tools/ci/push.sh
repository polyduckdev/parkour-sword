#!/bin/bash
# tools/ci/push.sh test            sends the current state to GitHub and runs all tests there (branch ci/test)
# tools/ci/push.sh NAME script.sh  runs script.sh there instead; it puts its results in out/ (branch ci/task, the run is called NAME)
# The main branch and the working folder stay as they are.
set -e
export GIT_DIR=/home/claude/parkour-sword/.git GIT_WORK_TREE=${WORK:-/home/claude/game} GIT_INDEX_FILE=$(mktemp -u /tmp/ci_index.XXXX)
cd "$GIT_WORK_TREE"; exec 9>/tmp/ci_push.lock; flock 9; cp "$GIT_DIR/index" "$GIT_INDEX_FILE"; trap 'rm -f "$GIT_INDEX_FILE"' EXIT
git add -A -- . ":!tests/_*.gd*"; git diff --cached --name-only --diff-filter=AM | while read -r f; do [ "$(stat -c %s "$f")" -lt 95000000 ] || { echo "too large: $f"; exit 1; }; done
b=ci/test; m="test: work in progress"
if [ "$1" != test ]; then
  b=ci/task; m=$1; h=$(git hash-object -w "$2"); git update-index --add --cacheinfo 100755,$h,tools/ci/task.sh
fi
p=$(git rev-parse HEAD)   # always on top of the last version, so that one bad push cannot block the next
c=$(git commit-tree "$(git write-tree)" -p "$p" -m "$m")
git update-ref "refs/ci/$b" "$c"; git push -q origin "+$c:refs/heads/$b"; echo "$b $c"
sleep 8; for i in 1 2 3 4 5 6; do id=$(gh api "repos/polyduckdev/parkour-sword/actions/runs?head_sha=$c" --jq '.workflow_runs[0].id // empty'); [ -n "$id" ] && break; sleep 5; done; echo "run $id"
