#!/usr/bin/env bash
# Move the `stable` tag to a released version, after the owner's sign-off.
#   scripts/ops/move-stable.sh 0.2.1
source "$(dirname "$0")/_lib.sh"
need git gh

[ $# -eq 1 ] || die "usage: $0 VERSION"
tag="v$1"
published=$(gh release view "$tag" -R "$OPS_REPO" --json isDraft --jq '.isDraft == false')
[ "$published" = true ] || die "$tag has not been published"
git -C "$OPS_ROOT" fetch -q origin --tags --force
target=$(git -C "$OPS_ROOT" rev-parse -q --verify "refs/tags/$tag^{commit}") || die "$tag does not exist"
git -C "$OPS_ROOT" tag -f stable "$target"
git -C "$OPS_ROOT" push -q -f origin refs/tags/stable
echo "stable -> $tag (${target:0:7})"
