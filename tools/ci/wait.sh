#!/bin/bash
# tools/ci/wait.sh RUN DIR [minutes]   waits for a run on GitHub, prints the end of a failed log, unpacks the results into DIR
R=repos/polyduckdev/parkour-sword/actions; end=$((SECONDS+60*$(printf %.0f ${3:-9})))
while s=$(gh api $R/runs/$1 --jq '[.status,.conclusion]|@tsv'); [[ "$s" != completed* ]]; do [ $SECONDS -gt $end ] && { echo "still $s, call again"; exit 2; }; sleep 15; done
echo "$s"; mkdir -p "$2"
for j in $(gh api $R/runs/$1/jobs --jq '.jobs[]|select(.conclusion=="failure")|.id'); do gh api $R/jobs/$j/logs | cut -c30-260 | grep -E "^(ok|FAIL|ERROR|##\[error\])|Error|Traceback" | tail -40; done
export GIT_DIR=$(mktemp -d); git init -q --bare; U=https://github.com/polyduckdev/parkour-sword
if git fetch -q --depth 1 $U "ci/out-$1" 2>/dev/null; then git --work-tree="$2" checkout -q FETCH_HEAD -- . ; git push -q $U ":refs/heads/ci/out-$1" 2>/dev/null; else echo "no results"; fi
rm -rf "$GIT_DIR"; ls "$2" | head -30
