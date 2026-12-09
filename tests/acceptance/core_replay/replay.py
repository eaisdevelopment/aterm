"""Prepare fresh source-only probes, run bounded jobs and inventory all release rows.

Only plan is a host-safe read-only action. Prepare/run/assemble require the
root-marked disconnected disposable fixture. No owner answers, agent profiles,
historical results or receipts can be imported into this checkpoint.
"""

from __future__ import annotations

import argparse
import ast
import collections
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import uuid
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapt import materialize
from catalog import jobs, rules
from common import (BACKENDS, DISPLAY_NAMES, HERE, MILESTONE_IDS, NEW_IDS, check_checkout, digest, fixture_guard,
                    git, load_json, manifest_rows, save_json)
from safety import SafetyError, directory_fd, read_at


def read_text(path: Path) -> str:
    directory = directory_fd(path.parent)
    try:
        return read_at(directory, path.name, 32 * 1024**2).decode()
    finally:
        os.close(directory)


def tool_hashes() -> dict[str, str]:
    return {str(path.relative_to(HERE)): digest(path) for path in sorted(HERE.rglob("*"))
            if path.is_file() and "__pycache__" not in path.parts}


def prepare(args: argparse.Namespace) -> None:
    proof = fixture_guard(args.nonce, args.sha)
    source, output = args.checkout.absolute(), args.output.absolute()
    check_checkout(source, args.sha, args.version)
    if source != HERE.parents[2]:
        raise SafetyError("execute replay tooling from the exact supplied candidate checkout")
    if (not args.output.is_absolute() or output.resolve() != output or output.is_relative_to(source)
            or output.exists() or not output.parent.is_dir()):
        raise SafetyError("replay needs a new absolute output outside the frozen candidate")
    required = manifest_rows(source, args.sha)
    if set(rules()) != required:
        raise SafetyError("replay rule IDs differ from the candidate manifest")
    output.mkdir(mode=0o700)
    generated = materialize(output)
    for relative in ("revision.txt", "inherited/commit", "exact-features/revision"):
        (output / relative).write_text(args.sha + "\n")
        generated[relative] = digest(output / relative)
    compatibility = ast.parse(git(source, "show", args.sha + ":tests/acceptance/schema_compatibility.py"))
    pins = [ast.literal_eval(node.value) for node in compatibility.body if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "RELEASES" for target in node.targets)]
    if len(pins) != 1 or not pins[0]:
        raise SafetyError("candidate schema compatibility pins missing")
    metadata = {"version": 1, "candidate": args.sha, "package_version": args.version, "nonce": args.nonce,
                "checkout": str(source), "sway_prefix": str(args.sway_prefix.absolute()),
                "inherited_ids": sorted(required - NEW_IDS - MILESTONE_IDS), "newer_ids": sorted(NEW_IDS),
                "milestone_ids": sorted(MILESTONE_IDS),
                "tool_hashes": tool_hashes(), "generated_hashes": generated,
                "schema_pins": pins[0], "fixture_proof": proof}
    save_json(output / "candidate.json", metadata)
    save_json(output / "plan.json", [{"id": row, "display": DISPLAY_NAMES[backend],
        "candidate": args.sha, "version": args.version, "status": "not-run",
        "sources": rule["sources"], "pending_condition": rule.get("pending_condition")}
        for backend in BACKENDS for row, rule in sorted(rules().items())])
    print(json.dumps({"prepared": str(output), "inherited_pairs": len(BACKENDS) * len(required - NEW_IDS - MILESTONE_IDS),
                      "newer_pairs": len(BACKENDS) * len(NEW_IDS), "milestone_pairs": len(BACKENDS) * len(MILESTONE_IDS),
                      "executed": False, "historical_evidence_copied": False}), flush=True)


