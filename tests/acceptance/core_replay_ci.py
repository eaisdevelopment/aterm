"""Own a capped disposable container for fresh integrated replay, never host UI/state.

Use --job normal-launch for the first diagnostic run. Without --gate, success
means the requested execution/evidence collection completed; it is never a
claim that all release conditions passed. With --gate every open row fails.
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
MILESTONE_IDS = {f"019/WM-{number:02d}" for number in range(1, 12)} | {"020/UI-01"}
EXTRAS = ("sway", "wtype", "grim", "x11-utils", "vim", "htop", "mc")
TEARDOWN_PIN = "b6ab9d17711b4870f40b42bfc5917b231e114e01"
TEARDOWN_BASELINE = "/home/core-regression/teardown-v1.0.0"
TEARDOWN_OUTPUT = "/opt/aterm-core-evidence/teardown"
TEARDOWN_CODE = ("tests/acceptance/core_teardown_comparison_live.py",
                 *("tests/acceptance/core_replay/" + name for name in ("common.py", "safety.py", "scope.py")))
TEARDOWN_EXITS = {"success": 0, "failure": 7, "cancel": 143, "timeout": 143}

# This fixed preparation code runs as UID 12345 in the same verified SYSTEM
# service as the comparison parent. It never runs in an inner scope or host.
TEARDOWN_WORKER = r'''"""Prepare pinned supporting evidence only inside the private replay service."""
import hashlib
import json
import os
from pathlib import Path
import resource
import stat
import subprocess
import sys
import tarfile

source = Path("/home/core-regression/source")
baseline = Path("/home/core-regression/teardown-v1.0.0")
output = Path("/opt/aterm-core-evidence/teardown")
pin = "b6ab9d17711b4870f40b42bfc5917b231e114e01"
nonce, revision, version, encoded = sys.argv[1:]
expected = json.loads(encoded)
required = {"tests/acceptance/core_teardown_comparison_live.py", *("tests/acceptance/core_replay/" + name for name in ("common.py", "safety.py", "scope.py"))}
if set(expected) != required:
    raise SystemExit("unexpected comparison code inventory")
observed_blobs = {}
for relative, checksum in expected.items():
    path = source / relative
    details = path.lstat()
    if not stat.S_ISREG(details.st_mode) or path.resolve() != path or details.st_size > 1024**2:
        raise SystemExit("unsafe comparison source")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != checksum:
        raise SystemExit("comparison source differs from reviewed frozen bytes")
    observed_blobs[relative] = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
sys.path.insert(0, str(source / "tests/acceptance/core_replay"))
from common import check_checkout, fixture_guard, git
proof = fixture_guard(nonce, revision)
check_checkout(source, revision, version)
for relative, blob in observed_blobs.items():
    if git(source, "rev-parse", revision + ":" + relative) != blob:
        raise SystemExit("comparison source differs from candidate Git tree")
if git(source, "rev-parse", "refs/tags/v1.0.0^{commit}") != pin:
    raise SystemExit("baseline release tag differs from immutable pin")
if baseline.exists() or baseline.is_symlink() or output.exists() or output.is_symlink():
    raise SystemExit("comparison requires fresh private fixture output")
output.mkdir(mode=0o700)
baseline.mkdir(mode=0o700)
environment = {"PATH":"/usr/bin:/bin", "LANG":"C", "HOME":"/nonexistent/core-replay",
    "GIT_CONFIG_NOSYSTEM":"1", "GIT_CONFIG_GLOBAL":"/dev/null", "GIT_TERMINAL_PROMPT":"0", "GIT_NO_LAZY_FETCH":"1"}
archive = output / "baseline-source.tar"
def archive_limit():
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 * 1024**2, 64 * 1024**2))
with archive.open("xb") as stream:
    subprocess.run(["/usr/bin/git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
        "-c", "safe.directory=" + str(source), "-c", "tar.umask=0022", "-C", str(source),
        "archive", "--format=tar", pin], env=environment, stdin=subprocess.DEVNULL,
        stdout=stream, stderr=subprocess.DEVNULL, timeout=30, check=True, preexec_fn=archive_limit)
with tarfile.open(archive) as packed:
    members = packed.getmembers()
    if len(members) > 20000 or sum(member.size for member in members) > 64 * 1024**2:
        raise SystemExit("pinned baseline archive outside fixture bound")
    packed.extractall(baseline, filter="data")
marker = "1.0.0\n" + pin + "\n"
with (baseline / "_version.txt").open("x") as stream:
    stream.write(marker)
archive.unlink()
blobs = {}
for line in git(source, "ls-tree", "-r", pin, "--", "aterm").splitlines():
    header, relative = line.split("\t", 1)
    mode, kind, checksum = header.split()
    if mode not in ("100644", "100755") or kind != "blob":
        raise SystemExit("unsupported baseline package inventory")
    blobs[relative] = checksum
receipt = {"format":1,"candidate":revision,"package_version":version,"nonce":nonce,"source":str(source),
    "code_sha256":expected,"fixture":proof,"supporting_process_only":True,"rows_promoted":False,
    "baseline":{"revision":pin,"version":"1.0.0","source":str(baseline),"package_blobs":blobs,
        "marker_sha256":hashlib.sha256(marker.encode()).hexdigest()}}
with (output / "inputs.json").open("x") as stream:
    json.dump(receipt, stream, sort_keys=True)
    stream.write("\n")
# All comparison/log children inherit a finite per-file output bound. The fixed
# source exporter above has its separate finite archive bound.
resource.setrlimit(resource.RLIMIT_FSIZE, (8 * 1024**2, 8 * 1024**2))
os.execve("/usr/bin/python3", ["/usr/bin/python3", "-I", str(source / "tests/acceptance/core_teardown_comparison_live.py"),
    "run", "--candidate", str(source), "--sha", revision, "--version", version,
    "--baseline", str(baseline), "--nonce", nonce, "--output", str(output / "results")],
    {"PATH":"/usr/bin:/bin","LANG":"C.UTF-8","HOME":"/home/core-regression",
     "XDG_RUNTIME_DIR":"/run/user/12345","DBUS_SESSION_BUS_ADDRESS":"unix:path=/run/user/12345/bus",
     "PYTHONDONTWRITEBYTECODE":"1"})
'''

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
    if (not isinstance(plan, dict) or not isinstance(plan.get("rows"), dict) or len(plan["rows"]) != 98
            or not (MANUAL_IDS | MILESTONE_IDS) <= set(plan["rows"]) or not isinstance(plan.get("jobs"), dict)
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


def replay_command(nonce: str, arguments: list[str], *, script: str = SCRIPT) -> list[str]:
    return ["systemd-run", "--system", "--wait", "--pipe", "--collect", "--quiet", "--no-ask-password",
            "--expand-environment=no", "--unit=aterm-core-replay-" + nonce + ".service",
            "--description=ATerm core replay " + nonce, "--property=Type=exec",
            "--property=User=12345", "--property=Group=12345", "--property=WorkingDirectory=" + SOURCE,
            "--property=MemoryMax=1792M", "--property=MemorySwapMax=0", "--property=TasksMax=448",
            "--property=RuntimeMaxSec=900", "--property=TimeoutStopSec=20", "--property=KillMode=control-group",
            "--property=OOMPolicy=kill", "--property=SendSIGKILL=yes", "--property=UMask=0077",
            "--setenv=HOME=/home/core-regression", "--setenv=XDG_RUNTIME_DIR=/run/user/12345",
            "--setenv=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/12345/bus", "--setenv=PYTHONDONTWRITEBYTECODE=1",
            "--", "/usr/bin/python3", "-I", script, *arguments]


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


def teardown_log_limit() -> None:
    """Cap the optional Docker client's streamed log independently of container caps."""
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 * 1024**2, 8 * 1024**2))


