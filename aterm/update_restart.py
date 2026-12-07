"""Reopen an installed update only after the previous GUI process has exited."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import time


def process_identity(pid: int) -> str | None:
    """A PID birth identity; an exited/zombie parent no longer owns the application bus."""
    try:
        with Path(f"/proc/{pid}/stat").open(encoding="ascii") as handle:
            text = handle.read(4097)
        if len(text) > 4096:
            raise OSError("Unexpected parent process metadata")
        fields = text[text.rfind(")") + 2:].split()
        return fields[19] if fields[0] not in ("Z", "X") else None
    except FileNotFoundError:
        return None
    except (UnicodeError, IndexError) as exc:
        raise OSError("Could not verify parent process metadata") from exc


def restart_after_exit(pid: int, identity: str, root: Path, seconds: float = 120) -> bool:
    """Wait without signalling any process; PID reuse also means the old GUI exited."""
    deadline = time.monotonic() + seconds
    while process_identity(pid) == identity:
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.05)
    os.execv(str(root / "bin/aterm"), [str(root / "bin/aterm")])
    return True  # only reached by an injected exec in tests


def schedule_restart(root: Path) -> None:
    """Start a detached, finite waiter; the old app finishes all pending worker writes first."""
    identity = process_identity(os.getpid())
    if identity is None:
        raise OSError("Could not verify this app's process identity for restart")
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), str(os.getpid()), identity, str(root)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit(2)
    raise SystemExit(0 if restart_after_exit(int(sys.argv[1]), sys.argv[2], Path(sys.argv[3])) else 1)
