#!/usr/bin/env bash
# Block until the remote changes (a push to any branch, or a PR opened or
# closed), then print the latest branches. Gives up after N minutes (default 25).
#   scripts/ops/watch-remote.sh [MINUTES]
source "$(dirname "$0")/_lib.sh"
need git gh

minutes=${1:-25}
snapshot() {
  { gh pr list -R "$OPS_REPO" --state open --json number --jq '[.[].number]|join(",")' 2>/dev/null || true
    git -C "$OPS_ROOT" ls-remote origin 'refs/heads/*' | sort; } | md5sum
}
before=$(snapshot)
for _ in $(seq 1 "$minutes"); do
  sleep 60
  if [ "$(snapshot)" != "$before" ]; then
    git -C "$OPS_ROOT" fetch -q origin --prune
    git -C "$OPS_ROOT" branch -r --sort=-committerdate \
      --format='%(committerdate:relative) %(refname:short) %(objectname:short)' | head -5
    exit 0
  fi
done
echo "no remote change in $minutes min"
