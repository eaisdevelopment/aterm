#!/usr/bin/env bash
# Create a branch in its own worktree, cut from origin/main (or BASE).
#   scripts/ops/new-worktree.sh fix/ITEM-01 [BASE]
# Prints the worktree path. Work never happens in the shared main checkout,
# which stays on main.
source "$(dirname "$0")/_lib.sh"
need git

[ $# -ge 1 ] || die "usage: $0 BRANCH [BASE]"
branch=$1
base=${2:-origin/main}
path="$OPS_WORKTREES/aterm-$(echo "$branch" | tr '/' '-')"

git -C "$OPS_ROOT" fetch -q origin --prune
[ -e "$path" ] && die "$path already exists"
if git -C "$OPS_ROOT" ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then
  die "branch $branch already exists on origin: check scripts/ops/pr-status.sh before starting it twice"
fi
mkdir -p "$OPS_WORKTREES"
git -C "$OPS_ROOT" worktree add -q -b "$branch" "$path" "$base"
echo "$path"