def load(output: Path) -> dict:
    if not output.is_absolute() or output.resolve() != output:
        raise SafetyError("literal absolute replay output required")
    metadata = load_json(output / "candidate.json")
    fixture_guard(metadata["nonce"], metadata["candidate"])
    if metadata.get("tool_hashes") != tool_hashes():
        raise SafetyError("replay tooling changed since preparation")
    source = Path(metadata["checkout"])
    check_checkout(source, metadata["candidate"], metadata["package_version"])
    if set(manifest_rows(source, metadata["candidate"])) != set(rules()):
        raise SafetyError("candidate release matrix changed")
    for relative, expected in metadata["generated_hashes"].items():
        if Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise SafetyError("materialized path escapes replay output")
        if digest(output / relative) != expected:
            raise SafetyError("materialized replay input changed")
    return metadata


def argv_for(output: Path, backend: str, job, metadata: dict) -> list[str]:
    xvfb = ["/usr/bin/xvfb-run", "-a", "-s", "-screen 0 1600x1000x24"]
    if job.contract:
        operation = ["--lifecycle"] if job.arguments[0] == "lifecycle" else []
        return [*xvfb, "env", "ATERM_CONTRACT_PRIVATE_XVFB=1", "/usr/bin/python3", str(output / job.runner),
                backend, "--candidate", metadata["candidate"], *operation]
    outer = [*xvfb, "env", "AD_OUTER_DISPLAY=1"] if backend == "wayland" else []
    return [*outer, "/usr/bin/python3", str(output / job.runner), backend, *job.arguments]


def fresh_environment(output: Path, backend: str, job, metadata: dict, attempt: str, directory: Path) -> dict:
    environment = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "TMPDIR": "/tmp",
                   "PYTHONDONTWRITEBYTECODE": "1", "ATERM_NO_SCOPE": "1",
                   "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/12345/bus",
                   "XDG_RUNTIME_DIR": "/run/user/12345", "G_DEBUG": "fatal-criticals",
                   "ATERM_REPLAY_SOURCE": metadata["checkout"], "ATERM_REPLAY_SHA": metadata["candidate"],
                   "ATERM_REPLAY_VERSION": metadata["package_version"], "ATERM_REPLAY_NONCE": metadata["nonce"],
                   "ATERM_REPLAY_ROOT": str(output), "ATERM_REPLAY_SWAY_PREFIX": metadata["sway_prefix"],
                   "ATERM_BACKLOG_SWAY_PREFIX": metadata["sway_prefix"],
                   "ATERM_REPLAY_OBSERVER": str(HERE / "observe.py"), "ATERM_REPLAY_JOB": job.name,
                   "ATERM_REPLAY_ATTEMPT": attempt, "ATERM_REPLAY_JUNIT": str(directory / "pytest.xml")}
    # This HOME is for the display driver and user-manager clients, never a provider profile.
    home = directory / "home"
    home.mkdir(mode=0o700)
    environment["HOME"] = str(home)
    return environment


def facts(path: Path) -> tuple[list[dict], list[dict], str]:
    text = read_text(path)
    observations, checks = [], []
    for line in text.splitlines():
        if line.startswith("{"):
            value = json.loads(line)
            if not isinstance(value, dict):
                raise SafetyError("non-object replay log record")
            if value.get("core_replay_observation") == 1:
                observations.append(value)
            if "check" in value or "case" in value:
                if type(value.get("pass")) is not bool:
                    raise SafetyError("non-boolean replay check result")
                checks.append(value)
    return observations, checks, text


def junit(path: Path) -> dict:
    if path.is_symlink() or not 0 < path.stat().st_size <= 32 * 1024**2:
        raise SafetyError("missing or unsafe targeted JUnit")
    report = ET.parse(path)
    cases, suites = report.findall(".//testcase"), report.findall(".//testsuite")
    if (not cases or not suites or report.findall(".//skipped") or report.findall(".//failure") or report.findall(".//error")
            or any(not suite.get("tests", "").isdigit() for suite in suites)
            or sum(int(suite.get("tests")) for suite in suites) != len(cases)
            or any(suite.get(key, "0") != "0" for suite in suites for key in ("skipped", "errors", "failures"))):
        raise SafetyError("targeted tests incomplete, skipped or failed")
    return {"tests": len(cases), "names": [case.get("name") for case in cases], "skipped": 0}


