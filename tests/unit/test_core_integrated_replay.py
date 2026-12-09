"""Replay tests manipulate private files only; no displays, managers or providers."""

import importlib.util
import ast
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "tests/acceptance/core_replay"
SHA = "a" * 40
NONCE = "b" * 32
ATTEMPT = "c" * 32
SCOPE = "aterm-accept-12345678-1234-1234-1234-123456789abc.scope"


@pytest.fixture
def replay(monkeypatch):
    # Use distinct module names to avoid other acceptance harnesses' common helpers.
    for name in ("common", "catalog", "adapt", "safety"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.syspath_prepend(str(TOOLS))
    spec = importlib.util.spec_from_file_location("core_integrated_replay", TOOLS / "replay.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def metadata(tmp_path):
    return {"candidate": SHA, "package_version": "1.3.0", "nonce": NONCE, "checkout": str(tmp_path / "candidate"), "schema_pins": []}


def fixture_receipt(replay, tmp_path, job_name="workspace", backend="x11"):
    meta = metadata(tmp_path)
    job = next(job for job in replay.jobs(backend) if job.name == job_name)
    driver = tmp_path / "receipts" / backend / job.name / "driver.log"
    driver.parent.mkdir(parents=True)
    driver.write_text("\n".join(json.dumps(row) for row in (
        {"core_replay_scope": 1, "attempt": ATTEMPT, "unit": SCOPE},
        {"core_replay_cleanup": 1, "attempt": ATTEMPT, "unit": SCOPE, "empty": True,
         "candidate": SHA, "version": "1.3.0", "verified": True, "scope_failed": False,
         "scope_result": "success", "launcher_settled": True})) + "\n")
    receipt = {"candidate": SHA, "version": "1.3.0", "nonce": NONCE, "backend": backend, "job": job.name,
               "attempt": ATTEMPT, "exit": 0, "status": "complete", "driver_log": str(driver.relative_to(tmp_path)), "artifacts": {}}
    for relative in job.logs:
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        observation = {"core_replay_observation": 1, "candidate": SHA, "version": "1.3.0", "backend": backend,
                       "actual_display": "GdkX11Display" if backend == "x11" else "GdkWaylandDisplay", "source": meta["checkout"],
                       "job": job.name, "attempt": ATTEMPT, "scope": SCOPE, "script": "private-fake-script", "script_sha256": "d" * 64}
        path.write_text(json.dumps(observation) + "\n")
    receipt["artifacts"] = {str(path.relative_to(tmp_path)): replay.digest(path) for path in (driver, *(tmp_path / relative for relative in job.logs))}
    return meta, job, receipt


def update_receipt_hash(replay, output, receipt, relative):
    receipt["artifacts"][relative] = replay.digest(output / relative)


def test_complete_candidate_plan_matches_authority_with_no_waivers(replay):
    spec = (ROOT / "docs/specification/ATerm_MVP_Specification.md").read_text()
    questions = (ROOT / "tests/acceptance/comprehension.md").read_text()
    expected = set(re.findall(r"^\|\s*([A-F][0-9]+)\s*\|", spec, re.M)) | set(re.findall(r"^## (C-[0-9]+)\b", questions, re.M)) | set(json.loads((ROOT / "tests/acceptance/release-rows.json").read_text()))
    rules = replay.rules()
    assert set(rules) == expected and len(expected) == 98
    assert len(expected - replay.NEW_IDS - replay.MILESTONE_IDS) == 74
    assert len(replay.NEW_IDS) == 12 and len(replay.MILESTONE_IDS) == 12
    assert replay.NEW_IDS.isdisjoint(replay.MILESTONE_IDS)
    for backend in replay.BACKENDS:
        jobs = {job.name: job for job in replay.jobs(backend)}
        for rule in rules.values():
            for source in rule["sources"]:
                assert source["job"] in jobs
                assert source["log"].format(backend=backend) in jobs[source["job"]].logs
        assert jobs["agents"].blocked
        assert jobs["normal-launch"].blocked is None
        for job in jobs.values():
            assert Path(replay.argv_for(Path("/private/replay"), backend, job, {"candidate": SHA})[0]).is_absolute()
    for name in ("C-01", "C-02", "C-03", "C-04", "008/SC-005", "B4", "D8", "008/SC-002", "016/SC-005", "016/SC-006"):
        assert rules[name]["pending_condition"]


def test_materialize_compiles_pinned_source_only_inputs_and_replaces_historical_paths(replay, tmp_path):
    generated = replay.materialize(tmp_path)
    assert len(generated) == 46
    assert not list(tmp_path.rglob("*.log")) and not list(tmp_path.rglob("*.png"))
    assert not list(tmp_path.rglob("owner-signoff.json"))
    assert not (tmp_path / "inherited/agents").exists()
    for relative, digest in generated.items():
        assert replay.digest(tmp_path / relative) == digest
        if relative.endswith(".py"):
            text = (tmp_path / relative).read_text()
            compile(text, relative, "exec")
            assert "/tmp/at-sec13-rows" not in text
            assert "/tmp/at59-grid-reflow" not in text
            assert "/tmp/aterm-release-baseline" not in text
            assert "/home/dev/" not in text
    assert "ATERM_REPLAY_OBSERVER" in (tmp_path / "inherited/workspace/run.py").read_text()
    assert "source = REPO" in (tmp_path / "switcher-contract/run.py").read_text()
    assert "packed.extractall" not in (tmp_path / "switcher-contract/run.py").read_text()
    assert '"normal-launch"' in (tmp_path / "newer/run.py").read_text()


@pytest.mark.parametrize("backend", ["x11", "wayland"])
@pytest.mark.parametrize("job", ["containment", "normal-launch"])
def test_only_containment_parent_uses_fixture_manager_bus(replay, tmp_path, monkeypatch, backend, job):
    replay.materialize(tmp_path)
    driver = ast.parse((tmp_path / "newer/run.py").read_text())
    function = next(node for node in ast.walk(driver) if isinstance(node, ast.FunctionDef) and node.name == "run")
    gui_env = {"XDG_RUNTIME_DIR": "/tmp/private-gui/r", "DBUS_SESSION_BUS_ADDRESS": "private-gui-bus",
               "WAYLAND_DISPLAY": "wayland-1"}
    original = dict(gui_env)
    prefix = ["private-display", "dbus-run-session", "--"]
    calls = []

    def capture(argv, **kwargs):
        calls.append((argv, kwargs["env"]))
        kwargs["stdout"].write("private fixture output\n")
        return SimpleNamespace(check_returncode=lambda: None)

    monkeypatch.setenv("ATERM_REPLAY_OBSERVER", "/candidate/observe.py")
    namespace = {"prefix": prefix, "env": gui_env, "backend": backend, "job": job,
                 "Path": Path, "os": __import__("os"), "evidence": tmp_path,
                 "subprocess": SimpleNamespace(run=capture, STDOUT=-2)}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "generated-run", "exec"), namespace)
    namespace["run"](["/candidate/probe.py"], "private.log")
    argv, environment = calls[0]
    assert gui_env == original
    assert argv[-4:] == ["/usr/bin/python3", "/candidate/observe.py", "--", "/candidate/probe.py"]
    if job == "containment":
        assert "dbus-run-session" not in argv
        assert environment["DBUS_SESSION_BUS_ADDRESS"] == "unix:path=/run/user/12345/bus"
        assert environment["XDG_RUNTIME_DIR"] == "/run/user/12345"
        assert environment["WAYLAND_DISPLAY"] == ("/tmp/private-gui/r/wayland-1" if backend == "wayland" else "wayland-1")
        assert (argv[0] == "xvfb-run") == (backend == "x11")
    else:
        assert argv[:len(prefix)] == prefix and environment == original


