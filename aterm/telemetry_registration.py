"""Publish only GUI identity and invocation-time heartbeats in private runtime storage.

The reader validates storage and schema without inferring process liveness. All
publisher filesystem/procfs work, including shutdown cleanup, runs via submit.
"""

from __future__ import annotations

import fcntl
import json
import os
import stat
import threading
import time
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from aterm.atomicfile import write_atomic

MAX_REGISTRATION_BYTES = 2048
_FIELDS = {"version", "instance_id", "pid", "start_ticks", "app_version",
           "observed_at", "monotonic_ns"}


class RegistrationError(ValueError):
    """Keep unsafe or malformed optional registration unavailable."""


@dataclass(frozen=True)
class AppRegistration:
    """Identify one publisher and one kernel process incarnation, never its work."""

    instance_id: str
    pid: int
    start_ticks: int
    app_version: str
    observed_at: datetime
    monotonic_ns: int


def _private(details: os.stat_result, directory: bool = False) -> None:
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if (not expected(details.st_mode) or details.st_uid != os.getuid()
            or stat.S_IMODE(details.st_mode) != (0o700 if directory else 0o600)):
        raise RegistrationError("Unsafe registration storage")


def _open_flags(directory: bool = False) -> int:
    return (os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
            | (os.O_DIRECTORY if directory else 0))


@contextmanager
def _directory(runtime: Path, *, create: bool = False):
    """Pin both verified directories so later operations cannot follow a swap."""
    parent = child = None
    try:
        if not runtime.is_absolute() or runtime.resolve(strict=True) != runtime:
            raise RegistrationError("Unsafe registration storage")
        parent = os.open(runtime, _open_flags(True))
        _private(os.fstat(parent), True)
        if create:
            try:
                os.mkdir("aterm-telemetry", 0o700, dir_fd=parent)
            except FileExistsError:
                pass
        try:
            child = os.open("aterm-telemetry", _open_flags(True), dir_fd=parent)
        except FileNotFoundError:
            if create:
                raise
            yield None
            return
        _private(os.fstat(child), True)
        yield child
    except (OSError, RuntimeError) as error:
        raise RegistrationError("Unavailable registration storage") from error
    finally:
        if child is not None:
            os.close(child)
        if parent is not None:
            os.close(parent)


def _unique(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise RegistrationError("Duplicate registration field")
        result[key] = value
    return result


def _decode(data: bytes) -> AppRegistration:
    try:
        if len(data) > MAX_REGISTRATION_BYTES:
            raise ValueError()
        value = json.loads(data.decode("utf-8"), object_pairs_hook=_unique)
        if not isinstance(value, dict) or value.keys() != _FIELDS:
            raise ValueError()
        if type(value["version"]) is not int or value["version"] != 1:
            raise ValueError()
        for key, minimum in (("pid", 1), ("start_ticks", 1), ("monotonic_ns", 0)):
            if type(value[key]) is not int or not minimum <= value[key] <= 2**63 - 1:
                raise ValueError()
        for key in ("instance_id", "app_version"):
            text = value[key]
            if (not isinstance(text, str) or not 1 <= len(text) <= 128
                    or not text.isprintable() or text.strip() != text):
                raise ValueError()
        observed = value["observed_at"]
        if not isinstance(observed, str) or len(observed) > 40:
            raise ValueError()
        timestamp = datetime.fromisoformat(observed)
        if timestamp.tzinfo is None or timestamp.utcoffset().total_seconds() != 0:
            raise ValueError()
        return AppRegistration(value["instance_id"], value["pid"],
                               value["start_ticks"], value["app_version"],
                               timestamp, value["monotonic_ns"])
    except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError):
        raise RegistrationError("Malformed registration") from None


def _read(directory: int) -> AppRegistration | None:
    try:
        descriptor = os.open("app.json", _open_flags(), dir_fd=directory)
    except FileNotFoundError:
        return None
    try:
        details = os.fstat(descriptor)
        _private(details)
        if details.st_size > MAX_REGISTRATION_BYTES:
            raise RegistrationError("Oversized registration")
        data = bytearray()
        while len(data) <= MAX_REGISTRATION_BYTES:
            chunk = os.read(descriptor, MAX_REGISTRATION_BYTES + 1 - len(data))
            if not chunk:
                break
            data.extend(chunk)
        return _decode(bytes(data))
    finally:
        os.close(descriptor)


def read_registration(runtime_directory: Path) -> AppRegistration | None:
    """Return absence or a validated record; reject unsafe/malformed storage."""
    with _directory(runtime_directory) as directory:
        if directory is None:
            return None
        try:
            return _read(directory)
        except OSError as error:
            raise RegistrationError("Unavailable registration") from error


def _process_start_ticks(pid: int) -> int:
    """Read one bounded proc stat record, preserving unknown/permission failures."""
    descriptor = os.open(f"/proc/{pid}/stat", _open_flags())
    try:
        data = os.read(descriptor, 4097)
    finally:
        os.close(descriptor)
    try:
        if len(data) > 4096 or int(data.split(b"(", 1)[0]) != pid:
            raise ValueError()
        fields = data[data.rindex(b")") + 1:].split()
        ticks = int(fields[19])
        if ticks <= 0:
            raise ValueError()
        return ticks
    except (ValueError, IndexError):
        raise RegistrationError("Unavailable process identity") from None