def validate_execution(output: Path, backend: str, job, metadata: dict, receipt: dict) -> None:
    expected = (metadata["candidate"], metadata["package_version"], metadata["nonce"], backend, job.name)
    if tuple(receipt.get(key) for key in ("candidate", "version", "nonce", "backend", "job")) != expected:
        raise SafetyError("receipt belongs to a different candidate/version/job/fixture")
    if receipt.get("exit") != 0 or receipt.get("status") != "complete":
        raise SafetyError("replay attempt did not complete")
    required = set(job.logs) | {receipt["driver_log"]}
    if not required <= set(receipt.get("artifacts", {})):
        raise SafetyError("receipt lacks required script logs")
    for relative, expected_hash in receipt["artifacts"].items():
        path = Path(relative)
        if path.is_absolute() or ".." in path.parts or digest(output / path) != expected_hash:
            raise SafetyError("fresh artifact changed or escaped replay output")
    driver = read_text(output / receipt["driver_log"])
    records = [json.loads(line) for line in driver.splitlines() if line.startswith("{")]
    scope = [value for value in records if value.get("core_replay_scope") == 1 and value.get("attempt") == receipt["attempt"]]
    cleanup = [value for value in records if value.get("core_replay_cleanup") == 1 and value.get("attempt") == receipt["attempt"]]
    if (len(scope) != 1 or len(cleanup) != 1 or cleanup[0].get("empty") is not True
            or cleanup[0].get("verified") is not True or cleanup[0].get("scope_failed") is not False
            or scope[0].get("unit") != cleanup[0].get("unit")
            or cleanup[0].get("candidate") != metadata["candidate"] or cleanup[0].get("version") != metadata["package_version"]):
        raise SafetyError("missing actual matching scope placement/cleanup evidence")
    if cleanup[0].get("scope_result") != "success" and not (
            cleanup[0].get("scope_result") == "unknown: unit absent"
            and cleanup[0].get("unit_absent") is True and cleanup[0].get("launcher_settled") is True):
        raise SafetyError("replay scope result is failed or unverified")
    for relative in job.logs:
        observations, checks, text = facts(output / relative)
        if (not observations or "Traceback (most recent call last)" in text
                or any(check["pass"] is not True for check in checks)):
            raise SafetyError("script output lacks actual execution evidence or contains a failure")
        for observed in observations:
            actual = "GdkX11Display" if backend == "x11" else "GdkWaylandDisplay"
            if tuple(observed.get(key) for key in ("candidate", "version", "backend", "actual_display", "source", "job", "attempt", "scope")) != (
                    metadata["candidate"], metadata["package_version"], backend, actual, metadata["checkout"], job.name, receipt["attempt"], scope[0]["unit"]):
                raise SafetyError("actual script import/display identity differs")
    if job.unit:
        xml = receipt.get("junit")
        if not isinstance(xml, str) or xml not in receipt["artifacts"]:
            raise SafetyError("targeted unit job lacks exact JUnit artifact")
        junit(output / xml)


