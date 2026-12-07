"""Capture ATerm's own resource and lifecycle state for local consumers.

The collector samples procfs and the dedicated tmux server's metadata. It never
reads terminal contents, never writes to the server, and never infers absence
from a failed or partial observation: an observation that did not complete
leaves the previous reading in place and turns *stale*, and only a successful,
complete observation may produce a start or a missing event.

Public entry points:

- :class:`Collector` - the sampling and projection state machine.
- :func:`read_process` / :func:`read_tmux_metadata` - the two sources, each
  replaceable in tests.
- :data:`DEFAULT_INTERVAL_SECONDS`, :data:`DEFAULT_STALE_SECONDS`,
  :data:`EVENT_RING` - the bounded defaults the spec fixes.
"""

from __future__ import annotations

import os
import math
import selectors
import subprocess
import threading
import time
import uuid
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Callable

from aterm import __version__, telemetry_protocol
from aterm.telemetry_registration import AppRegistration

DEFAULT_INTERVAL_SECONDS = 5.0
DEFAULT_STALE_SECONDS = 15.0
EVENT_RING = 256
MAX_PANES = 64
MAX_METADATA_BYTES = 16384

CLOCK_TICKS = os.sysconf("SC_CLK_TCK")
PAGE_SIZE = os.sysconf("SC_PAGE_SIZE")


def utc_now() -> str:
    """UTC capture time, second precision, always suffixed with Z."""

    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


# ---- sources -----------------------------------------------------------


@dataclass(frozen=True)
class ProcessReading:
    """One procfs reading. ``rss_bytes``/``cpu_ticks`` are None when unknown."""

    pid: int
    start_ticks: int
    rss_bytes: int | None
    cpu_ticks: int | None


def read_process(pid: int) -> ProcessReading | None:
    """Read PID, start ticks, RSS and cumulative CPU ticks from procfs.

    Returns None when the process identity cannot be verified: a disappeared
    process, an unreadable stat, or a malformed one. A verified process with an
    unreadable RSS keeps its identity and reports a null metric, which is the
    difference the spec draws between "unknown" and "zero".
    """

    if type(pid) is not int or pid <= 0:
        return None
    try:
        with open(f"/proc/{pid}/stat", "rb") as handle:
            raw = handle.read(4096)
    except OSError:
        return None
    # comm may contain spaces and parentheses; the fields resume after the last ")".
    closing = raw.rfind(b")")
    if closing == -1:
        return None
    fields = raw[closing + 2 :].split()
    if len(fields) < 20:
        return None
    try:
        start_ticks = int(fields[19])
        cpu_ticks = int(fields[11]) + int(fields[12])
    except (ValueError, IndexError):
        return None
    # RSS comes from the same stat line as the identity and the CPU ticks.
    # A second file would race the first: the process may exec, exit or be
    # replaced between the two reads, and the numbers would describe two
    # different processes (TEL-02).
    rss_bytes: int | None = None
    try:
        pages = int(fields[21])
        rss_bytes = pages * PAGE_SIZE
    except (ValueError, IndexError):
        rss_bytes = None
    return ProcessReading(pid, start_ticks, rss_bytes, cpu_ticks)


@dataclass(frozen=True)
class PaneReading:
    session_id: str
    pane_id: str
    pid: int


@dataclass(frozen=True)
class TmuxReading:
    """A complete or partial answer from the server, never a bare list.

    ``complete`` is False when the server answered with more panes than
    ``MAX_PANES``; a partial answer may describe what is present but must
    never be used to claim that something is absent (TEL-02).
    """

    panes: tuple[PaneReading, ...]
    complete: bool
    reason: str | None = None
    server_pid: int | None = None


