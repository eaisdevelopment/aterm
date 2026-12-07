"""The test guard proves containment before workload IO; all managers are fake."""

import importlib.util
import json
import os
from pathlib import Path
import signal
import subprocess
import sys

import pytest


OPS = Path(__file__).resolve().parents[2] / "scripts/ops"
NONCE = "1234567890abcdef" * 2
UNIT = f"aterm-test-{NONCE}.service"
ORIGIN = "/user.slice/user-1000.slice/user@1000.service/app.slice/tmux-spawn-private.scope"
GROUP = f"/user.slice/user-1000.slice/user@1000.service/aterm.slice/aterm-tests.slice/{UNIT}"


@pytest.fixture
def guard(monkeypatch):
    monkeypatch.syspath_prepend(str(OPS))
    spec = importlib.util.spec_from_file_location("ops_test_guard", OPS / "test_guard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def record(guard, state):
    return {"version": 1, "unit": UNIT, "nonce": NONCE, "origin": ORIGIN,
            "guard_pid": 77777, "guard_start": 100, "limits": guard.limits(1024, 128, 300),
            "command": ["/usr/bin/python3", "-c", "print('$HOME; %s')"],
            "environment": {"PATH": "/usr/bin:/bin", "ATERM_NO_SCOPE": "1"},
            "directory": str(state)}


def properties(record, *, active="active"):
    return {"Id": record["unit"], "LoadState": "loaded", "ActiveState": active,
            "Transient": "yes", "Slice": "aterm-tests.slice", "ControlGroup": GROUP,
            "Description": "ATerm bounded test " + NONCE, "MainPID": str(os.getpid()),
            "KillMode": "control-group", "SendSIGKILL": "yes", "OOMPolicy": "kill",
            "Restart": "no", "Type": "exec", "InvocationID": "a" * 32,
            "RuntimeMaxUSec": "5min", "TimeoutStopUSec": "3s", "Result": "success"}


def missing(unit):
    return {"Id": unit, "LoadState": "not-found", "ActiveState": "inactive", "ControlGroup": ""}


def proc_identity(proc, pid, start, group):
    directory = proc / str(pid)
    directory.mkdir(parents=True, exist_ok=True)
    fields = ["S"] + ["0"] * 18 + [str(start)]
    (directory / "stat").write_text(f"{pid} (private name with ) parentheses) " + " ".join(fields))
    (directory / "cgroup").write_text("0::" + group + "\n")
    return directory


@pytest.fixture
def service(guard, tmp_path, monkeypatch):
    state = tmp_path / "launch"
    state.mkdir(mode=0o700)
    launch = record(guard, state)
    proc = tmp_path / "proc"
    proc_identity(proc, launch["guard_pid"], 100, ORIGIN)
    proc_identity(proc, os.getpid(), 200, GROUP)
    cgroups = tmp_path / "cgroup"
    directory = cgroups / GROUP.removeprefix("/")
    directory.mkdir(parents=True)
    for name, value in {"memory.max": str(1024**3), "memory.swap.max": "0",
                        "pids.max": "128", "memory.oom.group": "1"}.items():
        (directory / name).write_text(value)
    values = properties(launch)
    monkeypatch.setattr(guard, "query_unit", lambda unit, **kwargs: dict(values))
    return launch, state, proc, cgroups, values


@pytest.mark.parametrize("memory,tasks,seconds", [(0, 128, 300), (4097, 128, 300),
                                                  (1024, 0, 300), (1024, 513, 300),
                                                  (1024, 128, 0), (1024, 128, 1801),
                                                  (True, 128, 300)])
def test_invalid_limits_fail_before_any_process(guard, monkeypatch, memory, tasks, seconds):
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("process started"))
    with pytest.raises(guard.SafetyError):
        guard.limits(memory, tasks, seconds)


@pytest.mark.parametrize("command", [[], ["python3"], ["-H"], ["/bin/true", "\0"],
                                      ["/bin/true", "x" * 65537]])
def test_invalid_command_refused(guard, command):
    with pytest.raises(guard.SafetyError):
        guard.command_arguments(command)


