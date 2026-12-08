"""Bounded, read-only host samples; process ancestry is evidence, not agent state.

Each sample replaces its predecessor. No process history, terminal contents,
environment or command line is retained. CPU percentages use one logical CPU;
RSS totals may repeat shared pages and are never labelled unique RAM usage.
"""

from __future__ import annotations

import os
from pathlib import Path
import re
import selectors
import subprocess
import time
from collections import deque
from dataclasses import dataclass, replace

from aterm.model import SESSION_PATTERN

MAX_PROCESSES = 8192
MAX_PANES = 1024
MAX_OUTPUT = 131072
INTERVAL = 5
STALE_SECONDS = 15
PAGES = os.sysconf("SC_PAGE_SIZE")
TICKS = os.sysconf("SC_CLK_TCK")


@dataclass(frozen=True)
class Process:
    pid: int
    start_ticks: int
    parent: int
    name: str
    rss: int
    ticks: int
    cpu: float | None = None
    project_id: str | None = None
    owner: str = "Unassigned"


@dataclass(frozen=True)
class Pane:
    session: str
    pane: str
    pid: int
    server_pid: int
    history_bytes: int


@dataclass(frozen=True)
class LifecycleEvent:
    """Freeze the observed association; later renames cannot relabel old events."""

    timestamp: str
    label: str
    message: str
    pane: str = ""
    session: str = ""

    def text(self, *, diagnostic: bool = False) -> str:
        detail = f" [{self.session} {self.pane}]" if diagnostic and self.pane else ""
        return f"{self.timestamp} — {self.label}: {self.message}{detail}"


def sorted_processes(processes: tuple[Process, ...], column: str = "rss",
                     descending: bool = True, limit: int = 20) -> list[Process]:
    """Sort numeric observations before limiting; unknown CPU always follows values."""
    if column not in ("name", "cpu", "rss"):
        raise ValueError("Unknown process sort column")
    rows = sorted(processes, key=lambda p: (p.pid, p.start_ticks))
    known = [p for p in rows if getattr(p, column) is not None]
    unknown = [p for p in rows if getattr(p, column) is None]
    known.sort(key=lambda p: p.name.casefold() if column == "name" else getattr(p, column),
               reverse=descending)
    return (known + unknown)[:max(0, limit)]


@dataclass(frozen=True)
class Sample:
    captured: float
    host_cpu: float | None
    load: tuple[float, float, float] | None
    memory_total: int | None
    memory_available: int | None
    swap_total: int | None
    swap_free: int | None
    processes: tuple[Process, ...]
    panes: tuple[Pane, ...]
    tmux_complete: bool
    process_complete: bool
    events: tuple[LifecycleEvent, ...]
    note: str


def read_process(pid: int, proc: Path = Path("/proc")) -> Process | None:
    """Read identity, CPU and RSS together; unreadable processes stay unknown."""
    try:
        with (proc / str(pid) / "stat").open("rb") as handle:
            raw = handle.read(4096)
        end = raw.rfind(b")")
        parts = raw[end + 2:].split()
        if end < 0 or int(raw.split(b"(", 1)[0]) != pid:
            return None
        # Only a kernel process basename, never its argv or terminal title.
        name = raw[raw.find(b"(") + 1:end].decode("utf-8", "replace")
        name = "".join(c if c.isprintable() else "?" for c in name)[:64]
        return Process(pid, int(parts[19]), int(parts[1]), name,
                       max(0, int(parts[21])) * PAGES, int(parts[11]) + int(parts[12]))
    except (OSError, ValueError, IndexError):
        return None