def read_tmux_metadata(
    tmux_path: str, environment: dict[str, str]
) -> TmuxReading | None:
    """List panes of the dedicated server, read only.

    Returns None for any failure, including a server that is not running: the
    caller turns that into ``unavailable`` rather than into "no panes", because
    an empty list is a claim about a server that answered.
    """

    # TEL-01 excludes terminal commands and filesystem paths, so the format
    # asks only for stable identity: session_id, pane_id, pane_pid and server PID. Session
    # names are user text and pane_start_command is a command line.
    argv = [
        tmux_path,
        "-N",
        "-L",
        "aterm",
        "list-panes",
        "-a",
        "-F",
        "#{session_id}\t#{pane_id}\t#{pane_pid}\t#{pid}",
    ]
    process = None
    output = bytearray()
    try:
        process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, env=environment)
        deadline = time.monotonic() + 2.0
        with selectors.DefaultSelector() as selector:
            selector.register(process.stdout, selectors.EVENT_READ)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    return None
                chunk = os.read(process.stdout.fileno(), min(4096, MAX_METADATA_BYTES + 1 - len(output)))
                if not chunk:
                    break
                output.extend(chunk)
                if len(output) > MAX_METADATA_BYTES:
                    return None
        if process.wait(timeout=max(.001, deadline - time.monotonic())) != 0:
            return None
        lines = output.decode("ascii").splitlines()
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return None
    finally:
        if process is not None:
            if process.poll() is None:
                process.kill()  # Only this owned metadata client, never a pane or server.
            process.wait(timeout=1)
            process.stdout.close()
    panes: list[PaneReading] = []
    server_pid = None
    import re
    for line in lines:
        parts = line.split("\t")
        if len(parts) != 4:
            return None
        try:
            if not re.fullmatch(r"\$[0-9]{1,12}", parts[0]) or not re.fullmatch(r"%[0-9]{1,12}", parts[1]):
                return None
            pid = int(parts[2])
            if not 1 <= pid <= 2**31 - 1:
                return None
            current_server = int(parts[3])
            if not 1 <= current_server <= 2**31 - 1 or server_pid not in (None, current_server):
                return None
            server_pid = current_server
        except ValueError:
            return None
        panes.append(PaneReading(parts[0], parts[1], pid))
    panes.sort(key=lambda pane: (pane.session_id, pane.pane_id))
    complete = len(panes) <= MAX_PANES
    return TmuxReading(
        panes=tuple(panes[:MAX_PANES]),
        complete=complete,
        reason=None if complete else "pane_limit",
        server_pid=server_pid,
    )


# ---- collector ---------------------------------------------------------


@dataclass
class _Observation:
    state: str = "unavailable"
    observed_at: str | None = None
    age_ms: int | None = None
    monotonic_at: float | None = None


@dataclass
class _Event:
    sequence: int
    observed_at: str
    kind: str
    subject: dict