def test_service_argv_has_all_bounds_and_never_interpolates_command(guard, tmp_path):
    launch = record(guard, tmp_path)
    argv = guard.service_command(launch, tmp_path)
    assert argv[0] == "/usr/bin/systemd-run"
    assert "--user" in argv and "--wait" in argv and "--pipe" in argv
    assert "--scope" not in argv and "--shell" not in argv
    assert "--expand-environment=no" in argv
    assert "--unit=" + UNIT in argv and "--slice=aterm-tests.slice" in argv
    for item in ("MemoryMax=1073741824", "MemorySwapMax=0", "TasksMax=128", "RuntimeMaxSec=300s",
                 "KillMode=control-group", "OOMPolicy=kill", "TimeoutStopSec=3s", "Restart=no"):
        assert "--property=" + item in argv
    assert argv[argv.index("--") + 1:][:2] == ["/usr/bin/python3", "-I"]
    assert not any("$HOME" in item or "print(" in item for item in argv)


def test_verify_uses_actual_kernel_files_and_manager_timespans(guard, service):
    launch, state, proc, cgroups, values = service
    proof = guard.verify_service(launch, proc=proc, cgroups=cgroups)
    assert proof["cgroup"] == GROUP
    assert proof["kernel_limits"] == {"memory.max": 1024**3, "pids.max": 128}
    assert guard.duration_us("1min 30s") == 90000000


@pytest.mark.parametrize("key,value", [("RuntimeMaxUSec", "infinity"), ("RuntimeMaxUSec", "6min"),
                                       ("TimeoutStopUSec", "4s"), ("MainPID", "1"),
                                       ("ControlGroup", ORIGIN), ("Slice", "app.slice"),
                                       ("KillMode", "process"), ("OOMPolicy", "continue"),
                                       ("SendSIGKILL", "no"), ("Transient", "no"),
                                       ("Description", "foreign"), ("Restart", "always"),
                                       ("Type", "simple"), ("InvocationID", ""),
                                       ("Id", "foreign.service"), ("LoadState", "not-found")])
def test_unproven_manager_bounds_or_ownership_refuse(guard, service, key, value):
    launch, state, proc, cgroups, values = service
    values[key] = value
    with pytest.raises(guard.SafetyError):
        guard.verify_service(launch, proc=proc, cgroups=cgroups)


@pytest.mark.parametrize("filename,value", [("memory.max", "max"), ("memory.max", str(2 * 1024**3)),
                                            ("pids.max", "max"), ("pids.max", "129"),
                                            ("memory.swap.max", "1"), ("memory.oom.group", "0")])
def test_missing_or_ineffective_kernel_limits_refuse(guard, service, filename, value):
    launch, state, proc, cgroups, values = service
    (cgroups / GROUP.removeprefix("/") / filename).write_text(value)
    with pytest.raises(guard.SafetyError):
        guard.verify_service(launch, proc=proc, cgroups=cgroups)


@pytest.mark.parametrize("group,origin", [(ORIGIN, ORIGIN), (GROUP, "/"),
                                          (GROUP, GROUP), (GROUP + "/child", ORIGIN),
                                          (ORIGIN + "/aterm-tests.slice/" + UNIT, ORIGIN),
                                          ("/tmux-spawn-other.scope/aterm-tests.slice/" + UNIT, ORIGIN)])
def test_inside_or_unexpected_cgroup_refuses(guard, group, origin):
    with pytest.raises(guard.SafetyError):
        guard.placement(group, origin, UNIT)


def test_symlink_kernel_limit_is_not_followed(guard, service, tmp_path):
    launch, state, proc, cgroups, values = service
    target = tmp_path / "foreign"
    target.write_text(str(1024**3))
    path = cgroups / GROUP.removeprefix("/") / "memory.max"
    path.unlink()
    path.symlink_to(target)
    with pytest.raises(OSError):
        guard.verify_service(launch, proc=proc, cgroups=cgroups)


