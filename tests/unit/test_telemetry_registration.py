"""Registration storage never follows unsafe paths or outlives its publisher."""

import dataclasses
import fcntl
import json
import os
import stat
import threading
from datetime import datetime, timezone
from pathlib import Path

import pytest

from aterm import telemetry_registration as registration
from aterm.telemetry_registration import (
    AppRegistration, RegistrationError, RegistrationPublisher, read_registration,
)


@pytest.fixture
def runtime(tmp_path):
    path = tmp_path / "runtime"
    path.mkdir(mode=0o700)
    return path


@pytest.fixture
def record():
    return {
        "version": 1, "instance_id": "nonce", "pid": os.getpid(),
        "start_ticks": registration._process_start_ticks(os.getpid()),
        "app_version": "0.4.0", "observed_at": "2026-12-05T12:00:00+00:00",
        "monotonic_ns": 100,
    }


def write_record(runtime, record):
    child = runtime / "aterm-telemetry"
    child.mkdir(mode=0o700, exist_ok=True)
    path = child / "app.json"
    path.write_bytes(json.dumps(record).encode())
    path.chmod(0o600)
    return path


def publisher(runtime):
    jobs = []
    return RegistrationPublisher(runtime, jobs.append, "0.4.0"), jobs


def drain(jobs):
    while jobs:
        jobs.pop(0)()


def test_absence_and_frozen_record(runtime, record, monkeypatch):
    assert read_registration(runtime) is None
    path = write_record(runtime, record)
    monkeypatch.setattr(registration, "_process_start_ticks", lambda _: pytest.fail("reader inspected procfs"))
    result = read_registration(runtime)
    assert isinstance(result, AppRegistration)
    assert result.observed_at == datetime(2026, 12, 5, 12, tzinfo=timezone.utc)
    assert result.start_ticks == record["start_ticks"]
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.pid = 1
    path.unlink()
    assert read_registration(runtime) is None


@pytest.mark.parametrize("kind", ["relative", "dotdot", "alias", "public", "foreign"])
def test_refuse_unsafe_runtime_without_changing_it(runtime, kind, monkeypatch):
    candidate = runtime
    if kind == "relative":
        candidate = Path("runtime")
    elif kind == "dotdot":
        candidate = runtime / ".." / "runtime"
    elif kind == "alias":
        candidate = runtime.parent / "alias"
        candidate.symlink_to(runtime, target_is_directory=True)
    elif kind == "public":
        runtime.chmod(0o755)
    elif kind == "foreign":
        monkeypatch.setattr(registration.os, "getuid", lambda: os.geteuid() + 1)
    original_mode = runtime.stat().st_mode
    with pytest.raises(RegistrationError):
        read_registration(candidate)
    pub, jobs = publisher(candidate)
    pub.publish()
    drain(jobs)
    assert not (runtime / "aterm-telemetry").exists()
    assert runtime.stat().st_mode == original_mode


@pytest.mark.parametrize("kind", ["symlink", "public", "foreign", "file"])
def test_refuse_unsafe_child_without_changing_it(runtime, kind, monkeypatch):
    child = runtime / "aterm-telemetry"
    canary = runtime.parent / "canary"
    canary.mkdir(mode=0o700)
    if kind == "symlink":
        child.symlink_to(canary, target_is_directory=True)
    elif kind == "file":
        child.write_text("untouched")
    else:
        child.mkdir(mode=0o755 if kind == "public" else 0o700)
    if kind == "foreign":
        original = registration.os.fstat
        def foreign(fd):
            result = original(fd)
            if os.readlink(f"/proc/self/fd/{fd}") == str(child):
                values = list(result)
                values[4] = os.getuid() + 1
                return os.stat_result(values)
            return result
        monkeypatch.setattr(registration.os, "fstat", foreign)
    before = child.lstat()
    with pytest.raises(RegistrationError):
        read_registration(runtime)
    pub, jobs = publisher(runtime)
    pub.publish()
    drain(jobs)
    assert child.lstat() == before
    assert list(canary.iterdir()) == []


