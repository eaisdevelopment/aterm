#!/usr/bin/env bash
# Wait for the tests workflow on the current origin/main commit.
#   scripts/ops/wait-main-ci.sh [MINUTES]
# Exit 0 when the run succeeded, 1 when it failed or did not finish in time.
source "$(dirname "$0")/_lib.sh"
need git gh

minutes=${1:-15}
git -C "$OPS_ROOT" fetch -q origin
commit=$(git -C "$OPS_ROOT" rev-parse origin/main)
for _ in $(seq 1 $((minutes * 4))); do
  read -r status conclusion < <(gh run list -R "$OPS_REPO" --workflow tests.yml --branch main --commit "$commit" --limit 1 \
    --json status,conclusion --jq '.[0] | "\(.status // "none") \(.conclusion // "none")"')
  if [ "$status" = completed ]; then
    echo "CI on main ${commit:0:7}: $conclusion"
    [ "$conclusion" = success ]
    exit
  fi
  sleep 15
done
echo "CI on main ${commit:0:7}: not finished after $minutes min"
exit 1
