"""Reproduce reviewed contract violations against a frozen collector snapshot."""

import socket
import stat
import os
import subprocess
import sys
import errno
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest

from aterm.telemetry_collector import (
    Collector, PaneReading, ProcessReading, TmuxReading, _release_endpoint, serve, read_tmux_metadata,
)
from aterm.telemetry_protocol import TelemetryError, read_projection
from aterm.telemetry_registration import AppRegistration, RegistrationPublisher, read_registration
from aterm import telemetry_collector as collector_module
from aterm import telemetry_registration as registration_module


def runtime(tmp_path):
    root = tmp_path / "runtime"
    root.mkdir(mode=0o700)
    return root


def test_failed_process_source_marks_retained_resource_stale(tmp_path):
    readings = [ProcessReading(700, 11, 4096, 10), None]
    collector = Collector(runtime(tmp_path), app_pid=700, read_process_=lambda _: readings.pop(0))
    collector.sample()
    collector.sample()
    record, = collector.snapshot()["resources"]
    assert record["observation"]["state"] == "stale"


def test_unknown_process_identity_is_omitted_from_resource_projection(tmp_path):
    collector = Collector(runtime(tmp_path), tmux_path="fixture", read_process_=lambda _: None,
                          read_tmux_=lambda *_: TmuxReading((PaneReading("$1", "%1", 700),), True))
    collector.sample()
    assert collector.snapshot()["resources"] == []


def test_partial_pid_change_does_not_emit_a_missing_event(tmp_path):
    readings = [TmuxReading((PaneReading("$1", "%1", 700),), True),
                TmuxReading((PaneReading("$1", "%1", 701),), False)]
    collector = Collector(runtime(tmp_path), tmux_path="fixture", read_process_=lambda _: None,
                          read_tmux_=lambda *_: readings.pop(0))
    collector.sample()
    cursor = collector.snapshot()["cursor"]
    collector.sample()
    assert all(event["kind"] != "pane_missing" for event in collector.events(cursor, 64)["events"])


def test_partial_observation_does_not_forget_omitted_pane_history(tmp_path):
    readings = [TmuxReading((PaneReading("$1", "%1", 700), PaneReading("$1", "%2", 701)), True),
                TmuxReading((PaneReading("$1", "%1", 700),), False),
                TmuxReading((), True)]
    collector = Collector(runtime(tmp_path), tmux_path="fixture", read_process_=lambda _: None,
                          read_tmux_=lambda *_: readings.pop(0))
    collector.sample()
    collector.sample()
    cursor = collector.snapshot()["cursor"]
    collector.sample()
    ended = {event["subject"]["pane_id"] for event in collector.events(cursor, 64)["events"]
             if event["kind"] == "pane_missing"}
    assert ended == {"%1", "%2"}


def test_zero_cursor_reports_a_gap_after_ring_expiry(tmp_path):
    counter = iter(range(180))
    collector = Collector(runtime(tmp_path), tmux_path="fixture", read_process_=lambda _: None,
                          read_tmux_=lambda *_: TmuxReading((PaneReading("$1", "%" + str(next(counter)), 700),), True))
    for _ in range(180):
        collector.sample()
    assert collector.events({"instance_id": collector.instance_id, "sequence": 0}, 64)["gap"] is True


def test_pid_reuse_does_not_leave_two_current_resource_identities(tmp_path):
    readings = [ProcessReading(700, 11, 4096, 10), ProcessReading(700, 22, 8192, 20)]
    collector = Collector(runtime(tmp_path), app_pid=700, read_process_=lambda _: readings.pop(0))
    collector.sample()
    collector.sample()
    records = collector.snapshot()["resources"]
    assert records == []
    assert collector.snapshot()["app"]["pid"] is None
    assert [event["kind"] for event in collector.events(None, 64)["events"]] == ["app_started", "app_ended"]


