"""One atomic file-replacement primitive, shared by every store.

Config, saved layouts and viewer saves all need the same sequence: write a
temporary file in the target's directory, flush it to disk, set the mode, then
replace the target and fsync the directory. Keeping one implementation means
the durability rules cannot drift apart.
"""

from __future__ import annotations

import os
import ctypes
import errno
import tempfile
from collections.abc import Callable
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


def rename_noreplace(source: str | Path, target: str | Path, *, directory_fd: int | None = None) -> None:
    """Publish a file or directory with one Linux rename, never replacing a racing name."""
    rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if rename is None:
        raise OSError(errno.ENOSYS, "This system cannot safely publish without replacing a destination")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    descriptor = -100 if directory_fd is None else directory_fd  # Linux AT_FDCWD.
    if rename(descriptor, os.fsencode(source), descriptor, os.fsencode(target), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), str(target))


def write_atomic(
    path,
    data: bytes,
    *,
    mode: int = DEFAULT_MODE,
    prefix: str = ".aterm-",
    before_replace: Callable[[], None] | None = None,
    replace_existing: bool = True,
) -> None:
    """Replace ``path`` with ``data`` without ever exposing a partial file.

    A caller may revalidate its input after staging and before replacement.
    If staging or that check fails, the previous file remains in place.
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
        if before_replace is not None:
            before_replace()
        if replace_existing:
            os.replace(temporary, target)
        else:
            # A single commit leaves no fallible staging-name unlink after the
            # target becomes visible. Unsupported filesystems refuse safely.
            rename_noreplace(temporary, target)
        fsync_directory(directory)
    except BaseException:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass
        raise
