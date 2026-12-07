"""Validate optional process evidence using private files/recording Docker only."""

from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
ACCEPTANCE = ROOT / "tests/acceptance"
SHA, NONCE = "a" * 40, "d" * 32


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def ci(monkeypatch):
    monkeypatch.syspath_prepend(str(ACCEPTANCE))
    return load_module("teardown_phase_ci", ACCEPTANCE / "core_replay_ci.py")


def proof(nonce=NONCE, revision=SHA, index=None):
    inner = index is not None
    unit = (f"aterm-accept-00000000-0000-0000-0000-{index:012x}.scope" if inner
            else "aterm-core-replay-" + nonce + ".service")
    group = ("/user.slice/user-12345.slice/user@12345.service/aterm.slice/aterm-replay.slice/" if inner
             else "/system.slice/") + unit
    return {"uid": 12345, "unit": unit, "cgroup": group, "nonce": nonce, "candidate": revision,
            "external_network": "disconnected", "kernel_limits": {
                "memory.max": (1536 if inner else 1792) * 1024**2, "pids.max": 384 if inner else 448}}


def fixture_data(ci, nonce=NONCE, code=None):
    code = code or {path: "e" * 64 for path in ci.TEARDOWN_CODE}
    baseline = {"revision": ci.TEARDOWN_PIN, "version": "1.0.0", "source": ci.TEARDOWN_BASELINE,
        "marker_sha256": hashlib.sha256(("1.0.0\n" + ci.TEARDOWN_PIN + "\n").encode()).hexdigest(),
        "package_blobs": {"aterm/__init__.py": "f" * 40}}
    inputs = {"format": 1, "candidate": SHA, "package_version": "1.3.0", "nonce": nonce, "source": ci.SOURCE,
        "code_sha256": code, "fixture": proof(nonce), "supporting_process_only": True, "rows_promoted": False,
        "baseline": baseline}
    summary = {"candidate": SHA, "version": "1.3.0", "pass": True, "fixture": inputs["fixture"],
        "baseline": {key: baseline[key] for key in ("revision", "version", "package_blobs")},
        "physical_dialog_input": "not tested; real close controller with presentation adapter",
        "harness_provenance": "new common bounded harness for both products; no historical harness claim", "records": []}
    for pin in (ci.TEARDOWN_PIN, SHA):
        for kind, variants in (("product", ("direct", "wrapped")), ("harness", tuple(ci.TEARDOWN_EXITS))):
            for variant in variants:
                index = len(summary["records"])
                scoped = proof(nonce, index=index)
                attempt = f"ct-{index:08d}"
                cleanup = {"core_replay_cleanup": 1, "attempt": attempt, "candidate": SHA, "version": "1.3.0",
                    "nonce": nonce, "unit": scoped["unit"], "verified": True, "empty": True,
                    "scope_failed": False, "scope_result": "success", "unit_absent": False, "launcher_settled": True}
                record = {"revision": pin, "version": "1.0.0" if pin == ci.TEARDOWN_PIN else "1.3.0",
                    "kind": kind, "pass": True, "cleanup": cleanup, "outer_adjacent_preserved": True,
                    "private_state": "/tmp/" + attempt}
                if kind == "product":
                    before = [{"pid": 1000 + index, "start_ticks": 10 + index, "cgroup": scoped["cgroup"]}]
                    record.update(check="016.SC005.product-close", style=variant,
                        public_api="aterm.terminal_close.TerminalClose.start",
                        module=(ci.TEARDOWN_BASELINE if pin == ci.TEARDOWN_PIN else ci.SOURCE) + "/aterm/terminal_close.py",
                        scope=scoped, adjacent_preserved=True, uncertain_survivor_warning=False,
                        confirmation=[{"session": "aterm_t_" + variant, "live": True, "process_count": 2}],
                        pane_before={"server": 900, "session": "$1", "created": 10, "pane": "%1", "pid": before[0]["pid"]},
                        processes_before=before, survivors_after_product_close=(before if pin == ci.TEARDOWN_PIN else []))
                else:
                    record.update(mode=variant, returncode=ci.TEARDOWN_EXITS[variant], deadline_expired=variant == "timeout",
                                  survivors=[], common_new_harness=True, product_close_invoked=False)
                summary["records"].append(record)
    return inputs, summary


