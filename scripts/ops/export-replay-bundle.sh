#!/usr/bin/env bash
# Freeze a clean exact HEAD and release tags for a private full-history replay.
# Does not fetch, check out, modify refs, or publish anything.
source "$(dirname "$0")/_lib.sh"
need git python3 sha256sum

[ $# -eq 3 ] || die "usage: $0 WORKTREE FULL_SHA NEW_PRIVATE_OUTPUT_DIRECTORY"
wt=$1 expected=$2 output=$3
[[ "$expected" =~ ^[0-9a-f]{40}$ ]] || die "full commit SHA required"
[ "$(git -C "$wt" rev-parse HEAD)" = "$expected" ] || die "worktree HEAD differs from expected SHA"
[ "$(git -C "$wt" rev-parse --is-shallow-repository)" = false ] || die "full history required"
[ -z "$(git -C "$wt" status --porcelain)" ] || die "clean worktree required"

# Match the existing release exporter's private, canonical ancestor contract.
/usr/bin/python3 - "$output" <<'PY'
import os
import stat
import sys

path = sys.argv[1]
if (not os.path.isabs(path) or path != os.path.abspath(path)
        or path != os.path.realpath(path) or os.path.lexists(path)
        or any(ord(c) < 32 or ord(c) == 127 for c in path)):
    raise SystemExit("new absolute canonical output directory required")
parent = os.path.dirname(path)
while True:
    details = os.stat(parent, follow_symlinks=False)
    sticky_anchor = (parent in ("/tmp", "/var/tmp") and details.st_uid == 0
                     and details.st_mode & stat.S_ISVTX)
    if (not stat.S_ISDIR(details.st_mode) or details.st_uid not in (0, os.getuid())
            or (details.st_mode & 0o022 and not sticky_anchor)):
        raise SystemExit("unsafe replay output ancestor: " + parent)
    ancestor = os.path.dirname(parent)
    if ancestor == parent:
        break
    parent = ancestor
PY

umask 077
mkdir -m 700 -- "$output"
GIT_NO_LAZY_FETCH=1 git -C "$wt" bundle create "$output/source.bundle" HEAD --tags
git -C "$wt" bundle verify "$output/source.bundle" > "$output/verify.log" 2>&1
git bundle list-heads "$output/source.bundle" > "$output/heads.txt"
[[ "$(git bundle list-heads "$output/source.bundle" HEAD)" == "$expected HEAD" ]] || die "bundle HEAD differs"
[ "$(git -C "$wt" rev-parse HEAD)" = "$expected" ] || die "worktree HEAD changed during export"
[ -z "$(git -C "$wt" status --porcelain)" ] || die "worktree changed during export"
printf '%s\n' "$expected" > "$output/revision.txt"
(cd -- "$output" && sha256sum source.bundle > SHA256SUMS)
note "exported exact HEAD and release tags to $output/source.bundle"
