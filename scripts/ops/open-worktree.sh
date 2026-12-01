#!/usr/bin/env bash
# Check out an EXISTING remote branch in its own worktree (for a rebase or a
# fix-up), tracking origin/BRANCH. Prints the path. Use new-worktree.sh to
# start a new branch instead.
#   scripts/ops/open-worktree.sh fix/STB-06
source "$(dirname "$0")/_lib.sh"
need git

[ $# -eq 1 ] || die "usage: $0 BRANCH"
branch=$1
path="$OPS_WORKTREES/aterm-$(echo "$branch" | tr '/' '-')"
git -C "$OPS_ROOT" fetch -q origin --prune
git -C "$OPS_ROOT" ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1 \
  || die "origin has no branch $branch"
if [ -d "$path" ]; then
  [ "$(git -C "$path" branch --show-current)" = "$branch" ] || die "$path exists on another branch"
  [ -z "$(git -C "$path" status --porcelain)" ] || die "$path has uncommitted changes"
  git -C "$path" reset -q --hard "origin/$branch"
else
  if git -C "$OPS_ROOT" rev-parse -q --verify "refs/heads/$branch" >/dev/null; then
    git -C "$OPS_ROOT" worktree add -q "$path" "$branch"
    git -C "$path" reset -q --hard "origin/$branch"
  else
    git -C "$OPS_ROOT" worktree add -q --track -b "$branch" "$path" "origin/$branch"
  fi
fi
echo "$path"