def write_fixture(root, inputs, summary):
    (root / "results").mkdir(parents=True, exist_ok=True)
    (root / "inputs.json").write_text(json.dumps(inputs))
    (root / "results/summary.json").write_text(json.dumps(summary))
    for index, record in enumerate(summary["records"]):
        variant = record["style" if record["kind"] == "product" else "mode"]
        stem = record["revision"][:12] + "-" + record["kind"] + "-" + variant
        scoped = record.get("scope", proof(inputs["nonce"], index=index))
        rows = [{"core_replay_scope": 1, "attempt": Path(record["private_state"]).name, **scoped}]
        if record["kind"] == "product":
            rows.append({key: value for key, value in record.items() if key not in (
                "kind", "cleanup", "outer_adjacent_preserved", "private_state")})
        rows.append(record["cleanup"])
        (root / "results" / (stem + ".json")).write_text(json.dumps(record))
        (root / "results" / (stem + ".log")).write_text("\n".join(json.dumps(row) for row in rows) + "\n")


def test_phase_runs_in_system_service_and_has_no_host_or_inner_scope_fallback(ci):
    command = ci.replay_command(NONCE, [NONCE, SHA, "1.3.0", "{}"], script=ci.safe.FIXTURE + "/teardown_phase.py")
    assert "--system" in command and "--scope" not in command
    for setting in ("User=12345", "Group=12345", "MemoryMax=1792M", "MemorySwapMax=0",
                    "TasksMax=448", "RuntimeMaxSec=900", "KillMode=control-group", "OOMPolicy=kill"):
        assert "--property=" + setting in command
    compile(ci.TEARDOWN_WORKER, "private-teardown-phase.py", "exec")
    assert ci.TEARDOWN_WORKER.index("proof = fixture_guard") < ci.TEARDOWN_WORKER.index('output.mkdir')
    assert ci.TEARDOWN_WORKER.index('reviewed frozen bytes') < ci.TEARDOWN_WORKER.index('from common import')
    assert ci.TEARDOWN_PIN in ci.TEARDOWN_WORKER and "tar.umask=0022" in ci.TEARDOWN_WORKER
    assert "GIT_CONFIG_GLOBAL\":\"/dev/null" in ci.TEARDOWN_WORKER
    assert "resource.RLIMIT_FSIZE" in ci.TEARDOWN_WORKER


def test_all_twelve_actual_case_receipts_validate_without_promoting_rows(ci, tmp_path):
    inputs, summary = fixture_data(ci)
    write_fixture(tmp_path, inputs, summary)
    result = ci.copied_teardown(tmp_path, NONCE, SHA, "1.3.0", inputs["code_sha256"])
    assert result["validated"] is True and result["cases"] == 12
    assert result["rows_promoted"] is False and result["per_display_acceptance"] is False
    assert len(result["artifacts"]) == 24
    assert {"016/SC-005", "016/SC-006"} <= ci.MANUAL_IDS


@pytest.mark.parametrize("defect", ["nonce", "source", "code", "baseline-pin", "baseline-marker", "baseline-blobs",
    "missing-case", "duplicate-case", "version", "false-adjacent", "unverified", "oom", "ambiguous-absence",
    "wrong-close-module", "wrong-api", "wrong-pane", "candidate-survivor", "foreign-survivor", "false-timeout",
    "wrong-exit", "relabel-new-harness", "wrong-scope-placement", "unbounded-kernel", "reused-scope", "reused-attempt"])