def test_symlinked_service_directory_is_refused_without_changes(tmp_path):
    root = runtime(tmp_path)
    foreign = tmp_path / "foreign"
    foreign.mkdir(mode=0o755)
    (foreign / "canary").write_text("keep")
    (root / "aterm-telemetry").symlink_to(foreign, target_is_directory=True)
    collector = Collector(root)
    with pytest.raises((ValueError, PermissionError, RuntimeError, OSError)):
        serve(collector, stop=lambda: True)
    assert stat.S_IMODE(foreign.stat().st_mode) == 0o755
    assert sorted(path.name for path in foreign.iterdir()) == ["canary"]


def test_endpoint_timeout_is_not_evidence_of_a_stale_socket(tmp_path, monkeypatch):
    path = runtime(tmp_path) / "socket"
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(path))
        path.chmod(0o600)
        before = path.stat()

        def timeout(_path):
            raise TimeoutError("owned fixture timeout")

        class Probe:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                pass
            def settimeout(self, _value):
                pass
            def connect(self, target):
                timeout(target)
        monkeypatch.setattr(socket, "socket", lambda *_: Probe())
        with pytest.raises((RuntimeError, OSError)):
            _release_endpoint(str(path))
        assert path.stat().st_ino == before.st_ino


def test_retained_resource_age_uses_monotonic_capture_time(tmp_path, monkeypatch):
    clock = [10.0]
    collector = Collector(runtime(tmp_path), app_pid=700, clock=lambda: clock[0],
                          read_process_=lambda _: ProcessReading(700, 11, 4096, 10))
    collector.sample()
    clock[0] += 17
    monkeypatch.setattr(time, "time", lambda: -100000)
    record, = collector.snapshot()["resources"]
    assert record["observation"]["state"] == "stale"
    assert record["observation"]["age_ms"] == 17000


def test_cpu_interval_matches_the_actual_delta_after_a_failed_sample(tmp_path):
    clock = [0.0]
    readings = [ProcessReading(700, 11, 4096, 10), None, ProcessReading(700, 11, 4096, 30)]
    collector = Collector(runtime(tmp_path), app_pid=700, clock=lambda: clock[0],
                          read_process_=lambda _: readings.pop(0))
    collector.sample()
    clock[0] = 2
    collector.sample()
    clock[0] = 5
    collector.sample()
    record, = collector.snapshot()["resources"]
    assert record["interval_ms"] == 5000
    assert record["cpu_percent"] is not None


def test_unix_reads_use_captured_state_while_sampling_is_blocked(tmp_path):
    root = runtime(tmp_path)
    entered, release, stop = threading.Event(), threading.Event(), threading.Event()

    def blocked(*_args):
        entered.set()
        release.wait(2)
        return TmuxReading((), True)

    collector = Collector(root, tmux_path="fixture", read_tmux_=blocked)
    thread = threading.Thread(target=serve, args=(collector, stop.is_set))
    thread.start()
    try:
        assert entered.wait(2)
        started = time.monotonic()
        result = read_projection(root, {"version": 1, "operation": "snapshot"})
        assert result["cursor"]["sequence"] == 0 and result["tmux"]["observation"]["state"] == "unavailable"
        assert time.monotonic() - started < .5
    finally:
        stop.set()
        release.set()
        thread.join(4)
    assert not thread.is_alive()


def test_shutdown_preserves_a_replacement_endpoint_inode(tmp_path):
    root = runtime(tmp_path)
    stop = threading.Event()
    collector = Collector(root)
    thread = threading.Thread(target=serve, args=(collector, stop.is_set))
    thread.start()
    path = root / "aterm-telemetry/supervisor.sock"
    try:
        deadline = time.monotonic() + 2
        while not path.exists() and time.monotonic() < deadline:
            time.sleep(.01)
        original = path.stat().st_ino
        path.unlink()
        with socket.socket(socket.AF_UNIX) as replacement:
            replacement.bind(str(path))
            path.chmod(0o600)
            identity = path.stat().st_ino
            assert identity != original
            stop.set()
            thread.join(4)
            assert not thread.is_alive()
            assert path.stat().st_ino == identity
    finally:
        stop.set()
        thread.join(4)


