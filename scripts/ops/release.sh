#!/usr/bin/env bash
# After owner approval, stage the exact main candidate and publish its draft.
# Moving stable remains a separate sign-off through move-stable.sh.
source "$(dirname "$0")/_lib.sh"
need git gh python3 sha256sum jq

[[ $# -eq 3 || $# -eq 4 ]] || die "usage: $0 VERSION EVIDENCE.json CHECKLIST.md [OWNER_DECISION.json]"
version=$1 evidence=$2 checklist=$3
tag="v$version"
[[ "$tag" =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] ||
  die "invalid release tag $tag"
[ -s "$checklist" ] || die "completed release checklist is missing or empty"

git -C "$OPS_ROOT" fetch -q origin --prune --tags
commit=$(git -C "$OPS_ROOT" rev-parse origin/main)
got=$(git -C "$OPS_ROOT" show "$commit:aterm/__init__.py" | sed -n 's/^__version__ = "\(.*\)"$/\1/p')
[ "$got" = "$version" ] || die "origin/main has __version__ $got, expected $version"
git -C "$OPS_ROOT" cat-file -e "$commit:.github/workflows/release.yml" ||
  die "origin/main is missing the tag workflow"
git -C "$OPS_ROOT" show "$commit:CHANGELOG.md" | awk -v heading="## [$version]" '
  /^## \[/ { include = (index($0, heading) == 1); found += include; next }
  include && /[^[:space:]]/ { content = 1 }
  END { exit (found != 1 || !content) }
' || die "CHANGELOG.md must contain one non-empty [$version] section"

ci=$(gh run list -R "$OPS_REPO" --workflow tests.yml --branch main --commit "$commit" \
  --limit 1 --json conclusion --jq '.[0].conclusion // "none"')
[ "$ci" = success ] || die "CI on main at ${commit:0:7} returned '$ci'"

bundle=$(mktemp -d)
trap 'rm -rf -- "$bundle"' EXIT
approval_args=() extra_assets=()
if [ $# -eq 4 ]; then
  [ -s "$4" ] || die "explicit owner publication decision is missing or empty"
  cp -- "$4" "$bundle/publication-decision.json"
  approval_args=(--owner-approval "$bundle/publication-decision.json")
  extra_assets=(publication-decision.json)
fi
git -C "$OPS_ROOT" show "$commit:tests/acceptance/summarise.py" |
  python3 - "$evidence" --repo "$OPS_ROOT" --release "$commit" --gate "${approval_args[@]}" |
  tee "$bundle/acceptance-report.md"
cp -- "$evidence" "$bundle/acceptance.json"
cp -- "$checklist" "$bundle/release-checklist.md"

tag_commit=$(git -C "$OPS_ROOT" rev-parse --quiet --verify "refs/tags/$tag^{commit}" || true)
case "$tag_commit" in
  "") git -C "$OPS_ROOT" tag -a "$tag" "$commit" -m "ATerm $version" ;;
  "$commit") ;;
  *) die "$tag already points to $tag_commit" ;;
esac
git -C "$OPS_ROOT" push -q origin "refs/tags/$tag"

run=
for ((attempt=0; attempt<30; attempt++)); do
  # The workflow-specific endpoint can return 404 before GitHub indexes its first run.
  run=$(gh api --method GET "repos/$OPS_REPO/actions/runs" \
    -f event=push -f branch="$tag" -f head_sha="$commit" \
    --jq '[.workflow_runs[] | select((.path | split("@")[0]) == ".github/workflows/release.yml")][0].id // empty')
  [ -z "$run" ] || break
  sleep 5
done
[ -n "$run" ] || die "GitHub has not reported the release workflow for $tag"
gh run watch -R "$OPS_REPO" "$run" --exit-status

release=$(gh release view "$tag" -R "$OPS_REPO" --json isDraft,assets,url)
download="$bundle/download"
mkdir -- "$download"
archive="aterm-$version.tar.gz"
package="aterm_${version}_all.deb"
gh release download "$tag" -R "$OPS_REPO" --pattern "$archive" \
  --pattern "$package" --pattern SHA256SUMS --dir "$download"
(
  cd -- "$download"
  sha256sum --strict --check SHA256SUMS
)

for asset in acceptance.json acceptance-report.md release-checklist.md "${extra_assets[@]}"; do
  if jq -e --arg name "$asset" 'any(.assets[]; .name == $name)' <<<"$release" >/dev/null; then
    gh release download "$tag" -R "$OPS_REPO" --pattern "$asset" --dir "$download"
    cmp "$bundle/$asset" "$download/$asset" || die "Attached $asset differs"
  elif jq -e '.isDraft' <<<"$release" >/dev/null; then
    gh release upload "$tag" "$bundle/$asset" -R "$OPS_REPO"
  else
    die "Published release $tag is missing $asset"
  fi
done

if jq -e '.isDraft' <<<"$release" >/dev/null; then
  gh release edit "$tag" -R "$OPS_REPO" --draft=false
fi
jq -r '.url' <<<"$release"
