"""Pure guard/identity/verdict checks; never start test children or a manager."""

import hashlib
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


SCRIPT = Path(__file__).parents[1] / "acceptance/core_teardown_comparison_live.py"
SPEC = importlib.util.spec_from_file_location("comparison_under_test", SCRIPT)
comparison = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = comparison
SPEC.loader.exec_module(comparison)


def cleanup(**values):
    return {"verified": True, "empty": True, "scope_failed": False, **values}


@pytest.mark.parametrize("mode,code,expired", [
    ("success", 0, False), ("failure", 7, False),
    ("cancel", 143, False), ("timeout", 143, True),
])
def test_only_actual_matching_outcome_and_verified_empty_scope_pass(mode, code, expired):
    assert comparison.outcome(mode, code, expired, cleanup(), [])
    assert not comparison.outcome(mode, 125, expired, cleanup(), [])
    assert not comparison.outcome(mode, code, expired, cleanup(verified=False), [])
    assert not comparison.outcome(mode, code, expired, cleanup(empty=False), [])
    assert not comparison.outcome(mode, code, expired, cleanup(scope_failed=True), [])
    assert not comparison.outcome(mode, code, expired, cleanup(), [{"pid": 123}])


def test_timeout_label_without_real_deadline_cannot_pass():
    assert not comparison.outcome("timeout", 143, False, cleanup(), [])
    assert not comparison.outcome("cancel", 143, True, cleanup(), [])


def test_host_refusal_precedes_files_and_any_process_action(tmp_path, monkeypatch):
    monkeypatch.setenv("ATERM_COMPARISON_NONCE", "a" * 32)
    monkeypatch.setenv("ATERM_COMPARISON_SHA", "b" * 40)
    calls = []
    def refuse(*_args, **_kwargs):
        calls.append("guard")
        raise ValueError("not disposable fixture")
    monkeypatch.setattr(comparison, "helpers", lambda: (SimpleNamespace(fixture_guard=refuse), None))
    monkeypatch.setattr(comparison.subprocess, "Popen", lambda *_a, **_k: pytest.fail("started a child"))
    output = tmp_path / "not-created"
    with pytest.raises(ValueError, match="not disposable"):
        comparison.run(SimpleNamespace(nonce="a" * 32, sha="b" * 40, output=output))
    assert calls == ["guard"] and not output.exists()
    with pytest.raises(ValueError, match="not disposable"):
        comparison.payload(tmp_path, "token", leaf=True, nonce="a" * 32, sha="b" * 40, scope=None)


def test_payload_passes_guard_context_to_leaf_without_environment(tmp_path, monkeypatch):
    for key in ("ATERM_COMPARISON_NONCE", "ATERM_COMPARISON_SHA", "ATERM_ACCEPTANCE_SCOPE"):
        monkeypatch.delenv(key, raising=False)
    scope = "aterm-accept-12345678-1234-1234-1234-123456789abc.scope"
    guards, children = [], []
    common = SimpleNamespace(fixture_guard=lambda *a, **k: guards.append((a, k)))
    monkeypatch.setattr(comparison, "helpers", lambda: (common, None))
    monkeypatch.setattr(comparison.signal, "signal", lambda *_: None)
    monkeypatch.setattr(comparison.time, "sleep", lambda *_: None)
    monkeypatch.setattr(comparison.subprocess, "Popen", lambda argv, **_k: children.append(argv))
    comparison.payload(tmp_path, "c" * 32, leaf=False, nonce="a" * 32, sha="b" * 40, scope=scope)
    assert guards == [(("a" * 32, "b" * 40), {"scope": scope})]
    command, = children
    for flag, value in (("--nonce", "a" * 32), ("--sha", "b" * 40), ("--scope", scope)):
        assert command[command.index(flag) + 1] == value
    assert command[-1] == "--leaf"


def test_environment_has_only_private_paths_and_no_owner_overrides(tmp_path, monkeypatch):
    for key in ("HOME", "TMUX", "TMUX_PANE", "DBUS_SESSION_BUS_ADDRESS", "BASH_ENV", "ENV", "PYTHONPATH"):
        monkeypatch.setenv(key, "/owner/canary")
    environment = comparison.fixture_environment(tmp_path)
    assert not {"TMUX", "TMUX_PANE", "DBUS_SESSION_BUS_ADDRESS", "BASH_ENV", "ENV", "PYTHONPATH"} & environment.keys()
    assert environment["PATH"] == "/usr/bin:/bin"
    assert environment["ATERM_TELEMETRY_RUNTIME"] == environment["XDG_RUNTIME_DIR"]
    assert all("/owner/" not in value for value in environment.values())
    for path in tmp_path.iterdir():
        assert path.stat().st_mode & 0o777 == 0o700


