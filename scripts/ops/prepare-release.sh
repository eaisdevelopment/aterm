#!/usr/bin/env bash
# Build exact source/checksums for a checked-out tag or an untagged review candidate.
set -euo pipefail

fail() { printf '%s\n' "$*" >&2; exit 1; }
candidate=0
if [[ $# -eq 3 && "$1" == --candidate ]]; then
    candidate=1
    tag="v$2" output=$3
else
    [[ $# -eq 2 ]] || fail "usage: $0 TAG OUTPUT_DIRECTORY | --candidate VERSION OUTPUT_DIRECTORY"
    tag=$1 output=$2
fi
[[ "$tag" =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]] ||
    fail "Invalid release tag $tag"
version=${tag#v}
cd -- "$(git rev-parse --show-toplevel)"
commit=$(git rev-parse HEAD)
if [[ "$candidate" -eq 0 ]]; then
    tagged=$(git rev-parse --verify "refs/tags/$tag^{commit}") ||
        fail "Tag $tag does not identify a commit"
    [[ "$tagged" == "$commit" ]] || fail "Tag $tag does not match the checked-out commit"
fi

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

output=$(/usr/bin/python3 - "$output" <<'PY'
import os
import stat
import sys

path = os.path.abspath(sys.argv[1])
if path != os.path.realpath(path) or any(ord(char) < 32 or ord(char) == 127 for char in path):
    raise SystemExit("Release output must have a canonical path without symlinked ancestors")
parent = os.path.dirname(path)
while True:
    details = os.stat(parent, follow_symlinks=False)
    sticky_anchor = parent in ("/tmp", "/var/tmp") and details.st_uid == 0 and details.st_mode & stat.S_ISVTX
    if (not stat.S_ISDIR(details.st_mode) or details.st_uid not in (0, os.getuid())
            or (details.st_mode & 0o022 and not sticky_anchor)):
        raise SystemExit("Unsafe release output ancestor: " + parent)
    ancestor = os.path.dirname(parent)
    if ancestor == parent:
        break
    parent = ancestor
print(path)
PY
)
# Claim a fresh destination exclusively. Existing directories, files and links
# are never adopted; retries use a new output, preserving prior good exports.
umask 077
mkdir -- "$output" || fail "Release output must be a new directory with an existing parent: $output"
prefix="aterm-$version"
stage=$(mktemp -d -- "$output/.release-stage.XXXXXXXX")
cleanup() {
    rm -f -- "$stage/$prefix.tar.gz" "$stage/release-notes.md" "$stage/SHA256SUMS"
    rmdir -- "$stage" 2>/dev/null || true
    rmdir -- "$output" 2>/dev/null || true
}
trap cleanup EXIT
printf -v version_marker '%s\n%s\n' "$version" "$commit"
git -c tar.umask=0022 archive --format=tar --prefix="$prefix/" \
    --add-virtual-file="$prefix/_version.txt:$version_marker" "$commit" | gzip -n > "$stage/$prefix.tar.gz"
printf '%s\n' "$notes" > "$stage/release-notes.md"
(
    cd -- "$stage"
    sha256sum "$prefix.tar.gz" > SHA256SUMS
)
# The checksum is the final publication step; a failed build publishes none.
mv -- "$stage/$prefix.tar.gz" "$stage/release-notes.md" "$output/"
mv -- "$stage/SHA256SUMS" "$output/"