@dataclass
class Collector:
    """Sample, project and keep the bounded event history.

    ``app_pid`` is the explicit optional input the spec allows while the app
    registers itself; without it the app observation stays unavailable and
    resource attribution remains ``unknown`` rather than being guessed.
    """

    runtime_directory: str | os.PathLike
    tmux_path: str | None = None
    app_pid: int | None = None
    server_pid: int | None = None
    tmux_tmpdir: str | None = None
    interval_seconds: float = DEFAULT_INTERVAL_SECONDS
    stale_seconds: float = DEFAULT_STALE_SECONDS
    clock: Callable[[], float] = time.monotonic
    read_process_: Callable[[int], ProcessReading | None] = read_process
    read_tmux_: Callable[
        [str, dict[str, str]], TmuxReading | None
    ] = read_tmux_metadata

    instance_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    # The service knows its own version. The *app's* version is a different
    # claim: it may only come from an explicitly supplied value, and only while
    # the app identity is verified. It is never inferred from pane output.
    service_version: str = __version__
    app_version: str | None = None
    app_start_ticks: int | None = None
    app_source: Callable[[], AppRegistration | None] | None = None

    def __post_init__(self) -> None:
        if not math.isfinite(self.interval_seconds) or not .01 <= self.interval_seconds <= 300:
            raise ValueError("invalid sample interval")
        if not math.isfinite(self.stale_seconds) or not 0 <= self.stale_seconds <= 3600:
            raise ValueError("invalid stale interval")
        self._sample_lock = threading.Lock()
        self._sequence = 0
        self._events: list[_Event] = []
        self._panes: dict[tuple[str, str], PaneReading] = {}
        self._observed_panes: set[tuple[str, str]] = set()
        self._pane_pids: dict[tuple[str, str], int] = {}
        self._observed_sessions: set[str] = set()
        self._tmux_observation = _Observation()
        self._tmux_counts: tuple[int | None, int | None] = (None, None)
        self._tmux_truncated = False
        self._app_observation = _Observation()
        self._app_identity: tuple[int, int] | None = None
        self._resources: list[dict] = []
        self._cpu_reference: dict[tuple[int, int], tuple[int, float]] = {}
        self._last_sample_at: float | None = None
        self._status = "starting"
        self._tmux_panes: list[PaneReading] = []
        self._pane_identities: dict[tuple[str, str], tuple[int, int | None]] = {}
        self._current_starts: dict[tuple[str, str], int | None] = {}
        self._server_start_ticks: int | None = None
        self._publish_state()

    # -- environment the sources need --

    def _environment(self) -> dict[str, str]:
        environment = {"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}
        root = self.tmux_tmpdir or os.environ.get("TMUX_TMPDIR")
        if root is not None:
            environment["TMUX_TMPDIR"] = validate_tmux_root(root)
        return environment

    def _age_ms(self, observed: _Observation) -> int | None:
        if observed.observed_at is None or observed.monotonic_at is None:
            return None
        age = (self.clock() - observed.monotonic_at) * 1000
        return max(0, int(age))

    def _observation_dict(self, observed: _Observation) -> dict:
        age = self._age_ms(observed)
        state = observed.state
        if state == "fresh" and age is not None and age >= self.stale_seconds * 1000:
            state = "stale"
        return {"state": state, "observed_at": observed.observed_at, "age_ms": age}

    # -- events --

    def _emit(self, kind: str, subject: dict) -> None:
        self._sequence += 1
        self._events.append(_Event(self._sequence, utc_now(), kind, subject))
        del self._events[: max(0, len(self._events) - EVENT_RING)]

    # -- sampling --

    def sample(self) -> None:
        """Take one observation. Failure never produces absence or end events."""
        with self._sample_lock:
            now = self.clock()
            interval = None if self._last_sample_at is None else now - self._last_sample_at
            self._last_sample_at = now
            self._sample_app(interval)
            self._sample_tmux()
            self._sample_server()
            self._bound_identity_maps()
            self._status = "ready" if self._tmux_observation.state == "fresh" and not self._tmux_truncated else "degraded"
            self._publish_state()

    def _sample_app(self, interval: float | None) -> None:
        registration = None
        if self.app_source is not None:
            try:
                registration = self.app_source()
            except (OSError, ValueError):
                self._app_observation.state = "stale" if self._app_identity else "unavailable"
                self._mark_resources_stale({"app"})
                return
            if registration is None:
                if self._app_identity is not None:
                    self._emit("app_ended", {"pid": self._app_identity[0], "start_ticks": self._app_identity[1]})
                self._app_identity = None
                self._app_observation = _Observation()
                self._resources = [record for record in self._resources if record["role"] != "app"]
                return
            pid = registration.pid
            expected_ticks = registration.start_ticks
        else:
            pid, expected_ticks = self.app_pid, self.app_start_ticks
        if pid is None:
            self._app_observation = _Observation()
            return
        reading = self.read_process_(pid)
        if reading is None:
            if self.read_process_ is read_process:
                try:
                    os.stat(f"/proc/{pid}")
                except FileNotFoundError:
                    if self._app_identity is not None:
                        self._emit("app_ended", {"pid": self._app_identity[0], "start_ticks": self._app_identity[1]})
                    self._app_identity = None
                    self._app_observation = _Observation()
                    self._resources = [record for record in self._resources if record["role"] != "app"]
                    return
                except OSError:
                    pass
            # Keep the last verified identity and reading, marked stale.
            if self._app_observation.observed_at is not None:
                self._app_observation.state = "stale"
            self._mark_resources_stale({"app"})
            return
        if expected_ticks is not None and reading.start_ticks != expected_ticks:
            if self._app_identity is not None:
                self._emit("app_ended", {"pid": self._app_identity[0], "start_ticks": self._app_identity[1]})
            self._app_identity = None
            self._app_observation = _Observation()
            self._resources = [record for record in self._resources if record["role"] != "app"]
            return
        if registration is not None and registration.monotonic_ns / 1e9 > self.clock():
            self._app_observation.state = "stale" if self._app_identity else "unavailable"
            self._mark_resources_stale({"app"})
            return
        identity = (reading.pid, reading.start_ticks)
        if self._app_identity is not None and identity != self._app_identity:
            self._emit("app_ended", {"pid": self._app_identity[0], "start_ticks": self._app_identity[1]})
            self._emit("app_started", {"pid": reading.pid, "start_ticks": reading.start_ticks})
        elif self._app_identity is None:
            self._emit("app_started", {"pid": reading.pid, "start_ticks": reading.start_ticks})
        self._app_identity = identity
        if registration is None:
            self.app_start_ticks = reading.start_ticks
            self._app_observation = _Observation("fresh", utc_now(), 0, self.clock())
        else:
            self.app_version = registration.app_version
            self._app_observation = _Observation(
                "fresh", registration.observed_at.isoformat(), 0, registration.monotonic_ns / 1e9,
            )

        self._record_resource(reading, "app", None, interval)

    def _sample_tmux(self) -> None:
        if not self.tmux_path:
            return
        try:
            answer = self.read_tmux_(self.tmux_path, self._environment())
        except (OSError, ValueError, subprocess.SubprocessError):
            answer = None
        if answer is None:
            if self._tmux_observation.observed_at is not None:
                self._tmux_observation.state = "stale"
            self._mark_resources_stale({"pane"})
            return
        panes = list(answer.panes[:MAX_PANES])
        if answer.server_pid is not None:
            if self.server_pid != answer.server_pid:
                self._server_start_ticks = None
                self._resources = [record for record in self._resources if record["role"] != "server"]
            self.server_pid = answer.server_pid
        complete = answer.complete and len(answer.panes) <= MAX_PANES
        self._tmux_observation = _Observation("fresh", utc_now(), 0, self.clock())
        self._tmux_panes = panes
        self._tmux_truncated = not complete
        sessions = {pane.session_id for pane in panes}
        current = {(pane.session_id, pane.pane_id): pane for pane in panes}
        # A linked tmux window can appear in several sessions. Keep every
        # lifecycle row, but read and record each process once per sample so
        # duplicate rows cannot overwrite its inter-sample CPU baseline.
        readings = {pid: self.read_process_(pid) for pid in dict.fromkeys(pane.pid for pane in panes)}
        identities = {key: (pane.pid, readings[pane.pid].start_ticks if readings[pane.pid] else None)
                      for key, pane in current.items()}
        self._current_starts = {key: identity[1] for key, identity in identities.items()}
        # Lifecycle baselines change only after a complete observation. Partial
        # reads can display captured panes, but cannot erase the earlier baseline.
        if complete:
            for session in sorted(sessions - self._observed_sessions):
                self._emit("session_observed", {"session_id": session})
            for session in sorted(self._observed_sessions - sessions):
                self._emit("session_missing", {"session_id": session})
            for key in sorted(self._pane_identities.keys() | identities.keys()):
                old, new = self._pane_identities.get(key), identities.get(key)
                changed = old is not None and new is not None and (
                    old[0] != new[0] or old[1] is not None and new[1] is not None and old[1] != new[1]
                )
                if old is not None and (new is None or changed):
                    self._emit("pane_missing", self._pane_subject(key, old))
                if new is not None and (old is None or changed):
                    self._emit("pane_observed", self._pane_subject(key, new))
            # A temporary procfs failure cannot erase a previously verified
            # incarnation for a still-present pane with the same numeric PID.
            self._pane_identities = {
                key: self._pane_identities[key]
                if identity[1] is None and key in self._pane_identities
                and self._pane_identities[key][0] == identity[0]
                else identity
                for key, identity in identities.items()
            }
            self._observed_sessions = sessions
            self._observed_panes = set(current)
            self._pane_pids = {key: pane.pid for key, pane in current.items()}
            self._drop_absent_resources()
        self._tmux_counts = (len(sessions), len(panes)) if complete else (None, None)
        for pid, reading in readings.items():
            if reading is not None:
                self._record_resource(reading, "pane", None, None)
            else:
                self._record_unknown(pid)
    def _sample_server(self) -> None:
        if self.server_pid is None:
            return
        reading = self.read_process_(self.server_pid)
        if reading is None:
            self._record_unknown(self.server_pid)
        elif self._server_start_ticks is not None and reading.start_ticks != self._server_start_ticks:
            self._resources = [record for record in self._resources if record["role"] != "server"]
        else:
            self._server_start_ticks = reading.start_ticks
            self._record_resource(reading, "server", None, None)

    @staticmethod
    def _pane_subject(key, identity) -> dict:
        return {"session_id": key[0], "pane_id": key[1], "pid": identity[0],
                "start_ticks": identity[1], "terminal_id": None}

    def _mark_resources_stale(self, roles: set[str]) -> None:
        for record in self._resources:
            if record["role"] in roles:
                record["observation"]["state"] = "stale"

    def _drop_absent_resources(self) -> None:
        """Forget panes that a complete observation says are gone (TEL-02).

        Only pane-keyed records are dropped, and only on completeness: a failed
        or partial read keeps them, because their last reading is history the
        consumer can still show with its age.
        """
        live_pids = {pane.pid for pane in self._tmux_panes}
        self._resources = [
            record
            for record in self._resources
            if record.get("role") != "pane" or record.get("pid") in live_pids
        ]
        self._cpu_reference = {
            identity: value
            for identity, value in self._cpu_reference.items()
            if identity[0] in live_pids
            or (self._app_identity is not None and identity == self._app_identity)
            or identity == (self.server_pid, self._server_start_ticks)
        }

    def _bound_identity_maps(self) -> None:
        """Keep every identity map bounded by what one observation can hold."""
        limit = MAX_PANES + 2
        if len(self._resources) > limit:
            del self._resources[: len(self._resources) - limit]
        if len(self._cpu_reference) > limit:
            newest = sorted(
                self._cpu_reference.items(), key=lambda item: item[1][1]
            )[-limit:]
            self._cpu_reference = dict(newest)
        if len(self._pane_pids) > MAX_PANES:
            self._pane_pids = dict(
                sorted(self._pane_pids.items())[:MAX_PANES]
            )

    def _interval_since_last(self) -> float | None:
        return self.interval_seconds

    def _record_unknown(self, pid: int) -> None:
        """Omit unverified identities and age any previously verified reading."""
        for record in self._resources:
            if record["pid"] == pid:
                record["observation"]["state"] = "stale"

    def _record_resource(
        self,
        reading: ProcessReading,
        role: str,
        terminal_id: str | None,
        interval: float | None,
    ) -> None:
        identity = (reading.pid, reading.start_ticks)
        cpu_percent = None
        elapsed = None
        now = self.clock()
        previous = self._cpu_reference.get(identity)
        if previous is not None and reading.cpu_ticks is not None:
            ticks, when = previous
            elapsed = now - when
            if elapsed > 0 and reading.cpu_ticks >= ticks:
                delta = reading.cpu_ticks - ticks
                cpu_percent = round(delta / CLOCK_TICKS / elapsed * 100.0, 2)
        if reading.cpu_ticks is not None:
            self._cpu_reference[identity] = (reading.cpu_ticks, now)
        self._resources = [
            record
            for record in self._resources
            if record["pid"] != reading.pid and not (role in ("app", "server") and record["role"] == role)
        ]
        self._resources.append(
            {
                "pid": reading.pid,
                "start_ticks": reading.start_ticks,
                "role": role,
                "terminal_id": terminal_id,
                "source": "procfs",
                "observation": {"state": "fresh", "observed_at": utc_now(), "age_ms": 0},
                "rss_bytes": reading.rss_bytes,
                "cpu_percent": cpu_percent,
                "interval_ms": int(elapsed * 1000) if elapsed is not None and elapsed > 0 else 0,
                "_monotonic": now,
            }
        )

    # -- projections --

    def _capture_snapshot(self) -> dict:
        panes = [{"terminal_id": None, "session_id": pane.session_id, "pane_id": pane.pane_id,
                  "pid": pane.pid, "start_ticks": self._current_starts.get((pane.session_id, pane.pane_id))}
                 for pane in self._tmux_panes]
        session_count, pane_count = self._tmux_counts
        return {
            "instance_id": self.instance_id,
            "service": {"version": self.service_version, "status": self._status},
            "app": {"version": self.app_version if self._app_identity else None,
                    "pid": self._app_identity[0] if self._app_identity else None,
                    "start_ticks": self._app_identity[1] if self._app_identity else None,
                    "observation": {**self._observation_dict(self._app_observation),
                                    "_monotonic": self._app_observation.monotonic_at}},
            "tmux": {"session_count": session_count, "pane_count": pane_count,
                     "observation": {**self._observation_dict(self._tmux_observation),
                                     "_monotonic": self._tmux_observation.monotonic_at},
                     "truncated": self._tmux_truncated, "panes": panes},
            "resources": deepcopy(self._resources),
            "cursor": {"instance_id": self.instance_id, "sequence": self._sequence},
        }

    def _publish_state(self) -> None:
        # One reference publishes an immutable captured state/cursor/event set.
        # Requests never traverse the sampler's mutable identity maps or do IO.
        self._projection = (self._capture_snapshot(), tuple(deepcopy(self._events)), self._sequence)

    def snapshot(self) -> dict:
        captured, _events, _sequence = self._projection
        result = deepcopy(captured)
        now = self.clock()
        observations = [result["app"]["observation"], result["tmux"]["observation"]]
        for record in result["resources"]:
            record["observation"]["_monotonic"] = record.pop("_monotonic")
            observations.append(record["observation"])
        for observation in observations:
            sampled = observation.pop("_monotonic")
            age = None if sampled is None else max(0, int((now - sampled) * 1000))
            observation["age_ms"] = age
            if observation["state"] == "fresh" and age is not None and age >= self.stale_seconds * 1000:
                observation["state"] = "stale"
        if result["tmux"]["observation"]["state"] != "fresh" and result["service"]["status"] == "ready":
            result["service"]["status"] = "degraded"
        return result

    def events(self, cursor: dict | None, limit: int) -> dict:
        if type(limit) is not int or not 1 <= limit <= 64:
            raise ValueError("invalid event limit")
        _snapshot, events, last = self._projection
        first = events[0].sequence if events else last + 1
        if cursor is not None:
            telemetry_protocol.validate_cursor(cursor)
            position = cursor["sequence"]
            if cursor["instance_id"] != self.instance_id or position > last or position < first - 1:
                return self._page([], {"instance_id": self.instance_id, "sequence": last}, True, False)
        else:
            position = first - 1
        page = [event for event in events if event.sequence > position][:limit]
        next_sequence = page[-1].sequence if page else position
        return self._page(
            [{"sequence": event.sequence, "observed_at": event.observed_at,
              "kind": event.kind, "subject": deepcopy(event.subject)} for event in page],
            {"instance_id": self.instance_id, "sequence": next_sequence}, False,
            any(event.sequence > next_sequence for event in events),
        )

    def _page(self, events, next_cursor, gap, has_more) -> dict:
        return {
            "instance_id": self.instance_id,
            "gap": gap,
            "next_cursor": next_cursor,
            "has_more": has_more,
            "events": events,
        }

    def project(self, request: dict) -> dict:
        """Answer one validated request from captured state, never by sampling."""

        if request["operation"] == "snapshot":
            return self.snapshot()
        cursor = request.get("cursor")
        return self.events(cursor, request.get("limit", 64))


def _validate_runtime(root) -> str:
    """Require a canonical, owned 0700 directory without modifying it."""
    import stat
    path = os.fspath(root)
    if not os.path.isabs(path) or os.path.realpath(path) != path:
        raise ValueError("runtime directory must be canonical and absolute")
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise PermissionError("runtime directory must be owned and mode 0700")
    return path


def validate_tmux_root(root) -> str:
    """Accept protected metadata roots, including sticky shared /tmp layouts."""
    import stat
    path = os.fspath(root)
    if not os.path.isabs(path) or os.path.realpath(path) != path:
        raise ValueError("metadata root must be canonical and absolute")
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, os.getuid()):
        raise PermissionError("unsafe metadata root")
    if info.st_mode & 0o022 and not info.st_mode & stat.S_ISVTX:
        raise PermissionError("writable metadata root must be sticky")
    try:
        child = os.lstat(os.path.join(path, f"tmux-{os.getuid()}"))
    except FileNotFoundError:
        return path
    if not stat.S_ISDIR(child.st_mode) or child.st_uid != os.getuid() or stat.S_IMODE(child.st_mode) != 0o700:
        raise PermissionError("unsafe per-user metadata directory")
    return path


