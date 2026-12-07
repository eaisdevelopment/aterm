"""Own a capped disposable container for fresh integrated replay, never host UI/state.

Use --job normal-launch for the first diagnostic run. Without --gate, success
means the requested execution/evidence collection completed; it is never a
claim that the 172 release conditions passed. With --gate every open row fails.
No images are built/pulled and no host packages, profiles or mounts are used.
The candidate must include the strengthened verified scope receipts (ef71df6
or later); this controller rejects older or unverified cleanup breadcrumbs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import signal
import stat
import subprocess
import sys
import tempfile
import time
import uuid
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parent))
import core_regression_ci as safe


SOURCE = "/home/core-regression/source"
REPLAY = "/opt/aterm-core-evidence/replay"
SCRIPT = SOURCE + "/tests/acceptance/core_replay/replay.py"
JOBS = ("normal-launch", "workspace", "lifecycle", "clipboard", "files", "config-error", "f4b", "grid",
        "pointer", "programs", "owner", "agents", "features-keys", "features-viewer", "features-activity",
        "features-unit", "verified-created", "key-policy", "policy-unit", "switcher-targets", "switcher-contract",
        "switcher-lifecycle", "ownership-created", "ownership-lifecycle", "manual-marks", "ownership-unit",
        "strict-compatibility", "continuity", "terminal-menu", "files-menu", "overview", "history-find",
        "config-recovery", "navigator", "viewer-navigation", "containment")
MANUAL_IDS = {"C-01", "C-02", "C-03", "C-04", "008/SC-005", "B4", "D8", "008/SC-002", "016/SC-005", "016/SC-006"}
EXTRAS = ("sway", "wtype", "grim", "x11-utils", "vim", "htop", "mc")

# Fixed worker bytes, copied as data then run only in our bounded private root
# service. Importing the frozen preparation helper defines functions only.
SETUP_WORKER = '''"""Private capped fixture setup only; no host execution entry point."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

mode, nonce, revision = sys.argv[1:]
if mode not in ("extra", "layout"):
    raise SystemExit("unknown fixture setup mode")
spec = importlib.util.spec_from_file_location("frozen_core_prepare", "/opt/aterm-core-regression/core_regression_live.py")
helper = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = helper
spec.loader.exec_module(helper)
proof = helper.fixture_guard(nonce, revision, mode)
if mode == "extra":
    environment = {"PATH":"/usr/bin:/bin", "LANG":"C.UTF-8", "DEBIAN_FRONTEND":"noninteractive"}
    subprocess.run(["apt-get", "-y", "--no-install-recommends", "-o", "Acquire::Retries=2", "-o", "Acquire::http::Timeout=15",
                    "install", "sway", "wtype", "grim", "x11-utils", "vim", "htop", "mc"],
                   stdin=subprocess.DEVNULL, env=environment, check=True, timeout=300)
else:
    root = Path("/opt/aterm-core-replay")
    root.mkdir(mode=0o755)
    marker = root / "fixture.json"
    descriptor = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o444)
    with os.fdopen(descriptor, "w") as stream:
        json.dump({"version":1,"kind":"core-integrated-replay","nonce":nonce,"revision":revision,"uid":12345}, stream)
        stream.write("\\n")
    marker.chmod(0o444)
    os.chown(marker, 0, 0)
