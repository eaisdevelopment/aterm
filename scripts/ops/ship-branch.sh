#!/usr/bin/env bash
# Commit everything in a worktree, push it, and open a PR against main if none
# is open for the branch.
#   scripts/ops/ship-branch.sh WORKTREE "Commit subject" ["PR body"]
# Set OPS_PR_DRAFT=1 for a draft; OPS_PR_BASE overrides the default main base.
# Refuses to run on main or in a worktree whose branch is main.
source "$(dirname "$0")/_lib.sh"
need git gh

[ $# -ge 2 ] || die "usage: $0 WORKTREE SUBJECT [BODY]"
wt=$1 subject=$2 body=${3:-}
[[ ${OPS_PR_DRAFT:-0} == 0 || ${OPS_PR_DRAFT:-0} == 1 ]] || die "OPS_PR_DRAFT must be 0 or 1"
branch=$(git -C "$wt" branch --show-current)
[ -n "$branch" ] || die "$wt is not on a branch"
[ "$branch" != main ] || die "refusing to commit on main"

if [ -n "$(git -C "$wt" status --porcelain)" ]; then
  git -C "$wt" add -A
  git -C "$wt" commit -q -m "$subject"
fi
git -C "$wt" push -q -u origin "$branch"

if [ -z "$(gh pr list -R "$OPS_REPO" --state open --head "$branch" --json number --jq '.[].number')" ]; then
  create_options=(--base "${OPS_PR_BASE:-main}" --head "$branch" --title "$subject")
  if [[ ${OPS_PR_DRAFT:-0} == 1 ]]; then
    create_options+=(--draft)
  fi
  gh pr create -R "$OPS_REPO" "${create_options[@]}" --body "${body:-$subject}"
else
  note "PR for $branch already open; pushed"
fi