@pytest.mark.parametrize("kind", ["symlink", "foreign", "public", "fifo"])
def test_unsafe_record_preserves_canary(runtime, record, kind, monkeypatch):
    path = write_record(runtime, record)
    canary = runtime.parent / "file-canary"
    canary.write_bytes(b"do not touch")
    if kind == "symlink":
        path.unlink()
        path.symlink_to(canary)
    elif kind == "public":
        path.chmod(0o644)
    elif kind == "fifo":
        path.unlink()
        os.mkfifo(path, 0o600)
    elif kind == "foreign":
        original = registration.os.fstat
        def foreign(fd):
            result = original(fd)
            if os.readlink(f"/proc/self/fd/{fd}") == str(path):
                values = list(result)
                values[4] = os.getuid() + 1
                return os.stat_result(values)
            return result
        monkeypatch.setattr(registration.os, "fstat", foreign)
    before = path.lstat()
    with pytest.raises(RegistrationError):
        read_registration(runtime)
    pub, jobs = publisher(runtime)
    pub.publish()
    drain(jobs)
    pub.close()
    drain(jobs)
    assert path.lstat() == before
    assert canary.read_bytes() == b"do not touch"


@pytest.mark.parametrize("change", [
    {"extra": True}, {"version": True}, {"version": 2}, {"pid": True},
    {"pid": 0}, {"start_ticks": -1}, {"monotonic_ns": 2**63},
    {"monotonic_ns": 1.5}, {"instance_id": ""}, {"instance_id": "x" * 129},
    {"instance_id": "nonce\n"}, {"app_version": []}, {"app_version": " v1"},
    {"observed_at": "2026-12-05T12:00:00"},
    {"observed_at": "2026-12-05T12:00:00+01:00"}, {"observed_at": False},
])
def test_schema_rejects_invalid_values(runtime, record, change):
    record.update(change)
    write_record(runtime, record)
    with pytest.raises(RegistrationError):
        read_registration(runtime)


@pytest.mark.parametrize("bad", [
    b'{"version":1,"version":1}', b'[]', b'{', b'null',
    b'{}' + b' ' * 2047,
])
def test_duplicate_malformed_and_bounded_records_are_preserved(runtime, record, bad):
    path = write_record(runtime, record)
    path.write_bytes(bad)
    with pytest.raises(RegistrationError):
        read_registration(runtime)
    pub, jobs = publisher(runtime)
    pub.publish()
    drain(jobs)
    pub.close()
    drain(jobs)
    assert path.read_bytes() == bad


def test_missing_field_is_rejected(runtime, record):
    del record["monotonic_ns"]
    write_record(runtime, record)
    with pytest.raises(RegistrationError):
        read_registration(runtime)


def test_real_process_identity_and_invocation_time(runtime):
    pub, jobs = publisher(runtime)
    before = datetime.now(timezone.utc)
    pub.publish()
    invoked_by = datetime.now(timezone.utc)
    drain(jobs)
    result = read_registration(runtime)
    assert result.pid == os.getpid()
    assert result.start_ticks == registration._process_start_ticks(os.getpid())
    assert result.app_version == "0.4.0"
    assert before <= result.observed_at <= invoked_by
    assert result.monotonic_ns > 0
    path = runtime / "aterm-telemetry" / "app.json"
    assert path.stat().st_size <= 2048
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert json.loads(path.read_bytes()).keys() == registration._FIELDS
    pub.close()
    assert path.exists()  # Caller only schedules cleanup.
    drain(jobs)
    assert not path.exists()


def test_publish_and_close_never_do_caller_filesystem_or_procfs_io(runtime, monkeypatch):
    pub, jobs = publisher(runtime)
    with monkeypatch.context() as guard:
        def forbidden(*args, **kwargs):
            pytest.fail("caller performed filesystem/procfs IO")
        guard.setattr(registration.os, "open", forbidden)
        guard.setattr(Path, "resolve", forbidden)
        guard.setattr(registration, "_process_start_ticks", forbidden)
        pub.publish()
        pub.close()
    drain(jobs)
    assert read_registration(runtime) is None


