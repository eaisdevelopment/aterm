"""Validate soak bounds and measurement invariants without executing any workload."""

import asyncio
import importlib.util
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "acceptance/telemetry_systemd_live.py"
RUNNER = SOURCE.with_name("telemetry_systemd_ci.sh")


def forbidden(*args, **kwargs):
    pytest.fail("display-free limits tests must not execute processes or managers")


@pytest.fixture
def fixture(monkeypatch):
    spec = importlib.util.spec_from_file_location("telemetry_soak_fixture", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.delenv(module.SOAK_ENV, raising=False)
    monkeypatch.setattr(module.subprocess, "run", forbidden)
    monkeypatch.setattr(module.subprocess, "Popen", forbidden)
    monkeypatch.setattr(module.subprocess, "check_output", forbidden)
    return module


def reading(pid=101, start_ticks=1001, rss_bytes=4096, cpu_ticks=10):
    return SimpleNamespace(pid=pid, start_ticks=start_ticks, rss_bytes=rss_bytes, cpu_ticks=cpu_ticks)


def test_default_window_and_existing_gtk_user_budgets_remain(fixture):
    limits = fixture.fixture_limits()
    assert limits == {"window_seconds": 20, "gtk_seconds": 130, "wayland_seconds": 130,
                      "user_seconds": 290, "root_seconds": 330, "ci_seconds": 360,
                      "load_seconds": 190}


@pytest.mark.parametrize("value", ["20", "21", "60", "120", "299", "300"])
def test_nested_deadlines_cover_both_windows_and_cleanup(fixture, value):
    limits = fixture.fixture_limits(value)
    window = int(value)
    assert limits["window_seconds"] == window
    assert limits["gtk_seconds"] >= 2 * window + 90
    assert limits["user_seconds"] >= limits["gtk_seconds"] + limits["wayland_seconds"] + 30
    assert limits["root_seconds"] >= limits["user_seconds"] + 40
    assert limits["ci_seconds"] >= limits["root_seconds"] + 30
    assert limits["load_seconds"] > limits["gtk_seconds"] > window
    assert all(type(value) is int and 0 < value <= 920 for value in limits.values())


def test_maximum_window_has_finite_sufficient_budgets(fixture):
    limits = fixture.fixture_limits("300")
    assert (limits["gtk_seconds"], limits["user_seconds"], limits["root_seconds"],
            limits["ci_seconds"], limits["load_seconds"]) == (690, 850, 890, 920, 750)


@pytest.mark.parametrize("value", ["", "0", "19", "301", "999", "1000", "-20", "+20",
    "020", "20.0", "2e2", "20 ", " 20", "20\n", "30\x00", "٢٣", "２０", "9" * 10000,
    20, 300.0, True, b"20"])
def test_invalid_window_is_rejected_without_processes(fixture, value):
    with pytest.raises(ValueError):
        fixture.fixture_limits(value)


def test_environment_value_is_validated_and_passed_to_limits_mode(fixture, monkeypatch, capsys):
    monkeypatch.setenv(fixture.SOAK_ENV, "300")
    assert fixture.fixture_limits()["window_seconds"] == 300
    monkeypatch.setattr(sys, "argv", [str(SOURCE), "--limits"])
    runpy.run_path(str(SOURCE), run_name="__main__")
    assert capsys.readouterr().out == "300 690 850 890 920 750\n"


@pytest.mark.parametrize("entry", ["root", "user", "gtk"])
def test_invalid_environment_precedes_fixture_work(fixture, monkeypatch, tmp_path, entry):
    monkeypatch.setenv(fixture.SOAK_ENV, "301")
    monkeypatch.setenv("ATERM_SYSTEMD_FIXTURE", "1")
    monkeypatch.setattr(fixture, "fixture_guard", lambda uid: None)
    base = tmp_path / "must-not-be-created"
    monkeypatch.setattr(fixture, "BASE", base)
    with pytest.raises(ValueError):
        if entry == "root":
            fixture.foreign_peer_check()
        elif entry == "user":
            fixture.run_user()
        else:
            asyncio.run(fixture.gtk_probe(base))
    assert not base.exists()


def test_rss_window_retains_intermediate_maximum_without_history(fixture):
    window = fixture.ProcessWindow(reading(rss_bytes=4096))
    window.observe(reading(rss_bytes=65536, cpu_ticks=20))
    window.observe(reading(rss_bytes=8192, cpu_ticks=25))
    assert window.peak_rss_bytes == 65536
    assert window.samples == 3
    assert window.identity == (101, 1001)
    assert window.last_cpu_ticks == 25


@pytest.mark.parametrize("value", [None, reading(pid=202), reading(start_ticks=2002),
    reading(rss_bytes=None), reading(cpu_ticks=None), reading(rss_bytes=-1),
    reading(cpu_ticks=-1), reading(rss_bytes=True), reading(cpu_ticks=True), reading(cpu_ticks=9)])
def test_rss_window_refuses_replacement_unknowns_or_counter_reset(fixture, value):
    window = fixture.ProcessWindow(reading())
    with pytest.raises(AssertionError):
        window.observe(value)
    assert window.samples == 1
    assert window.peak_rss_bytes == 4096


def test_load_verification_requires_all_original_48_sessions(fixture):
    names = ["aterm-fixture", *("load-" + str(index) for index in range(47))]
    assert fixture.load_sessions_present("\n".join(names), "aterm-fixture")
    assert not fixture.load_sessions_present("\n".join(names[:-1]), "aterm-fixture")
    assert not fixture.load_sessions_present("\n".join([*names[:-1], "unrelated"]), "aterm-fixture")
    assert not fixture.load_sessions_present("\n".join([*names[:-1], "load-0"]), "aterm-fixture")
    assert not fixture.load_sessions_present("\n".join(names), "load-0")


def test_heartbeat_freshness_tracks_both_workload_sizes(fixture):
    snapshot = {"app": {"pid": 100, "observation": {"state": "fresh"}}, "tmux": {"session_count": 1}}
    assert fixture.s_is_fresh(snapshot, 100)
    assert not fixture.s_is_fresh(snapshot, 100, 48)
    snapshot["tmux"]["session_count"] = 48
    assert fixture.s_is_fresh(snapshot, 100, 48)
    snapshot["app"]["observation"]["state"] = "stale"
    assert not fixture.s_is_fresh(snapshot, 100, 48)


def test_runner_carries_validated_limits_into_bounded_private_service(fixture):
    # Inspect the runner only: this test never invokes a shell, Docker or systemd.
    text = RUNNER.read_text()
    assert text.index('telemetry_systemd_live.py" --limits') < text.index("docker create")
    assert "--network=none" in text and "--pull=never" in text
    assert '--setenv="ATERM_TELEMETRY_SOAK_SECONDS=$window"' in text
    assert 'systemd-run --system --wait --pipe --collect --unit=aterm-telemetry-fixture' in text
    assert "--property=TasksMax=448" in text and "--pids-limit=512" in text
    assert '--property="RuntimeMaxSec=$root_seconds"' in text
    assert '/usr/bin/timeout "${ci_seconds}s" docker exec "$container_id"' in text
    assert 'docker rm --force "$candidate"' in text and "^[0-9a-f]{64}$" in text
    assert "trap cleanup EXIT" in text and "--cidfile" in text


def test_previous_counter_survives_interrupted_staged_write(fixture, monkeypatch, tmp_path):
    path = tmp_path / "pty-bytes"
    fixture.publish_pty_count(path, 0)
    previous_inode = path.stat().st_ino
    original_fdopen = fixture.os.fdopen
    observed = []
    class InterruptedWriter:
        def __init__(self, descriptor):
            self.handle = original_fdopen(descriptor, "wb")
        def __enter__(self):
            return self
        def __exit__(self, *args):
            self.handle.close()
        def write(self, data):
            self.handle.write(data[:1])
            self.handle.flush()
            # A genuinely partial staged value is visible only at its temp name.
            staged, = tmp_path.glob(".pty-counter-*")
            assert staged.read_bytes() == b"1"
            observed.append(path.read_bytes())
            fixture.assert_zero_pty_bytes(path)
            raise OSError("interrupted staged write")
    monkeypatch.setattr(fixture.os, "fdopen", lambda descriptor, mode: InterruptedWriter(descriptor))
    with pytest.raises(OSError, match="interrupted"):
        fixture.publish_pty_count(path, 1234)
    assert observed == [b"0"]
    assert path.read_bytes() == b"0" and path.stat().st_ino == previous_inode
    assert list(tmp_path.glob(".pty-counter-*")) == []


def test_failed_counter_replace_preserves_previous_complete_value(fixture, monkeypatch, tmp_path):
    path = tmp_path / "pty-bytes"
    fixture.publish_pty_count(path, 0)
    previous_inode = path.stat().st_ino
    def failed_replace(source, target):
        assert Path(source).read_bytes() == b"1234"
        assert Path(source).stat().st_mode & 0o777 == 0o600
        assert Path(target).read_bytes() == b"0"
        fixture.assert_zero_pty_bytes(path)
        raise OSError("injected replace failure")
    monkeypatch.setattr(fixture.os, "replace", failed_replace)
    with pytest.raises(OSError, match="replace failure"):
        fixture.publish_pty_count(path, 1234)
    assert path.read_bytes() == b"0" and path.stat().st_ino == previous_inode
    assert list(tmp_path.glob(".pty-counter-*")) == []


def test_counter_success_publishes_complete_private_value_atomically(fixture, monkeypatch, tmp_path):
    path = tmp_path / "pty-bytes"
    fixture.publish_pty_count(path, 0)
    original_replace = fixture.os.replace
    observed = []
    def inspected_replace(source, target):
        observed.append(Path(target).read_bytes())
        assert Path(source).read_bytes() == b"1234"
        original_replace(source, target)
        observed.append(Path(target).read_bytes())
    monkeypatch.setattr(fixture.os, "replace", inspected_replace)
    fixture.publish_pty_count(path, 1234)
    assert observed == [b"0", b"1234"]
    assert path.stat().st_mode & 0o777 == 0o600
    assert list(tmp_path.glob(".pty-counter-*")) == []


def test_old_truncate_pattern_deterministically_exposes_empty_value(fixture, tmp_path):
    path = tmp_path / "old-counter"
    path.write_text("0")
    with path.open("w") as writer:
        # Path.write_text opens with this same truncating mode before its write.
        assert path.read_bytes() == b""
        with pytest.raises(AssertionError, match="observed=''$"):
            fixture.assert_zero_pty_bytes(path)
        writer.write("0")
        writer.flush()
        fixture.assert_zero_pty_bytes(path)


@pytest.mark.parametrize("raw, diagnostic", [(b"1", "'1'"), (b"", "''"),
    (b"0\n", "'0\\n'"), (b"01", "'01'")])
def test_counter_diagnostics_keep_every_nonzero_or_malformed_value_failing(fixture, tmp_path, raw, diagnostic):
    path = tmp_path / "counter"
    path.write_bytes(raw)
    with pytest.raises(AssertionError) as error:
        fixture.assert_zero_pty_bytes(path)
    assert "observed=" + diagnostic in str(error.value)
    assert path.read_bytes() == raw


def test_counter_failure_diagnostic_is_bounded(fixture, tmp_path):
    path = tmp_path / "counter"
    path.write_bytes(b"7" * 10000)
    with pytest.raises(AssertionError) as error:
        fixture.assert_zero_pty_bytes(path)
    message = str(error.value)
    assert "observed='" + "7" * 128 + "'" in message
    assert "truncated after 128 bytes" in message
    assert len(message) < 256


def test_probe_publishes_initial_zero_and_only_changes(fixture, monkeypatch, tmp_path):
    import tty
    monkeypatch.setattr(tty, "setraw", lambda descriptor: None)
    readiness = iter(([], [0], [], [0], [0]))
    monkeypatch.setattr(fixture.select, "select", lambda *args: (next(readiness), [], []))
    data = iter((b"ab", b"c", b""))
    monkeypatch.setattr(fixture.os, "read", lambda *args: next(data))
    published = []
    monkeypatch.setattr(fixture, "publish_pty_count", lambda path, count: published.append(count))
    fixture.pty_probe(tmp_path / "counter")
    assert published == [0, 2, 3]


@pytest.mark.parametrize('operation', ['write', 'remove'])
@pytest.mark.parametrize('reached', [False, True])
def test_installer_fault_probe_never_accepts_failure_before_its_failpoint(
        fixture, monkeypatch, tmp_path, capsys, operation, reached):
    # The disposable stand-in returns the same installer error before or after
    # publication. Only the latter may produce a successful helper receipt.
    packaged = tmp_path / 'packaged'
    (packaged / 'bin').mkdir(parents=True)
    (packaged / 'bin/install-telemetry').write_text('''
from pathlib import Path
NAMES = ('aterm-telemetry.service', 'aterm-telemetry.slice')
def _atomic_write(path, data, mode):
    pass
def _remove_unit(path):
    pass
def main(arguments):
    if REACHED:
        try:
            if '--uninstall' in arguments:
                _remove_unit(Path(NAMES[0]))
            else:
                _atomic_write(Path(NAMES[0]), b'unit', 0o644)
        except OSError:
            return 1
    return 1
'''.replace('REACHED', str(reached)))
    source = tmp_path / 'retry-export'
    source.mkdir()
    monkeypatch.setattr(fixture, 'SOURCE', packaged)
    monkeypatch.setattr(fixture, 'BASE', tmp_path)
    monkeypatch.setattr(fixture, 'fixture_guard', lambda uid: None)
    monkeypatch.setenv('ATERM_SYSTEMD_FIXTURE', '1')
    if reached:
        assert fixture.installer_fault(source, operation) == 0
        import json
        receipt = json.loads(capsys.readouterr().out)
        assert receipt['failpoint_reached'] is True
        assert receipt['installer_returncode'] == 1 and receipt['operation'] == operation
    else:
        with pytest.raises(AssertionError, match='did not reach'):
            fixture.installer_fault(source, operation)
        assert capsys.readouterr().out == ''