def test_metadata_overflow_is_bounded_and_reaps_only_the_query_child(tmp_path):
    command = tmp_path / "metadata-fixture"
    completed = tmp_path / "query-finished"
    command.write_text("#!/usr/bin/python3\nimport sys,time\n"
                       "sys.stdout.write('$1\\t%1\\t700\\n' * 50000)\nsys.stdout.flush()\ntime.sleep(5)\n"
                       + "open(" + repr(str(completed)) + ", 'w').write('unexpected')\n")
    command.chmod(0o700)
    started = time.monotonic()
    assert read_tmux_metadata(str(command), {}) is None
    assert time.monotonic() - started < 3
    assert not completed.exists()


def test_a_symlinked_service_lock_preserves_its_foreign_target(tmp_path):
    root = runtime(tmp_path)
    directory = root / "aterm-telemetry"
    directory.mkdir(mode=0o700)
    canary = tmp_path / "canary"
    canary.write_text("keep")
    canary.chmod(0o600)
    (directory / "service.lock").symlink_to(canary)
    with pytest.raises(OSError):
        serve(Collector(root), stop=lambda: True)
    assert canary.read_text() == "keep" and not (directory / "supervisor.sock").exists()


def test_registered_gui_health_ages_separately_from_live_process_metrics(tmp_path):
    clock = [100.0]
    record = AppRegistration("fixture", 700, 11, "1.3.0-fixture", datetime.now(timezone.utc), 100_000_000_000)
    collector = Collector(runtime(tmp_path), app_source=lambda: record, clock=lambda: clock[0],
                          read_process_=lambda _: ProcessReading(700, 11, 4096, 10))
    collector.sample()
    assert collector.snapshot()["app"]["version"] == "1.3.0-fixture"
    clock[0] = 116.0
    collector.sample()
    snapshot = collector.snapshot()
    assert snapshot["app"]["observation"]["state"] == "stale"
    assert snapshot["app"]["observation"]["age_ms"] == 16000
    assert snapshot["resources"][0]["observation"]["state"] == "fresh"


def test_registration_failure_is_stale_but_confirmed_withdrawal_ends_the_app(tmp_path):
    record = AppRegistration("fixture", 700, 11, "1.3.0-fixture", datetime.now(timezone.utc), time.monotonic_ns())
    rounds = [record, PermissionError(), None]

    def source():
        current = rounds.pop(0)
        if isinstance(current, Exception):
            raise current
        return current

    collector = Collector(runtime(tmp_path), app_source=source,
                          read_process_=lambda _: ProcessReading(700, 11, 4096, 10))
    collector.sample()
    collector.sample()
    assert collector.snapshot()["app"]["observation"]["state"] == "stale"
    assert [e["kind"] for e in collector.events(None, 64)["events"]] == ["app_started"]
    collector.sample()
    assert collector.snapshot()["app"]["pid"] is None and collector.snapshot()["resources"] == []
    assert [e["kind"] for e in collector.events(None, 64)["events"]] == ["app_started", "app_ended"]


def test_registration_does_not_bless_reused_pid_or_future_heartbeat(tmp_path):
    record = AppRegistration("fixture", 700, 11, "1.3.0-fixture", datetime.now(timezone.utc), time.monotonic_ns())
    collector = Collector(runtime(tmp_path), app_source=lambda: record,
                          read_process_=lambda _: ProcessReading(700, 22, 4096, 10))
    collector.sample()
    assert collector.snapshot()["app"]["pid"] is None
    assert collector.snapshot()["resources"] == []
    future = AppRegistration("future", 700, 22, "1.3.0-fixture", record.observed_at, time.monotonic_ns() + 100_000_000_000)
    collector.app_source = lambda: future
    collector.sample()
    assert collector.snapshot()["app"]["pid"] is None and collector.snapshot()["resources"] == []