def run(args: argparse.Namespace) -> int:
    if not args.output.is_absolute():
        raise SafetyError("absolute replay output required")
    output = args.output.absolute()
    metadata = load(output)
    offered = {job.name: job for job in jobs(args.backend)}
    if args.job not in offered:
        raise SafetyError("unknown replay job")
    job = offered[args.job]
    directory = output / "receipts" / args.backend / job.name
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)  # Fresh output required for retries.
    receipt = {"candidate": metadata["candidate"], "version": metadata["package_version"], "nonce": metadata["nonce"],
               "backend": args.backend, "job": job.name, "attempt": uuid.uuid4().hex, "exit": None,
               "status": "not-run", "artifacts": {}, "driver_log": str((directory / "driver.log").relative_to(output))}
    if job.blocked:
        receipt["reason"] = job.blocked
        save_json(directory / "receipt.json", receipt)
        print(json.dumps({"job": job.name, "backend": args.backend, "status": "not-run", "reason": job.blocked}))
        return 0
    for name in ("xvfb-run", "xdotool", "xwininfo", "dbus-run-session", "systemd-run", "systemctl"):
        if not (Path("/usr/bin") / name).exists():
            raise SafetyError("missing disposable display/scope prerequisites")
    if args.backend == "wayland" and not all((Path(metadata["sway_prefix"]) / "bin" / name).is_file() for name in ("sway", "swaymsg", "wtype")):
        raise SafetyError("Sway, swaymsg and wtype are required inside the fixture")
    environment = fresh_environment(output, args.backend, job, metadata, receipt["attempt"], directory)
    command = ["/usr/bin/python3", str(HERE / "scope.py"), "--nonce", metadata["nonce"], "--sha", metadata["candidate"],
               "--attempt", receipt["attempt"], "--permit", str(directory / "permit.json"), "--", *argv_for(output, args.backend, job, metadata)]
    before_images = {str(path): digest(path) for path in output.rglob("*.png")}
    process = None
    interrupted = [0]
    previous = {}

    def cancel(number: int, _frame: object) -> None:
        interrupted[0] = interrupted[0] or number
        if process is not None and process.poll() is None:
            process.terminate()  # Own scope controller, whose handler revokes then reaps its exact scope.

    try:
        for number in (signal.SIGINT, signal.SIGTERM):
            previous[number] = signal.signal(number, cancel)
        with (output / receipt["driver_log"]).open("xb") as log:
            process = subprocess.Popen(command, cwd=metadata["checkout"], env=environment, stdin=subprocess.DEVNULL,
                                       stdout=log, stderr=subprocess.STDOUT)
            try:
                receipt["exit"] = process.wait(timeout=790)
            except subprocess.TimeoutExpired:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=3)
                receipt["exit"] = 124
        check_checkout(Path(metadata["checkout"]), metadata["candidate"], metadata["package_version"])
        expected = set(job.logs) | {receipt["driver_log"]}
        if job.name == 'normal-launch':
            expected.update(f'newer/{args.backend}-normal-{kind}.{suffix}'
                            for kind in ('module', 'source-bin') for suffix in ('log', 'json'))
        if job.unit:
            receipt["junit"] = str((directory / "pytest.xml").relative_to(output))
            expected.add(receipt["junit"])
        for image in output.rglob("*.png"):
            if before_images.get(str(image)) != digest(image):
                expected.add(str(image.relative_to(output)))
        receipt["artifacts"] = {relative: digest(output / relative) for relative in sorted(expected) if (output / relative).is_file()}
        receipt["status"] = "complete" if receipt["exit"] == 0 else "failed"
        validate_execution(output, args.backend, job, metadata, receipt)
    except (OSError, ValueError, SafetyError, ET.ParseError, subprocess.SubprocessError) as error:
        receipt["status"] = "failed"
        receipt["reason"] = str(error) if isinstance(error, SafetyError) else type(error).__name__
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)
        save_json(directory / "receipt.json", receipt)
    print(json.dumps({"job": job.name, "backend": args.backend, "status": receipt["status"], "receipt": str(directory / "receipt.json")}), flush=True)
    return 0 if receipt["status"] == "complete" and not interrupted[0] else 1


