#!/usr/bin/env bash
# Tag a release on origin/main and publish the GitHub release.
#   scripts/ops/release.sh 0.3.0 /path/to/acceptance.json
# Checks first, and stops on any mismatch:
#   - aterm/__init__.py on origin/main says __version__ = VERSION;
#   - CHANGELOG.md has a "## [VERSION]" section (used as the release notes);
#   - the tag does not exist yet;
#   - the tests workflow on main succeeded for that commit;
#   - acceptance evidence covers that revision.
# Moving `stable` is a separate step (scripts/ops/move-stable.sh), because it
# waits for the owner's sign-off.
source "$(dirname "$0")/_lib.sh"
need git gh python3

[ $# -eq 2 ] || die "usage: $0 VERSION EVIDENCE.json"
version=$1 tag="v$1"
evidence=$2

git -C "$OPS_ROOT" fetch -q origin --prune --tags
commit=$(git -C "$OPS_ROOT" rev-parse origin/main)

got=$(git -C "$OPS_ROOT" show origin/main:aterm/__init__.py | sed -n 's/^__version__ = "\(.*\)"/\1/p')
[ "$got" = "$version" ] || die "origin/main has __version__ $got, not $version"

notes=$(git -C "$OPS_ROOT" show origin/main:CHANGELOG.md | awk -v v="$version" '
  index($0, "## [" v "]") == 1 {on=1; next}
  on && /^## \[/ {exit}
  on {print}')
[ -n "$notes" ] || die "CHANGELOG.md has no [$version] section"

git -C "$OPS_ROOT" rev-parse -q --verify "refs/tags/$tag" >/dev/null && die "$tag already exists"

ci=$(gh run list -R "$OPS_REPO" --workflow tests.yml --branch main --commit "$commit" --limit 1 --json conclusion --jq '.[0].conclusion // "none"')
[ "$ci" = success ] || die "CI on main at ${commit:0:7} is '$ci', not success"

git -C "$OPS_ROOT" show "$commit:tests/acceptance/summarise.py" |
  python3 - "$evidence" --repo "$OPS_ROOT" --release "$commit" --gate

git -C "$OPS_ROOT" tag -a "$tag" "$commit" -m "ATerm $version"
git -C "$OPS_ROOT" push -q origin "$tag"
printf '%s\n' "$notes" | gh release create "$tag" -R "$OPS_REPO" --title "ATerm $version" --notes-file -
echo "released $tag at ${commit:0:7}"