@pytest.mark.parametrize("phase", ["success", "unverified", "revoked", "reused-guard", "signal"])
def test_worker_never_forks_before_proof_and_current_permit(guard, service, monkeypatch, phase):
    launch, state, proc, cgroups, values = service
    directory = guard.private_directory(state)
    guard.save_record(directory, "launch.json", launch)
    os.close(directory)
    original_verify = guard.verify_service
    original_identity = guard.process_identity
    monkeypatch.setattr(guard, "process_identity", lambda pid, _proc=None: original_identity(pid, proc))
    events = []

    def verify(record):
        events.append("verify")
        proof = original_verify(record, proc=proc, cgroups=cgroups)
        if phase == "unverified":
            raise guard.SafetyError("no limits")
        if phase == "revoked":
            (state / "launch.json").unlink()
        if phase == "reused-guard":
            proc_identity(proc, launch["guard_pid"], 101, ORIGIN)
        return proof

    class Workload:
        def __init__(self, command, **kwargs):
            events.append("workload")
            assert command == launch["command"]
            assert kwargs["env"] == launch["environment"]
            assert kwargs["stdin"] is subprocess.DEVNULL

        def wait(self):
            return -15 if phase == "signal" else 23

    monkeypatch.setattr(guard, "verify_service", verify)
    monkeypatch.setattr(subprocess, "Popen", Workload)
    if phase in ("success", "signal"):
        assert guard.worker(state, NONCE) == (143 if phase == "signal" else 23)
        assert events == ["verify", "workload"]
        result = json.loads((state / "result.json").read_bytes())
        assert result["returncode"] == (-15 if phase == "signal" else 23)
    else:
        with pytest.raises((OSError, guard.SafetyError)):
            guard.worker(state, NONCE)
        assert events == ["verify"]


@pytest.mark.parametrize("kind", ["public-file", "linked-file", "symlink", "public-directory", "nonce"])
def test_unsafe_launch_records_refuse_before_work(guard, tmp_path, monkeypatch, kind):
    state = tmp_path / "launch"
    state.mkdir(mode=0o700)
    launch = record(guard, state)
    directory = guard.private_directory(state)
    guard.save_record(directory, "launch.json", launch)
    os.close(directory)
    if kind == "public-file":
        (state / "launch.json").chmod(0o644)
    elif kind == "public-directory":
        state.chmod(0o755)
    elif kind == "linked-file":
        os.link(state / "launch.json", tmp_path / "foreign-link")
    elif kind == "symlink":
        (state / "launch.json").rename(tmp_path / "foreign-file")
        (state / "launch.json").symlink_to(tmp_path / "foreign-file")
    monkeypatch.setattr(guard, "verify_service", lambda *a, **k: pytest.fail("proof reached"))
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("workload started"))
    with pytest.raises((OSError, guard.SafetyError)):
        guard.worker(state, "b" * 32 if kind == "nonce" else NONCE)


def test_clean_environment_has_private_paths_and_no_tmux_or_manager_env(guard, tmp_path, monkeypatch):
    monkeypatch.setenv("TMUX", "/owner/socket,1,2")
    monkeypatch.setenv("HOME", "/owner/home")
    monkeypatch.setenv("LD_PRELOAD", "/owner/inject.so")
    monkeypatch.setenv("DISPLAY", ":private")
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/owner/bus")
    state = tmp_path / "launch"
    state.mkdir(mode=0o700)
    environment = guard.workload_environment(state, ["DISPLAY"])
    assert environment["DISPLAY"] == ":private"
    assert environment["HOME"] == str(state / "home")
    assert environment["ATERM_NO_SCOPE"] == "1"
    assert environment["ATERM_TELEMETRY_RUNTIME"] == str(state / "runtime")
    assert not {"TMUX", "LD_PRELOAD", "DBUS_SESSION_BUS_ADDRESS"} & environment.keys()
    for key in ("HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_RUNTIME_DIR", "TMUX_TMPDIR"):
        assert Path(environment[key]).stat().st_mode & 0o777 == 0o700


