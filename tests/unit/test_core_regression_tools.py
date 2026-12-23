"""Private-file/recording-Docker tests; never invoke a manager, display or tmux."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
from types import SimpleNamespace

import pytest


ACCEPTANCE = Path(__file__).resolve().parents[1] / "acceptance"
REVISION = "a" * 40
IMAGE = "sha256:" + "b" * 64
CID = "c" * 64
NONCE = "d" * 32
CLIPBOARD = "test_clipboard_shortcuts_with_a_real_vte_and_tmux_pane"


@pytest.fixture
def modules():
    loaded = []
    for name in ("core_regression_ci", "core_regression_live"):
        spec = importlib.util.spec_from_file_location(name, ACCEPTANCE / (name + ".py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        loaded.append(module)
    return tuple(loaded)


def summary(ci):
    return {"passed": True, "revision": REVISION, "nonce": NONCE, "displays": {
        backend: {"passed": True, "worker_returncode": 0, "actual_display": actual,
                  "steps": {name: {"passed": True} for name in ci.REQUIRED_STEPS}}
        for backend, actual in (("x11", "GdkX11Display"), ("wayland", "GdkWaylandDisplay"))}}


def junit(path, tag=""):
    path.parent.mkdir(parents=True, exist_ok=True)
    cases = "".join(f'<testcase name="{CLIPBOARD}[tmux-mouse-{mode}]">{tag}</testcase>'
                    for mode in ("off", "on"))
    path.write_text(f'<testsuites><testsuite tests="2">{cases}</testsuite></testsuites>')
    (path.parent / 'mutation.log').write_text('7/7 documented mutations caught\n')


def test_host_refuses_zero_exit_without_complete_mutation_evidence(modules, tmp_path):
    ci, _ = modules
    value = summary(ci)
    for backend in ('x11', 'wayland'):
        junit(tmp_path / backend / 'pytest.xml')
    (tmp_path / 'wayland/mutation.log').write_text('6/7 documented mutations caught\n')
    assert not ci.validate_summary(value, NONCE, REVISION, tmp_path)


@pytest.mark.parametrize("tag", ["<skipped/>", "<failure/>", "<error/>"])
def test_skipped_or_failed_junit_never_passes(modules, tmp_path, tag):
    ci, live = modules
    path = tmp_path / "pytest.xml"
    junit(path, tag)
    with pytest.raises(live.RegressionError):
        live.strict_junit(path)


def test_junit_requires_cases_and_live_clipboard_case(modules, tmp_path):
    ci, live = modules
    path = tmp_path / "pytest.xml"
    for text in ("<testsuites/>", '<testsuites><testsuite><testcase name="other"/></testsuite></testsuites>'):
        path.write_text(text)
        with pytest.raises(live.RegressionError):
            live.strict_junit(path)
    junit(path)
    assert live.strict_junit(path) == {"tests": 2, "skipped": 0, "failures": 0, "errors": 0}


@pytest.mark.parametrize("name", [CLIPBOARD, f"{CLIPBOARD}[tmux-mouse-off]", f"{CLIPBOARD}[tmux-mouse-on]"])
def test_both_validators_reject_missing_clipboard_mouse_mode(modules, tmp_path, name):
    ci, live = modules
    value = summary(ci)
    for backend in ("x11", "wayland"):
        junit(tmp_path / backend / "pytest.xml")
    path = tmp_path / "wayland/pytest.xml"
    path.write_text(f'<testsuites><testsuite tests="1"><testcase name="{name}"/></testsuite></testsuites>')
    with pytest.raises(live.RegressionError):
        live.strict_junit(path)
    assert not ci.validate_summary(value, NONCE, REVISION, tmp_path)


@pytest.mark.parametrize("change", ["missing-display", "wrong-backend", "missing-step", "failed-step", "skip-xml", "wrong-revision"])
def test_host_checks_actual_backend_complete_steps_and_copied_junit(modules, tmp_path, change):
    ci, live = modules
    value = summary(ci)
    for backend in ("x11", "wayland"):
        junit(tmp_path / backend / "pytest.xml")
    assert ci.validate_summary(value, NONCE, REVISION, tmp_path)
    if change == "missing-display":
        del value["displays"]["wayland"]
    elif change == "wrong-backend":
        value["displays"]["wayland"]["actual_display"] = "GdkX11Display"
    elif change == "missing-step":
        del value["displays"]["x11"]["steps"]["mapped_window"]
    elif change == "failed-step":
        value["displays"]["x11"]["steps"]["entrypoint_alive_only"]["passed"] = False
    elif change == "wrong-revision":
        value["revision"] = "f" * 40
    else:
        junit(tmp_path / "wayland/pytest.xml", "<skipped/>")
    assert not ci.validate_summary(value, NONCE, REVISION, tmp_path)


def details(nonce=NONCE):
    return {"Id": CID, "Image": IMAGE, "Config": {"Labels": {"io.aterm.core-regression": nonce}},
            "HostConfig": {"Memory": 2 * 1024**3, "MemorySwap": 2 * 1024**3,
                           "NanoCpus": 2 * 10**9, "PidsLimit": 512, "CgroupnsMode": "private",
                           "Privileged": False, "Binds": [], "NetworkMode": "bridge"},
            "Mounts": [], "NetworkSettings": {"Networks": {"bridge": {}}}}


@pytest.mark.parametrize("change", ["foreign", "bind", "privileged", "memory", "tasks", "image", "host-network"])
def test_wrong_container_boundary_is_refused(modules, change):
    ci, live = modules
    value = details()
    if change == "foreign":
        value["Config"]["Labels"][ci.LABEL] = "foreign"
    elif change == "bind":
        value["Mounts"] = [{"Type": "bind", "Source": "/owner"}]
    elif change == "privileged":
        value["HostConfig"]["Privileged"] = True
    elif change == "memory":
        value["HostConfig"]["Memory"] = 0
    elif change == "tasks":
        value["HostConfig"]["PidsLimit"] = 0
    elif change == "image":
        value["Image"] = "sha256:" + "f" * 64
    else:
        value["HostConfig"]["NetworkMode"] = "host"
    with pytest.raises(ci.FixtureError):
        ci.validate_container(value, CID, NONCE, IMAGE)


def test_command_plans_have_no_build_pull_host_mount_or_unbounded_service(modules, tmp_path):
    ci, live = modules
    argv = ci.create_command(IMAGE, tmp_path / "cid", NONCE)
    assert "--pull=never" in argv and "--network=bridge" in argv
    assert "--memory=2g" in argv and "--memory-swap=2g" in argv and "--pids-limit=512" in argv
    assert "--cpus=2" in argv and "--cgroupns=private" in argv
    assert not any(item in argv for item in ("--privileged", "--volume", "-v", "--mount"))
    for phase, bound in (("prepare", 600), ("root", 900)):
        plan = ci.service_command(phase, NONCE, REVISION)
        assert "--system" in plan and "--scope" not in plan
        for value in ("MemoryMax=1792M", "MemorySwapMax=0", "TasksMax=448", f"RuntimeMaxSec={bound}"):
            assert "--property=" + value in plan


@pytest.mark.parametrize("mode", ["success", "regression", "prepare-fail", "copy-timeout", "foreign-cleanup", "bad-boundary"])
def test_recording_docker_retains_failures_and_cleans_only_exact_owned_cid(modules, tmp_path, monkeypatch, mode):
    ci, live = modules
    bundle = tmp_path / "history.bundle"
    bundle.write_bytes(b"private fake full history bundle")
    output = tmp_path / "evidence"
    calls = []
    container = details()
    nonce = [None]

    def run(command, **kwargs):
        assert command[0] == "docker"
        assert kwargs["env"]["DOCKER_HOST"] == "unix:///var/run/docker.sock"
        assert kwargs["env"]["HOME"] == str(output)
        calls.append(command)
        code, stdout = 0, b""
        if command[1:3] == ["image", "inspect"]:
            stdout = json.dumps([{"Id": IMAGE}]).encode()
        elif command[1] == "create":
            nonce[0] = command[command.index("--label") + 1].split("=", 1)[1]
            container["Config"]["Labels"][ci.LABEL] = nonce[0]
            Path(command[command.index("--cidfile") + 1]).write_text(CID + "\n")
        elif command[1] == "inspect":
            if mode == "foreign-cleanup" and any("--root" in item for item in calls):
                container["Config"]["Labels"][ci.LABEL] = "foreign"
            if mode == "bad-boundary":
                container["HostConfig"]["Memory"] = 0
            stdout = json.dumps([container]).encode()
        elif command[1:3] == ["network", "disconnect"]:
            container["NetworkSettings"]["Networks"] = {}
        elif command[1] == "exec" and "--prepare" in command and mode == "prepare-fail":
            code = 1
        elif command[1] == "exec" and "--root" in command:
            assert container["NetworkSettings"]["Networks"] == {}
            code = 1 if mode == "regression" else 0
        elif command[1] == "cp" and command[2].startswith(CID + ":"):
            if mode == "copy-timeout":
                raise subprocess.TimeoutExpired("recording-docker", 45)
            destination = Path(command[3])
            value = summary(ci)
            value["nonce"] = nonce[0]
            value["passed"] = mode != "regression"
            (destination / "summary.json").write_text(json.dumps(value))
            for backend in ("x11", "wayland"):
                junit(destination / backend / "pytest.xml")
        return subprocess.CompletedProcess(command, code, stdout)

    monkeypatch.setattr(ci.subprocess, "run", run)
    code = ci.execute(argparse.Namespace(image=IMAGE, revision=REVISION, bundle=bundle, output=output))
    assert code == (0 if mode == "success" else 1)
    result = json.loads((output / "result.json").read_bytes())
    assert result["passed"] == (mode == "success")
    removals = [command for command in calls if command[1] == "rm"]
    assert removals == ([] if mode == "foreign-cleanup" else [["docker", "rm", "--force", CID]])
    assert not any("build" in command or "pull" in command for command in calls)
    assert (output / "input.bundle").read_bytes() == bundle.read_bytes()
    ownership = [index for index, command in enumerate(calls) if command[1] == "exec" and "chown" in command]
    preparation = [index for index, command in enumerate(calls) if command[1] == "exec" and "--prepare" in command]
    if preparation:
        assert ownership and ownership[0] < preparation[0]
        assert calls[ownership[0]][3:] == ["chown", "0:0", ci.FIXTURE + "/input.bundle",
                                         ci.FIXTURE + "/fixture.json", ci.FIXTURE + "/core_regression_live.py"]


def test_invalid_inputs_and_symlinks_fail_before_docker(modules, tmp_path, monkeypatch):
    ci, live = modules
    bundle = tmp_path / "history.bundle"
    bundle.write_text("private")
    alias = tmp_path / "alias"
    alias.symlink_to(bundle)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("Docker contacted"))
    with pytest.raises(ci.FixtureError):
        ci.execute(argparse.Namespace(image="ubuntu:latest", revision=REVISION, bundle=bundle, output=tmp_path / "out"))
    with pytest.raises(ci.FixtureError):
        ci.freeze(alias, tmp_path / "copy")
    with pytest.raises(ci.FixtureError):
        ci.literal_path(Path("relative"))


def test_live_entry_refuses_wrong_uid_before_any_manager_or_display_action(modules, monkeypatch):
    ci, live = modules
    monkeypatch.setattr(live.os, "getuid", lambda: 99999)
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("process launched"))
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **k: pytest.fail("manager queried"))
    assert live.main(["--root", "--nonce", NONCE, "--revision", REVISION]) == 1


def test_schema_coverage_requires_every_pin_current_and_correct_display(modules, tmp_path, monkeypatch):
    ci, live = modules
    source = tmp_path / "source"
    path = source / "tests/acceptance/schema_compatibility.py"
    path.parent.mkdir(parents=True)
    old = "e" * 40
    path.write_text("RELEASES = ((\"v0.1.0\", 1, \"" + old + "\"),)\n")
    monkeypatch.setattr(live, "SOURCE", source)
    log = tmp_path / "schema.log"
    rows = [{"source_commit": commit, "target_commit": REVISION, "display": "wayland", "identity": "private pane"}
            for commit in (old, REVISION)]
    log.write_text("\n".join(json.dumps(row) for row in rows))
    assert live.schema_evidence(log, REVISION, "wayland")["rows"] == 2
    rows[-1]["display"] = "x11"
    log.write_text("\n".join(json.dumps(row) for row in rows))
    with pytest.raises(live.RegressionError):
        live.schema_evidence(log, REVISION, "wayland")


@pytest.mark.parametrize("attribute", ['skipped="1"', 'failures="1"', 'errors="1"', 'tests="0"'])
def test_declared_junit_failures_or_inconsistent_counts_cannot_hide_in_xml(modules, tmp_path, attribute):
    ci, live = modules
    path = tmp_path / "pytest.xml"
    tests = "" if attribute.startswith("tests=") else 'tests="1" '
    path.write_text(f'<testsuites><testsuite {tests}{attribute}><testcase name="{CLIPBOARD}"/></testsuite></testsuites>')
    with pytest.raises(live.RegressionError):
        live.strict_junit(path)


@pytest.mark.parametrize("survives", [False, True])
def test_alive_probe_observes_real_entrypoint_child_and_never_claims_mapping(modules, tmp_path, monkeypatch, survives):
    ci, live = modules
    (tmp_path / "x11").mkdir()
    monkeypatch.setattr(live, "EVIDENCE", tmp_path)
    monkeypatch.setattr(live, "fixture_guard", lambda *a, **k: {})
    signals = []
    monkeypatch.setattr(live.os, "killpg", lambda pid, sig: signals.append((pid, sig)))

    class App:
        pid = 424242
        code = None

        def __init__(self, command, **kwargs):
            assert command == ["/usr/bin/python3", "-m", "aterm"]
            assert kwargs["start_new_session"] is True

        def wait(self, timeout):
            if timeout == 8 and survives:
                raise subprocess.TimeoutExpired("private-entrypoint", 8)
            self.code = 0
            return 0

        def poll(self):
            return self.code

    monkeypatch.setattr(subprocess, "Popen", App)
    assert live.entrypoint_probe("x11", NONCE, REVISION) == (0 if survives else 1)
    proof = json.loads((tmp_path / "x11/entrypoint-proof.json").read_bytes())
    assert proof["actual_entrypoint_pid"] == App.pid
    assert proof["mapped_window_proven"] is False
    assert proof["survived_seconds"] == (8 if survives else 0)
    assert bool(signals) == survives


@pytest.mark.parametrize("bad", [None, "init.scope", "unbounded-memory", "external-network", "unbounded-runtime"])
def test_root_guard_proves_actual_placement_limits_and_no_network_without_host_reads(modules, monkeypatch, bad):
    ci, live = modules
    unit = f"aterm-core-root-{NONCE}.service"
    group = "/system.slice/" + ("init.scope" if bad == "init.scope" else unit)
    directory = "/sys/fs/cgroup" + group
    files = {"/proc/1/comm": "systemd\n", "/proc/self/cgroup": "0::" + group + "\n",
             "/etc/os-release": 'ID=ubuntu\nVERSION_ID="24.04"\n',
             directory + "/memory.max": "max" if bad == "unbounded-memory" else str(1792 * 1024**2),
             directory + "/pids.max": "448", directory + "/memory.swap.max": "0",
             directory + "/memory.oom.group": "1"}
    monkeypatch.setattr(live.os, "getuid", lambda: 0)
    monkeypatch.setattr(Path, "is_file", lambda path: str(path) == "/.dockerenv")
    monkeypatch.setattr(Path, "read_text", lambda path, *a, **k: files[str(path)])
    monkeypatch.setattr(Path, "lstat", lambda path: SimpleNamespace(st_mode=stat.S_IFREG | 0o444, st_uid=0))
    monkeypatch.setattr(live, "read_json", lambda *a, **k: {"version": 1, "nonce": NONCE,
        "revision": REVISION, "uid": 12345, "kind": "core-full-regression", "bundle_sha256": "f" * 64})
    monkeypatch.setattr(live.os, "listdir", lambda path: ["lo", "eth0"] if bad == "external-network" else ["lo"])

    def show(command, **kwargs):
        assert command[0] == "systemctl" and command[-2:] == ["--", unit]
        return (f"Id={unit}\nMainPID={os.getpid()}\nRuntimeMaxUSec=" +
                ("infinity" if bad == "unbounded-runtime" else "15min") +
                "\nKillMode=control-group\nSendSIGKILL=yes\nOOMPolicy=kill\n")

    monkeypatch.setattr(subprocess, "check_output", show)
    if bad:
        with pytest.raises(live.RegressionError):
            live.fixture_guard(NONCE, REVISION, "root")
    else:
        proof = live.fixture_guard(NONCE, REVISION, "root")
        assert proof["kernel_limits"] == {"memory.max": 1792 * 1024**2, "pids.max": 448}
        assert proof["runtime_max_us"] == 900 * 10**6
        assert proof["external_network_disconnected"] is True
