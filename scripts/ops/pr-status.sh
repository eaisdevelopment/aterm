#!/usr/bin/env bash
# List open PRs: number, head -> base, mergeability and CI.
#   scripts/ops/pr-status.sh
source "$(dirname "$0")/_lib.sh"
need gh

gh pr list -R "$OPS_REPO" --state open --limit 100 \
  --json number,headRefName,baseRefName,mergeable,statusCheckRollup \
  --jq 'sort_by(.number)[] |
    "#\(.number)\t\(.headRefName) -> \(.baseRefName)\t\(.mergeable)\t\([.statusCheckRollup[]? | (.conclusion // .state // "PENDING")] | unique | join(","))"'
