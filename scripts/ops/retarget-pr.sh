#!/usr/bin/env bash
# Change a PR's base branch through the REST API.
#   scripts/ops/retarget-pr.sh 24 main
# (`gh pr edit --base` fails on this repository: it queries the deprecated
# classic Projects field.)
source "$(dirname "$0")/_lib.sh"
need gh

[ $# -eq 2 ] || die "usage: $0 PR BASE"
gh api -X PATCH "repos/$OPS_REPO/pulls/$1" -f base="$2" \
  --jq '"retargeted #\(.number) -> \(.base.ref)"'