def test_confirmed_process_exit_ends_a_previously_verified_manual_input(tmp_path):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        collector = Collector(runtime(tmp_path), app_pid=child.pid)
        collector.sample()
        assert collector.snapshot()["app"]["pid"] == child.pid
        child.terminate()
        child.wait(timeout=3)
        collector.sample()
        assert collector.snapshot()["app"]["pid"] is None
        assert [e["kind"] for e in collector.events(None, 64)["events"]] == ["app_started", "app_ended"]
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait(timeout=3)


def test_actual_cli_service_reads_private_registration_and_restarts_with_a_gap(tmp_path):
    root = runtime(tmp_path)
    with ThreadPoolExecutor(max_workers=1) as executor:
        publisher = RegistrationPublisher(root, executor.submit, "1.3.0-fixture")
        publisher.publish()
        deadline = time.monotonic() + 3
        while read_registration(root) is None and time.monotonic() < deadline:
            time.sleep(.01)
        assert read_registration(root) is not None
        instances = []
        cursor = None
        try:
            for _ in range(2):
                process = subprocess.Popen([
                    sys.executable, "-m", "aterm.telemetry_service", "--runtime", str(root),
                    "--tmux", "/bin/false", "--interval", ".02", "--stale", ".05",
                ], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
                try:
                    deadline = time.monotonic() + 4
                    snapshot = None
                    while time.monotonic() < deadline:
                        try:
                            candidate = read_projection(root, {"version": 1, "operation": "snapshot"})
                            if candidate["app"]["pid"] == os.getpid():
                                snapshot = candidate
                                break
                        except (OSError, ValueError, TelemetryError):
                            pass
                        time.sleep(.01)
                    assert snapshot is not None, candidate.get("app") if "candidate" in locals() else None
                    instances.append(snapshot["instance_id"])
                    assert snapshot["app"]["version"] == "1.3.0-fixture"
                    if cursor is not None:
                        result = read_projection(root, {"version": 1, "operation": "events", "cursor": cursor})
                        assert result["gap"] is True
                    cursor = snapshot["cursor"]
                    time.sleep(.08)
                    stale = read_projection(root, {"version": 1, "operation": "snapshot"})
                    assert stale["app"]["observation"]["state"] == "stale"
                finally:
                    process.terminate()
                    process.wait(timeout=4)
                    diagnostic = process.stderr.read().decode()
                    assert process.returncode == 0 and "Traceback" not in diagnostic, diagnostic
                    process.stderr.close()
            assert instances[0] != instances[1]
        finally:
            publisher.close()


def test_verified_pane_identity_survives_an_unreadable_intermediate_sample(tmp_path):
    readings = [ProcessReading(700, 11, 4096, 10), None, ProcessReading(700, 22, 4096, 30)]
    collector = Collector(runtime(tmp_path), tmux_path="fixture", read_process_=lambda _: readings.pop(0),
                          read_tmux_=lambda *_: TmuxReading((PaneReading("$1", "%1", 700),), True))
    collector.sample()
    collector.sample()
    cursor = collector.snapshot()["cursor"]
    collector.sample()
    events = collector.events(cursor, 64)["events"]
    assert [event["kind"] for event in events] == ["pane_missing", "pane_observed"]
    assert events[0]["subject"]["start_ticks"] == 11
    assert events[1]["subject"]["start_ticks"] == 22


def test_partial_metadata_is_explicitly_degraded(tmp_path):
    collector = Collector(runtime(tmp_path), tmux_path="fixture", read_process_=lambda _: None,
                          read_tmux_=lambda *_: TmuxReading((PaneReading("$1", "%1", 700),), False))
    collector.sample()
    snapshot = collector.snapshot()
    assert snapshot["service"]["status"] == "degraded"
    assert snapshot["tmux"]["truncated"] is True
    assert snapshot["tmux"]["pane_count"] is None


def test_stale_endpoint_already_removed_by_peer_does_not_block_start(tmp_path, monkeypatch):
    path = runtime(tmp_path) / "socket"
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(path))
        path.chmod(0o600)

        class Probe:
            def __enter__(self):
                return self
            def __exit__(self, *_args):
                pass
            def settimeout(self, _value):
                pass
            def connect(self, target):
                path.unlink()
                raise FileNotFoundError(errno.ENOENT, "gone")

        monkeypatch.setattr(socket, "socket", lambda *_: Probe())
        _release_endpoint(str(path))
        assert not path.exists()


