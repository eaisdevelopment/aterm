"""Close a confirmed tmux session and clean up only its verified processes."""

from __future__ import annotations

import os
import re
import select
import signal
import time
from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path

from aterm.tmux import (
    TMUX_SERVER,
    CommandResult,
    SessionIdentity,
    TmuxError,
    list_panes_argv,
    parse_process_table,
    process_table_argv,
    run_metadata,
    session_gone,
)


_CLOSE_FIELDS = (
    "#{session_name} #{session_created} #{pid} #{session_id} #{start_time} "
    "#{pane_id} #{pane_pid} #{pane_dead} #{window_linked}"
)
_CLOSED = "aterm-verified-close"
_CHANGED = "The session changed after inspection. The terminal was kept. Try again."


@dataclass(frozen=True)
class _Pane:
    id: str
    pid: int
    dead: bool
    shared: bool


@dataclass(frozen=True)
class CloseTarget:
    """Metadata captured for the session the operator is asked to close."""

    identity: SessionIdentity
    server_started: int
    panes: tuple[_Pane, ...]


@dataclass(frozen=True)
class _Process:
    pid: int
    parent: int
    started: int


@dataclass(frozen=True)
class _Pinned:
    pane: _Pane
    process: _Process
    fd: int


def inspect_target(
    tmux_path: str, name: str, *, run: Callable[..., CommandResult] = run_metadata,
) -> CloseTarget | None:
    """Read the exact session and its full pane set in one tmux request."""
    argv = list_panes_argv(tmux_path, name)
    # Without the trailing colon, a pane command can fall back to a window
    # target even when the requested exact session no longer exists.
    argv[argv.index("-t") + 1] += ":"
    argv[-1] = _CLOSE_FIELDS
    result = run(argv)
    if session_gone(result.returncode, result.stderr):
        return None
    if result.returncode or result.stderr.strip():
        raise TmuxError(result.stderr.strip() or "tmux could not verify the session.")
    identity = None
    server_started = None
    panes = []
    try:
        for line in result.stdout.splitlines():
            session, birth, server, sid, start, pane, pid, dead, shared = line.split()
            found = SessionIdentity(session, int(birth), int(server), sid)
            started = int(start)
            if (
                session != name or found.created <= 0 or found.server_pid <= 0 or started <= 0
                or not re.fullmatch(r"\$\d+", sid) or not re.fullmatch(r"%\d+", pane)
                or dead not in {"0", "1"} or shared not in {"0", "1"} or int(pid) <= 0
                or (identity is not None and (identity, server_started) != (found, started))
            ):
                raise ValueError
            identity, server_started = found, started
            panes.append(_Pane(pane, int(pid), dead == "1", shared == "1"))
    except ValueError as exc:
        raise TmuxError("tmux returned incomplete session identity or pane metadata.") from exc
    if identity is None or server_started is None or len({pane.id for pane in panes}) != len(panes):
        raise TmuxError("tmux returned incomplete session identity or pane metadata.")
    return CloseTarget(identity, server_started, tuple(sorted(panes, key=lambda pane: pane.id)))


def _process(pid: int) -> _Process | None:
    try:
        stat = Path(f"/proc/{pid}/stat").read_bytes()
        fields = stat[stat.rindex(b")") + 1:].split()
        if fields[0] in {b"Z", b"X"}:
            return None
        return _Process(pid, int(fields[1]), int(fields[19]))
    except (OSError, ValueError, IndexError):
        return None


def _pin_tree(
    target: CloseTarget, stack: ExitStack, run: Callable[..., CommandResult],
) -> tuple[list[_Pinned], bool]:
    """Pin observed ancestry while each process's PID, birth time and parent agree.

    A process that left the ancestry before observation cannot be attributed
    to the pane by this snapshot.
    """
    server = _process(target.identity.server_pid)
    if server is None or not hasattr(os, "pidfd_open") or not hasattr(signal, "pidfd_send_signal"):
        return [], any(not pane.dead for pane in target.panes)
    try:
        snapshot = run(process_table_argv())
    except TmuxError:
        return [], True
    if snapshot.returncode or snapshot.stderr.strip():
        return [], True
    entries = parse_process_table(snapshot.stdout)
    if len(entries) != len([line for line in snapshot.stdout.splitlines() if line.strip()]):
        return [], True
    children: dict[int, list[int]] = {}
    for entry in entries:
        children.setdefault(entry.ppid, []).append(entry.pid)
    roots = [pane for pane in target.panes if not pane.dead and not pane.shared]
    server_children = set(children.get(server.pid, ()))
    pending = [(pane, pane.pid, server) for pane in roots if pane.pid in server_children]
    pinned = []
    seen = {server.pid}
    pane_pids = {pane.pid for pane in target.panes}
    uncertain = len(roots) != len(pending) or any(pane.shared and not pane.dead for pane in target.panes)
    for pane, pid, parent in pending:
        if pid in seen or (pid != pane.pid and pid in pane_pids):
            uncertain = True
            continue
        seen.add(pid)
        before = _process(pid)
        if before is None or before.parent != parent.pid or before.started < parent.started:
            uncertain = True
            continue
        try:
            fd = os.pidfd_open(pid)
        except OSError:
            uncertain = True
            continue
        stack.callback(os.close, fd)
        if _process(pid) != before or _process(parent.pid) != parent:
            uncertain = True
            continue
        pinned.append(_Pinned(pane, before, fd))
        pending.extend((pane, child, before) for child in children.get(pid, ()))

    # A process that changed parents while the snapshot was being pinned can
    # no longer establish the ancestry of its descendants.
    verified = {server.pid} if _process(server.pid) == server else set()
    stable = []
    for item in pinned:
        if item.process.parent in verified and _process(item.process.pid) == item.process:
            verified.add(item.process.pid)
            stable.append(item)
        else:
            uncertain = True
    return stable, uncertain


