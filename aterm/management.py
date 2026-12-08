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
class ManagedSession:
    identity: SessionIdentity
    attached: int
    panes: int
    clients: int
    history_bytes: int
    label: str
    owned: bool


@dataclass(frozen=True)
class Inventory:
    captured: float
    present: bool | None
    complete: bool
    server: Process | None
    uptime: float | None
    sessions: tuple[ManagedSession, ...]
    note: str = ""

    def session(self, name: str) -> ManagedSession | None:
        return next((row for row in self.sessions if row.identity.name == name), None)


def inventory_argv(tmux_path: str) -> list[str]:
    """-N refuses to start a missing server; format strings never read commands."""
    return [tmux_path, "-N", "-L", "aterm", "list-sessions", "-F",
            "S\t#{session_id}\t#{session_name}\t#{session_created}\t#{pid}\t#{session_attached}",
            ";", "list-panes", "-a", "-F",
            "P\t#{session_id}\t#{pane_id}\t#{history_bytes}",
            ";", "list-clients", "-F", "C\t#{session_id}\t#{client_pid}"]


def parse_inventory(text: str, owners: Mapping[str, str],
                    server_read: Callable[[int], Process | None] = read_process,
                    boot_seconds: float | None = None) -> Inventory:
    """Partial, malformed and unknown rows cannot authorize management actions."""
    sessions: dict[str, tuple[SessionIdentity, int]] = {}
    panes: dict[str, list[tuple[str, int]]] = {}
    clients: dict[str, set[int]] = {}
    seen_panes: set[str] = set()
    complete = True
    lines = text.splitlines()
    if len(lines) > MAX_ROWS:
        complete = False
    for line in lines[:MAX_ROWS]:
        fields = line.split("\t")
        try:
            kind, sid = fields[:2]
            if not re.fullmatch(r"\$[0-9]{1,12}", sid):
                raise ValueError("invalid session ID")
            if kind == "S" and len(fields) == 6:
                _, _, name, created, pid, attached = fields
                if (not name or len(name) > 256 or not name.isprintable() or sid in sessions
                        or min(int(created), int(pid)) < 1 or int(attached) < 0):
                    raise ValueError("invalid session row")
                sessions[sid] = SessionIdentity(name, int(created), int(pid), sid), int(attached)
            elif kind == "P" and len(fields) == 4:
                _, _, pane, history = fields
                if (not re.fullmatch(r"%[0-9]{1,12}", pane) or pane in seen_panes
                        or int(history) < 0):
                    raise ValueError("invalid pane row")
                seen_panes.add(pane)
                panes.setdefault(sid, []).append((pane, int(history)))
            elif kind == "C" and len(fields) == 3 and int(fields[2]) > 0:
                current = clients.setdefault(sid, set())
                if int(fields[2]) in current:
                    raise ValueError("duplicate client")
                current.add(int(fields[2]))
            else:
                raise ValueError("unexpected inventory row")
        except (ValueError, IndexError):
            complete = False
    pids = {identity.server_pid for identity, _ in sessions.values()}
    server = server_read(next(iter(pids))) if len(pids) == 1 else None
    if (not sessions or server is None or len(pids) != 1
            or (panes.keys() | clients.keys()) - sessions.keys()):
        complete = False
    rows = []
    names = set()
    for sid, (identity, attached) in sessions.items():
        if not panes.get(sid) or identity.name in names or attached != len(clients.get(sid, ())):
            complete = False
        names.add(identity.name)
        rows.append(ManagedSession(identity, attached, len(panes.get(sid, ())),
                                   len(clients.get(sid, ())),
                                   sum(size for _, size in panes.get(sid, ())),
                                   owners.get(identity.name, "Unknown ownership"),
                                   identity.name in owners))
    uptime = (max(0.0, boot_seconds - server.start_ticks / TICKS)
              if server is not None and boot_seconds is not None else None)
    return Inventory(time.monotonic(), True, complete, server, uptime,
                     tuple(sorted(rows, key=lambda row: row.identity.session_id)),
                     "" if complete else "Partial or unverified inventory; refresh before actions")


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
                             inventory.uptime, inventory.sessions, "Partial inventory; tmux reported an error")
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