def evaluate(output: Path, backend: str, row_id: str, rule: dict, metadata: dict) -> tuple[str, list[str]]:
    statuses, references = [], []
    available = {job.name: job for job in jobs(backend)}
    for source in rule["sources"]:
        job = available[source["job"]]
        receipt_path = output / "receipts" / backend / job.name / "receipt.json"
        references.append(str(receipt_path.relative_to(output)))
        if not receipt_path.exists():
            statuses.append("not-run")
            continue
        receipt = load_json(receipt_path)
        if receipt.get("status") == "not-run":
            statuses.append("not-run")
            continue
        try:
            validate_execution(output, backend, job, metadata, receipt)
            _observations, records, text = facts(output / source["log"].format(backend=backend))
            checked = collections.defaultdict(list)
            for record in records:
                checked[record.get("check", record.get("case"))].append(record)
            for name in source["checks"]:
                if name.startswith("@"):
                    special(name, output, backend, receipt, records, text, metadata)
                elif not checked[name] or any(record["pass"] is not True for record in checked[name]):
                    raise SafetyError("required actual script check missing or failed")
            if row_id == "008/SC-003":
                all_targets = checked["SC-003.all-targets"]
                activated, restored = checked["SC-003.target-activated"], checked["SC-004.escape-restores-exact-widget"]
                if (len(all_targets) != 1 or all_targets[0].get("count") != 60 or all_targets[0].get("max_non_text_keys", 99) > 4
                        or len(activated) != 60 or len(restored) != 60
                        or len({tuple(value["target"]) for value in activated}) != 60
                        or [value["target"] for value in activated] != [value["target"] for value in restored]):
                    raise SafetyError("not all 60 distinct switcher targets exercised")
            if row_id == "016/SC-004":
                values = checked["files.clipboard"]
                if len(values) != 10 or len({(value["row"], value["action"]) for value in values}) != 10:
                    raise SafetyError("both unselected rows and all five clipboard actions are required")
            if row_id == "normal-launch":
                values = checked["normal.launcher-mapped"]
                if (len(values) != 2 or {value.get("kind") for value in values} != {"module", "source-bin"}
                        or any(value.get("api_activation_used") is not False or value.get("alive_only_accepted") is not False
                               or not value.get("windows") for value in values)):
                    raise SafetyError("both actual normal launchers must map without API activation")
            if row_id == "007/SC-002" and len(checked["mark.jump-focus"]) != 3:
                raise SafetyError("all three marked keyboard jumps are required")
            if row_id == "010/SC-003" and (len(checked["recovery.order"]) != 2 or
                    {value.get("session") for value in checked["recovery.no-create-or-kill"]} != {"aterm_t_recover", "aterm_t_adopt"}):
                raise SafetyError("recovery identity/order checks incomplete")
            statuses.append("pass")
        except (OSError, ValueError, KeyError, SafetyError, ET.ParseError):
            statuses.append("fail")
    if rule.get("pending_condition") or not rule["sources"]:
        statuses.append("not-run")
    return ("fail" if "fail" in statuses else "not-run" if "not-run" in statuses else "pass"), references


def special(name: str, output: Path, backend: str, receipt: dict, records: list[dict], text: str, metadata: dict) -> None:
    if name == "@missing-dependency":
        if "F4b PASS:" not in text:
            raise SafetyError("missing-dependency visible path not observed")
    elif name in ("@targeted-tests", "@ownership-tests", "@marks-tests"):
        result = junit(output / receipt["junit"])
        names = result["names"]
        if name == "@ownership-tests":
            required = ("menu_load_prunes_only_after_complete_discovery", "stale_load_discovery_cannot_replace_the_current_layout",
                        "failed_ownership_cleanup_can_retry", "layout_load_over_capacity_keeps_current_tabs_and_disk_state",
                        "recovery_discards_stale_or_dismissed_verification", "a_terminal_cannot_have_two_ownership_records",
                        "outside_ownership_limit_preserves_the_last_valid_config")
            if any(not any(flag in observed for observed in names) for flag in required):
                raise SafetyError("specific ownership unit cases did not execute")
        if name == "@marks-tests" and "test_marks_path_uses_metadata_without_terminal_text_or_tmux_commands" not in names:
            raise SafetyError("marks privacy unit case did not execute")
    elif name == "@schema":
        values = [json.loads(line) for line in text.splitlines() if line.startswith("{")]
        values = [row for row in values if "source_commit" in row]
        pins = metadata["schema_pins"]
        if (len(values) != len(pins) + 1 or [row["source"] for row in values] != [pin[0] for pin in pins] + ["current"]
                or [row["source_commit"] for row in values] != [pin[2] for pin in pins] + [metadata["candidate"]]
                or any(row["target_commit"] != metadata["candidate"] or row["display"] != backend or not row.get("identity") for row in values)):
            raise SafetyError("complete pinned historical GUI migration/rollback rows missing")
    else:
        raise SafetyError("unknown receipt check policy")