def test_pending_heartbeats_coalesce_and_keep_latest_invocation(runtime, monkeypatch):
    pub, jobs = publisher(runtime)
    counter = iter(range(100))
    monkeypatch.setattr(registration.time, "monotonic_ns", lambda: next(counter))
    for _ in range(100):
        pub.publish()
    assert len(jobs) == 1
    drain(jobs)
    assert read_registration(runtime).monotonic_ns == 99


def test_heartbeat_during_worker_coalesces_without_another_job(runtime, monkeypatch):
    pub, jobs = publisher(runtime)
    original = pub._publish
    calls = []
    def publishing(observed, monotonic):
        calls.append(monotonic)
        if len(calls) == 1:
            for _ in range(25):
                pub.publish()
            assert jobs == []
        original(observed, monotonic)
    monkeypatch.setattr(pub, "_publish", publishing)
    pub.publish()
    drain(jobs)
    assert len(calls) == 2
    assert read_registration(runtime).monotonic_ns == calls[-1]


def test_delayed_publish_after_close_leaves_no_registration(runtime):
    pub, jobs = publisher(runtime)
    pub.publish()
    pub.close()
    pub.publish()
    assert len(jobs) == 1
    drain(jobs)
    assert read_registration(runtime) is None
    assert not (runtime / "aterm-telemetry").exists()


def test_inflight_late_write_is_cleaned_after_close(runtime, monkeypatch):
    pub, jobs = publisher(runtime)
    started, release = threading.Event(), threading.Event()
    original = registration.write_atomic
    def delayed(*args, **kwargs):
        started.set()
        assert release.wait(3)
        original(*args, **kwargs)
    monkeypatch.setattr(registration, "write_atomic", delayed)
    pub.publish()
    worker = threading.Thread(target=jobs.pop())
    worker.start()
    try:
        assert started.wait(3)
        pub.close()
    finally:
        release.set()
        worker.join(3)
    assert not worker.is_alive()
    assert read_registration(runtime) is None


def test_old_publisher_cleanup_preserves_new_nonce(runtime):
    old, old_jobs = publisher(runtime)
    new, new_jobs = publisher(runtime)
    old.publish()
    drain(old_jobs)
    old_record = read_registration(runtime)
    new.publish()
    drain(new_jobs)
    new_record = read_registration(runtime)
    assert old_record.pid == new_record.pid
    assert old_record.start_ticks == new_record.start_ticks
    assert old_record.instance_id != new_record.instance_id
    old.close()
    drain(old_jobs)
    assert read_registration(runtime) == new_record
    new.close()
    drain(new_jobs)
    assert read_registration(runtime) is None


@pytest.mark.parametrize("field", ["pid", "start_ticks"])
def test_cleanup_matches_complete_identity(runtime, field):
    pub, jobs = publisher(runtime)
    pub.publish()
    drain(jobs)
    path = runtime / "aterm-telemetry" / "app.json"
    changed = json.loads(path.read_bytes())
    changed[field] += 1
    write_record(runtime, changed)
    pub.close()
    drain(jobs)
    assert json.loads(path.read_bytes()) == changed


@pytest.mark.parametrize("outcome", ["live", "dead", "reused", "permission", "unknown"])
def test_replacement_requires_verified_dead_or_reused_identity(runtime, record, monkeypatch, outcome):
    record["pid"] = os.getpid() + 100000
    path = write_record(runtime, record)
    original = registration._process_start_ticks
    def identity(pid):
        if pid == os.getpid():
            return original(pid)
        if outcome == "dead":
            raise FileNotFoundError()
        if outcome == "permission":
            raise PermissionError()
        if outcome == "unknown":
            raise RegistrationError("unknown")
        return record["start_ticks"] + (outcome == "reused")
    monkeypatch.setattr(registration, "_process_start_ticks", identity)
    pub, jobs = publisher(runtime)
    pub.publish()
    drain(jobs)
    actual = json.loads(path.read_bytes())
    if outcome in ("dead", "reused"):
        assert actual["pid"] == os.getpid()
    else:
        assert actual == record