def test_false_or_incomplete_process_evidence_is_rejected(ci, tmp_path, defect):
    inputs, summary = fixture_data(ci)
    expected_code = deepcopy(inputs["code_sha256"])
    product, harness = summary["records"][6], summary["records"][-1]
    if defect == "nonce": inputs["nonce"] = "b" * 32
    elif defect == "source": inputs["source"] = "/foreign/source"
    elif defect == "code": inputs["code_sha256"][ci.TEARDOWN_CODE[0]] = "b" * 64
    elif defect == "baseline-pin": inputs["baseline"]["revision"] = "b" * 40
    elif defect == "baseline-marker": inputs["baseline"]["marker_sha256"] = "b" * 64
    elif defect == "baseline-blobs": summary["baseline"]["package_blobs"] = {}
    elif defect == "missing-case": summary["records"].pop()
    elif defect == "duplicate-case": summary["records"][-1] = deepcopy(summary["records"][-2])
    elif defect == "version": product["version"] = "1.0.0"
    elif defect == "false-adjacent": product["outer_adjacent_preserved"] = False
    elif defect == "unverified": product["cleanup"]["verified"] = False
    elif defect == "oom": product["cleanup"]["scope_result"] = "oom-kill"
    elif defect == "ambiguous-absence": product["cleanup"].update(scope_result="unknown: unit absent", unit_absent=True, launcher_settled=False)
    elif defect == "wrong-close-module": product["module"] = ci.TEARDOWN_BASELINE + "/aterm/terminal_close.py"
    elif defect == "wrong-api": product["public_api"] = "tmux.kill-session"
    elif defect == "wrong-pane": product["pane_before"]["pid"] = 8888
    elif defect == "candidate-survivor": product["survivors_after_product_close"] = deepcopy(product["processes_before"])
    elif defect == "foreign-survivor": summary["records"][0]["survivors_after_product_close"][0]["cgroup"] = "/foreign.scope"
    elif defect == "false-timeout": harness["deadline_expired"] = False
    elif defect == "wrong-exit": harness["returncode"] = 0
    elif defect == "relabel-new-harness": harness["product_close_invoked"] = True
    elif defect == "wrong-scope-placement": product["scope"]["cgroup"] = "/init.scope/" + product["scope"]["unit"]
    elif defect == "unbounded-kernel": product["scope"]["kernel_limits"]["memory.max"] = 2**40
    elif defect == "reused-scope": product["scope"]["unit"] = summary["records"][0]["scope"]["unit"]
    elif defect == "reused-attempt": product["private_state"] = summary["records"][0]["private_state"]
    write_fixture(tmp_path, inputs, summary)
    with pytest.raises(ci.safe.FixtureError):
        ci.copied_teardown(tmp_path, NONCE, SHA, "1.3.0", expected_code)


def test_zero_summary_cannot_replace_missing_actual_log_or_case(ci, tmp_path):
    inputs, summary = fixture_data(ci)
    write_fixture(tmp_path, inputs, summary)
    path = next((tmp_path / "results").glob("*.log"))
    path.write_text('{"pass":true,"exit":0}\n')
    with pytest.raises(ci.safe.FixtureError, match="actual scope"):
        ci.copied_teardown(tmp_path, NONCE, SHA, "1.3.0", inputs["code_sha256"])


def test_artifact_difference_and_bounded_json_fail_closed(ci, tmp_path):
    inputs, summary = fixture_data(ci)
    write_fixture(tmp_path, inputs, summary)
    path = next(path for path in (tmp_path / "results").glob("*.json") if path.name != "summary.json")
    path.write_text('{"pass":true}')
    with pytest.raises(ci.safe.FixtureError, match="case differs"):
        ci.copied_teardown(tmp_path, NONCE, SHA, "1.3.0", inputs["code_sha256"])
    (tmp_path / "inputs.json").write_bytes(b" " * 131073)
    with pytest.raises(ci.safe.FixtureError, match="unsafe copied"):
        ci.copied_teardown(tmp_path, NONCE, SHA, "1.3.0", inputs["code_sha256"])