def test_inheriting_a_private_compositor_runtime_cannot_redirect_app_registration(guard, tmp_path, monkeypatch):
    state = tmp_path / "launch"
    state.mkdir(mode=0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/private/compositor")
    monkeypatch.setenv("ATERM_TELEMETRY_RUNTIME", "/unrelated/registration")
    monkeypatch.setenv("GDK_BACKEND", "wayland")
    environment = guard.workload_environment(state, ["XDG_RUNTIME_DIR", "GDK_BACKEND"])
    assert environment["XDG_RUNTIME_DIR"] == "/private/compositor"
    assert environment["GDK_BACKEND"] == "wayland"
    assert environment["ATERM_TELEMETRY_RUNTIME"] == str(state / "runtime")


@pytest.mark.parametrize("active", ["failed", "active", "foreign", "populated"])
def test_cleanup_targets_only_positively_owned_exact_service(guard, tmp_path, monkeypatch, active):
    launch = record(guard, tmp_path)
    calls = []
    values = properties(launch, active="active" if active == "active" else "failed")
    values["Result"] = "oom-kill"
    if active == "foreign":
        values["Description"] = "other owner"

    def query(unit, **kwargs):
        calls.append(("show", unit))
        assert unit == UNIT
        return dict(values)

    def capture(command, **kwargs):
        calls.append(tuple(command))
        assert command[-2:] == ["--", UNIT]
        if "stop" in command:
            values["ActiveState"] = "inactive"
        return 0, ""

    monkeypatch.setattr(guard, "query_unit", query)
    monkeypatch.setattr(guard, "capture", capture)
    monkeypatch.setattr(guard, "empty_group", lambda group: active != "populated")
    if active in ("foreign", "populated"):
        with pytest.raises(guard.SafetyError):
            guard.finish_service(launch)
        assert all(call[0] == "show" for call in calls)
    else:
        assert guard.finish_service(launch)["Result"] == "oom-kill"
        assert any(("stop" if active == "active" else "reset-failed") in call for call in calls)
    assert not any("aterm-tests.slice" == arg or ORIGIN == arg for call in calls for arg in call)


@pytest.mark.parametrize("outcome", ["success", "exit", "signal", "no-result", "interrupt", "timeout",
                                     "cleanup-fail", "service-fail", "cancel-absent"])
def test_controller_exit_status_and_late_start_revocation(guard, tmp_path, monkeypatch, capsys, outcome):
    state = tmp_path / "private-launch"

    def mkdtemp(**kwargs):
        assert kwargs["dir"] == "/tmp"
        state.mkdir(mode=0o700)
        return str(state)

    monkeypatch.setattr(guard.tempfile, "mkdtemp", mkdtemp)
    monkeypatch.setattr(guard, "process_identity", lambda *a, **k: (100, ORIGIN))
    monkeypatch.setattr(guard, "read_file", lambda *a, **k: "cpu memory pids")
    monkeypatch.setattr(guard, "query_unit", lambda unit, **kwargs: missing(unit))
    clock = [0.0]
    monkeypatch.setattr(guard.time, "monotonic", lambda: clock[0])
    submitted = []

    class Launcher:
        def __init__(self, command, **kwargs):
            assert command[0] == "/usr/bin/systemd-run"
            assert kwargs["env"]["DBUS_SESSION_BUS_ADDRESS"].startswith("unix:path=/run/user/")
            self.returncode = None
            directory = guard.private_directory(state)
            launch = guard.load_record(directory, "launch.json")
            submitted.append(launch)
            if outcome not in ("no-result", "interrupt", "timeout", "cancel-absent"):
                raw = {"exit": 17, "signal": -15}.get(outcome, 0)
                guard.save_record(directory, "result.json", {"version": 1, "unit": launch["unit"],
                                                            "returncode": raw})
            os.close(directory)

        def wait(self, timeout):
            if self.returncode is not None:
                return self.returncode
            if outcome in ("interrupt", "cancel-absent"):
                signal.getsignal(signal.SIGINT)(signal.SIGINT, None)
                raise subprocess.TimeoutExpired("fake-client", timeout)
            if outcome == "timeout":
                clock[0] = 10000
                raise subprocess.TimeoutExpired("fake-client", timeout)
            self.returncode = {"exit": 17, "signal": 143, "service-fail": 1}.get(outcome, 0)
            return self.returncode

        def poll(self):
            return self.returncode

        def kill(self):
            assert not (state / "launch.json").exists()  # Revocation precedes client/manager cleanup.
            self.returncode = -9

    def finish(launch):
        assert launch == submitted[0]
        assert not (state / "launch.json").exists()
        if outcome == "cleanup-fail":
            raise guard.SafetyError("manager unavailable")
        if outcome == "cancel-absent":
            return {"Result": "unknown: unit not found at snapshot"}
        return {"Result": "oom-kill" if outcome == "service-fail" else "success"}

    monkeypatch.setattr(subprocess, "Popen", Launcher)
    monkeypatch.setattr(guard, "finish_service", finish)
    code = guard.run(["/usr/bin/python3", "-m", "pytest"], guard.limits(1024, 128, 300), [])
    assert code == {"success": 0, "exit": 17, "signal": 143, "no-result": 125,
                    "interrupt": 130, "timeout": 124, "cleanup-fail": 125, "service-fail": 1,
                    "cancel-absent": 125}[outcome]
    assert not state.exists()
    summary = json.loads(capsys.readouterr().err)
    assert summary["cleanup_verified"] == (outcome not in ("cleanup-fail", "cancel-absent"))
    assert "command" not in summary and "environment" not in summary


def test_existing_unit_refuses_without_launching(guard, monkeypatch):
    monkeypatch.setattr(guard, "process_identity", lambda *a, **k: (100, ORIGIN))
    monkeypatch.setattr(guard, "read_file", lambda *a, **k: "memory pids")
    monkeypatch.setattr(guard, "query_unit", lambda unit, **kwargs: {"LoadState": "loaded"})
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("process started"))
    with pytest.raises(guard.SafetyError):
        guard.run(["/usr/bin/true"], guard.limits(1024, 128, 300), [])