@pytest.mark.parametrize("field,value", [("candidate", "e" * 40), ("version", "1.2.0"), ("backend", "wayland"), ("nonce", "f" * 32), ("exit", 1), ("status", "not-run")])
def test_wrong_old_or_failed_receipt_never_promotes(replay, tmp_path, field, value):
    meta, job, receipt = fixture_receipt(replay, tmp_path)
    receipt[field] = value
    with pytest.raises(replay.SafetyError):
        replay.validate_execution(tmp_path, "x11", job, meta, receipt)


@pytest.mark.parametrize("change", ["no-cleanup", "wrong-attempt", "nonempty", "fake-breadcrumb", "wrong-display", "wrong-source", "failed-check", "changed-log", "unverified-cleanup", "scope-oom", "unknown-result"])
def test_actual_script_identity_scope_cleanup_and_hashes_are_required(replay, tmp_path, change):
    meta, job, receipt = fixture_receipt(replay, tmp_path)
    replay.validate_execution(tmp_path, "x11", job, meta, receipt)
    if change in ("no-cleanup", "wrong-attempt", "nonempty", "fake-breadcrumb", "unverified-cleanup", "scope-oom", "unknown-result"):
        path = tmp_path / receipt["driver_log"]
        values = [json.loads(line) for line in path.read_text().splitlines()]
        if change == "no-cleanup":
            values.pop()
        elif change == "wrong-attempt":
            values[-1]["attempt"] = "x"
        elif change == "nonempty":
            values[-1]["empty"] = False
        elif change == "unverified-cleanup":
            values[-1]["verified"] = False
        elif change == "scope-oom":
            values[-1]["scope_failed"] = True
            values[-1]["scope_result"] = "oom-kill"
        elif change == "unknown-result":
            values[-1]["scope_result"] = "unknown"
        else:
            values.pop()
        path.write_text("\n".join(json.dumps(value) for value in values) + "\n" + ("Verified empty test scope aterm-accept-forged\n" if change == "fake-breadcrumb" else ""))
        update_receipt_hash(replay, tmp_path, receipt, receipt["driver_log"])
    else:
        relative = job.logs[0]
        path = tmp_path / relative
        value = json.loads(path.read_text())
        if change == "wrong-display":
            value["actual_display"] = "GdkX11Display-but-environment-says-Wayland"
        elif change == "wrong-source":
            value["source"] = "/old/1.2/source"
        path.write_text(json.dumps(value) + "\n" + ('{"check":"private.failed","pass":false}\n' if change == "failed-check" else ""))
        if change != "changed-log":
            update_receipt_hash(replay, tmp_path, receipt, relative)
        else:
            path.write_text(path.read_text() + "modified after receipt\n")
    with pytest.raises(replay.SafetyError):
        replay.validate_execution(tmp_path, "x11", job, meta, receipt)