def test_pin_refuses_foreign_group_before_opening_pidfd(monkeypatch):
    safety = SimpleNamespace(process_identity=lambda _pid: (7, "/other.scope"))
    monkeypatch.setattr(comparison, "helpers", lambda: (None, safety))
    monkeypatch.setattr(comparison.os, "pidfd_open", lambda *_: pytest.fail("pinned foreign process"))
    with pytest.raises(ValueError, match="escaped"):
        comparison.Pinned.open(42, "/expected.scope")


def test_pin_rechecks_birth_and_closes_fd_after_identity_change(monkeypatch):
    values = iter([(7, "/expected.scope"), (8, "/expected.scope")])
    monkeypatch.setattr(comparison, "helpers", lambda: (None, SimpleNamespace(process_identity=lambda _pid: next(values))))
    monkeypatch.setattr(comparison.os, "pidfd_open", lambda *_: 900)
    closed = []
    monkeypatch.setattr(comparison.os, "close", closed.append)
    with pytest.raises(ValueError, match="changed"):
        comparison.Pinned.open(42, "/expected.scope")
    assert closed == [900]


def test_cleanup_never_signals_a_changed_identity(monkeypatch):
    item = comparison.Pinned(42, 7, "/expected.scope", 900)
    monkeypatch.setattr(comparison.Pinned, "exited", lambda _self: False)
    monkeypatch.setattr(comparison, "helpers", lambda: (None, SimpleNamespace(process_identity=lambda _pid: (8, "/expected.scope"))))
    monkeypatch.setattr(comparison.signal, "pidfd_send_signal", lambda *_: pytest.fail("signalled reused PID"))
    with pytest.raises(ValueError, match="changed"):
        item.reap()


@pytest.mark.parametrize("exited", [True, False])
def test_procfs_exit_race_requires_same_pidfd_to_confirm_exit(monkeypatch, exited):
    item = comparison.Pinned(42, 7, "/expected.scope", 900)
    states = iter([False, exited])
    monkeypatch.setattr(comparison.Pinned, "exited", lambda _self: next(states))
    def gone(_pid):
        raise ProcessLookupError("synthetic exit race")
    monkeypatch.setattr(comparison, "helpers", lambda: (None, SimpleNamespace(process_identity=gone)))
    monkeypatch.setattr(comparison.signal, "pidfd_send_signal", lambda *_: pytest.fail("signalled absent process"))
    if exited:
        item.reap()
    else:
        with pytest.raises(ProcessLookupError):
            item.reap()


def test_pidfd_signal_exit_race_requires_same_fd_to_be_readable(monkeypatch):
    item = comparison.Pinned(42, 7, "/expected.scope", 900)
    states = iter([False, True])
    monkeypatch.setattr(comparison.Pinned, "exited", lambda _self: next(states))
    monkeypatch.setattr(comparison, "helpers", lambda: (None, SimpleNamespace(process_identity=lambda _pid: (7, "/expected.scope"))))
    def gone(fd, number):
        assert fd == 900 and number == comparison.signal.SIGKILL
        raise ProcessLookupError("synthetic exit race")
    monkeypatch.setattr(comparison.signal, "pidfd_send_signal", gone)
    item.reap()


def baseline_fixture(tmp_path, monkeypatch):
    root = tmp_path / "baseline"
    root.mkdir(mode=0o700)
    (root / "aterm").mkdir(mode=0o700)
    data = b'__version__ = "1.0.0"\n'
    (root / "aterm/__init__.py").write_bytes(data)
    (root / "aterm/__init__.py").chmod(0o644)
    (root / "_version.txt").write_text("1.0.0\n" + comparison.BASELINE + "\n")
    oid = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
    common = SimpleNamespace(git=lambda *_: "100644 blob " + oid + "\taterm/__init__.py")
    safety = SimpleNamespace(read_file=lambda path, _limit: path.read_text())
    monkeypatch.setattr(comparison, "helpers", lambda: (common, safety))
    return root


