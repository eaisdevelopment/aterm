"""Inspect bounded source-export archives before any disposable installation.

Accept either the public version-prefixed release asset or a flat Git export.
Nothing is extracted or installed by this read-only inspection.
"""

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import sys
import tarfile


def inspect_archive(path: Path) -> dict:
    if not path.is_absolute() or path.resolve() != path:
        raise ValueError("canonical absolute archive required")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= 64 * 1024**2:
        raise ValueError("regular archive within 64 MiB required")
    checksum = hashlib.sha256()
    with path.open('rb') as stream:
        while chunk := stream.read(65536):
            checksum.update(chunk)
        stream.seek(0)
        names, markers, total = set(), {}, 0
        with tarfile.open(fileobj=stream, mode='r|*') as packed:
            for member in packed:
                name = member.name.rstrip('/')
                parts = PurePosixPath(name).parts
                if (not name or len(name) > 1024 or str(PurePosixPath(name)) != name
                        or name.startswith('/') or '..' in parts or '.' in parts
                        or any(ord(char) < 32 or ord(char) == 127 for char in name)
                        or name in names or not (member.isfile() or member.isdir())
                        or member.linkname or not 0 <= member.size <= 16 * 1024**2):
                    raise ValueError("unsafe archive entry")
                names.add(name)
                total += member.size
                if len(names) > 20000 or total > 128 * 1024**2:
                    raise ValueError("expanded archive exceeds fixture bound")
                if member.isfile() and parts[-1] == '_version.txt' and len(parts) <= 2:
                    if member.size > 256:
                        raise ValueError("oversized source marker")
                    markers[name] = packed.extractfile(member).read().decode('ascii').splitlines()
    if len(markers) != 1:
        raise ValueError("one source-export version marker required")
    marker, lines = next(iter(markers.items()))
    if (len(lines) != 2 or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', lines[0])
            or not re.fullmatch(r'[0-9a-f]{40}', lines[1])):
        raise ValueError("source marker must identify exact version and commit")
    strip = 0
    if marker != '_version.txt':
        prefix = 'aterm-' + lines[0]
        if marker != prefix + '/_version.txt' or any(name != prefix and not name.startswith(prefix + '/') for name in names):
            raise ValueError("release prefix and marker disagree")
        strip = 1
    return {'archive_sha256': checksum.hexdigest(), 'version': lines[0], 'commit': lines[1],
            'strip_components': strip, 'members': len(names), 'expanded_bytes': total}


if __name__ == '__main__':
    receipt = inspect_archive(Path(sys.argv[1]))
    print(json.dumps({'fixture_archive': receipt}), file=sys.stderr)
    print(receipt['strip_components'])
