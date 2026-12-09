"""Outer replay controller uses recording Docker and private files only."""

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[2]
ACCEPTANCE = ROOT / "tests/acceptance"
SHA = "a" * 40
IMAGE = "sha256:" + "b" * 64
CID = "c" * 64
NONCE = "d" * 32
SCOPE = "aterm-accept-12345678-1234-1234-1234-123456789abc.scope"


@pytest.fixture
def ci(monkeypatch):
    monkeypatch.syspath_prepend(str(ACCEPTANCE))
    spec = importlib.util.spec_from_file_location("new_core_replay_ci", ACCEPTANCE / "core_replay_ci.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def plan(monkeypatch):
    monkeypatch.syspath_prepend(str(ACCEPTANCE / "core_replay"))
    for name in ("common", "catalog", "safety"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    spec = importlib.util.spec_from_file_location("pure_replay_catalog", ACCEPTANCE / "core_replay/catalog.py")
    catalog = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(catalog)
    return {"rows": catalog.rules(), "jobs": {backend: [job._asdict() for job in catalog.jobs(backend)] for backend in ("x11", "wayland")}}


def options(tmp_path, **changes):
    bundle = tmp_path / "full-history.bundle"
    bundle.write_bytes(b"private fake full Git history")
    value = dict(image=IMAGE, bundle=bundle, revision=SHA, version="1.3.0", output=tmp_path / "new-evidence",
                 job=["normal-launch"], backend=[], skip_extra_packages=False, gate=False)
    value.update(changes)
    return argparse.Namespace(**value)


def details(nonce):
    return {"Id": CID, "Image": IMAGE, "Config": {"Labels": {"io.aterm.core-regression": nonce}},
            "HostConfig": {"Memory": 2 * 1024**3, "MemorySwap": 2 * 1024**3, "NanoCpus": 2 * 10**9,
                           "PidsLimit": 512, "CgroupnsMode": "private", "Privileged": False,
                           "Binds": [], "NetworkMode": "bridge"}, "Mounts": [],
            "NetworkSettings": {"Networks": {"bridge": {}}}}


def evidence(root, ci, plan, nonce, attempted, *, failed=False, final=True):
    root.mkdir(parents=True, exist_ok=True)
    (root / "candidate.json").write_text(json.dumps({"candidate": SHA, "package_version": "1.3.0", "nonce": nonce, "checkout": ci.SOURCE}))
    rows = [{"id": row, "display": display, "result": "not-run", "commit": SHA, "version": "1.3.0"}
            for row in plan["rows"] for display in ("X11", "Wayland")]
    (root / "candidate-matrix.json").write_text(json.dumps(rows))
    normal = {backend: "not-run" for backend in ("x11", "wayland")}
    for backend, name in attempted:
        offered = next(job for job in plan["jobs"][backend] if job["name"] == name)
        directory = root / "receipts" / backend / name
        directory.mkdir(parents=True)
        attempt = (backend + "-" + name).encode().hex()
        status = "not-run" if offered.get("blocked") else "failed" if failed and backend == "x11" else "complete"
        receipt = {"candidate": SHA, "version": "1.3.0", "nonce": nonce, "backend": backend, "job": name,
                   "attempt": attempt, "status": status, "exit": 0 if status == "complete" else 1,
                   "driver_log": str((directory / "driver.log").relative_to(root)), "artifacts": {}}
        if status == "complete":
            driver = [
                {"core_replay_scope": 1, "attempt": attempt, "unit": SCOPE, "candidate": SHA, "nonce": nonce},
                {"core_replay_cleanup": 1, "attempt": attempt, "unit": SCOPE, "candidate": SHA, "version": "1.3.0", "nonce": nonce,
                 "empty": True, "verified": True, "scope_failed": False, "scope_result": "success", "launcher_settled": True}]
            (directory / "driver.log").write_text("\n".join(json.dumps(value) for value in driver) + "\n")
            for relative in offered["logs"]:
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                records = [{"core_replay_observation": 1, "candidate": SHA, "version": "1.3.0", "backend": backend,
                            "actual_display": "GdkX11Display" if backend == "x11" else "GdkWaylandDisplay", "source": ci.SOURCE,
                            "job": name, "attempt": attempt, "scope": SCOPE}]
                if name == "normal-launch":
                    records += [{"check": "normal.launcher-mapped", "pass": True, "kind": kind,
                                 "windows": [{"pid": 123, "id": "private-window"}], "api_activation_used": False,
                                 "alive_only_accepted": False} for kind in ("module", "source-bin")]
                path.write_text("\n".join(json.dumps(value) for value in records) + "\n")
            paths = [directory / "driver.log", *(root / value for value in offered["logs"])]
            if offered["unit"]:
                xml = directory / "pytest.xml"
                xml.write_text('<testsuites><testsuite tests="1" errors="0" failures="0" skipped="0"><testcase name="private_test"/></testsuite></testsuites>')
                receipt["junit"] = str(xml.relative_to(root))
                paths.append(xml)
            receipt["artifacts"] = {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
        (directory / "receipt.json").write_text(json.dumps(receipt))
        if name == "normal-launch" and final:
            normal[backend] = "pass" if status == "complete" else "fail"
    (root / "normal-launcher.json").write_text(json.dumps({"candidate": SHA, "version": "1.3.0", "results": normal, "alive_only_or_api_mapping_accepted": False}))


def test_selection_and_candidate_catalog_are_exact(ci, plan, tmp_path):
    assert len(ci.JOBS) == 36
    for backend in ("x11", "wayland"):
        assert set(ci.JOBS) == {job["name"] for job in plan["jobs"][backend]}
    backends, jobs = ci.selection(options(tmp_path, job=[], backend=[]))
    assert backends == ["x11", "wayland"] and len(jobs) == 36 and jobs[0] == "normal-launch"
    assert ci.selection(options(tmp_path, job=["workspace", "workspace"], backend=["wayland"])) == (["wayland"], ["normal-launch", "workspace"])


def test_user_and_setup_commands_are_bounded_and_literal(ci):
    for mode in ("extra", "layout"):
        command = ci.root_setup(mode, NONCE, SHA)
        assert "--system" in command and "--scope" not in command
        for setting in ("MemoryMax=1792M", "MemorySwapMax=0", "TasksMax=448", "RuntimeMaxSec=600"):
            assert "--property=" + setting in command
    command = ci.replay_command(NONCE, ["run", "--output", ci.REPLAY, "wayland", "--job", "normal-launch"])
    assert "--unit=aterm-core-replay-" + NONCE + ".service" in command
    for setting in ("User=12345", "Group=12345", "WorkingDirectory=" + ci.SOURCE,
                    "MemoryMax=1792M", "MemorySwapMax=0", "TasksMax=448", "RuntimeMaxSec=900", "OOMPolicy=kill"):
        assert "--property=" + setting in command
    assert "--expand-environment=no" in command
    assert len(ci.SETUP_WORKER.encode()) <= 1024**2
    compile(ci.SETUP_WORKER, "private-setup.py", "exec")
    assert ci.SETUP_WORKER.index("helper.fixture_guard") < ci.SETUP_WORKER.index('subprocess.run(["apt-get"')


@pytest.mark.parametrize("mode", ["success", "gate-open", "job-failed", "job-timeout", "copy-timeout", "foreign-cleanup", "prepare-failed", "bad-caps", "unit-unsettled", "missing-matrix"])
def test_recording_docker_lifecycle_failures_and_exact_cleanup(ci, plan, tmp_path, monkeypatch, mode):
    args = options(tmp_path, gate=mode == "gate-open")
    calls, attempted, assembly = [], [], []
    container = details("")
    nonce = [None]
    clock = [0]
    ci_time = SimpleNamespace(monotonic=lambda: clock[0], sleep=lambda seconds: clock.__setitem__(0, clock[0] + 20))
    monkeypatch.setattr(ci, "time", ci_time)

    def run(command, **kwargs):
        assert command[0] == "docker"
        assert kwargs["env"]["DOCKER_HOST"] == "unix:///var/run/docker.sock"
        assert kwargs["env"]["HOME"] == str(args.output)
        calls.append(command)
        code, response = 0, b""
        if command[1:3] == ["image", "inspect"]:
            response = json.dumps([{"Id": IMAGE}]).encode()
        elif command[1] == "create":
            nonce[0] = command[command.index("--label") + 1].split("=", 1)[1]
            container["Config"]["Labels"][ci.safe.LABEL] = nonce[0]
            Path(command[command.index("--cidfile") + 1]).write_text(CID + "\n")
        elif command[1] == "inspect":
            if mode == "foreign-cleanup" and attempted:
                container["Config"]["Labels"][ci.safe.LABEL] = "foreign"
            if mode == "bad-caps":
                container["HostConfig"]["Memory"] = 0
            response = json.dumps([container]).encode()
        elif command[1:3] == ["network", "disconnect"]:
            container["NetworkSettings"]["Networks"] = {}
        elif command[1] == "exec" and "--prepare" in command and mode == "prepare-failed":
            code = 1
        elif command[1] == "exec" and "systemctl" in command and "show" in command:
            unit = "aterm-core-replay-" + nonce[0] + ".service"
            response = f"Id={unit}\nLoadState=not-found\nActiveState=inactive\nControlGroup=\nJob=\n".encode()
            if mode == "unit-unsettled" and attempted:
                response = f"Id={unit}\nLoadState=loaded\nActiveState=active\nControlGroup=/system.slice/{unit}\nJob=\n".encode()
        elif command[1] == "exec" and ci.SCRIPT in command:
            assert container["NetworkSettings"]["Networks"] == {}
            operation = command[command.index(ci.SCRIPT) + 1:]
            if operation[0] == "plan":
                response = json.dumps(plan).encode()
            elif operation[0] == "run":
                backend = operation[3]
                name = operation[-1]
                attempted.append((backend, name))
                if mode == "job-timeout":
                    raise subprocess.TimeoutExpired("recording-Docker", 960)
                if mode == "job-failed" and backend == "x11":
                    code = 1
            elif operation[0] == "assemble":
                assembly.append(operation)
                code = 1 if "--gate" in operation or (attempted and mode == "job-failed") else 0
        elif command[1] == "cp" and command[2].startswith(CID + ":"):
            if mode == "copy-timeout":
                raise subprocess.TimeoutExpired("recording-copy", 90)
            copied = Path(command[3])
            if assembly:
                final = len(assembly) > 1
                evidence(copied / "replay", ci, plan, nonce[0], attempted,
                         failed=mode in ("job-failed", "job-timeout"), final=final)
                if mode == "missing-matrix":
                    (copied / "replay/candidate-matrix.json").unlink()
        if kwargs.get("preexec_fn"):
            assert kwargs["preexec_fn"] is ci.capture_file_limit  # Never execute it in the fake manager.
        kwargs["stdout"].write(response)
        return subprocess.CompletedProcess(command, code)

    monkeypatch.setattr(ci.subprocess, "run", run)
    code = ci.execute(args)
    assert code == (0 if mode == "success" else 1)
    result = json.loads((args.output / "result.json").read_bytes())
    assert result["release_ready"] is False
    assert "passed" not in result
    if mode in ("success", "gate-open"):
        assert result["execution_succeeded"] is True
        assert result["evidence"]["matrix_rows"] == 196
        assert result["evidence"]["row_results"]["not-run"] == 196
    removals = [command for command in calls if command[1] == "rm"]
    assert removals == ([] if mode == "foreign-cleanup" else [["docker", "rm", "--force", CID]])
    assert not any("build" in command or "pull" in command or "--mount" in command for command in calls)
    if mode == "job-timeout":
        assert len(attempted) == 1 and len(assembly) == 1  # No nonce-unit reuse after an unsettled timeout.
        assert len(json.loads((args.output / "container/replay/candidate-matrix.json").read_bytes())) == 196
    if mode == "unit-unsettled":
        assert len(attempted) == 1


@pytest.mark.parametrize("change", ["wrong-version", "manual-pass", "milestone-pass", "scope-oom", "scope-unverified", "absent-unsettled", "changed-log", "api-mapping", "one-launcher"])
def test_outer_receipt_refusals_do_not_promote_partial_or_old_evidence(ci, plan, tmp_path, change):
    evidence(tmp_path, ci, plan, NONCE, [("x11", "normal-launch")])
    receipt_path = tmp_path / "receipts/x11/normal-launch/receipt.json"
    receipt = json.loads(receipt_path.read_bytes())
    if change == "wrong-version":
        receipt["version"] = "1.2.0"
    elif change in ("manual-pass", "milestone-pass"):
        path = tmp_path / "candidate-matrix.json"
        values = json.loads(path.read_bytes())
        row_id = "C-01" if change == "manual-pass" else "019/WM-01"
        next(value for value in values if value["id"] == row_id)["result"] = "pass"
        path.write_text(json.dumps(values))
    else:
        relative = receipt["driver_log"] if change.startswith("scope-") or change == "absent-unsettled" else "newer/x11-normal-launch.log"
        path = tmp_path / relative
        records = [json.loads(line) for line in path.read_text().splitlines()]
        if change == "scope-oom":
            records[-1].update(scope_failed=True, scope_result="oom-kill")
        elif change == "scope-unverified":
            records[-1]["verified"] = False
        elif change == "absent-unsettled":
            records[-1].update(scope_result="unknown: unit absent", unit_absent=True, launcher_settled=False)
        elif change == "api-mapping":
            records[-1]["api_activation_used"] = True
        elif change == "one-launcher":
            records.pop()
        path.write_text("\n".join(json.dumps(value) for value in records) + "\n")
        if change == "changed-log":
            path.write_text(path.read_text() + "changed after receipt\n")
        else:
            receipt["artifacts"][relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    receipt_path.write_text(json.dumps(receipt))
    with pytest.raises(ci.safe.FixtureError):
        ci.copied_evidence(tmp_path, NONCE, SHA, "1.3.0", plan, ["x11"], ["normal-launch"])


def test_bad_pins_and_foreign_output_refuse_before_docker(ci, tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("Docker contacted"))
    args = options(tmp_path, image="ubuntu:latest")
    with pytest.raises(ci.safe.FixtureError):
        ci.execute(args)
    args = options(tmp_path, revision="short")
    with pytest.raises(ci.safe.FixtureError):
        ci.execute(args)
    alias = tmp_path / "linked-output"
    alias.symlink_to(tmp_path / "foreign")
    args = options(tmp_path, output=alias)
    with pytest.raises(ci.safe.FixtureError):
        ci.execute(args)


@pytest.mark.parametrize("change", ["duplicate-job", "escaping-log", "missing-rows"])
def test_malformed_candidate_plan_is_refused(ci, plan, change):
    value = json.loads(json.dumps(plan))
    ci.validate_plan(value)
    if change == "duplicate-job":
        value["jobs"]["x11"][-1] = value["jobs"]["x11"][0]
    elif change == "escaping-log":
        value["jobs"]["wayland"][0]["logs"] = ["../../outside.log"]
    else:
        value["rows"].pop("C-01")
    with pytest.raises(ci.safe.FixtureError):
        ci.validate_plan(value)


def test_response_file_limit_is_installed_only_in_client_child(ci, monkeypatch):
    calls = []
    monkeypatch.setattr(ci.resource, "setrlimit", lambda *arguments: calls.append(arguments))
    ci.capture_file_limit()
    assert calls == [(ci.resource.RLIMIT_FSIZE, (2 * 1024**2, 2 * 1024**2))]
