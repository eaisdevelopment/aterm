"""Explicit session exports preserve unknown files and revalidate chosen targets."""

from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import stat

from aterm.atomicfile import write_atomic
from aterm.workspace_document import WorkspaceDocumentError, decode_workspace, read_workspace_file


def _revision(info: os.stat_result) -> tuple[int, ...]:
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns,
            info.st_mode, info.st_uid, info.st_nlink)


@dataclass(frozen=True)
class SessionDestination:
    """A chosen directory inode and optional readable document revision, not permission to overwrite."""

    path: Path
    directory: tuple[int, int]
    original: tuple[int, ...] | None


def inspect_destination(path: str | Path) -> SessionDestination:
    """Inspect off-thread before asking whether to replace an existing session file."""
    target = Path(path)
    if not target.is_absolute() or not target.name or "\x00" in str(target):
        raise WorkspaceDocumentError("Choose an absolute session file path")
    # Resolve the parent once, retaining the selected file's no-follow semantics.
    target = target.parent.resolve(strict=True) / target.name
    descriptor = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        parent = os.fstat(descriptor)
        pinned = Path(f"/proc/self/fd/{descriptor}") / target.name
        try:
            before = os.stat(target.name, dir_fd=descriptor, follow_symlinks=False)
        except FileNotFoundError:
            original = None
        else:
            if not stat.S_ISREG(before.st_mode):
                raise WorkspaceDocumentError("Choose a regular session file; links and special files are refused")
            # Unsupported/corrupt files are preserved, even after a generic Save chooser.
            read_workspace_file(pinned)
            after = os.stat(target.name, dir_fd=descriptor, follow_symlinks=False)
            if _revision(before) != _revision(after):
                raise WorkspaceDocumentError("The selected file changed; select it again")
            original = _revision(after)
        return SessionDestination(target, (parent.st_dev, parent.st_ino), original)
    finally:
        os.close(descriptor)


def save_session_file(destination: SessionDestination, payload: bytes, *, replace: bool = False) -> Path:
    """Publish immutable metadata, refusing changed targets and unconfirmed replacement."""
    decode_workspace(payload)
    if destination.original is not None and not replace:
        raise WorkspaceDocumentError("Replacing this session file needs explicit confirmation")
    path = destination.path
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        def unchanged() -> None:
            info = os.fstat(parent)
            named = os.stat(path.parent, follow_symlinks=False)
            if ((info.st_dev, info.st_ino) != destination.directory
                    or (named.st_dev, named.st_ino) != destination.directory):
                raise WorkspaceDocumentError("The destination folder changed; choose it again")
            try:
                current = _revision(os.stat(path.name, dir_fd=parent, follow_symlinks=False))
            except FileNotFoundError:
                current = None
            if current != destination.original:
                raise WorkspaceDocumentError("The destination file changed; choose it again")
        unchanged()
        write_atomic(Path(f"/proc/self/fd/{parent}") / path.name, payload,
                     mode=0o600, prefix=".aterm-session-", before_replace=unchanged,
                     replace_existing=destination.original is not None)
    finally:
        os.close(parent)
    return path
