"""Can this host give us an inotify watch? Asked, not assumed (QLT-53).

A viewer's auto-reload needs one inotify watch on the file's directory. When
the per-user watch quota is used up, ``inotify_add_watch`` fails with ``ENOSPC``
and the monitor silently never attaches: the file simply stops following the
disk, and the user has no way to know. The check below asks the kernel directly
on a private descriptor, so it neither touches the project nor depends on the
configuration being read correctly (reading ``max_user_watches`` says what the
limit is, never how much of it is used).
"""

from __future__ import annotations

import ctypes
import errno
import os

IN_MODIFY = 0x00000002
IN_ATTRIB = 0x00000004
IN_MOVED_TO = 0x00000080
IN_DELETE = 0x00000200
IN_CREATE = 0x00000100
WATCH_MASK = IN_MODIFY | IN_ATTRIB | IN_MOVED_TO | IN_DELETE | IN_CREATE

O_NONBLOCK = 0o4000
O_CLOEXEC = 0o2000000

QUOTA_MESSAGE = (
    "Auto-reload is unavailable: the system's file-watch limit "
    "(fs.inotify.max_user_watches) is reached. Reopen the file to see changes."
)


def _libc():
    return ctypes.CDLL("libc.so.6", use_errno=True)


def can_watch(directory: str) -> tuple[bool, str | None]:
    """Return ``(True, None)`` if a watch can be placed, else (False, why).

    The watch is added and immediately removed on a descriptor of our own, so
    nothing in the project is modified and no watch is left behind.
    """
    try:
        libc = _libc()
    except OSError:
        # No libc to ask: do not claim a failure we cannot prove.
        return True, None
    fd = libc.inotify_init1(O_NONBLOCK | O_CLOEXEC)
    if fd < 0:
        return True, None
    try:
        wd = libc.inotify_add_watch(fd, os.fsencode(directory), WATCH_MASK)
        if wd < 0:
            code = ctypes.get_errno()
            if code == errno.ENOSPC:
                return False, QUOTA_MESSAGE
            return False, (
                "Auto-reload is unavailable for this folder "
                f"({os.strerror(code)}). Reopen the file to see changes."
            )
        libc.inotify_rm_watch(fd, wd)
        return True, None
    finally:
        try:
            os.close(fd)
        except OSError:
            pass


def quota_is_the_reason(message: str | None) -> bool:
    return bool(message) and "max_user_watches" in message