def teardown_records(path: Path) -> list[dict]:
    artifact_hash(path)
    if path.stat().st_size > 8 * 1024**2:
        raise safe.FixtureError("comparison log exceeds its bound")
    result = [json.loads(line) for line in path.read_text().splitlines() if line.startswith("{")]
    if any(not isinstance(value, dict) for value in result):
        raise safe.FixtureError("comparison log has a non-object record")
    return result


def teardown_scope(proof: dict, nonce: str, revision: str, *, inner: bool) -> str:
    if (not isinstance(proof, dict) or proof.get("uid") != 12345 or proof.get("nonce") != nonce
            or proof.get("candidate") != revision or proof.get("external_network") != "disconnected"):
        raise safe.FixtureError("comparison scope fixture identity differs")
    unit, group = proof.get("unit"), proof.get("cgroup")
    pattern = r"aterm-accept-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\.scope"
    if (not isinstance(unit, str) or (not re.fullmatch(pattern, unit) if inner
            else unit != "aterm-core-replay-" + nonce + ".service") or not isinstance(group, str)):
        raise safe.FixtureError("comparison scope unit differs")
    path = Path(group)
    if (not path.is_absolute() or str(path) != group or ".." in path.parts or path.name != unit
            or "init.scope" in path.parts or any("spawn-" in part for part in path.parts)
            or (inner and path.parent.name != "aterm-replay.slice")):
        raise safe.FixtureError("comparison cgroup placement differs")
    limits = proof.get("kernel_limits")
    if not isinstance(limits, dict):
        raise safe.FixtureError("comparison kernel bounds are absent")
    for name, maximum in (("memory.max", (1536 if inner else 1792) * 1024**2),
                          ("pids.max", 384 if inner else 448)):
        if type(limits.get(name)) is not int or not 0 < limits[name] <= maximum:
            raise safe.FixtureError("comparison kernel bounds differ")
    return group


