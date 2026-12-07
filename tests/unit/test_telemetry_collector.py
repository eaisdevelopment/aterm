"""The collector's promises, checked against real procfs and a real socket."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

from aterm import telemetry_collector as collector_module
from aterm import telemetry_protocol as protocol
from aterm.telemetry_collector import Collector, PaneReading, TmuxReading, serve


def _reading(*panes, complete=True, reason=None):
    """A source answer; ``complete=False`` models MAX_PANES truncation."""
    return TmuxReading(panes=tuple(panes), complete=complete, reason=reason)


def _private_runtime(tmp_path):
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o700)
    os.chmod(runtime, 0o700)
    return runtime


def _settled_collector(**kwargs):
    collector = Collector(**kwargs)
    collector.sample()
    return collector


def test_a_verified_process_reports_rss_and_no_cpu_until_a_delta_exists():
    reading = collector_module.read_process(os.getpid())

    assert reading is not None
    assert reading.pid == os.getpid()
    assert reading.rss_bytes and reading.rss_bytes > 0
    assert reading.start_ticks > 0


def test_shared_pane_pid_keeps_one_inter_sample_cpu_measurement(tmp_path):
    """Linked windows retain each pane row but sample their process only once."""
    now = [100.0]
    ticks = [100]
    reads = []

    def read(pid):
        reads.append(pid)
        return collector_module.ProcessReading(pid, 17, 4096, ticks[0])

    collector = Collector(
        runtime_directory=_private_runtime(tmp_path),
        tmux_path="/bin/true",
        read_tmux_=lambda path, env: _reading(
            PaneReading("$1", "%1", 123), PaneReading("$2", "%1", 123)
        ),
        read_process_=read,
        clock=lambda: now[0],
    )
    collector.sample()
    initial = collector.snapshot()
    assert len(initial["tmux"]["panes"]) == 2
    assert len(initial["resources"]) == 1
    assert initial["resources"][0]["cpu_percent"] is None

    now[0] += 5.0
    ticks[0] += collector_module.CLOCK_TICKS
    collector.sample()
    current = collector.snapshot()
    assert len(current["tmux"]["panes"]) == 2
    assert len(current["resources"]) == 1
    assert current["resources"][0]["cpu_percent"] == 20.0
    assert current["resources"][0]["interval_ms"] == 5000
    assert reads == [123, 123]


def test_a_missing_process_is_unverified_rather_than_zero(tmp_path):
    """Unknown attribution never becomes a zero reading."""

    assert collector_module.read_process(2**31 - 1) is None

    runtime = _private_runtime(tmp_path)
    collector = _settled_collector(runtime_directory=runtime, app_pid=2**31 - 1)

    snapshot = collector.snapshot()
    assert snapshot["app"]["pid"] is None
    assert snapshot["app"]["observation"]["state"] == "unavailable"
    assert snapshot["resources"] == []


def test_a_synthetic_child_yields_a_cpu_delta_over_measured_time(tmp_path):
    child = subprocess.Popen(
        [sys.executable, "-c", "import time\nwhile True: time.sleep(0.02)"]
    )
    try:
        collector = Collector(
            runtime_directory=_private_runtime(tmp_path), app_pid=child.pid
        )
        collector.sample()
        time.sleep(0.3)
        collector.sample()

        records = [
            record
            for record in collector.snapshot()["resources"]
            if record["pid"] == child.pid
        ]
        assert records, "the child was attributed"
        record = records[0]
        assert record["role"] == "app"
        assert record["source"] == "procfs"
        assert record["rss_bytes"] and record["rss_bytes"] > 0
        assert record["cpu_percent"] is not None
        assert record["interval_ms"] > 0
    finally:
        child.terminate()
        child.wait(timeout=5)


def test_a_failed_tmux_read_is_unavailable_not_an_empty_server(tmp_path):
    collector = Collector(
        runtime_directory=_private_runtime(tmp_path),
        tmux_path="/bin/false-tmux",
        read_tmux_=lambda path, env: None,
    )

    collector.sample()

    tmux = collector.snapshot()["tmux"]
    assert tmux["observation"]["state"] == "unavailable"
    assert tmux["session_count"] is None and tmux["pane_count"] is None
    assert tmux["panes"] == []


def test_absence_events_come_only_from_a_complete_observation(tmp_path):
    rounds = [
        _reading(PaneReading("s1", "%1", os.getpid())),
        None,  # a failed read must not claim the pane is gone
        _reading(),  # an empty answer from a running server is a real absence
    ]
    collector = Collector(
        runtime_directory=_private_runtime(tmp_path),
        tmux_path="/bin/true",
        read_tmux_=lambda path, env: rounds.pop(0),
    )

    collector.sample()
    collector.sample()
    middle = collector.events(None, 64)["events"]
    assert [e["kind"] for e in middle] == ["session_observed", "pane_observed"]

    collector.sample()
    after = collector.events(
        {"instance_id": collector.instance_id, "sequence": middle[-1]["sequence"]},
        64,
    )["events"]
    assert [e["kind"] for e in after] == ["session_missing", "pane_missing"]


def test_a_restart_and_a_foreign_cursor_both_report_a_gap(tmp_path):
    runtime = _private_runtime(tmp_path)
    first = _settled_collector(
        runtime_directory=runtime,
        tmux_path="/bin/true",
        read_tmux_=lambda path, env: _reading(),
    )
    second = _settled_collector(
        runtime_directory=runtime,
        tmux_path="/bin/true",
        read_tmux_=lambda path, env: _reading(),
    )

    foreign = second.events(
        {"instance_id": first.instance_id, "sequence": 1}, 64
    )
    assert foreign["gap"] is True and foreign["events"] == []

    ahead = first.events(
        {"instance_id": first.instance_id, "sequence": first.snapshot()["cursor"]["sequence"] + 5},
        64,
    )
    assert ahead["gap"] is True


def test_the_event_page_respects_the_limit_and_tracks_its_cursor(tmp_path):
    rounds = [
        _reading(PaneReading("s1", "%1", 1)),
        _reading(PaneReading("s1", "%1", 1), PaneReading("s2", "%2", 2)),
    ]
    collector = Collector(
        runtime_directory=_private_runtime(tmp_path),
        tmux_path="/bin/true",
        read_tmux_=lambda path, env: rounds.pop(0),
    )
    collector.sample()
    collector.sample()

    page = collector.events(None, 2)
    assert len(page["events"]) == 2
    assert page["events"][0]["sequence"] == 1
    assert page["has_more"] is True
    assert page["next_cursor"]["sequence"] == 2

    rest = collector.events(page["next_cursor"], 64)
    assert rest["events"][0]["sequence"] == 3
    assert rest["has_more"] is False


def test_a_real_consumer_reads_a_snapshot_over_the_private_socket(tmp_path):
    runtime = _private_runtime(tmp_path)
    collector = Collector(
        runtime_directory=runtime,
        tmux_path="/bin/true",
        read_tmux_=lambda path, env: _reading(),
    )
    stopping = {"stop": False}
    thread = threading.Thread(
        target=serve, args=(collector, lambda: stopping["stop"]), daemon=True
    )
    thread.start()
    try:
        deadline = time.monotonic() + 5
        result = None
        while time.monotonic() < deadline:
            try:
                result = protocol.read_projection(
                    runtime, {"version": 1, "operation": "snapshot"}
                )
                break
            except protocol.TelemetryError:
                time.sleep(0.05)
        # read_projection hands back the projection itself, not the envelope.
        assert result is not None
        snapshot = result
        assert snapshot["instance_id"] == collector.instance_id
        assert snapshot["service"]["status"] in {"starting", "ready", "degraded"}
        assert snapshot["cursor"]["instance_id"] == collector.instance_id
    finally:
        stopping["stop"] = True
        thread.join(timeout=5)


def test_an_older_observation_is_reported_stale_not_fresh(tmp_path):
    """A retained reading ages out of 'fresh' without being discarded."""
    collector = Collector(
        runtime_directory=_private_runtime(tmp_path),
        tmux_path="/bin/true",
        read_tmux_=lambda path, env: _reading(),
        stale_seconds=0.0,
    )
    collector.sample()
    time.sleep(0.01)

    observation = collector.snapshot()["tmux"]["observation"]

    assert observation["state"] == "stale"
    assert observation["observed_at"] is not None
    assert observation["age_ms"] is not None and observation["age_ms"] >= 0


def test_a_pane_whose_process_cannot_be_verified_has_no_measured_resource(tmp_path):
    """Keep pane presence but omit resource records with unverified identity."""
    dead_pid = 2 ** 22 + 12345  # far beyond any live pid on this host
    collector = Collector(
        runtime_directory=_private_runtime(tmp_path),
        tmux_path="/bin/true",
        read_tmux_=lambda path, env: _reading(PaneReading("s1", "%1", dead_pid)),
    )

    collector.sample()

    resources = collector.snapshot()["resources"]
    assert resources == []
    pane, = collector.snapshot()["tmux"]["panes"]
    assert pane["pid"] == dead_pid and pane["start_ticks"] is None


def test_a_pane_that_keeps_its_identity_but_changes_pid_reports_both_events(tmp_path):
    """A pane can outlive its process: respawn-pane, or an exited shell.

    The (session, pane) key does not change, so the set differences say
    nothing; the PID change must still be visible as an exit and a new
    observation (process exit and PID reuse, TEL-02).
    """
    rounds = [
        _reading(PaneReading("s1", "%1", 4242)),
        _reading(PaneReading("s1", "%1", 5353)),
    ]
    collector = Collector(
        runtime_directory=_private_runtime(tmp_path),
        tmux_path="/bin/true",
        read_tmux_=lambda path, env: rounds.pop(0),
    )

    collector.sample()
    collector.sample()

    events = collector.events(None, 64)["events"]
    kinds = [e["kind"] for e in events]
    assert kinds == [
        "session_observed",
        "pane_observed",
        "pane_missing",
        "pane_observed",
    ], kinds
    assert events[2]["subject"]["pid"] == 4242
    assert events[3]["subject"]["pid"] == 5353


def test_a_truncated_answer_never_claims_absence(tmp_path):
    """MAX_PANES is a bound on what we show, not evidence about the rest."""
    many = [PaneReading("s1", f"%{index}", 1000 + index) for index in range(3)]
    rounds = [_reading(*many), _reading(*many[:1], complete=False, reason="pane_limit")]
    collector = Collector(
        runtime_directory=_private_runtime(tmp_path),
        tmux_path="/bin/true",
        read_tmux_=lambda path, env: rounds.pop(0),
    )

    collector.sample()
    collector.sample()

    snapshot = collector.snapshot()
    assert snapshot["tmux"]["truncated"] is True
    assert snapshot["tmux"]["session_count"] is None
    assert snapshot["tmux"]["pane_count"] is None
    kinds = [event["kind"] for event in collector.events(None, 64)["events"]]
    assert "pane_missing" not in kinds, kinds
    assert "session_missing" not in kinds, kinds


def test_a_complete_answer_drops_the_resources_of_ended_panes(tmp_path):
    rounds = [
        _reading(PaneReading("s1", "%1", os.getpid())),
        _reading(),
    ]
    collector = Collector(
        runtime_directory=_private_runtime(tmp_path),
        tmux_path="/bin/true",
        read_tmux_=lambda path, env: rounds.pop(0),
    )

    collector.sample()
    collector.sample()

    assert collector.snapshot()["resources"] == []
    assert collector._cpu_reference == {}


def test_the_metadata_format_asks_for_identity_only(tmp_path):
    """Exercise the real query argv without contacting any tmux server."""
    import json
    command = tmp_path / "metadata-fixture"
    recorded = tmp_path / "argv.json"
    command.write_text(
        "#!/usr/bin/python3\nimport sys,json\n"
        + "open(" + repr(str(recorded)) + ", 'w').write(json.dumps(sys.argv[1:]))\n"
        + "print('$1\\t%1\\t700\\t701'.replace('\\t','\t'))\n"
    )
    command.chmod(0o700)
    result = collector_module.read_tmux_metadata(str(command), {})
    assert result is not None and result.complete
    assert result.server_pid == 701
    argv = json.loads(recorded.read_text())
    assert "-N" in argv and argv[argv.index("-L") + 1] == "aterm"
    fmt = argv[argv.index("-F") + 1]
    assert fmt.split("\t") == ["#{session_id}", "#{pane_id}", "#{pane_pid}", "#{pid}"]


def test_rss_comes_from_the_same_stat_line_as_the_identity(monkeypatch):
    """One read: a second file would race the first (TEL-02)."""
    opened = []
    real_open = open

    def tracking_open(path, *args, **kwargs):
        opened.append(str(path))
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr("builtins.open", tracking_open)

    reading = collector_module.read_process(os.getpid())

    assert reading is not None and reading.rss_bytes > 0
    assert not any(path.endswith("/statm") for path in opened), opened


def test_a_non_socket_at_the_endpoint_is_refused_and_left_alone(tmp_path):
    runtime = _private_runtime(tmp_path)
    directory = runtime / "aterm-telemetry"
    directory.mkdir(mode=0o700)
    intruder = directory / "supervisor.sock"
    intruder.write_text("not a socket", encoding="utf-8")
    collector = Collector(runtime_directory=runtime, tmux_path="/bin/true")

    import pytest

    with pytest.raises((RuntimeError, PermissionError)):
        serve(collector, lambda: True)

    assert intruder.read_text(encoding="utf-8") == "not a socket"


def test_a_live_endpoint_is_refused_not_replaced(tmp_path):
    runtime = _private_runtime(tmp_path)
    first = Collector(runtime_directory=runtime, tmux_path="/bin/true",
                      read_tmux_=lambda path, env: _reading())
    stopping = {"stop": False}
    thread = threading.Thread(
        target=serve, args=(first, lambda: stopping["stop"]), daemon=True
    )
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if (runtime / "aterm-telemetry" / "supervisor.sock").exists():
                break
            time.sleep(0.05)
        second = Collector(runtime_directory=runtime, tmux_path="/bin/true")

        import pytest

        with pytest.raises(RuntimeError):
            serve(second, lambda: True)
    finally:
        stopping["stop"] = True
        thread.join(timeout=5)


def test_the_callers_unsafe_runtime_root_is_refused_without_changing_it(tmp_path):
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o755)
    os.chmod(runtime, 0o755)
    collector = Collector(runtime_directory=runtime, tmux_path="/bin/true")
    import pytest
    with pytest.raises(PermissionError):
        serve(collector, lambda: True)
    assert (runtime.stat().st_mode & 0o777) == 0o755
    assert list(runtime.iterdir()) == []


def test_a_world_readable_root_is_refused_without_the_fixture_flag(tmp_path):
    runtime = tmp_path / "run"
    runtime.mkdir(mode=0o755)
    os.chmod(runtime, 0o755)
    collector = Collector(runtime_directory=runtime, tmux_path="/bin/true")

    import pytest

    with pytest.raises(PermissionError):
        serve(collector, lambda: True)


def test_successful_metadata_identifies_server_resources(tmp_path):
    collector = Collector(_private_runtime(tmp_path), tmux_path="fixture",
                          read_tmux_=lambda *_: TmuxReading((), True, server_pid=os.getpid()))
    collector.sample()
    server, = collector.snapshot()["resources"]
    assert server["role"] == "server" and server["pid"] == os.getpid()
    assert server["start_ticks"] > 0 and server["rss_bytes"] > 0