def assemble(args: argparse.Namespace) -> int:
    if not args.output.is_absolute():
        raise SafetyError("absolute replay output required")
    output = args.output.absolute()
    metadata = load(output)
    matrix = []
    for backend in BACKENDS:
        for row_id, rule in sorted(rules().items()):
            result, references = evaluate(output, backend, row_id, rule, metadata)
            input_method = ("Xvfb/XTEST" if backend == "x11" else "Native GdkWayland in private nested Sway; wtype keyboard/XTEST outer pointer")
            input_method += "; receipt-specific scripts, GTK callbacks/controlled clock and targeted unit support are identified in sources"
            if result != "pass":
                input_method = ("Not fully performed; planned/supporting " if result == "not-run" else "Failed attempt using ") + input_method
            matrix.append({"id": row_id, "result": result, "commit": metadata["candidate"], "version": metadata["package_version"],
                           "display": DISPLAY_NAMES[backend], "input": input_method,
                           "artifact": ", ".join(references) or "plan.json; no current execution receipt",
                           "paths": sorted(set(rule["paths"] + ["aterm", "tests/acceptance/core_replay"])),
                           "pending_condition": rule.get("pending_condition"), "sources": rule["sources"]})
    required_pairs = len(BACKENDS) * len(rules())
    if len(matrix) != required_pairs or len({(row["id"], row["display"]) for row in matrix}) != required_pairs:
        raise SafetyError("candidate matrix is incomplete")
    save_json(output / "candidate-matrix.json", matrix)
    counts = dict(collections.Counter(row["result"] for row in matrix))
    launcher_rule = {"sources": [{"job": "normal-launch", "log": "newer/{backend}-normal-launch.log", "checks": ["normal.launcher-mapped"]}]}
    launcher = {backend: evaluate(output, backend, "normal-launch", launcher_rule, metadata)[0] for backend in BACKENDS}
    save_json(output / "normal-launcher.json", {"candidate": metadata["candidate"], "version": metadata["package_version"],
                                               "results": launcher, "alive_only_or_api_mapping_accepted": False})
    normal_ready = all(value == "pass" for value in launcher.values())
    print(json.dumps({"candidate": metadata["candidate"], "version": metadata["package_version"],
                      "rows": required_pairs, "results": counts, "normal_launcher": launcher,
                      "release_ready": normal_ready and all(row["result"] == "pass" for row in matrix)}), flush=True)
    if args.gate:
        with (output / "gate-report.md").open("w") as report:
            completed = subprocess.run(["/usr/bin/python3", "tests/acceptance/summarise.py", str(output / "candidate-matrix.json"),
                                        "--repo", metadata["checkout"], "--release", metadata["candidate"], "--gate"],
                                       cwd=metadata["checkout"], stdin=subprocess.DEVNULL, stdout=report, stderr=subprocess.STDOUT, timeout=90)
        return completed.returncode if completed.returncode else int(not normal_ready)
    return 1 if counts.get("fail") or "fail" in launcher.values() else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("plan")
    setup = commands.add_parser("prepare")
    setup.add_argument("--checkout", required=True, type=Path)
    setup.add_argument("--sha", required=True)
    setup.add_argument("--version", required=True)
    setup.add_argument("--nonce", required=True)
    setup.add_argument("--output", required=True, type=Path)
    setup.add_argument("--sway-prefix", type=Path, default=Path("/usr"))
    work = commands.add_parser("run")
    work.add_argument("--output", required=True, type=Path)
    work.add_argument("backend", choices=BACKENDS)
    work.add_argument("--job", required=True)
    collect = commands.add_parser("assemble")
    collect.add_argument("--output", required=True, type=Path)
    collect.add_argument("--gate", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "plan":
            print(json.dumps({"inherited_per_display": len(rules()) - len(NEW_IDS) - len(MILESTONE_IDS),
                              "newer_per_display": len(NEW_IDS), "milestone_per_display": len(MILESTONE_IDS), "rows": rules(),
                              "jobs": {backend: [job._asdict() for job in jobs(backend)] for backend in BACKENDS}}, indent=2))
            return 0
        if args.action == "prepare":
            prepare(args)
            return 0
        return run(args) if args.action == "run" else assemble(args)
    except (OSError, ValueError, KeyError, SafetyError, ET.ParseError, subprocess.SubprocessError) as error:
        print("Core replay refused/failed: " + (str(error) if isinstance(error, SafetyError) else type(error).__name__), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