def teardown_processes(values: list, group: str, *, nonempty: bool = False) -> set[tuple[int, int]]:
    if not isinstance(values, list) or len(values) > 32 or (nonempty and not values):
        raise safe.FixtureError("comparison process inventory is invalid")
    identities = set()
    for value in values:
        if (not isinstance(value, dict) or set(value) != {"pid", "start_ticks", "cgroup"}
                or type(value["pid"]) is not int or not 0 < value["pid"] < 2**31
                or type(value["start_ticks"]) is not int or value["start_ticks"] <= 0
                or value["cgroup"] != group):
            raise safe.FixtureError("comparison process identity is invalid")
        identities.add((value["pid"], value["start_ticks"]))
    if len(identities) != len(values):
        raise safe.FixtureError("duplicate comparison process identity")
    return identities


def copied_teardown(root: Path, nonce: str, revision: str, version: str,
                    expected_code: dict[str, str]) -> dict:
    """Independently validate all twelve process-only cases; never promote a row."""
    inputs = bounded_json(root / "inputs.json", 131072)
    summary = bounded_json(root / "results/summary.json", 131072)
    if (not isinstance(inputs, dict) or inputs.get("format") != 1
            or tuple(inputs.get(key) for key in ("candidate", "package_version", "nonce", "source")) != (revision, version, nonce, SOURCE)
            or inputs.get("code_sha256") != expected_code or set(expected_code) != set(TEARDOWN_CODE)
            or inputs.get("supporting_process_only") is not True or inputs.get("rows_promoted") is not False):
        raise safe.FixtureError("comparison frozen input identity differs")
    for checksum in expected_code.values():
        if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
            raise safe.FixtureError("comparison code hash is invalid")
    teardown_scope(inputs.get("fixture"), nonce, revision, inner=False)
    baseline = inputs.get("baseline")
    marker = hashlib.sha256(("1.0.0\n" + TEARDOWN_PIN + "\n").encode()).hexdigest()
    if (not isinstance(baseline, dict) or baseline.get("revision") != TEARDOWN_PIN
            or baseline.get("version") != "1.0.0" or baseline.get("source") != TEARDOWN_BASELINE
            or baseline.get("marker_sha256") != marker or not isinstance(baseline.get("package_blobs"), dict)
            or not 0 < len(baseline["package_blobs"]) <= 1000):
        raise safe.FixtureError("comparison baseline pin or inventory differs")
    for relative, checksum in baseline["package_blobs"].items():
        path = Path(relative)
        if (not relative.startswith("aterm/") or path.is_absolute() or ".." in path.parts
                or not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{40}", checksum)):
            raise safe.FixtureError("comparison baseline blob inventory is invalid")
    if (not isinstance(summary, dict) or summary.get("candidate") != revision or summary.get("version") != version
            or summary.get("pass") is not True or summary.get("fixture") != inputs["fixture"]
            or summary.get("baseline") != {key: baseline[key] for key in ("revision", "version", "package_blobs")}
            or summary.get("physical_dialog_input") != "not tested; real close controller with presentation adapter"
            or summary.get("harness_provenance") != "new common bounded harness for both products; no historical harness claim"
            or not isinstance(summary.get("records"), list) or len(summary["records"]) != 12):
        raise safe.FixtureError("comparison summary identity, coverage or supporting scope differs")
    expected = {(pin, kind, variant) for pin in (TEARDOWN_PIN, revision)
                for kind, variants in (("product", ("direct", "wrapped")), ("harness", tuple(TEARDOWN_EXITS)))
                for variant in variants}
    seen, units, attempts, artifacts = set(), set(), set(), {}
    for record in summary["records"]:
        if not isinstance(record, dict):
            raise safe.FixtureError("invalid comparison case")
        pin, kind = record.get("revision"), record.get("kind")
        variant = record.get("style" if kind == "product" else "mode")
        if not all(isinstance(value, str) for value in (pin, kind, variant)):
            raise safe.FixtureError("comparison case identity is invalid")
        key = (pin, kind, variant)
        if key not in expected or key in seen:
            raise safe.FixtureError("missing, duplicated or unexpected comparison case")
        seen.add(key)
        wanted_version = "1.0.0" if pin == TEARDOWN_PIN else version
        if (record.get("version") != wanted_version or record.get("pass") is not True
                or record.get("outer_adjacent_preserved") is not True):
            raise safe.FixtureError("comparison case failed or adjacent process changed")
        state = record.get("private_state")
        if not isinstance(state, str) or not re.fullmatch(r"/tmp/ct-[a-z0-9_]{8}", state):
            raise safe.FixtureError("comparison case state identity differs")
        attempt = Path(state).name
        if attempt in attempts:
            raise safe.FixtureError("comparison attempt reused")
        attempts.add(attempt)
        stem = pin[:12] + "-" + kind + "-" + variant
        copied_record = bounded_json(root / "results" / (stem + ".json"), 131072)
        if copied_record != record:
            raise safe.FixtureError("comparison case differs from copied artifact")
        log = root / "results" / (stem + ".log")
        rows = teardown_records(log)
        scopes = [row for row in rows if row.get("core_replay_scope") == 1 and row.get("attempt") == attempt]
        cleanups = [row for row in rows if row.get("core_replay_cleanup") == 1 and row.get("attempt") == attempt]
        if len(scopes) != 1 or len(cleanups) != 1 or cleanups[0] != record.get("cleanup"):
            raise safe.FixtureError("comparison actual scope or cleanup receipt missing")
        proof, cleanup = scopes[0], cleanups[0]
        group = teardown_scope(proof, nonce, revision, inner=True)
        unit = proof["unit"]
        if unit in units or cleanup.get("unit") != unit:
            raise safe.FixtureError("comparison scope identity reused or changed")
        units.add(unit)
        if (tuple(cleanup.get(name) for name in ("candidate", "version", "nonce")) != (revision, version, nonce)
                or cleanup.get("verified") is not True or cleanup.get("empty") is not True
                or cleanup.get("scope_failed") is not False):
            raise safe.FixtureError("comparison cleanup is unverified or failed")
        if cleanup.get("scope_result") != "success" and not (
                cleanup.get("scope_result") == "unknown: unit absent" and cleanup.get("unit_absent") is True
                and cleanup.get("launcher_settled") is True):
            raise safe.FixtureError("comparison scope result is unknown or failed")
        if kind == "product":
            source = TEARDOWN_BASELINE if pin == TEARDOWN_PIN else SOURCE
            confirmation = record.get("confirmation")
            if (record.get("public_api") != "aterm.terminal_close.TerminalClose.start"
                    or record.get("module") != source + "/aterm/terminal_close.py"
                    or record.get("adjacent_preserved") is not True
                    or type(record.get("uncertain_survivor_warning")) is not bool
                    or record.get("scope") != {name: value for name, value in proof.items() if name not in ("core_replay_scope", "attempt")}
                    or not isinstance(confirmation, list) or len(confirmation) != 1
                    or not isinstance(confirmation[0], dict)
                    or confirmation[0].get("session") != "aterm_t_" + variant or confirmation[0].get("live") is not True
                    or type(confirmation[0].get("process_count")) is not int or confirmation[0]["process_count"] < 1):
                raise safe.FixtureError("comparison actual public close path identity differs")
            before = teardown_processes(record.get("processes_before"), group, nonempty=True)
            pane = record.get("pane_before")
            if (not isinstance(pane, dict) or set(pane) != {"server", "session", "created", "pane", "pid"}
                    or any(type(pane[name]) is not int or pane[name] <= 0 for name in ("server", "created", "pid"))
                    or not isinstance(pane["session"], str) or not re.fullmatch(r"\$[0-9]+", pane["session"])
                    or not isinstance(pane["pane"], str) or not re.fullmatch(r"%[0-9]+", pane["pane"])
                    or pane["pid"] not in {pid for pid, _started in before}):
                raise safe.FixtureError("comparison pane identity is absent or differs")
            survivors = teardown_processes(record.get("survivors_after_product_close"), group)
            if not survivors <= before or (pin == revision and survivors):
                raise safe.FixtureError("candidate survivors or unowned baseline survivors")
            observed = [row for row in rows if row.get("check") == "016.SC005.product-close"]
            if len(observed) != 1 or any(observed[0].get(name) != record.get(name) for name in observed[0]):
                raise safe.FixtureError("comparison actual product observation differs")
        else:
            if (type(record.get("returncode")) is not int or record["returncode"] != TEARDOWN_EXITS[variant]
                    or record.get("deadline_expired") is not (variant == "timeout")
                    or record.get("survivors") != [] or record.get("common_new_harness") is not True
                    or record.get("product_close_invoked") is not False):
                raise safe.FixtureError("comparison exit mode or survivor observation differs")
        artifacts[stem + ".log"] = artifact_hash(log)
        artifacts[stem + ".json"] = artifact_hash(root / "results" / (stem + ".json"))
    if seen != expected or any((root / "results").glob("*.failure.json")):
        raise safe.FixtureError("comparison coverage incomplete or failed attempt retained")
    return {"validated": True, "candidate": revision, "version": version, "nonce": nonce,
            "baseline": TEARDOWN_PIN, "cases": 12, "scope": "supporting process-only comparison",
            "per_display_acceptance": False, "rows_promoted": False, "artifacts": artifacts,
            "summary_sha256": artifact_hash(root / "results/summary.json"), "inputs_sha256": artifact_hash(root / "inputs.json")}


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
    if (not isinstance(rows, list) or len(rows) != 196 or len(expected) != 196
            or any(not isinstance(row, dict) for row in rows)
            or {(row.get("id"), row.get("display")) for row in rows} != expected
            or any(row.get("commit") != revision or row.get("version") != version
                   or row.get("result") not in ("pass", "fail", "not-run")
                   or (row.get("id") in (MANUAL_IDS | MILESTONE_IDS) and row.get("result") == "pass") for row in rows)):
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
    return {"matrix_rows": 196, "row_results": {state: sum(row["result"] == state for row in rows) for state in ("pass", "fail", "not-run")},
            "attempt_results": outcomes, "normal_launcher": normal["results"],
            "requested_execution_complete": (all(row["status"] in ("complete", "not-run") for row in outcomes)
                                              and all(normal["results"][backend] == "pass" for backend in backends)),
            "release_ready": all(row["result"] == "pass" for row in rows) and all(value == "pass" for value in normal["results"].values())}


def execute(args: argparse.Namespace) -> int:
    backends, selected = selection(args)
    teardown_requested = bool(getattr(args, "teardown_comparison", False))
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
    result["teardown_comparison"] = {"requested": teardown_requested, "validated": False,
        "supporting_process_only": True, "per_display_acceptance": False, "rows_promoted": False}
    log = (output / "controller.log").open("xb")
    previous = {}
    plan = None
    comparison_code = {}

    def cancel(_signum: int, _frame: object) -> None:
        raise safe.FixtureError("private replay interrupted")

    def command(argv: list[str], timeout: int = 30, *, capture: bool = False, check: bool = True,
                name: str | None = None, bounded_log: bool = False) -> subprocess.CompletedProcess:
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
                                           env=environment, timeout=timeout,
                                           preexec_fn=teardown_log_limit if bounded_log else None)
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

    def invoke(name: str, arguments: list[str], *, capture: bool = False, script: str = SCRIPT,
               bounded_log: bool = False) -> subprocess.CompletedProcess:
        retired()  # Never reuse the nonce unit while a previous job can still run.
        if inspect_owned().get("NetworkSettings", {}).get("Networks"):
            raise safe.FixtureError("replay network reappeared")
        try:
            completed = command(["docker", "exec", cid, *replay_command(nonce, arguments, script=script)], timeout=960,
                                capture=capture, check=False, name=name, bounded_log=bounded_log)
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
        if teardown_requested:
            checkout = Path(__file__).absolute().parents[2]
            for relative in TEARDOWN_CODE:
                frozen = output / "teardown-code" / relative
                frozen.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                comparison_code[relative] = safe.freeze(checkout / relative, frozen, 1024**2)
            (output / "teardown_phase.py").write_bytes(TEARDOWN_WORKER.encode())
            result["teardown_comparison"]["code_sha256"] = comparison_code
            result["teardown_comparison"]["phase_worker_sha256"] = hashlib.sha256(TEARDOWN_WORKER.encode()).hexdigest()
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
        files = ("input.bundle", "fixture.json", "core_regression_live.py", "replay_setup.py",
                 *(("teardown_phase.py",) if teardown_requested else ()))
        for name in files:
            command(["docker", "cp", str(output / name), cid + ":" + safe.FIXTURE + "/" + name])
        command(["docker", "exec", cid, "chown", "0:0", *(safe.FIXTURE + "/" + name for name in files)])
        command(["docker", "exec", cid, "chmod", "0444", safe.FIXTURE + "/fixture.json", safe.FIXTURE + "/core_regression_live.py", safe.FIXTURE + "/replay_setup.py"])
        if teardown_requested:
            command(["docker", "exec", cid, "chmod", "0444", safe.FIXTURE + "/teardown_phase.py"])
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
        # Preserve an honest whole 196-row Not-run matrix even if a later
        # launcher times out and its unsettled unit cannot safely be reused.
        initial = invoke("initial-assemble", ["assemble", "--output", REPLAY])
        if initial.returncode:
            raise safe.FixtureError("initial complete Not-run matrix could not be assembled")
        if teardown_requested:
            compared = invoke("teardown-comparison", [nonce, args.revision, args.version,
                json.dumps(comparison_code, sort_keys=True)], script=safe.FIXTURE + "/teardown_phase.py", bounded_log=True)
            result["teardown_comparison"]["returncode"] = compared.returncode
            if compared.returncode:
                raise safe.FixtureError("supporting teardown comparison failed; rows remain unpromoted")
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
            if teardown_requested:
                try:
                    result["teardown_comparison"].update(copied_teardown(output / "container/teardown", nonce,
                        args.revision, args.version, comparison_code))
                except (OSError, ValueError, KeyError, safe.FixtureError) as error:
                    result["teardown_comparison"]["evidence_error"] = str(error) if isinstance(error, safe.FixtureError) else type(error).__name__
            try:
                evidence = copied_evidence(output / "container/replay", nonce, args.revision, args.version, plan, backends, selected)
                result["evidence"] = evidence
                result["release_ready"] = evidence["release_ready"]
                result["execution_succeeded"] = bool(result["error"] is None and result["container_removed"]
                    and evidence["requested_execution_complete"] and len(result["attempted_jobs"]) == len(backends) * len(selected)
                    and all(attempt["returncode"] == 0 for attempt in result["attempted_jobs"])
                    and (not teardown_requested or (result["teardown_comparison"]["validated"]
                         and result["teardown_comparison"].get("returncode") == 0))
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
    parser.add_argument("--teardown-comparison", action="store_true",
                        help="Also run the pinned 1.0/candidate process-only comparison; never promote 016 rows")
    args = parser.parse_args(argv)
    try:
        return execute(args)
    except (OSError, ValueError, safe.FixtureError):
        print("Core replay controller refused invalid private fixture inputs.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