def test_directory_swap_keeps_endpoint_and_cleanup_in_the_claimed_inode(tmp_path, monkeypatch):
    root = runtime(tmp_path)
    claimed = root / "claimed-directory"
    original_claim = collector_module._claim_service_directory

    def claim(directory, **kwargs):
        descriptor = original_claim(directory, **kwargs)
        directory = root / "aterm-telemetry"
        directory.rename(claimed)
        directory.mkdir(mode=0o700)
        (directory / "supervisor.sock").write_text("foreign canary")
        return descriptor

    monkeypatch.setattr(collector_module, "_claim_service_directory", claim)
    serve(Collector(root), stop=lambda: True)
    assert (root / "aterm-telemetry/supervisor.sock").read_text() == "foreign canary"
    assert not (claimed / "supervisor.sock").exists()


def test_registration_reader_handles_legal_short_reads(tmp_path, monkeypatch):
    root = runtime(tmp_path)
    with ThreadPoolExecutor(max_workers=1) as executor:
        publisher = RegistrationPublisher(root, executor.submit, "1.3.0-fixture")
        publisher.publish()
        deadline = time.monotonic() + 2
        while read_registration(root) is None and time.monotonic() < deadline:
            time.sleep(.01)
        expected = read_registration(root)
        original_read = os.read
        monkeypatch.setattr(registration_module.os, "read", lambda fd, count: original_read(fd, min(count, 7)))
        assert read_registration(root) == expected
        publisher.close()


def test_metadata_root_can_be_shared_sticky_with_a_private_user_child(tmp_path):
    root = tmp_path / "shared"
    root.mkdir()
    root.chmod(0o1777)
    (root / f"tmux-{os.getuid()}").mkdir(mode=0o700)
    assert collector_module.validate_tmux_root(root) == str(root)
    root.chmod(0o777)
    with pytest.raises(PermissionError):
        collector_module.validate_tmux_root(root)


def test_explicit_server_metrics_do_not_depend_on_metadata_success(tmp_path):
    collector = Collector(runtime(tmp_path), server_pid=700,
                          read_process_=lambda _: ProcessReading(700, 11, 4096, 10))
    collector.sample()
    record, = collector.snapshot()["resources"]
    assert record["role"] == "server" and record["observation"]["state"] == "fresh"
    collector.tmux_path = "fixture"
    collector.read_tmux_ = lambda *_: None
    collector.sample()
    record, = collector.snapshot()["resources"]
    assert record["observation"]["state"] == "fresh"


def test_sampler_start_failure_cleans_endpoint_and_releases_lock(tmp_path, monkeypatch):
    root = runtime(tmp_path)
    original = threading.Thread.start
    monkeypatch.setattr(threading.Thread, "start", lambda _: (_ for _ in ()).throw(RuntimeError("task limit")))
    with pytest.raises(RuntimeError, match="task limit"):
        serve(Collector(root))
    assert not (root / "aterm-telemetry/supervisor.sock").exists()
    monkeypatch.setattr(threading.Thread, "start", original)
    serve(Collector(root), stop=lambda: True)
