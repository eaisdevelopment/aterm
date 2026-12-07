#!/usr/bin/env bash
# Build the release notes, exact source archive and checksum for a checked-out tag.
set -euo pipefail

fail() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# -eq 2 ]] || fail "usage: $0 TAG OUTPUT_DIRECTORY"
tag=$1 output=$2
[[ "$tag" =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] ||
    fail "Invalid release tag $tag"
version=${tag#v}
cd -- "$(git rev-parse --show-toplevel)"
commit=$(git rev-parse --verify "refs/tags/$tag^{commit}") ||
    fail "Tag $tag does not identify a commit"
[[ "$commit" == "$(git rev-parse HEAD)" ]] ||
    fail "Tag $tag does not match the checked-out commit"

declared=$(git show "$commit:aterm/__init__.py" | sed -n 's/^__version__ = "\(.*\)"$/\1/p')
[[ "$declared" == "$version" ]] ||
    fail "Tag $tag disagrees with __version__ $declared"

notes=$(git show "$commit:CHANGELOG.md" | awk -v heading="## [$version]" '
    /^## \[/ {
        include = (index($0, heading) == 1)
        found += include
        next
    }
    include { print; if ($0 ~ /[^[:space:]]/) content = 1 }
    END { if (found != 1 || !content) exit 1 }
') || fail "CHANGELOG.md must contain one non-empty [$version] section"

mkdir -p -- "$output"
prefix="aterm-$version"
git -c tar.umask=0022 archive --format=tar --prefix="$prefix/" "$commit" | gzip -n > "$output/$prefix.tar.gz"
printf '%s\n' "$notes" > "$output/release-notes.md"
(
    cd -- "$output"
    sha256sum "$prefix.tar.gz" > SHA256SUMS
)