print(json.dumps({"setup":mode,"complete":True,"proof":proof}), flush=True)
'''


def selection(args: argparse.Namespace) -> tuple[list[str], list[str]]:
    backends = [backend for backend in ("x11", "wayland") if not args.backend or backend in args.backend]
    if not backends or (args.backend and set(args.backend) - {"x11", "wayland"}):
        raise safe.FixtureError("unknown display selection")
    if args.job and set(args.job) - set(JOBS):
        raise safe.FixtureError("unknown replay job")
    selected = list(dict.fromkeys(("normal-launch", *(args.job or JOBS))))
    return backends, selected


def validate_plan(plan: dict) -> None:
    if (not isinstance(plan, dict) or not isinstance(plan.get("rows"), dict) or len(plan["rows"]) != 86
            or not MANUAL_IDS <= set(plan["rows"]) or not isinstance(plan.get("jobs"), dict)
            or set(plan["jobs"]) != {"x11", "wayland"}):
        raise safe.FixtureError("candidate replay plan is incomplete")
    for offered in plan["jobs"].values():
        if (not isinstance(offered, list) or len(offered) != 36 or any(not isinstance(job, dict) for job in offered)
                or {job.get("name") for job in offered} != set(JOBS)):
            raise safe.FixtureError("candidate replay job protocol differs")
        for job in offered:
            if (not isinstance(job.get("logs"), list) or not job["logs"]
                    or any(not isinstance(path, str) or Path(path).is_absolute() or ".." in Path(path).parts for path in job["logs"])):
                raise safe.FixtureError("candidate replay log paths are unsafe")


def root_setup(mode: str, nonce: str, revision: str) -> list[str]:
    if mode not in ("extra", "layout"):
        raise safe.FixtureError("unknown setup phase")
    return ["systemd-run", "--system", "--wait", "--pipe", "--collect", "--no-ask-password", "--expand-environment=no",
            "--unit=aterm-core-" + mode + "-" + nonce + ".service", "--property=Type=exec",
            "--property=MemoryMax=1792M", "--property=MemorySwapMax=0", "--property=TasksMax=448",
            "--property=RuntimeMaxSec=600", "--property=TimeoutStopSec=10", "--property=KillMode=control-group",
            "--property=OOMPolicy=kill", "--property=SendSIGKILL=yes", "--setenv=PYTHONDONTWRITEBYTECODE=1",
            "--", "/usr/bin/python3", "-I", safe.FIXTURE + "/replay_setup.py", mode, nonce, revision]


def replay_command(nonce: str, arguments: list[str]) -> list[str]:
    return ["systemd-run", "--system", "--wait", "--pipe", "--collect", "--quiet", "--no-ask-password",
            "--expand-environment=no", "--unit=aterm-core-replay-" + nonce + ".service",
            "--description=ATerm core replay " + nonce, "--property=Type=exec",
            "--property=User=12345", "--property=Group=12345", "--property=WorkingDirectory=" + SOURCE,
            "--property=MemoryMax=1792M", "--property=MemorySwapMax=0", "--property=TasksMax=448",
            "--property=RuntimeMaxSec=900", "--property=TimeoutStopSec=20", "--property=KillMode=control-group",
            "--property=OOMPolicy=kill", "--property=SendSIGKILL=yes", "--property=UMask=0077",
            "--setenv=HOME=/home/core-regression", "--setenv=XDG_RUNTIME_DIR=/run/user/12345",
            "--setenv=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/12345/bus", "--setenv=PYTHONDONTWRITEBYTECODE=1",
            "--", "/usr/bin/python3", "-I", SCRIPT, *arguments]


def bounded_json(path: Path, maximum: int = 4 * 1024**2):
    safe.literal_path(path)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > maximum:
            raise safe.FixtureError("unsafe copied evidence JSON")
        data = bytearray()
        while len(data) <= maximum:
            chunk = os.read(descriptor, min(65536, maximum + 1 - len(data)))
            if not chunk:
                break
            data.extend(chunk)
        if len(data) > maximum:
            raise safe.FixtureError("oversized evidence JSON")
        def unique(pairs):
            result = {}
            for key, value in pairs:
                if key in result:
                    raise safe.FixtureError("duplicate copied evidence key")
                result[key] = value
            return result
        return json.loads(data, object_pairs_hook=unique)
    finally:
        os.close(descriptor)


def artifact_hash(path: Path) -> str:
    safe.literal_path(path)
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(descriptor)
        minimum = 0 if path.suffix == '.log' else 1
        if not stat.S_ISREG(info.st_mode) or not minimum <= info.st_size <= 32 * 1024**2:
            raise safe.FixtureError("copied replay artifact is absent or outside its bound")
        result = hashlib.sha256()
        total = 0
        while data := os.read(descriptor, 65536):
            total += len(data)
            if total > 32 * 1024**2:
                raise safe.FixtureError("copied replay artifact grew beyond its bound")
            result.update(data)
        return result.hexdigest()
    finally:
        os.close(descriptor)


def capture_file_limit() -> None:
    """Bound a Docker client's captured response on disk before any host allocation."""
    resource.setrlimit(resource.RLIMIT_FSIZE, (2 * 1024**2, 2 * 1024**2))


def targeted_junit(path: Path) -> None:
    safe.literal_path(path)
    if not 0 < path.stat().st_size <= 8 * 1024**2:
        raise safe.FixtureError("copied targeted JUnit outside its bound")
    report = ET.parse(path)
    cases, suites = report.findall(".//testcase"), report.findall(".//testsuite")
    if (not cases or not suites or report.findall(".//skipped") or report.findall(".//failure") or report.findall(".//error")
            or any(not suite.get("tests", "").isdigit() for suite in suites)
            or sum(int(suite.get("tests")) for suite in suites) != len(cases)
            or any(suite.get(key, "0") != "0" for suite in suites for key in ("skipped", "errors", "failures"))):
        raise safe.FixtureError("copied targeted JUnit is incomplete or failing")


def copied_evidence(root: Path, nonce: str, revision: str, version: str, plan: dict,
                    backends: list[str], selected: list[str]) -> dict:
    metadata = bounded_json(root / "candidate.json")
    if (not isinstance(metadata, dict) or metadata.get("candidate") != revision
            or metadata.get("package_version") != version or metadata.get("nonce") != nonce
            or metadata.get("checkout") != SOURCE):
        raise safe.FixtureError("copied replay belongs to another candidate/fixture")
    rows = bounded_json(root / "candidate-matrix.json")
    expected = {(name, display) for name in plan["rows"] for display in ("X11", "Wayland")}
    if (not isinstance(rows, list) or len(rows) != 172 or len(expected) != 172
            or any(not isinstance(row, dict) for row in rows)
            or {(row.get("id"), row.get("display")) for row in rows} != expected
            or any(row.get("commit") != revision or row.get("version") != version
                   or row.get("result") not in ("pass", "fail", "not-run")
                   or (row.get("id") in MANUAL_IDS and row.get("result") == "pass") for row in rows)):
        raise safe.FixtureError("copied whole matrix is incomplete, stale or promotes manual conditions")
    outcomes = []
    for backend in backends:
        offered = {job["name"]: job for job in plan["jobs"][backend]}
        for name in selected:
            receipt = bounded_json(root / "receipts" / backend / name / "receipt.json")
            if (not isinstance(receipt, dict)
                    or tuple(receipt.get(key) for key in ("candidate", "version", "nonce", "backend", "job")) != (revision, version, nonce, backend, name)):
                raise safe.FixtureError("attempt receipt identity differs")
            status = receipt.get("status")
            offered_job = offered[name]
            if status == "not-run" and offered_job.get("blocked"):
                outcomes.append({"backend": backend, "job": name, "status": "not-run", "reason": offered_job["blocked"]})
                continue
            if status != "complete" or receipt.get("exit") != 0:
                outcomes.append({"backend": backend, "job": name, "status": "failed"})
                continue
            artifacts = receipt.get("artifacts")
            if (not isinstance(artifacts, dict) or len(artifacts) > 128 or not isinstance(receipt.get("driver_log"), str)
                    or not (set(offered_job["logs"]) | {receipt["driver_log"]}) <= set(artifacts)):
                raise safe.FixtureError("attempt lacks required script/driver artifact hashes")
            for relative, expected_hash in artifacts.items():
                path = Path(relative)
                if path.is_absolute() or ".." in path.parts or artifact_hash(root / path) != expected_hash:
                    raise safe.FixtureError("copied attempt artifact changed or escaped")
            # The inner assembler checks native input/per-row facts. Independently
            # require fresh actual script identity + real scope cleanup here too.
            driver_path = safe.literal_path(root / receipt["driver_log"])
            if driver_path.stat().st_size > 4 * 1024**2:
                raise safe.FixtureError("driver log exceeds verification bound")
            records = [json.loads(line) for line in driver_path.read_text().splitlines() if line.startswith("{")]
            scope = [entry for entry in records if entry.get("core_replay_scope") == 1 and entry.get("attempt") == receipt.get("attempt")]
            cleanup = [entry for entry in records if entry.get("core_replay_cleanup") == 1 and entry.get("attempt") == receipt.get("attempt")]
            if (len(scope) != 1 or len(cleanup) != 1 or cleanup[0].get("empty") is not True
                    or cleanup[0].get("verified") is not True or cleanup[0].get("scope_failed") is not False
                    or scope[0].get("unit") != cleanup[0].get("unit") or scope[0].get("candidate") != revision
                    or scope[0].get("nonce") != nonce or cleanup[0].get("candidate") != revision
                    or cleanup[0].get("version") != version or cleanup[0].get("nonce") != nonce):
                raise safe.FixtureError("matching actual scope execution/cleanup proof missing")
            if cleanup[0].get("scope_result") != "success" and not (
                    cleanup[0].get("scope_result") == "unknown: unit absent"
                    and cleanup[0].get("unit_absent") is True and cleanup[0].get("launcher_settled") is True):
                raise safe.FixtureError("scope result is failed or remains unverified")
            for relative in offered_job["logs"]:
                path = safe.literal_path(root / relative)
                if path.stat().st_size > 4 * 1024**2:
                    raise safe.FixtureError("script log exceeds verification bound")
                values = [json.loads(line) for line in path.read_text().splitlines() if line.startswith("{")]
                observed = [value for value in values if value.get("core_replay_observation") == 1]
                actual = "GdkX11Display" if backend == "x11" else "GdkWaylandDisplay"
                if not observed or any(tuple(value.get(key) for key in ("candidate", "version", "backend", "actual_display", "source", "job", "attempt", "scope")) != (
                        revision, version, backend, actual, SOURCE, name, receipt.get("attempt"), scope[0]["unit"]) for value in observed):
                    raise safe.FixtureError("copied actual-script import/display identity differs")
                if any(value.get("pass") is not True for value in values if "check" in value or "case" in value):
                    raise safe.FixtureError("copied actual script has a failed check")
                if name == "normal-launch":
                    checks = [value for value in values if value.get("check") == "normal.launcher-mapped"]
                    if (len(checks) != 2 or {value.get("kind") for value in checks} != {"module", "source-bin"}
                            or any(not value.get("windows") or value.get("api_activation_used") is not False
                                   or value.get("alive_only_accepted") is not False for value in checks)):
                        raise safe.FixtureError("both actual normal launchers must have native mapped-window proof")
            if offered_job.get("unit"):
                xml = receipt.get("junit")
                if not isinstance(xml, str) or xml not in artifacts:
                    raise safe.FixtureError("targeted unit attempt lacks JUnit")
                targeted_junit(root / xml)
            outcomes.append({"backend": backend, "job": name, "status": "complete"})
    normal = bounded_json(root / "normal-launcher.json")
    if (not isinstance(normal, dict) or normal.get("candidate") != revision or normal.get("version") != version
            or normal.get("alive_only_or_api_mapping_accepted") is not False
            or not isinstance(normal.get("results"), dict) or set(normal["results"]) != {"x11", "wayland"}):
        raise safe.FixtureError("normal-launcher result identity or policy differs")
    if any(value not in ("pass", "fail", "not-run") for value in normal["results"].values()):
        raise safe.FixtureError("unknown normal-launcher result")
    return {"matrix_rows": 172, "row_results": {state: sum(row["result"] == state for row in rows) for state in ("pass", "fail", "not-run")},
            "attempt_results": outcomes, "normal_launcher": normal["results"],
            "requested_execution_complete": (all(row["status"] in ("complete", "not-run") for row in outcomes)
                                              and all(normal["results"][backend] == "pass" for backend in backends)),
            "release_ready": all(row["result"] == "pass" for row in rows) and all(value == "pass" for value in normal["results"].values())}


def execute(args: argparse.Namespace) -> int:
    backends, selected = selection(args)
    if (not safe.EXACT_IMAGE.fullmatch(args.image) or not safe.EXACT_SHA.fullmatch(args.revision)
            or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+.a-zA-Z0-9]*)?", args.version)):
        raise safe.FixtureError("full image/Git pins and literal package version required")
    bundle, output = safe.literal_path(args.bundle), safe.literal_path(args.output)
    safe.private_output_parent(output)
    if output.exists() or not output.parent.is_dir():
        raise safe.FixtureError("new private output under safe existing parents required")
    output.mkdir(mode=0o700)
    (output / "docker-config").mkdir(mode=0o700)
    (output / "logs").mkdir(mode=0o700)
    environment = {"PATH": "/usr/bin:/bin", "LANG": "C", "HOME": str(output),
                   "DOCKER_CONFIG": str(output / "docker-config"), "DOCKER_HOST": "unix:///var/run/docker.sock"}
    nonce = uuid.uuid4().hex
    cidfile, cid = output / "container-id", None
    result = {"version": 1, "nonce": nonce, "candidate": args.revision, "package_version": args.version,
              "image": args.image, "backends": backends, "jobs": selected, "gate_requested": args.gate,
              "execution_succeeded": False, "release_ready": False, "evidence_copied": False,
              "container_removed": False, "attempted_jobs": [], "phases": [], "error": None}
    log = (output / "controller.log").open("xb")
    previous = {}
    plan = None

    def cancel(_signum: int, _frame: object) -> None:
        raise safe.FixtureError("private replay interrupted")

    def command(argv: list[str], timeout: int = 30, *, capture: bool = False, check: bool = True,
                name: str | None = None) -> subprocess.CompletedProcess:
        log.write((json.dumps({"command": argv, "timeout_seconds": timeout}) + "\n").encode())
        log.flush()
        stream = (output / "logs" / (name + ".log")).open("xb") if name else log
        try:
            if capture:
                # No communicate()/PIPE accumulation in the invoking pane. Only
                # bounded metadata/plan queries use this path; workload logs stream.
                with tempfile.TemporaryFile(dir=output) as captured:
                    completed = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=captured, stderr=stream,
                                               env=environment, timeout=timeout, preexec_fn=capture_file_limit)
                    captured.seek(0)
                    completed.stdout = captured.read(2 * 1024**2 + 1)
                if name:
                    stream.write(completed.stdout)
            else:
                completed = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=stream, stderr=stream,
                                           env=environment, timeout=timeout)
        finally:
            if name:
                stream.close()
        if capture and len(completed.stdout) > 2 * 1024**2:
            raise safe.FixtureError("fixture response exceeds bound")
        if check and completed.returncode:
            raise safe.FixtureError("private fixture command failed; see logs")
        return completed

    def inspect_owned(boundary: bool = True) -> dict:
        if cid is None:
            raise safe.FixtureError("no exact owned CID")
        values = json.loads(command(["docker", "inspect", cid], capture=True).stdout)
        if not isinstance(values, list) or len(values) != 1:
            raise safe.FixtureError("ambiguous container identity")
        (safe.validate_container if boundary else safe.validate_identity)(values[0], cid, nonce, args.image)
        return values[0]

    def retired() -> None:
        unit = "aterm-core-replay-" + nonce + ".service"
        deadline = time.monotonic() + 12
        while True:
            completed = command(["docker", "exec", cid, "systemctl", "show", "--property=Id,LoadState,ActiveState,ControlGroup,Job", "--", unit],
                                capture=True, check=False, timeout=3)
            values = dict(line.split("=", 1) for line in completed.stdout.decode().splitlines() if "=" in line)
            if (completed.returncode in (0, 1) and values.get("Id") == unit and values.get("LoadState") == "not-found"
                    and values.get("ActiveState") == "inactive" and not values.get("ControlGroup")
                    and values.get("Job") in (None, "", "0")):
                return
            if time.monotonic() >= deadline:
                raise safe.FixtureError("prior replay invocation is not confirmed terminal/collected")
            time.sleep(0.2)

    def invoke(name: str, arguments: list[str], *, capture: bool = False) -> subprocess.CompletedProcess:
        retired()  # Never reuse the nonce unit while a previous job can still run.
        if inspect_owned().get("NetworkSettings", {}).get("Networks"):
            raise safe.FixtureError("replay network reappeared")
        try:
            completed = command(["docker", "exec", cid, *replay_command(nonce, arguments)], timeout=960,
                                capture=capture, check=False, name=name)
            result["phases"].append({"name": name, "returncode": completed.returncode})
        except subprocess.TimeoutExpired:
            result["phases"].append({"name": name, "returncode": None, "timeout": True})
            raise
        retired()
        return completed

    try:
        result["bundle_sha256"] = safe.freeze(bundle, output / "input.bundle")
        for name in ("core_regression_live.py", "core_regression_ci.py", "core_replay_ci.py"):
            result[name + "_sha256"] = safe.freeze(Path(__file__).with_name(name).absolute(), output / name, 1024**2)
        payload = SETUP_WORKER.encode()
        if len(payload) > 1024**2:
            raise safe.FixtureError("fixed setup worker exceeds its bound")
        (output / "replay_setup.py").write_bytes(payload)
        result["setup_worker_sha256"] = hashlib.sha256(payload).hexdigest()
        (output / "fixture.json").write_text(json.dumps({"version": 1, "nonce": nonce, "revision": args.revision,
            "uid": 12345, "kind": "core-full-regression", "bundle_sha256": result["bundle_sha256"]}) + "\n")
        image = json.loads(command(["docker", "image", "inspect", args.image], capture=True).stdout)
        if not isinstance(image, list) or len(image) != 1 or image[0].get("Id") != args.image:
            raise safe.FixtureError("exact existing local image missing")
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous[signum] = signal.signal(signum, cancel)
        command(safe.create_command(args.image, cidfile, nonce))
        cid = safe.read_cid(cidfile)
        result["container_id"] = cid
        inspect_owned()
        command(["docker", "start", cid])
        deadline = time.monotonic() + 40
        while command(["docker", "exec", cid, "systemctl", "is-active", "--quiet", "multi-user.target"], check=False, timeout=3).returncode:
            if time.monotonic() >= deadline:
                raise safe.FixtureError("private systemd startup deadline exceeded")
            time.sleep(0.25)
        command(["docker", "exec", cid, "mkdir", safe.FIXTURE])
        files = ("input.bundle", "fixture.json", "core_regression_live.py", "replay_setup.py")
        for name in files:
            command(["docker", "cp", str(output / name), cid + ":" + safe.FIXTURE + "/" + name])
        command(["docker", "exec", cid, "chown", "0:0", *(safe.FIXTURE + "/" + name for name in files)])
        command(["docker", "exec", cid, "chmod", "0444", safe.FIXTURE + "/fixture.json", safe.FIXTURE + "/core_regression_live.py", safe.FIXTURE + "/replay_setup.py"])
        command(["docker", "exec", cid, *safe.service_command("prepare", nonce, args.revision)], timeout=650, name="base-prepare")
        if not args.skip_extra_packages:
            command(["docker", "exec", cid, *root_setup("extra", nonce, args.revision)], timeout=650, name="extra-packages")
        command(["docker", "exec", cid, *root_setup("layout", nonce, args.revision)], timeout=650, name="replay-layout")
        if set(inspect_owned().get("NetworkSettings", {}).get("Networks", {})) != {"bridge"}:
            raise safe.FixtureError("unexpected preparation network")
        command(["docker", "network", "disconnect", "bridge", cid])
        if inspect_owned().get("NetworkSettings", {}).get("Networks"):
            raise safe.FixtureError("external network survived disconnect")
        planned = invoke("plan", ["plan"], capture=True)
        if planned.returncode:
            raise safe.FixtureError("candidate replay plan failed")
        plan = json.loads(planned.stdout)
        validate_plan(plan)
        (output / "plan.json").write_text(json.dumps(plan, indent=2) + "\n")
        prepared = invoke("prepare", ["prepare", "--checkout", SOURCE, "--sha", args.revision,
                                      "--version", args.version, "--nonce", nonce, "--output", REPLAY, "--sway-prefix", "/usr"])
        if prepared.returncode:
            raise safe.FixtureError("candidate replay preparation failed")
        # Preserve an honest whole 172-row Not-run matrix even if a later
        # launcher times out and its unsettled unit cannot safely be reused.
        initial = invoke("initial-assemble", ["assemble", "--output", REPLAY])
        if initial.returncode:
            raise safe.FixtureError("initial complete Not-run matrix could not be assembled")
        schedule = [(backend, "normal-launch") for backend in backends]
        schedule += [(backend, job) for backend in backends for job in selected if job != "normal-launch"]
        for backend, job in schedule:
            attempt = {"backend": backend, "job": job, "returncode": None}
            result["attempted_jobs"].append(attempt)
            try:
                completed = invoke(backend + "-" + job, ["run", "--output", REPLAY, backend, "--job", job])
                attempt["returncode"] = completed.returncode
            except subprocess.TimeoutExpired:
                attempt["timeout"] = True
                # Missing unit evidence after killing a Docker client cannot
                # prove that a queued start will never appear. Do not reuse it.
                raise safe.FixtureError("unsettled replay launcher timed out; no nonce-unit reuse")
        assembled = invoke("assemble", ["assemble", "--output", REPLAY, *(["--gate"] if args.gate else [])])
        result["assembly_returncode"] = assembled.returncode
    except (OSError, ValueError, KeyError, safe.FixtureError, subprocess.SubprocessError) as error:
        result["error"] = str(error) if isinstance(error, safe.FixtureError) else type(error).__name__
    finally:
        for signum in previous:
            signal.signal(signum, signal.SIG_IGN)
        try:
            if cid is None and cidfile.exists():
                cid = safe.read_cid(cidfile)
                result["container_id"] = cid
            if cid is not None:
                inspect_owned(False)
                try:
                    copied = output / "container"
                    copied.mkdir(mode=0o700)
                    transfer = command(["docker", "cp", cid + ":" + safe.EVIDENCE + "/.", str(copied)], timeout=90, check=False)
                    result["evidence_copied"] = transfer.returncode == 0
                finally:
                    inspect_owned(False)
                    removed = command(["docker", "rm", "--force", cid], timeout=30, check=False)
                    result["container_removed"] = removed.returncode == 0
        except (OSError, ValueError, safe.FixtureError, subprocess.SubprocessError):
            result["cleanup_error"] = "exact owned CID cleanup or evidence copy unavailable"
        finally:
            for signum, handler in previous.items():
                signal.signal(signum, handler)
            log.close()
        if plan is not None and result["evidence_copied"]:
            try:
                evidence = copied_evidence(output / "container/replay", nonce, args.revision, args.version, plan, backends, selected)
                result["evidence"] = evidence
                result["release_ready"] = evidence["release_ready"]
                result["execution_succeeded"] = bool(result["error"] is None and result["container_removed"]
                    and evidence["requested_execution_complete"] and len(result["attempted_jobs"]) == len(backends) * len(selected)
                    and all(attempt["returncode"] == 0 for attempt in result["attempted_jobs"])
                    and not evidence["row_results"]["fail"] and result.get("assembly_returncode") in (0, 1))
            except (OSError, ValueError, KeyError, ET.ParseError, safe.FixtureError) as error:
                result["evidence_error"] = str(error) if isinstance(error, safe.FixtureError) else type(error).__name__
        (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"execution_succeeded": result["execution_succeeded"], "release_ready": result["release_ready"],
                      "output": str(output), "container_id": cid}), flush=True)
    if args.gate:
        return 0 if result["execution_succeeded"] and result["release_ready"] and result.get("assembly_returncode") == 0 else 1
    return 0 if result["execution_succeeded"] and result.get("assembly_returncode") == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--version", default="1.3.0")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--job", action="append", default=[], choices=JOBS, help="Run only selected jobs; normal-launch always runs first")
    parser.add_argument("--backend", action="append", default=[], choices=("x11", "wayland"))
    parser.add_argument("--skip-extra-packages", action="store_true", help="Use only when Sway/input/TUI packages are already in the private image")
    parser.add_argument("--gate", action="store_true", help="Fail on every open release row, including manual conditions")
    args = parser.parse_args(argv)
    try:
        return execute(args)
    except (OSError, ValueError, safe.FixtureError):
        print("Core replay controller refused invalid private fixture inputs.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
