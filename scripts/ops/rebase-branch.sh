#!/usr/bin/env bash
# Rebase a worktree's branch onto origin/main (or ONTO) and push it.
#   scripts/ops/rebase-branch.sh WORKTREE [ONTO]
# On a conflict the rebase is aborted, the conflicted files are listed, and
# nothing is pushed (exit 2): resolve by hand in that worktree, then re-run.
# Refuses main. Pushes with --force-with-lease, so a newer remote is never lost.
source "$(dirname "$0")/_lib.sh"
need git

[ $# -ge 1 ] || die "usage: $0 WORKTREE [ONTO]"
wt=$1 onto=${2:-origin/main}
branch=$(git -C "$wt" branch --show-current)
[ -n "$branch" ] || die "$wt is not on a branch"
[ "$branch" != main ] || die "refusing to rebase main"
[ -z "$(git -C "$wt" status --porcelain)" ] || die "$wt has uncommitted changes"

git -C "$wt" fetch -q origin --prune
if ! git -C "$wt" rebase -q "$onto" >/dev/null 2>&1; then
  echo "CONFLICT rebasing $branch onto $onto:"
  git -C "$wt" diff --name-only --diff-filter=U | sed 's/^/  /'
  git -C "$wt" rebase --abort
  exit 2
fi
git -C "$wt" push -q --force-with-lease origin "$branch"
echo "rebased $branch onto $onto and pushed ($(git -C "$wt" rev-parse --short HEAD))"
