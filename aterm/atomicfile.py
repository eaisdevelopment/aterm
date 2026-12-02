"""One atomic file-replacement primitive, shared by every store.

Config, saved layouts and viewer saves all need the same sequence: write a
temporary file in the target's directory, flush it to disk, set the mode, then
replace the target and fsync the directory. Keeping one implementation means
the durability rules cannot drift apart.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

DEFAULT_MODE = 0o600


def _read_umask() -> int:
    """Capture the process umask once when persistence is initialized."""
    value = os.umask(0)
    os.umask(value)
    return value


UMASK = _read_umask()


def new_file_mode(base: int = 0o666) -> int:
    """Mode for a file this process creates: ``base`` minus the umask."""
    return base & ~UMASK


def fsync_directory(directory) -> None:
    """Best-effort directory fsync so a rename survives a crash."""
    try:
        descriptor = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


def write_atomic(
    path,
    data: bytes,
    *,
    mode: int = DEFAULT_MODE,
    prefix: str = ".aterm-",
) -> None:
    """Replace ``path`` with ``data`` without ever exposing a partial file.

    Raises :class:`OSError` on failure; the previous file is left intact and no
    temporary file is left behind.
    """
    # Replace the named directory entry. The viewer passes a resolved target
    # for a file explicitly opened or chosen by the operator.
    target = Path(path)
    directory = target.parent
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, name = tempfile.mkstemp(
        prefix=prefix, suffix=".tmp", dir=str(directory)
    )
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, target)
        fsync_directory(directory)
    except OSError:
        try:
            temporary.unlink()
        except OSError:
            pass
        raise