def _guarded_kill(tmux_path: str, target: CloseTarget) -> list[str]:
    identity = target.identity
    checks = [
        f"#{{==:#{{pid}},{identity.server_pid}}}",
        f"#{{==:#{{start_time}},{target.server_started}}}",
        f"#{{==:#{{session_created}},{identity.created}}}",
        f"#{{==:#{{session_id}},{identity.session_id}}}",
    ]
    condition = checks.pop()
    for check in checks:
        condition = f"#{{&&:{check},{condition}}}"
    # Resolve the exact name inside tmux, then kill by its never-reused ID on
    # that server. The command queue cannot target a replacement by name.
    return [
        tmux_path, "-L", TMUX_SERVER, "if-shell", "-F", "-t", f"={identity.name}:", condition,
        f"kill-session -t '{identity.session_id}' ; display-message -p {_CLOSED}",
        "display-message -p aterm-session-changed",
    ]


def _live_panes(tmux_path: str, run: Callable[..., CommandResult]) -> set[tuple[str, int, int]]:
    result = run([tmux_path, "-L", TMUX_SERVER, "list-panes", "-a", "-F", "#{pane_id} #{pane_pid} #{pid}"])
    if session_gone(result.returncode, result.stderr):
        return set()
    if result.returncode or result.stderr.strip():
        raise TmuxError("tmux could not verify the remaining panes.")
    try:
        panes = set()
        for line in result.stdout.splitlines():
            pane, pid, server = line.split()
            if not re.fullmatch(r"%\d+", pane) or int(pid) <= 0 or int(server) <= 0:
                raise ValueError
            panes.add((pane, int(pid), int(server)))
        return panes
    except ValueError as exc:
        raise TmuxError("tmux returned incomplete metadata for the remaining panes.") from exc


def _signal_survivors(pinned: list[_Pinned], live: set[tuple[str, int, int]], server: int) -> bool:
    uncertain = False
    signalled = []
    for item in reversed(pinned):
        if (item.pane.id, item.pane.pid, server) in live:
            uncertain = True
            continue
        try:
            # tmux has already closed the pane and sent its normal hangup.
            signal.pidfd_send_signal(item.fd, signal.SIGKILL)
        except ProcessLookupError:
            continue
        except OSError:
            uncertain = True
            continue
        signalled.append(item.fd)
    deadline = time.monotonic() + 0.4
    for fd in signalled:
        poller = select.poll()
        poller.register(fd, select.POLLIN)
        if not poller.poll(max(0, int((deadline - time.monotonic()) * 1000))):
            uncertain = True
    return uncertain


def close_verified(
    tmux_path: str, name: str, confirmed: CloseTarget | None, *,
    still_current: Callable[[], bool], run: Callable[..., CommandResult] = run_metadata,
) -> bool:
    """Return whether the closed session may have unverified survivors."""
    if not still_current():
        raise TmuxError(_CHANGED)
    current = inspect_target(tmux_path, name, run=run)
    if current is None:
        return confirmed is not None
    if current != confirmed:
        raise TmuxError(_CHANGED)

    with ExitStack() as stack:
        pinned, uncertain = _pin_tree(current, stack, run)
        if inspect_target(tmux_path, name, run=run) != current or not still_current():
            raise TmuxError(_CHANGED)
        result = run(_guarded_kill(tmux_path, current))
        if session_gone(result.returncode, result.stderr):
            return True
        if result.returncode or result.stdout.strip() != _CLOSED or result.stderr.strip():
            raise TmuxError(result.stderr.strip() or _CHANGED)
        if not pinned:
            return uncertain
        try:
            live = _live_panes(tmux_path, run)
        except TmuxError:
            return True
        unverified = _signal_survivors(pinned, live, current.identity.server_pid)
        return uncertain or unverified