def test_missing_required_check_cannot_become_blanket_job_pass(replay, tmp_path):
    meta, job, receipt = fixture_receipt(replay, tmp_path, "clipboard")
    replay.save_json(tmp_path / "receipts/x11/clipboard/receipt.json", receipt)
    rule = replay.rules()["D1"]
    assert replay.evaluate(tmp_path, "x11", "D1", rule, meta)[0] == "fail"
    path = tmp_path / job.logs[0]
    path.write_text(path.read_text() + '{"check":"D1","pass":true}\n')
    update_receipt_hash(replay, tmp_path, receipt, job.logs[0])
    replay.save_json(tmp_path / "receipts/x11/clipboard/receipt.json", receipt)
    assert replay.evaluate(tmp_path, "x11", "D1", rule, meta)[0] == "pass"


def test_scripted_comprehension_support_never_becomes_person_answer(replay, tmp_path):
    meta, job, receipt = fixture_receipt(replay, tmp_path, "owner")
    path = tmp_path / job.logs[0]
    rule = replay.rules()["C-02"]
    for name in rule["sources"][0]["checks"]:
        path.write_text(path.read_text() + json.dumps({"check": name, "pass": True}) + "\n")
    update_receipt_hash(replay, tmp_path, receipt, job.logs[0])
    replay.save_json(tmp_path / "receipts/x11/owner/receipt.json", receipt)
    assert replay.evaluate(tmp_path, "x11", "C-02", rule, meta)[0] == "not-run"
    assert replay.evaluate(tmp_path, "x11", "016/SC-006", replay.rules()["016/SC-006"], meta)[0] == "not-run"