def _claim_service_directory(directory: str, *, directory_fd: int | None = None) -> int:
    """Lock a verified private service directory without following metadata links."""
    import fcntl
    import stat
    if directory_fd is None:
        _validate_runtime(directory)
    lock_path = os.path.join(directory, "service.lock") if directory_fd is None else "service.lock"
    descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK,
                         0o600, dir_fd=directory_fd)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1:
            raise PermissionError("unsafe service lock")
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("telemetry directory already has a service owner") from None
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def _endpoint_identity(socket_path: str):
    import stat
    info = os.lstat(socket_path)
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600:
        raise PermissionError("unsafe telemetry endpoint")
    return info.st_dev, info.st_ino


def _remove_owned_endpoint(socket_path: str, identity) -> None:
    try:
        if _endpoint_identity(socket_path) == identity:
            os.unlink(socket_path)
    except (FileNotFoundError, PermissionError):
        pass


def _release_endpoint(socket_path: str) -> None:
    """Only connection refusal permits removal of this exact owned stale inode."""
    import errno
    import socket
    try:
        identity = _endpoint_identity(socket_path)
    except FileNotFoundError:
        return
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
        probe.settimeout(.1)
        try:
            probe.connect(socket_path)
        except OSError as error:
            if error.errno == errno.ENOENT and not os.path.lexists(socket_path):
                return
            if error.errno != errno.ECONNREFUSED:
                raise RuntimeError("telemetry endpoint state is unknown") from None
            _remove_owned_endpoint(socket_path, identity)
        else:
            raise RuntimeError("telemetry endpoint is already live")