@pytest.mark.parametrize("fault", [None, "phase-failed", "bad-copied-nonce"])
def test_optional_controller_phase_is_recorded_copied_validated_and_exact_cid_removed(ci, tmp_path, monkeypatch, fault):
    helpers = load_module("recording_replay_test_helpers", ROOT / "tests/unit/test_core_replay_ci.py")
    monkeypatch.syspath_prepend(str(ACCEPTANCE / "core_replay"))
    for name in ("common", "catalog", "safety"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    catalog = load_module("optional_phase_catalog", ACCEPTANCE / "core_replay/catalog.py")
    plan = {"rows": catalog.rules(), "jobs": {backend: [job._asdict() for job in catalog.jobs(backend)] for backend in ("x11", "wayland")}}
    args = helpers.options(tmp_path, teardown_comparison=True)
    calls, attempted, assemblies, phases = [], [], [], []
    container = helpers.details("")
    nonce, code_hashes = [None], {}
    def recording(command, **kwargs):
        assert command[0] == "docker"
        calls.append(command)
        code, response = 0, b""
        if command[1:3] == ["image", "inspect"]:
            response = json.dumps([{"Id": helpers.IMAGE}]).encode()
        elif command[1] == "create":
            nonce[0] = command[command.index("--label") + 1].split("=", 1)[1]
            container["Config"]["Labels"][ci.safe.LABEL] = nonce[0]
            Path(command[command.index("--cidfile") + 1]).write_text(helpers.CID + "\n")
        elif command[1] == "inspect": response = json.dumps([container]).encode()
        elif command[1:3] == ["network", "disconnect"]: container["NetworkSettings"]["Networks"] = {}
        elif command[1] == "exec" and "systemctl" in command and "show" in command:
            unit = "aterm-core-replay-" + nonce[0] + ".service"
            response = f"Id={unit}\nLoadState=not-found\nActiveState=inactive\nControlGroup=\nJob=\n".encode()
        elif command[1] == "exec" and "--system" in command and ci.safe.FIXTURE + "/teardown_phase.py" in command:
            assert kwargs["preexec_fn"] is ci.teardown_log_limit  # Never execute it here.
            assert container["NetworkSettings"]["Networks"] == {}
            code_hashes.update(json.loads(command[-1]))
            assert set(code_hashes) == set(ci.TEARDOWN_CODE)
            phases.append("comparison")
            code = 7 if fault == "phase-failed" else 0
        elif command[1] == "exec" and ci.SCRIPT in command:
            operation = command[command.index(ci.SCRIPT) + 1:]
            if operation[0] == "plan": response = json.dumps(plan).encode()
            elif operation[0] == "assemble": assemblies.append(operation)
            elif operation[0] == "run": attempted.append((operation[3], operation[-1]))
        elif command[1] == "cp" and command[2].startswith(helpers.CID + ":"):
            destination = Path(command[3])
            helpers.evidence(destination / "replay", ci, plan, nonce[0], attempted, final=len(assemblies) > 1)
            if fault != "phase-failed":
                inputs, summary = fixture_data(ci, nonce[0], code_hashes)
                if fault == "bad-copied-nonce": inputs["nonce"] = "b" * 32
                write_fixture(destination / "teardown", inputs, summary)
        kwargs["stdout"].write(response)
        return subprocess.CompletedProcess(command, code)
    monkeypatch.setattr(ci.subprocess, "run", recording)
    result_code = ci.execute(args)
    result = json.loads((args.output / "result.json").read_text())
    assert phases == ["comparison"]
    assert result_code == (0 if fault is None else 1)
    assert result["teardown_comparison"]["validated"] is (fault is None)
    assert result["teardown_comparison"]["rows_promoted"] is False
    assert result["release_ready"] is False
    assert [call for call in calls if call[1:2] == ["rm"]] == [["docker", "rm", "--force", helpers.CID]]
