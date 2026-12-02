#!/usr/bin/env bash
# Merge PRs in the given order, stopping at the first one that is not clean.
#   scripts/ops/merge-prs.sh 12 14 19 ...
# A PR merges only when GitHub says MERGEABLE and every CI check is SUCCESS.
# After each merge, any open PR stacked on the merged branch is retargeted to
# main, so a stacked child never merges into a branch that is already merged.
# Exit status: 0 all merged, 2 stopped at an unclean PR, 1 error.
source "$(dirname "$0")/_lib.sh"
need gh

[ $# -gt 0 ] || die "usage: $0 PR [PR...]"

for n in "$@"; do
  state=$(gh pr view "$n" -R "$OPS_REPO" --json state --jq .state)
  if [ "$state" = MERGED ]; then note "#$n already merged"; continue; fi
  [ "$state" = OPEN ] || die "#$n is $state"

  head=$(gh pr view "$n" -R "$OPS_REPO" --json headRefName --jq .headRefName)
  base=$(gh pr view "$n" -R "$OPS_REPO" --json baseRefName --jq .baseRefName)
  [ "$base" = main ] || { echo "#$n targets $base, not main: retarget or merge its base first"; exit 2; }

  sha=$(gh pr view "$n" -R "$OPS_REPO" --json headRefOid --jq .headRefOid)
  mergeable=$(pr_mergeable "$n")
  # Wait (up to 15 min) while CI is still pending or has not registered yet.
  ci=$(pr_ci "$n" "$sha")
  for _ in $(seq 1 60); do
    case "$ci" in ""|*PENDING*|*IN_PROGRESS*|*QUEUED*|*EXPECTED*) sleep 15; ci=$(pr_ci "$n" "$sha");; *) break;; esac
  done
  # The SDLC gate: acodex must have passed this exact head (scripts/ops/qa-pass.sh).
  qa=$(gh api "repos/$OPS_REPO/commits/$sha/status" \
    --jq '[.statuses[] | select(.context == "qa/acodex")][0].state // "missing"')
  echo "#$n ($head @ ${sha:0:7}): $mergeable, CI $ci, qa/acodex $qa"
  if [ "$qa" != success ]; then
    echo "stop at #$n: no acodex PASS on ${sha:0:7}"
    exit 2
  fi
  if [ "$mergeable" != MERGEABLE ] || [ "$ci" != SUCCESS ]; then
    echo "stop at #$n"
    exit 2
  fi

  # Merge only the head acodex passed: GitHub refuses if the PR moved since.
  gh pr merge "$n" -R "$OPS_REPO" --merge --match-head-commit "$sha" >/dev/null
  echo "merged #$n"

  # Retarget children stacked on the branch that just merged.
  for child in $(gh pr list -R "$OPS_REPO" --state open --base "$head" --json number --jq '.[].number'); do
    "$(dirname "$0")/retarget-pr.sh" "$child" main
  done
done
