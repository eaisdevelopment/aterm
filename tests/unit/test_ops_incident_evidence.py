"""Incident snapshots expose bounded facts only, using a fake manager and procfs."""

import importlib.util
import json
import os
from pathlib import Path
import sys

import pytest


OPS = Path(__file__).resolve().parents[2] / "scripts/ops"
UNIT = "aterm-test-" + "a" * 32 + ".service"
GROUP = "/user.slice/aterm.slice/aterm-tests.slice/" + UNIT
SENTINEL = "never-emit-owner-commandline-or-environment"


@pytest.fixture
def modules(monkeypatch):
    monkeypatch.syspath_prepend(str(OPS))
    spec = importlib.util.spec_from_file_location("ops_incident_evidence", OPS / "incident_evidence.py")
    evidence = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(evidence)
    import _test_safety
    return evidence, _test_safety


@pytest.fixture
def proc(tmp_path):
    root = tmp_path / "proc"
    directory = root / "123"
    directory.mkdir(parents=True)
    fields = ["S"] + ["0"] * 18 + ["400"]
    (directory / "stat").write_text(f"123 ({SENTINEL}) " + " ".join(fields))
    (directory / "cgroup").write_text("0::" + GROUP + "\n")
    uid = os.getuid()
    (directory / "status").write_text(
        f"Name:\t{SENTINEL}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n"
        f"Gid:\t{os.getgid()}\nState:\tS (sleeping)\nPPid:\t1\nThreads:\t2\n"
        "VmRSS:\t123 kB\nVmSize:\t456 kB\n")
    (directory / "oom_score").write_text("50\n")
    (directory / "oom_score_adj").write_text("200\n")
    for filename in ("cmdline", "environ", "fd", "cwd", "root"):
        (directory / filename).write_text(SENTINEL)
    return root


def unit_values():
    return {"Id": UNIT, "LoadState": "loaded", "ActiveState": "failed", "SubState": "failed",
            "Result": "oom-kill", "ControlGroup": GROUP, "MainPID": "123", "MemoryPeak": "1024",
            "TasksCurrent": "[not set]", "ExecMainCode": "2", "ExecMainStatus": "9"}


def test_snapshot_is_allowlisted_and_does_not_claim_historical_pane_or_victim(modules, proc, monkeypatch):
    evidence, safety = modules
    calls = []

    def query(unit):
        calls.append(unit)
        return unit_values()

    monkeypatch.setattr(evidence, "query_unit", query)
    original = safety.read_at
    files = []

    def read(directory, name, *args, **kwargs):
        files.append(name)
        assert name in {"stat", "cgroup", "status", "oom_score", "oom_score_adj"}
        return original(directory, name, *args, **kwargs)

    monkeypatch.setattr(safety, "read_at", read)
    monkeypatch.setattr(evidence, "read_at", read)
    result = evidence.collect(123, UNIT, proc=proc)
    assert calls == [UNIT]
    assert SENTINEL not in json.dumps(result)
    assert result["pane_attribution"] == result["historical_oom_victim"] == "unknown"
    assert result["pid_unit_relation"].startswith("same current unit")
    assert result["process"]["VmRSS_KiB"] == 123
    assert result["process"]["start_ticks"] == 400
    assert result["unit"]["properties"]["Result"] == "oom-kill"
    assert result["unit"]["properties"]["TasksCurrent"] is None


@pytest.mark.parametrize("unit", ["*", "*.service", "app.slice", "user@1000.service other.service",
                                  "--all", "../owner.scope", "owner.service\nother.service", "/owner.scope"])
def test_invalid_scope_fails_before_manager_query(modules, monkeypatch, unit):
    evidence, safety = modules
    monkeypatch.setattr(safety, "capture", lambda *a, **k: pytest.fail("manager queried"))
    with pytest.raises(safety.SafetyError):
        evidence.collect(None, unit)


@pytest.mark.parametrize("pid", [0, -1, True, 2**31])
def test_invalid_pid_fails_before_reads(modules, pid, monkeypatch):
    evidence, safety = modules
    monkeypatch.setattr(evidence, "process_identity", lambda *a, **k: pytest.fail("PID read"))
    with pytest.raises(safety.SafetyError):
        evidence.collect(pid, None)


def test_missing_pid_or_unit_evidence_remains_unavailable(modules, tmp_path, monkeypatch):
    evidence, safety = modules
    monkeypatch.setattr(evidence, "query_unit", lambda *a, **k: (_ for _ in ()).throw(safety.SafetyError("no bus")))
    result = evidence.collect(123, UNIT, proc=tmp_path)
    assert result["process"]["state"] == result["unit"]["state"] == "unavailable"
    assert result["pid_unit_relation"] == "unknown"


def test_pid_reuse_during_snapshot_refuses_attribution(modules, proc, monkeypatch):
    evidence, safety = modules
    values = iter(((400, GROUP), (401, GROUP)))
    monkeypatch.setattr(evidence, "process_identity", lambda *a, **k: next(values))
    result = evidence.collect(123, None, proc=proc)
    assert result["process"]["state"] == "unavailable"
    assert result["pane_attribution"] == "unknown"