def test_assembler_starts_with_196_not_run_and_separate_normal_launcher_gap(replay, tmp_path, monkeypatch, capsys):
    meta = metadata(tmp_path)
    monkeypatch.setattr(replay, "load", lambda output: meta)
    args = type("Arguments", (), {"output": tmp_path, "gate": False})()
    assert replay.assemble(args) == 0
    matrix = replay.load_json(tmp_path / "candidate-matrix.json")
    assert len(matrix) == 196 and {row["result"] for row in matrix} == {"not-run"}
    assert {row["commit"] for row in matrix} == {SHA}
    assert {row["version"] for row in matrix} == {"1.3.0"}
    launcher = replay.load_json(tmp_path / "normal-launcher.json")
    assert launcher["results"] == {"x11": "not-run", "wayland": "not-run"}
    assert json.loads(capsys.readouterr().out)["release_ready"] is False


def test_retained_core_receipts_never_promote_new_workspace_milestones(replay, tmp_path):
    meta, job, receipt = fixture_receipt(replay, tmp_path)
    replay.save_json(tmp_path / "receipts/x11/workspace/receipt.json", receipt)
    replay.validate_execution(tmp_path, "x11", job, meta, receipt)
    for row_id in replay.MILESTONE_IDS:
        rule = replay.rules()[row_id]
        assert rule["pending_condition"]
        assert replay.evaluate(tmp_path, "x11", row_id, rule, meta)[0] == "not-run"


def test_native_launcher_window_requires_actual_pid_appid_xdg_shell_and_visibility(replay):
    spec = importlib.util.spec_from_file_location("normal_launcher_probe", TOOLS / "normal_launcher.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    view = {"id": 22, "pid": 321, "app_id": "io.github.aterm.Aterm", "name": "ATerm",
            "shell": "xdg_shell", "focused": True, "rect": {"width": 1024, "height": 768}}
    assert len(module.native_windows({"nodes": [view]}, 321, view["app_id"], "ATerm")) == 1
    for key, value in (("pid", 999), ("app_id", "different"), ("shell", "xwayland"), ("focused", False), ("rect", {"width": 0, "height": 0})):
        wrong = dict(view)
        wrong[key] = value
        assert module.native_windows({"nodes": [wrong]}, 321, view["app_id"], "ATerm") == []


def test_fixture_refuses_wrong_uid_before_manager_or_procfs_reads(replay, monkeypatch):
    import common
    monkeypatch.setattr(common.os, "getuid", lambda: 99999)
    monkeypatch.setattr(common, "capture", lambda *a, **k: pytest.fail("manager queried"))
    monkeypatch.setattr(common, "read_file", lambda *a, **k: pytest.fail("procfs or cgroup read"))
    with pytest.raises(replay.SafetyError):
        common.fixture_guard(NONCE, SHA)