def test_cleanup_preserves_malformed_replacement(runtime):
    pub, jobs = publisher(runtime)
    pub.publish()
    drain(jobs)
    path = runtime / "aterm-telemetry" / "app.json"
    path.write_bytes(b"malformed")
    pub.close()
    drain(jobs)
    assert path.read_bytes() == b"malformed"


def test_none_runtime_and_rejected_submission_are_optional(monkeypatch):
    def rejected(_):
        raise RuntimeError("executor closed")
    pub = RegistrationPublisher(None, lambda _: pytest.fail("unavailable runtime submitted"), "0.4.0")
    pub.publish()
    pub.close()
    pub = RegistrationPublisher(Path("relative"), rejected, "0.4.0")
    pub.publish()
    assert not pub._scheduled
    pub.close()


def test_rejected_cleanup_uses_worker_fallback(runtime):
    pub, jobs = publisher(runtime)
    pub.publish()
    drain(jobs)
    finished = threading.Event()
    original = pub._cleanup
    def cleanup():
        try:
            original()
        finally:
            finished.set()
    pub._cleanup = cleanup
    def rejected(_):
        raise RuntimeError("executor closed")
    pub._submit = rejected
    pub.close()
    assert finished.wait(3)
    assert read_registration(runtime) is None


def test_duplicate_field_in_an_otherwise_valid_record_is_rejected(runtime, record):
    path = write_record(runtime, record)
    valid = path.read_bytes()
    path.write_bytes(valid[:-1] + b',"pid":' + str(record["pid"]).encode() + b'}')
    with pytest.raises(RegistrationError):
        read_registration(runtime)


def test_real_live_other_pid_registration_is_preserved(runtime, record):
    record["pid"] = os.getppid()
    record["start_ticks"] = registration._process_start_ticks(record["pid"])
    path = write_record(runtime, record)
    before = path.read_bytes()
    pub, jobs = publisher(runtime)
    pub.publish()
    drain(jobs)
    assert path.read_bytes() == before


def test_revalidate_existing_file_before_atomic_replacement(runtime, monkeypatch):
    child = runtime / "aterm-telemetry"
    child.mkdir(mode=0o700)
    canary = runtime.parent / "replacement-canary"
    canary.write_bytes(b"untouched")
    original = registration.write_atomic
    def swapped(*args, **kwargs):
        (child / "app.json").symlink_to(canary)
        original(*args, **kwargs)
    monkeypatch.setattr(registration, "write_atomic", swapped)
    pub, jobs = publisher(runtime)
    pub.publish()
    drain(jobs)
    assert (child / "app.json").is_symlink()
    assert canary.read_bytes() == b"untouched"
    assert list(child.glob(".registration-*.tmp")) == []


def test_proc_identity_read_is_bounded_and_checks_pid(monkeypatch):
    requests = []
    original_read = registration.os.read
    def bounded(fd, maximum):
        requests.append(maximum)
        return original_read(fd, maximum)
    monkeypatch.setattr(registration.os, "read", bounded)
    assert registration._process_start_ticks(os.getpid()) > 0
    assert requests == [4097]
    monkeypatch.setattr(registration.os, "read", lambda *args: b"x" * 4097)
    with pytest.raises(RegistrationError):
        registration._process_start_ticks(os.getpid())


def test_proc_identity_handles_parentheses_in_process_name(monkeypatch):
    fields = [b"S"] + [b"0"] * 18 + [b"12345"]
    data = str(os.getpid()).encode() + b" (name ) with (parens)) " + b" ".join(fields)
    monkeypatch.setattr(registration.os, "read", lambda *args: data)
    assert registration._process_start_ticks(os.getpid()) == 12345