def _identity(record: AppRegistration) -> tuple[str, int, int]:
    return record.instance_id, record.pid, record.start_ticks


@contextmanager
def _writer_lock(directory: int):
    """Serialize cooperating publishers without waiting for a held lock."""
    descriptor = os.open(".registration.lock", _open_flags() | os.O_CREAT,
                         0o600, dir_fd=directory)
    try:
        _private(os.fstat(descriptor))
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(descriptor)


class RegistrationPublisher:
    """Coalesce heartbeats off GTK and remove only this publisher's full identity.

    ``submit`` must schedule its zero-argument callable on a worker, never inline.
    Call close before shutting down that executor. A rejected cleanup submission
    falls back to a daemon worker. Lock contention makes telemetry unavailable;
    failed cleanup preserves storage for the collector's heartbeat-age check.
    Ownership admission uses an immutable first-publish claim, independently
    of the latest pending heartbeat, so coalescing cannot steal a newer nonce.
    """

    def __init__(self, runtime_directory: Path | None,
                 submit: Callable[[Callable[[], None]], object],
                 app_version: str) -> None:
        self._runtime = runtime_directory
        self._submit = submit
        self._version = app_version
        self._nonce = uuid.uuid4().hex
        self._state = threading.Lock()
        self._io = threading.Lock()
        self._closed = False
        self._scheduled = False
        self._pending: tuple[datetime, int] | None = None
        self._record: AppRegistration | None = None
        self._claim_ns: int | None = None
        self._superseded = False

    def publish(self) -> None:
        """Capture invocation time and keep at most one queued worker/heartbeat."""
        heartbeat = datetime.now(timezone.utc), time.monotonic_ns()
        with self._state:
            if self._closed or self._runtime is None:
                return
            if self._claim_ns is None:
                self._claim_ns = heartbeat[1]
            self._pending = heartbeat
            if self._scheduled:
                return
            self._scheduled = True
        self._schedule()

    def close(self) -> None:
        """Mark closure immediately; the worker drains or cleans any late write."""
        with self._state:
            self._closed = True
            self._pending = None
            if self._runtime is None or self._scheduled:
                return
            self._scheduled = True
        self._schedule(cleanup=True)

    def _schedule(self, *, cleanup: bool = False) -> None:
        try:
            self._submit(self._run)
        except Exception:
            if cleanup:
                try:
                    threading.Thread(target=self._run, daemon=True).start()
                except RuntimeError:
                    with self._state:
                        self._scheduled = False
            else:
                with self._state:
                    self._scheduled = False
                    closed = self._closed
                if closed:
                    self.close()

    def _run(self) -> None:
        with self._io:
            while True:
                with self._state:
                    closed = self._closed
                    heartbeat = self._pending
                    self._pending = None
                    if not closed and heartbeat is None:
                        self._scheduled = False
                        return
                try:
                    if closed:
                        self._cleanup()
                    elif heartbeat is not None:
                        self._publish(*heartbeat)
                except Exception:
                    # Telemetry is optional; no worker exception reaches GTK.
                    pass
                if closed:
                    with self._state:
                        self._scheduled = False
                    return

    def _publish(self, observed_at: datetime, monotonic_ns: int) -> None:
        if self._superseded:
            return
        assert self._claim_ns is not None
        pid = os.getpid()
        record = AppRegistration(self._nonce, pid, _process_start_ticks(pid),
                                 self._version, observed_at, monotonic_ns)
        data = json.dumps({"version": 1, "instance_id": record.instance_id,
                           "pid": record.pid, "start_ticks": record.start_ticks,
                           "app_version": record.app_version,
                           "observed_at": record.observed_at.isoformat(),
                           "monotonic_ns": record.monotonic_ns},
                          ensure_ascii=True, separators=(",", ":")).encode()
        _decode(data)
        with _directory(self._runtime, create=True) as directory:
            with _writer_lock(directory):
                def check() -> None:
                    existing = _read(directory)
                    _private(os.fstat(directory), True)
                    if existing is None:
                        return
                    if (existing.pid, existing.start_ticks) == (pid, record.start_ticks):
                        other_publisher = existing.instance_id != self._nonce
                        if other_publisher and existing.monotonic_ns >= self._claim_ns:
                            # Admission uses the immutable first-publish claim,
                            # never a later coalesced heartbeat's timestamp.
                            self._superseded = True
                            raise RegistrationError("Newer application publisher exists")
                        if existing.monotonic_ns > monotonic_ns:
                            raise RegistrationError("Newer application heartbeat exists")
                        return
                    try:
                        current_ticks = _process_start_ticks(existing.pid)
                    except (FileNotFoundError, ProcessLookupError):
                        return
                    if current_ticks == existing.start_ticks:
                        raise RegistrationError("Another application is registered")
                check()
                write_atomic(Path(f"/proc/self/fd/{directory}/app.json"), data,
                             mode=0o600, prefix=".registration-", before_replace=check)
                self._record = record

    def _cleanup(self) -> None:
        if self._record is None:
            return
        with _directory(self._runtime) as directory:
            if directory is None:
                return
            with _writer_lock(directory):
                existing = _read(directory)
                if existing is not None and _identity(existing) == _identity(self._record):
                    os.unlink("app.json", dir_fd=directory)
