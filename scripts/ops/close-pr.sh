#!/usr/bin/env bash
# Close a PR with a comment saying why, and delete its branch.
#   scripts/ops/close-pr.sh 43 "Superseded by the same fix on main"
source "$(dirname "$0")/_lib.sh"
need gh

[ $# -eq 2 ] || die "usage: $0 PR REASON"
[ "$(gh pr view "$1" -R "$OPS_REPO" --json state --jq .state)" = OPEN ] || die "#$1 is not open"
gh pr close "$1" -R "$OPS_REPO" --comment "$2" --delete-branch
echo "closed #$1"