@pytest.mark.parametrize("operation", ["publish", "close"])
def test_held_writer_lock_finishes_worker_without_mutation_or_retry(runtime, operation):
    pub, jobs = publisher(runtime)
    pub.publish()
    drain(jobs)
    child = runtime / "aterm-telemetry"
    path = child / "app.json"
    before = path.read_bytes()
    before_inode = path.stat().st_ino
    lock_path = child / ".registration.lock"
    descriptor = os.open(lock_path, os.O_RDWR | os.O_NOFOLLOW)
    os.write(descriptor, b"held-lock canary")
    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finished = threading.Event()
    worker = None
    try:
        getattr(pub, operation)()
        assert len(jobs) == 1
        work = jobs.pop()
        def run():
            try:
                work()
            finally:
                finished.set()
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        assert finished.wait(0.5), "worker waited for an independently held lock"
        worker.join(0.5)
        assert not worker.is_alive()
        assert not pub._scheduled
        assert jobs == []  # Contention schedules no retry or cleanup loop.
        assert path.read_bytes() == before
        assert path.stat().st_ino == before_inode
        assert lock_path.read_bytes() == b"held-lock canary"
        assert list(child.glob(".registration-*.tmp")) == []
    finally:
        fcntl.flock(descriptor, fcntl.LOCK_UN)
        os.close(descriptor)
        if worker is not None:
            worker.join(1)


@pytest.mark.parametrize("previously_registered", [False, True])
def test_delayed_old_publish_and_close_preserve_newer_publisher(runtime, previously_registered):
    old, old_jobs = publisher(runtime)
    newer, newer_jobs = publisher(runtime)
    if previously_registered:
        old.publish()
        drain(old_jobs)
    old.publish()  # Capture A's heartbeat, but leave its worker queued.
    newer.publish()
    drain(newer_jobs)
    newer_record = read_registration(runtime)
    drain(old_jobs)  # Delayed A must not replace B's newer invocation.
    assert read_registration(runtime) == newer_record
    assert old._superseded
    old.publish()  # A cannot reclaim ownership even with a later heartbeat.
    drain(old_jobs)
    assert read_registration(runtime) == newer_record
    old.close()
    drain(old_jobs)
    assert read_registration(runtime) == newer_record
    newer.close()
    drain(newer_jobs)
    assert read_registration(runtime) is None


def test_equal_capture_time_preserves_existing_other_publisher_nonce(runtime, monkeypatch):
    monkeypatch.setattr(registration.time, "monotonic_ns", lambda: 100)
    old, old_jobs = publisher(runtime)
    newer, newer_jobs = publisher(runtime)
    old.publish()
    newer.publish()
    drain(newer_jobs)
    newer_record = read_registration(runtime)
    drain(old_jobs)
    old.close()
    drain(old_jobs)
    assert read_registration(runtime) == newer_record


def test_coalesced_old_heartbeat_cannot_reclaim_newer_publisher(runtime, monkeypatch):
    timestamps = iter((10, 20, 30))
    monkeypatch.setattr(registration.time, "monotonic_ns", lambda: next(timestamps))
    old, old_jobs = publisher(runtime)
    newer, newer_jobs = publisher(runtime)
    old.publish()  # A claims at t1, while its one worker remains queued.
    newer.publish()  # B claims and writes at t2.
    drain(newer_jobs)
    newer_record = read_registration(runtime)
    assert newer_record.monotonic_ns == 20
    old.publish()  # A's pending heartbeat becomes t3 before its worker runs.
    assert len(old_jobs) == 1
    assert old._pending[1] == 30
    drain(old_jobs)
    assert read_registration(runtime) == newer_record
    assert old._superseded
    old.close()
    drain(old_jobs)
    assert read_registration(runtime) == newer_record
    newer.close()
    drain(newer_jobs)
    assert read_registration(runtime) is None