def test_foreign_uid_not_reported(modules, proc):
    evidence, safety = modules
    (proc / "123/status").write_text("Uid:\t999999 999999 999999 999999\n")
    assert evidence.collect(123, None, proc=proc)["process"]["state"] == "unavailable"


@pytest.mark.parametrize("filename", ["status", "stat", "cgroup", "oom_score"])
def test_symlink_proc_files_refuse_without_following(modules, proc, tmp_path, filename):
    evidence, safety = modules
    source = proc / "123" / filename
    source.rename(tmp_path / "foreign")
    source.symlink_to(tmp_path / "foreign")
    assert evidence.collect(123, None, proc=proc)["process"]["state"] == "unavailable"


def test_oversized_status_and_noncanonical_group_are_unavailable(modules, proc):
    evidence, safety = modules
    (proc / "123/status").write_text("x" * 32769)
    assert evidence.collect(123, None, proc=proc)["process"]["state"] == "unavailable"
    (proc / "123/cgroup").write_text("0::/user/../owner.scope\n")
    with pytest.raises(safety.SafetyError):
        safety.process_identity(123, proc)


def test_manager_request_is_one_literal_show_with_only_safe_properties(modules, monkeypatch):
    evidence, safety = modules
    calls = []

    def capture(command):
        calls.append(command)
        return 0, "\n".join(f"{key}={value}" for key, value in unit_values().items())

    monkeypatch.setattr(safety, "capture", capture)
    result = evidence.collect(None, UNIT)
    assert result["unit"]["state"] == "observed"
    assert len(calls) == 1
    assert calls[0][:3] == ["/usr/bin/systemctl", "--user", "show"]
    assert calls[0][-2:] == ["--", UNIT]
    request = " ".join(calls[0])
    for forbidden in ("ExecStart", "Description", "Environment", "journal", "tmux", "list-units"):
        assert forbidden not in request


@pytest.mark.parametrize("response", [f"Id={UNIT}\nId={UNIT}", "Id=foreign.service",
                                       f"Id={UNIT}\nEnvironment={SENTINEL}",
                                       f"Id={UNIT}\nControlGroup=/user/../owner.scope"])
def test_malformed_or_overbroad_manager_evidence_refused(modules, monkeypatch, response):
    evidence, safety = modules
    monkeypatch.setattr(safety, "capture", lambda *a: (0, response))
    with pytest.raises(safety.SafetyError):
        safety.query_unit(UNIT)


def test_exact_not_found_exit_one_is_supported_without_claiming_a_death(modules, monkeypatch):
    evidence, safety = modules
    response = f"Id={UNIT}\nLoadState=not-found\nActiveState=inactive\nControlGroup=\n"
    monkeypatch.setattr(safety, "capture", lambda *a: (1, response))
    result = evidence.collect(None, UNIT)
    assert result["unit"]["properties"]["LoadState"] == "not-found"
    assert result["historical_oom_victim"] == "unknown"


def test_unknown_property_values_are_not_copied_into_output(modules, monkeypatch):
    evidence, safety = modules
    values = unit_values()
    values.update(Result=SENTINEL, MemoryPeak=SENTINEL, SubState=SENTINEL)
    monkeypatch.setattr(evidence, "query_unit", lambda unit: values)
    result = evidence.collect(None, UNIT)
    assert SENTINEL not in json.dumps(result)
    assert result["unit"]["properties"]["Result"] is None


def test_manager_environment_ignores_remote_and_private_bus_overrides(modules, monkeypatch):
    evidence, safety = modules
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/foreign/private-bus")
    monkeypatch.setenv("SYSTEMD_BUS_ADDRESS", "tcp:host=foreign")
    monkeypatch.setenv("SYSTEMD_HOST", "owner@foreign")
    environment = safety.manager_environment()
    assert environment["DBUS_SESSION_BUS_ADDRESS"] == f"unix:path=/run/user/{os.getuid()}/bus"
    assert not {"SYSTEMD_HOST", "SYSTEMD_BUS_ADDRESS"} & environment.keys()


@pytest.mark.parametrize("kind", ["bounded", "too-large", "timeout"])
def test_capture_bounds_fake_manager_output_and_time(modules, tmp_path, kind):
    evidence, safety = modules
    script = tmp_path / "fake-manager.py"
    script.write_text({"bounded": "print('Id=private.service')",
                       "too-large": "print('x' * 100000)",
                       "timeout": "import time; time.sleep(5)"}[kind])
    command = ["/usr/bin/python3", "-I", str(script)]
    if kind == "bounded":
        assert safety.capture(command, timeout=1, limit=128) == (0, "Id=private.service\n")
    else:
        with pytest.raises(safety.SafetyError):
            safety.capture(command, timeout=0.1, limit=128)


def test_cli_prints_no_snapshot_without_explicit_target(modules, capsys):
    evidence, safety = modules
    assert evidence.main([]) == 2
    assert capsys.readouterr().out == ""
