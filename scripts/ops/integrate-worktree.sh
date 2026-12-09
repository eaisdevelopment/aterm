#!/usr/bin/env bash
# Merge explicit remote branches into a clean isolated integration worktree.
# No remote branch, main checkout, tag, or installed application is changed.
#   scripts/ops/integrate-worktree.sh WORKTREE BRANCH [BRANCH...]
source "$(dirname "$0")/_lib.sh"
need git realpath

[ $# -ge 2 ] || die "usage: $0 WORKTREE BRANCH [BRANCH...]"
wt=$(realpath -- "$1")
shift
parent=$(realpath -- "$OPS_WORKTREES")
[[ "$wt" == "$parent/"* ]] || die "target must be under the isolated worktree directory"
[[ "$(git -C "$wt" rev-parse --show-toplevel)" == "$wt" ]] || die "target must be a worktree root"
common=$(git -C "$OPS_ROOT" rev-parse --path-format=absolute --git-common-dir)
[[ "$(git -C "$wt" rev-parse --path-format=absolute --git-common-dir)" == "$common" ]] ||
    die "target belongs to another repository"
branch=$(git -C "$wt" branch --show-current)
[[ "$branch" == integrate/* || "$branch" == release/* ]] ||
    die "target branch must start with integrate/ or release/"
[ -z "$(git -C "$wt" status --porcelain)" ] || die "target has uncommitted changes"
refspecs=()
for source_branch in "$@"; do
    git check-ref-format --branch "$source_branch" >/dev/null || die "invalid source branch"
    refspecs+=("+refs/heads/$source_branch:refs/remotes/origin/$source_branch")
done
# A release checkout may track only main or a few selected branches. Fetch
# the requested heads explicitly without changing its configured refspecs.
git -C "$OPS_ROOT" fetch -q origin "${refspecs[@]}"
for source_branch in "$@"; do
    git -C "$wt" rev-parse --verify "refs/remotes/origin/$source_branch^{commit}" >/dev/null ||
        die "source branch not found: $source_branch"
done
for source_branch in "$@"; do
    pin=$(git -C "$wt" rev-parse "refs/remotes/origin/$source_branch^{commit}")
    if ! git -C "$wt" merge --no-edit "$pin"; then
        git -C "$wt" diff --name-only --diff-filter=U >&2
        die "integration stopped; resolve the preserved conflict in $wt before continuing"
    fi
    note "integrated $source_branch at $pin"
done
git -C "$wt" rev-parse HEAD
