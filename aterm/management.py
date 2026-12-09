"""Bounded dedicated-server inventory; a matching name never establishes ownership."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
import os
from pathlib import Path
import re
import time

from aterm.resource_monitor import Process, TICKS, read_process
from aterm.tmux import SessionIdentity, bounded_metadata, is_no_server

MAX_BYTES = 128 * 1024
MAX_ROWS = 2048


@dataclass(frozen=True)
class ManagedPane:
    """Current history allocation metadata, never pane contents."""
    id: str
    history_bytes: int
    history_lines: int
    history_limit: int


@dataclass(frozen=True)
class ManagedSession:
    identity: SessionIdentity
    attached: int
    panes: int
    clients: int
    history_bytes: int
    label: str
    owned: bool
    pane_details: tuple[ManagedPane, ...] = ()


@dataclass(frozen=True)
class Inventory:
    captured: float
    present: bool | None
    complete: bool
    server: Process | None
    uptime: float | None
    sessions: tuple[ManagedSession, ...]
    note: str = ""
    server_started: int | None = None

    def session(self, name: str) -> ManagedSession | None:
        return next((row for row in self.sessions if row.identity.name == name), None)


def inventory_argv(tmux_path: str) -> list[str]:
    """-N refuses to start a missing server; format strings never read commands."""
    # One format expansion also works for an intentionally empty server and
    # avoids crossing three independent session/pane/client observations.
    projection = ("R\t#{pid}\t#{start_time}\n"
                  "#{S:S\t#{session_id}\t#{session_name}\t#{session_created}\t#{pid}\t#{session_attached}\n"
                  "#{W:#{P:P\t#{session_id}\t#{pane_id}\t#{history_bytes}\t#{history_size}\t#{history_limit}\n}}}"
                  "#{L:#{?client_session,C\t#{client_session}\t#{client_pid}\n,}}E")
    return [tmux_path, "-N", "-L", "aterm", "display-message", "-p", projection]


def parse_inventory(text: str, owners: Mapping[str, str],
                    server_read: Callable[[int], Process | None] = read_process,
                    boot_seconds: float | None = None) -> Inventory:
    """Partial, malformed and unknown rows cannot authorize management actions."""
    sessions: dict[str, tuple[SessionIdentity, int]] = {}
    panes: dict[str, list[ManagedPane]] = {}
    clients: dict[str, set[int]] = {}
    seen_panes: set[str] = set()
    complete = True
    server_identity = None
    finished = False
    lines = text.splitlines()
    if len(lines) > MAX_ROWS:
        complete = False
    for line in lines[:MAX_ROWS]:
        if line == 'E' and not finished:
            finished = True
            continue
        if finished:
            complete = False
            continue
        fields = line.split("\t")
        try:
            kind, sid = fields[:2]
            if kind == "R" and len(fields) == 3:
                if server_identity is not None or min(int(sid), int(fields[2])) <= 0:
                    raise ValueError("invalid server row")
                server_identity = int(sid), int(fields[2])
                continue
            if kind == "C" and len(fields) == 3 and int(fields[2]) > 0:
                if not sid or not sid.isprintable() or len(sid) > 256:
                    raise ValueError("invalid client session")
                current = clients.setdefault(sid, set())
                if int(fields[2]) in current:
                    raise ValueError("duplicate client")
                current.add(int(fields[2]))
                continue
            if not re.fullmatch(r"\$[0-9]{1,12}", sid):
                raise ValueError("invalid session ID")
            if kind == "S" and len(fields) == 6:
                _, _, name, created, pid, attached = fields
                if (not name or len(name) > 256 or not name.isprintable() or sid in sessions
                        or min(int(created), int(pid)) < 1 or int(attached) < 0):
                    raise ValueError("invalid session row")
                sessions[sid] = SessionIdentity(name, int(created), int(pid), sid), int(attached)
            elif kind == "P" and len(fields) == 6:
                _, _, pane, history, history_lines, history_limit = fields
                if (not re.fullmatch(r"%[0-9]{1,12}", pane) or pane in seen_panes
                        or min(int(history), int(history_lines), int(history_limit)) < 0):
                    raise ValueError("invalid pane row")
                seen_panes.add(pane)
                panes.setdefault(sid, []).append(ManagedPane(pane, int(history), int(history_lines), int(history_limit)))
            else:
                raise ValueError("unexpected inventory row")
        except (ValueError, IndexError):
            complete = False
    pids = {identity.server_pid for identity, _ in sessions.values()}
    server = server_read(server_identity[0]) if server_identity is not None else None
    if (not finished or server is None or server_identity is None or (pids and pids != {server_identity[0]})
            or panes.keys() - sessions.keys()
            or clients.keys() - {identity.name for identity, _ in sessions.values()}):
        complete = False
    rows = []
    names = set()
    for sid, (identity, attached) in sessions.items():
        if not panes.get(sid) or identity.name in names or attached != len(clients.get(identity.name, ())):
            complete = False
        names.add(identity.name)
        rows.append(ManagedSession(identity, attached, len(panes.get(sid, ())),
                                   len(clients.get(identity.name, ())),
                                   sum(pane.history_bytes for pane in panes.get(sid, ())),
                                   owners.get(identity.name, "Unknown ownership"),
                                   identity.name in owners, tuple(panes.get(sid, ()))))
    uptime = (max(0.0, boot_seconds - server.start_ticks / TICKS)
              if server is not None and boot_seconds is not None else None)
    return Inventory(time.monotonic(), True, complete, server, uptime,
                     tuple(sorted(rows, key=lambda row: row.identity.session_id)),
                     "" if complete else "Partial or unverified inventory; refresh before actions",
                     server_identity[1] if server_identity else None)


def read_inventory(tmux_path: str | None, owners: Mapping[str, str]) -> Inventory:
    """Read only the dedicated local server; errors are unavailable, not absence."""
    if not tmux_path:
        return Inventory(time.monotonic(), None, False, None, None, (), "tmux unavailable")
    try:
        answer = bounded_metadata(inventory_argv(tmux_path))
        if answer.returncode:
            absent = is_no_server(answer.returncode, answer.stderr)
            return Inventory(time.monotonic(), False if absent else None, absent,
                             None, None, (), "Server not running" if absent else "Inventory unavailable")
        boot = None
        try:
            boot = float(Path("/proc/uptime").read_text().split()[0])
        except (OSError, ValueError, IndexError):
            pass
        def server_read(pid: int) -> Process | None:
            directory = Path("/proc") / str(pid)
            try:
                if directory.stat().st_uid != os.getuid():
                    return None
            except OSError:
                return None
            return read_process(pid)
        inventory = parse_inventory(answer.stdout, owners, server_read, boot)
        if answer.stderr.strip():
            return Inventory(inventory.captured, inventory.present, False, inventory.server,
                             inventory.uptime, inventory.sessions, "Partial inventory; tmux reported an error",
                             inventory.server_started)
        return inventory
    except (OSError, ValueError, TimeoutError):
        return Inventory(time.monotonic(), None, False, None, None, (), "Inventory unavailable or bounded read failed")


def same_server(before: Inventory, after: Inventory) -> bool:
    """A reused PID, missing observation or partial answer cannot authorize actions."""
    return bool(before.complete and after.complete and before.present and after.present
                and before.server and after.server
                and (before.server.pid, before.server.start_ticks)
                == (after.server.pid, after.server.start_ticks))


def verified_owned_selection(before: Inventory, after: Inventory, name: str) -> bool:
    row, current = before.session(name), after.session(name)
    return bool(0 <= time.monotonic() - before.captured < 15
                and 0 <= time.monotonic() - after.captured < 15
                and same_server(before, after) and row and current and row.owned and current.owned
                and row.identity == current.identity)