def serve(collector: Collector, stop: Callable[[], bool] | None = None) -> None:
    """Serve captured state with exclusive endpoint ownership and bounded shutdown."""
    import socket
    import stat
    runtime = _validate_runtime(collector.runtime_directory)
    directory = os.path.join(runtime, "aterm-telemetry")
    try:
        os.mkdir(directory, 0o700)
    except FileExistsError:
        pass
    _validate_runtime(directory)
    directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory_fd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError("unsafe telemetry directory")
        descriptor = _claim_service_directory(directory, directory_fd=directory_fd)
    except BaseException:
        os.close(directory_fd)
        raise
    # Bind, probe and unlink through the same pinned inode as the lock.
    socket_path = f"/proc/self/fd/{directory_fd}/supervisor.sock"
    cancelled = threading.Event()
    sampler = None
    identity = None

    def sample_loop():
        while not cancelled.is_set():
            try:
                collector.sample()
            except (OSError, ValueError, subprocess.SubprocessError):
                # Failed observation retains captured state; its age becomes stale.
                pass
            if cancelled.wait(collector.interval_seconds):
                break

    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            _release_endpoint(socket_path)
            listener.bind(socket_path)
            os.chmod(socket_path, 0o600)
            identity = _endpoint_identity(socket_path)
            listener.listen(8)
            listener.settimeout(.1)
            candidate = threading.Thread(target=sample_loop, daemon=True)
            candidate.start()
            sampler = candidate
            while not (stop and stop()):
                try:
                    connection, _ = listener.accept()
                except socket.timeout:
                    continue
                with connection:
                    telemetry_protocol.serve_projection(connection, collector.project)
    finally:
        cancelled.set()
        try:
            if sampler is not None:
                sampler.join(timeout=3)
        finally:
            try:
                if identity is not None:
                    _remove_owned_endpoint(socket_path, identity)
            finally:
                os.close(descriptor)
                os.close(directory_fd)