def parse_panes(text: str) -> tuple[tuple[Pane, ...], bool]:
    """Reject malformed observations; truncated sources cannot establish absence."""
    lines = text.splitlines()
    panes = []
    complete = len(lines) <= MAX_PANES
    seen = set()
    for line in lines[:MAX_PANES]:
        fields = line.split("\t")
        if len(fields) != 5 or not SESSION_PATTERN.fullmatch(fields[0]):
            complete = False
            continue
        try:
            session, pane, pid, server, history = fields
            numbers = int(pid), int(server), int(history)
            if (not re.fullmatch(r"%[0-9]{1,12}", pane) or min(numbers[:2]) < 1
                    or max(numbers[:2]) > 2**31 - 1 or numbers[2] < 0 or pane in seen):
                raise ValueError("invalid pane identity")
            seen.add(pane)
            panes.append(Pane(session, pane, *numbers))
        except ValueError:
            complete = False
    return tuple(panes), complete


def read_panes(tmux_path: str | None) -> tuple[tuple[Pane, ...], bool]:
    """Use metadata only, with no server creation, a byte cap and total deadline."""
    if not tmux_path:
        return (), False
    command = [tmux_path, "-N", "-L", "aterm", "list-panes", "-a", "-F",
               "#{session_name}\t#{pane_id}\t#{pane_pid}\t#{pid}\t#{history_bytes}"]
    process = None
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        output = bytearray()
        deadline = time.monotonic() + 2
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    return (), False
                chunk = os.read(process.stdout.fileno(), min(4096, MAX_OUTPUT + 1 - len(output)))
                if not chunk:
                    break
                output.extend(chunk)
                if len(output) > MAX_OUTPUT:
                    return (), False
        if process.wait(timeout=max(0.01, deadline - time.monotonic())):
            return (), False
        return parse_panes(output.decode("utf-8", "strict"))
    except (OSError, ValueError, UnicodeError, subprocess.TimeoutExpired):
        return (), False
    finally:
        if process is not None:
            # Only this short-lived read client is ours; never signal a server.
            if process.poll() is None:
                process.kill()
            try:
                process.wait(timeout=0.3)
            except subprocess.TimeoutExpired:
                pass
            if process.stdout is not None:
                process.stdout.close()


def attribute(processes: dict[int, Process], panes: tuple[Pane, ...],
              owners: dict[str, tuple[str, str]]) -> dict[int, Process]:
    """Attribute current verified ancestry; PID reuse and missing links stay unknown."""
    roots = {pane.pid: pane for pane in panes if pane.pid in processes}
    result = {}
    for pid, process in processes.items():
        current = process
        seen = set()
        for _ in range(128):
            if current.pid in seen:
                break
            seen.add(current.pid)
            if current.pid in roots:
                pane = roots[current.pid]
                if pane.session in owners:
                    project, label = owners[pane.session]
                    process = replace(process, project_id=project, owner=label)
                break
            parent = processes.get(current.parent)
            if parent is None or parent.start_ticks > current.start_ticks:
                break
            current = parent
        result[pid] = process
    return result


def project_level(cpu: float | None, rss: int | None) -> tuple[str, str]:
    """Presentation thresholds, not claims that a workload is faulty or an agent is busy."""
    if cpu is None or rss is None:
        return "Unknown", "#757575"
    if cpu >= 100 or rss >= 4 * 2**30:
        return "High", "#d84848"
    if cpu >= 50 or rss >= 2 * 2**30:
        return "Elevated", "#b2850d"
    return "Low", "#2e9d47"