def test_nonempty_test_artifacts_are_retained_without_a_recursive_walk(guard, tmp_path, monkeypatch):
    state = tmp_path / "private-launch"
    state.mkdir(mode=0o700)
    (state / "home").mkdir(mode=0o700)
    (state / "home" / "test-file").write_text("private artifact")
    directory = guard.private_directory(state)
    guard.save_record(directory, "launch.json", {"not": "printed"})
    monkeypatch.setattr(Path, "rglob", lambda *a, **k: pytest.fail("recursive walk"))
    try:
        assert guard.remove_launch_state(directory, state) == str(state)
    finally:
        os.close(directory)
    assert not (state / "launch.json").exists()
    assert (state / "home" / "test-file").read_text() == "private artifact"


def test_no_cgroup_v2_or_manager_means_no_launcher_fallback(guard, monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: pytest.fail("process started"))
    monkeypatch.setattr(guard, "process_identity", lambda *a, **k: (_ for _ in ()).throw(guard.SafetyError("no v2")))
    assert guard.main(["--", "/usr/bin/true"]) == 125


def test_invalid_record_types_fail_closed(guard, tmp_path):
    launch = record(guard, tmp_path)
    launch["origin"] = 123
    with pytest.raises(guard.SafetyError):
        guard.validate_record(launch, NONCE)


def test_cleanup_rejects_non_guard_identity_before_query(guard, tmp_path, monkeypatch):
    launch = record(guard, tmp_path)
    launch["unit"] = "owner.service"
    monkeypatch.setattr(guard, "query_unit", lambda *a, **k: pytest.fail("owner unit queried"))
    with pytest.raises(guard.SafetyError):
        guard.finish_service(launch)


def test_isolated_worker_imports_helper_and_refuses_public_state_without_manager(guard, tmp_path):
    state = tmp_path / "public-state"
    state.mkdir(mode=0o755)
    state.chmod(0o755)
    completed = subprocess.run(["/usr/bin/python3", "-I", str(OPS / "test_guard.py"),
                                "--worker", str(state), NONCE], stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=3)
    assert completed.returncode == 125
    assert completed.stdout == ""
    assert "no inline fallback" in completed.stderr
    assert "Traceback" not in completed.stderr