def scope_module():
    spec = importlib.util.spec_from_file_location("core_scope_review", TOOLS / "scope.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('settled', [False, True])
def test_absent_scope_is_not_verified_after_an_unsettled_start(replay, monkeypatch, settled):
    module = scope_module()
    monkeypatch.setattr(module, 'query_unit', lambda *a, **k: {
        'LoadState': 'not-found', 'ActiveState': 'inactive', 'ControlGroup': ''})
    monkeypatch.setattr(module, 'capture', lambda *a, **k: pytest.fail('absent unit must not be stopped'))
    receipt = module.clean(SCOPE, NONCE, launcher_settled=settled)
    assert receipt['verified'] is settled and receipt['empty'] is settled
    assert receipt['scope_result'] == 'unknown: unit absent'


def test_known_scope_oom_is_preserved_even_after_successful_empty_cleanup(replay, monkeypatch):
    module = scope_module()
    monkeypatch.setattr(module, 'query_unit', lambda *a, **k: {
        'Id': SCOPE, 'LoadState': 'loaded', 'ActiveState': 'failed', 'Result': 'oom-kill',
        'Transient': 'yes', 'Description': 'ATerm core replay ' + NONCE,
        'Slice': 'aterm-replay.slice',
        'ControlGroup': '/user.slice/aterm-replay.slice/' + SCOPE})
    calls = []
    def stopped(command, **kwargs):
        calls.append(command)
        return 0, ''
    monkeypatch.setattr(module, 'capture', stopped)
    monkeypatch.setattr(module, 'read_file', lambda *a, **k: 'populated 0\n')
    receipt = module.clean(SCOPE, NONCE, launcher_settled=True)
    assert receipt['empty'] is True and receipt['verified'] is True
    assert receipt['scope_failed'] is True and receipt['scope_result'] == 'oom-kill'
    assert calls == [['/usr/bin/systemctl', '--user', 'stop', '--', SCOPE]]


@pytest.mark.parametrize('changed', [False, True])
def test_startup_diagnostics_fence_identity_and_omit_arguments_environment_and_names(replay, monkeypatch, changed):
    spec = importlib.util.spec_from_file_location('normal_startup_diagnostics', TOOLS / 'normal_launcher.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    identity = (123, '/private-fixture-scope')
    monkeypatch.setattr(module, 'process_identity', lambda pid: (124, identity[1]) if changed else identity)
    reads = []
    def private_fields(path, limit):
        reads.append(path.name)
        assert not changed
        if path.name == 'status':
            return 'Name:\tforbidden\nState:\tS (sleeping)\nThreads:\t2\nVmRSS:\t128 kB\n'
        assert path.name == 'wchan'
        return 'poll_schedule_timeout\n'
    monkeypatch.setattr(module, 'read_file', private_fields)
    result = module.startup_diagnostics(10, identity, {'nodes': []}, None)
    if changed:
        assert reads == [] and result['process'] == {'unavailable': 'SafetyError'}
    else:
        assert reads == ['status', 'wchan']
        assert result['process'] == {'State': 'S (sleeping)', 'Threads': '2',
                                      'VmRSS': '128 kB', 'wchan': 'poll_schedule_timeout'}


@pytest.mark.parametrize('case', ['settled-gone', 'unsettled-gone', 'still-active', 'still-populated', 'prior-oom'])
def test_stop_gc_race_requires_settled_absence_and_empty_old_group_without_losing_failure(replay, monkeypatch, case):
    module = scope_module()
    before = {'Id': SCOPE, 'LoadState': 'loaded', 'ActiveState': 'active', 'Result': 'success',
              'Transient': 'yes', 'Description': 'ATerm core replay ' + NONCE,
              'Slice': 'aterm-replay.slice', 'ControlGroup': '/user.slice/aterm-replay.slice/' + SCOPE}
    if case == 'prior-oom':
        before.update(ActiveState='failed', Result='oom-kill')
    after = {'Id': SCOPE, 'LoadState': 'not-found', 'ActiveState': 'inactive', 'ControlGroup': ''}
    if case == 'still-active':
        after = before
    answers = iter((before, after))
    monkeypatch.setattr(module, 'query_unit', lambda *a, **k: next(answers))
    monkeypatch.setattr(module, 'capture', lambda *a, **k: (1, ''))
    monkeypatch.setattr(module, 'read_file', lambda *a, **k: 'populated 1\n' if case == 'still-populated' else 'populated 0\n')
    if case in ('unsettled-gone', 'still-active', 'still-populated'):
        with pytest.raises(module.SafetyError):
            module.clean(SCOPE, NONCE, launcher_settled=case != 'unsettled-gone')
    else:
        receipt = module.clean(SCOPE, NONCE, launcher_settled=True)
        assert receipt['verified'] is True and receipt['unit_absent'] is True and receipt['stop_returncode'] == 1
        assert receipt['scope_failed'] is (case == 'prior-oom')
        assert receipt['scope_result'] == ('oom-kill' if case == 'prior-oom' else 'success')