def test_baseline_is_verified_against_blob_bytes_not_version_label(tmp_path, monkeypatch):
    root = baseline_fixture(tmp_path, monkeypatch)
    assert comparison.validate_baseline(tmp_path, root)["revision"] == comparison.BASELINE
    (root / "aterm/__init__.py").write_bytes(b'__version__ = "1.0.0"\n# changed\n')
    with pytest.raises(ValueError, match="bytes differ"):
        comparison.validate_baseline(tmp_path, root)


def test_baseline_extra_importable_file_is_refused(tmp_path, monkeypatch):
    root = baseline_fixture(tmp_path, monkeypatch)
    (root / "aterm/foreign.py").write_text("raise RuntimeError('canary')\n")
    with pytest.raises(ValueError, match="inventory differs"):
        comparison.validate_baseline(tmp_path, root)


def test_writable_baseline_directory_is_refused_without_touching_canary(tmp_path, monkeypatch):
    root = baseline_fixture(tmp_path, monkeypatch)
    canary = root / "aterm/__init__.py"
    before = canary.read_bytes()
    (root / "aterm").chmod(0o777)
    with pytest.raises(ValueError, match="unsafe baseline package directory"):
        comparison.validate_baseline(tmp_path, root)
    assert canary.read_bytes() == before


def test_baseline_symlink_file_cannot_substitute_matching_bytes(tmp_path, monkeypatch):
    root = baseline_fixture(tmp_path, monkeypatch)
    canary = tmp_path / "canary"
    canary.write_bytes((root / "aterm/__init__.py").read_bytes())
    (root / "aterm/__init__.py").unlink()
    (root / "aterm/__init__.py").symlink_to(canary)
    with pytest.raises(ValueError, match="unsafe baseline package file"):
        comparison.validate_baseline(tmp_path, root)
    assert canary.read_bytes() == b'__version__ = "1.0.0"\n'


def test_scope_argv_fences_candidate_and_keeps_arguments_literal(tmp_path):
    args = SimpleNamespace(nonce="a" * 32, sha="b" * 40)
    command = comparison.scope_command(args, tmp_path, tmp_path / "source space", "1.0.0", comparison.BASELINE,
                                       "product", "wrapped")
    assert command[0] == "/usr/bin/python3" and command.count("--") == 2
    assert command[command.index("--") + 1] == "/usr/bin/dbus-run-session"
    assert "--config-file=" + str(comparison.HERE.parent / "isolated-session.conf") in command
    assert command[command.index("--sha") + 1] == args.sha
    assert command[command.index("--source") + 1] == str(tmp_path / "source space")
    assert command[command.index("--product-sha") + 1] == comparison.BASELINE


def test_cleanup_receipt_requires_exact_attempt_once(tmp_path):
    path = tmp_path / "log"
    path.write_text('{"core_replay_cleanup":1,"attempt":"other","empty":true}\n')
    with pytest.raises(ValueError, match="missing exact"):
        comparison.cleanup_record(path, "current")
    path.write_text('{"core_replay_cleanup":1,"attempt":"current","empty":true}\n' * 2)
    with pytest.raises(ValueError, match="missing exact"):
        comparison.cleanup_record(path, "current")


def test_cleanup_receipt_binds_scope_candidate_version_and_nonce(tmp_path):
    path = tmp_path / "log"
    scope = {"core_replay_scope": 1, "attempt": "current", "unit": "private.scope",
             "candidate": "a" * 40, "nonce": "b" * 32}
    done = {"core_replay_cleanup": 1, "attempt": "current", "unit": "private.scope",
            "candidate": "a" * 40, "nonce": "b" * 32, "version": "1.3.0"}
    path.write_text(json.dumps(scope) + "\n" + json.dumps(done) + "\n")
    assert comparison.cleanup_record(path, "current", candidate="a" * 40, nonce="b" * 32, version="1.3.0") == done
    done["candidate"] = "c" * 40
    path.write_text(json.dumps(scope) + "\n" + json.dumps(done) + "\n")
    with pytest.raises(ValueError, match="identities differ"):
        comparison.cleanup_record(path, "current", candidate="a" * 40, nonce="b" * 32, version="1.3.0")
