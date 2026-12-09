"""Explicit file-tree writes: exclusive creation and staged copies never overwrite."""

from __future__ import annotations

from contextlib import contextmanager
import ctypes
from dataclasses import dataclass
import errno
import os
from pathlib import Path
import stat
import tempfile
import threading
import time

from aterm.atomicfile import fsync_directory, new_file_mode

MAX_COPY_ENTRIES = 100_000
MAX_COPY_BYTES = 16 * 2**30
MAX_COPY_SECONDS = 300
MAX_COPY_DEPTH = 64


def child_name(name: str) -> str:
    """A single literal filename; keep meaningful spaces and Unicode unchanged."""
    if (not name or not name.strip() or name in (".", "..")
            or "/" in name or "\x00" in name or any(not c.isprintable() for c in name)):
        raise ValueError("Enter one file or folder name, without path separators or control characters")
    return name


@contextmanager
def _directory(path: str):
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        yield descriptor
    finally:
        os.close(descriptor)


def create_child(directory: str, name: str, *, folder: bool) -> str:
    """Create exactly one empty child; O_EXCL/mkdir preserve every existing entry."""
    name = child_name(name)
    with _directory(directory) as parent:
        if folder:
            os.mkdir(name, new_file_mode(0o777), dir_fd=parent)
        else:
            descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                 new_file_mode(), dir_fd=parent)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        os.fsync(parent)
    return os.path.join(directory, name)


@dataclass
class _CopyBudget:
    cancel: threading.Event
    deadline: float
    entries: int = 0
    bytes: int = 0

    def check(self, *, entry: bool = False, size: int = 0, depth: int = 0) -> None:
        self.entries += int(entry)
        self.bytes += size
        if self.cancel.is_set():
            raise InterruptedError("Copy cancelled; source and existing destinations are unchanged")
        if (time.monotonic() > self.deadline or self.entries > MAX_COPY_ENTRIES
                or self.bytes > MAX_COPY_BYTES or depth > MAX_COPY_DEPTH):
            raise ValueError("Copy exceeds the limit: 100,000 entries, 16 GiB, 64 levels or 5 minutes")


def _revision(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def _copy_entry(parent: int, name: str, target: Path, budget: _CopyBudget, depth: int = 0) -> None:
    budget.check(entry=True, depth=depth)
    descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                         dir_fd=parent)
    try:
        before = os.fstat(descriptor)
        if stat.S_ISREG(before.st_mode):
            if before.st_size > MAX_COPY_BYTES - budget.bytes:
                raise ValueError("Copy exceeds the 16 GiB limit")
            with target.open("xb") as output:
                while True:
                    budget.check()
                    data = os.read(descriptor, 1024 * 1024)
                    if not data:
                        break
                    budget.check(size=len(data))
                    output.write(data)
                output.flush()
                os.fsync(output.fileno())
            # Never propagate setuid/setgid/sticky ownership privileges.
            target.chmod(stat.S_IMODE(before.st_mode) & 0o777)
        elif stat.S_ISDIR(before.st_mode):
            target.mkdir(mode=0o700)
            with os.scandir(descriptor) as children:
                for child in children:
                    _copy_entry(descriptor, child.name, target / child.name, budget, depth+1)
            target.chmod(stat.S_IMODE(before.st_mode) & 0o777)
            fsync_directory(target)
        else:
            raise ValueError("Only regular files and folders can be copied; links and special files are refused")
        if _revision(os.fstat(descriptor)) != _revision(before):
            raise ValueError("The source changed during copying; retry when its contents are stable")
    finally:
        os.close(descriptor)


def _publish(parent: int, staged: str, name: str) -> None:
    """Linux RENAME_NOREPLACE refuses even a racing destination creation."""
    # Ubuntu's libc provides renameat2. There is no overwrite-capable fallback.
    rename = getattr(ctypes.CDLL(None, use_errno=True), "renameat2", None)
    if rename is None:
        raise OSError(errno.ENOSYS, "This system cannot safely publish a copied directory")
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    if rename(parent, os.fsencode(staged), parent, os.fsencode(name), 1):
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), name)


def _remove_staging(parent: int, name: str) -> None:
    """Remove our staged entries through pinned directory inodes, never links.

    Source modes may have made a finished directory read-only before a later
    copy/publication failure. Pin it without requiring read access, then restore
    owner access on that inode alone. A raced link is unlinked, never followed.
    """
    try:
        pinned = os.open(name, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                         dir_fd=parent)
    except OSError as exc:
        if exc.errno not in (errno.ENOTDIR, errno.ELOOP):
            raise
        os.unlink(name, dir_fd=parent)
        return
    try:
        info = os.fstat(pinned)
        if info.st_uid != os.getuid():
            raise PermissionError("The staging directory owner changed; cleanup refused")
        os.chmod(f"/proc/self/fd/{pinned}", stat.S_IMODE(info.st_mode) | 0o700)
        directory = os.open(".", os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC, dir_fd=pinned)
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    _remove_staging(directory, entry.name)
        finally:
            os.close(directory)
        current = os.stat(name, dir_fd=parent, follow_symlinks=False)
        if (current.st_dev, current.st_ino) != (info.st_dev, info.st_ino):
            raise OSError("The staging directory changed; cleanup refused")
        os.rmdir(name, dir_fd=parent)
    finally:
        os.close(pinned)


def copy_into(source: str, directory: str, cancel: threading.Event | None = None) -> str:
    """Copy on request through a private staging directory; source is always read-only."""
    source_path = Path(os.path.abspath(source))
    name = child_name(source_path.name)
    budget = _CopyBudget(cancel if cancel is not None else threading.Event(),
                         time.monotonic()+MAX_COPY_SECONDS)
    with _directory(str(source_path.parent)) as original, _directory(directory) as parent:
        # Comparing canonical endpoints rejects self and descendant copies before staging.
        source_info = os.stat(name, dir_fd=original, follow_symlinks=False)
        if not (stat.S_ISREG(source_info.st_mode) or stat.S_ISDIR(source_info.st_mode)):
            raise ValueError("Only regular files and folders can be copied; links and special files are refused")
        destination = Path(os.readlink(f"/proc/self/fd/{parent}"))
        canonical = Path(os.readlink(f"/proc/self/fd/{original}")) / name
        if destination == canonical or canonical in destination.parents:
            raise ValueError("A folder cannot be copied into itself or one of its descendants")
        try:
            os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError(errno.EEXIST, "The destination already exists; nothing was overwritten", name)
        stage = Path(tempfile.mkdtemp(prefix=".aterm-copy-", dir=f"/proc/self/fd/{parent}"))
        try:
            _copy_entry(original, name, stage / "payload", budget)
            if _revision(os.stat(name, dir_fd=original, follow_symlinks=False)) != _revision(source_info):
                raise ValueError("The selected source was replaced while copying; nothing was published")
            budget.check()
            if _revision(os.stat(directory, follow_symlinks=False))[:2] != _revision(os.fstat(parent))[:2]:
                raise ValueError("The destination folder changed; retry from the current file tree")
            _publish(parent, stage.name + "/payload", name)
            os.fsync(parent)
        finally:
            # Only our private staging directory is removed, never source or target.
            _remove_staging(parent, stage.name)
    return os.path.join(directory, name)
