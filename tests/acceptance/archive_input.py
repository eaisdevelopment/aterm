"""Inspect bounded source-export archives before any disposable installation.

Accept either the public version-prefixed release asset or a flat Git export.
Nothing is extracted or installed. An optional private destination receives
only the already validated compressed snapshot used for installation.
"""

from contextlib import ExitStack
import hashlib
import gzip
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import resource
import signal
import stat
import sys
import tarfile


MAX_ARCHIVE_BYTES = 64 * 1024**2
MAX_EXPANDED_BYTES = 128 * 1024**2


class ExpandedLimit:
    """Bound decompression before tarfile can allocate extension-header data."""

    def __init__(self, stream) -> None:
        self.stream = stream
        self.total = 0

    def read(self, size: int) -> bytes:
        if size < 0:
            raise ValueError('unbounded archive read refused')
        data = self.stream.read(min(size, MAX_EXPANDED_BYTES - self.total + 1))
        self.total += len(data)
        if self.total > MAX_EXPANDED_BYTES:
            raise ValueError('expanded archive stream exceeds fixture bound')
        return data


def inspect_archive(path: Path, frozen_copy: Path | None = None) -> dict:
    if not path.is_absolute() or path.resolve() != path:
        raise ValueError("canonical absolute archive required")
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_ARCHIVE_BYTES:
        raise ValueError("regular archive within 64 MiB required")
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, 'rb') as stream:
        opened = os.fstat(stream.fileno())
        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino, opened.st_size) != (info.st_dev, info.st_ino, info.st_size):
            raise ValueError('archive changed before bounded snapshot')
        data = stream.read(info.st_size + 1)
        if len(data) != info.st_size:
            raise ValueError('archive changed during bounded snapshot')
    checksum = hashlib.sha256(data).hexdigest()
    with ExitStack() as stack:
        raw = stack.enter_context(io.BytesIO(data))
        decoded = stack.enter_context(gzip.GzipFile(fileobj=raw)) if data.startswith(b'\x1f\x8b') else raw
        names, markers, total = set(), {}, 0
        with tarfile.open(fileobj=ExpandedLimit(decoded), mode='r|') as packed:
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
                if len(names) > 20000 or total > MAX_EXPANDED_BYTES:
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
    if frozen_copy is not None:
        parent = frozen_copy.parent
        details = parent.lstat()
        if (not frozen_copy.is_absolute() or frozen_copy.resolve() != frozen_copy
                or not stat.S_ISDIR(details.st_mode) or details.st_uid != os.getuid()
                or stat.S_IMODE(details.st_mode) != 0o700):
            raise ValueError('snapshot needs a canonical private parent')
        descriptor = os.open(frozen_copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(data)
    return {'archive_sha256': checksum, 'version': lines[0], 'commit': lines[1],
            'strip_components': strip, 'members': len(names), 'expanded_bytes': total}


if __name__ == '__main__':
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
    def expired(_number, _frame):
        raise TimeoutError('archive preflight exceeded 15 seconds')
    signal.signal(signal.SIGALRM, expired)
    signal.alarm(15)
    receipt = inspect_archive(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) == 3 else None)
    print(json.dumps({'fixture_archive': receipt}), file=sys.stderr)
    print(receipt['strip_components'], receipt['archive_sha256'])