class ResourceSampler:
    """One worker owns finite baselines and events; GTK sees immutable samples."""

    def __init__(self, proc: Path = Path("/proc")) -> None:
        self.proc = proc
        self.previous: dict[int, Process] = {}
        self.previous_time: float | None = None
        self.previous_cpu: tuple[int, int] | None = None
        self.pane_identities: dict[str, tuple[str, int, int, int]] = {}
        self.pane_labels: dict[str, tuple[str, str]] = {}
        self.events: deque[LifecycleEvent] = deque(maxlen=32)
        self.event_count = 0

    def sample(self, tmux_path: str | None, owners: dict[str, tuple[str, str]],
               app_pid: int) -> Sample:
        began = time.monotonic()
        rows = {}
        complete = True
        with os.scandir(self.proc) as entries:
            count = 0
            for entry in entries:
                if not entry.name.isdecimal():
                    continue
                count += 1
                if count > MAX_PROCESSES or time.monotonic() - began > 1.5:
                    complete = False
                    break
                reading = read_process(int(entry.name), self.proc)
                if reading is not None:
                    rows[reading.pid] = reading
                elif (self.proc / entry.name).exists():
                    # An unreadable surviving identity may hide usage. A process
                    # that exited while enumerating does not make an absence claim.
                    complete = False
        panes, tmux_complete = read_panes(tmux_path)
        now = time.monotonic()
        elapsed = now - self.previous_time if self.previous_time is not None else 0
        for pid, process in list(rows.items()):
            old = self.previous.get(pid)
            if (old is not None and old.start_ticks == process.start_ticks and elapsed > 0
                    and process.ticks >= old.ticks):
                rows[pid] = replace(process, cpu=100 * (process.ticks - old.ticks) / TICKS / elapsed)
        # Re-read roots before attribution so a stale tmux pane_pid is not adopted.
        verified = []
        for pane in panes:
            current = read_process(pane.pid, self.proc)
            old = rows.get(pane.pid)
            if current and old and current.start_ticks == old.start_ticks:
                verified.append(pane)
            else:
                tmux_complete = False
        rows = attribute(rows, tuple(verified), owners)
        for pid in {pane.server_pid for pane in panes}:
            if pid in rows:
                rows[pid] = replace(rows[pid], owner="tmux server")
        if app_pid in rows:
            rows[app_pid] = replace(rows[app_pid], owner="ATerm")
        if tmux_complete:
            identities = {p.pane: (p.session, p.server_pid, p.pid, rows[p.pid].start_ticks)
                          for p in verified}
            for key in sorted(self.pane_identities):
                if identities.get(key) != self.pane_identities[key]:
                    session, label = self.pane_labels[key]
                    self._event("terminal no longer detected", key, session, label)
            labels = {}
            for pane in verified:
                label = owners.get(pane.session, ("", "Unassigned terminal"))[1]
                # Names are user metadata, not markup or terminal titles.
                label = "".join(c if c.isprintable() else " " for c in label)[:512]
                labels[pane.pane] = pane.session, label
                if self.pane_identities.get(pane.pane) != identities[pane.pane]:
                    self._event("terminal detected", pane.pane, pane.session, label)
            self.pane_identities = identities
            self.pane_labels = labels
        memory = {}
        try:
            for line in (self.proc / "meminfo").read_text().splitlines():
                key, value = line.split(":", 1)
                memory[key] = int(value.split()[0]) * 1024
        except (OSError, ValueError, IndexError):
            pass
        host_cpu = None
        try:
            with (self.proc / "stat").open() as handle:
                values = [int(v) for v in handle.readline().split()[1:9]]
            total, idle = sum(values), values[3] + values[4]
            if self.previous_cpu:
                delta = total - self.previous_cpu[0]
                if delta > 0:
                    host_cpu = max(0, min(100, 100 * (delta - idle + self.previous_cpu[1]) / delta))
            self.previous_cpu = total, idle
        except (OSError, ValueError, IndexError):
            self.previous_cpu = None
        try:
            load = tuple(float(v) for v in (self.proc / "loadavg").read_text().split()[:3])
            if len(load) != 3:
                load = None
        except (OSError, ValueError):
            load = None
        self.previous, self.previous_time = rows, now
        notes = []
        if not tmux_complete:
            notes.append("tmux unavailable or partial; attribution incomplete")
        if not complete:
            notes.append("Process scan partial")
        return Sample(now, host_cpu, load, memory.get("MemTotal"), memory.get("MemAvailable"),
                      memory.get("SwapTotal"), memory.get("SwapFree"), tuple(rows.values()),
                      tuple(verified), tmux_complete, complete, tuple(self.events), "; ".join(notes))

    def _event(self, message: str, pane: str = "", session: str = "",
               label: str = "Unassigned terminal") -> None:
        self.event_count += 1
        self.events.append(LifecycleEvent(time.strftime("%H:%M:%S"), label, message,
                                          pane, session))
