"""Full regression inside the nonce-bound disposable core systemd fixture only.

The root supervisor and private UID workers remain in one bounded system
service. Container caps also cover any explicitly created sibling user units.
Alive-only entry-point evidence is deliberately separate from mapped GUI proof.
"""

from __future__ import annotations

import argparse
import ast
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shlex
import signal
import stat
import subprocess
import sys
import time
import xml.etree.ElementTree as ET


FIXTURE = Path("/opt/aterm-core-regression")
EVIDENCE = Path("/opt/aterm-core-evidence")
BASE = Path("/home/core-regression")
SOURCE = BASE / "source"
UID = 12345
REQUIRED_STEPS = {"actual_display", "entrypoint_alive_only", "mapped_window", "pytest",
                  "schema_compatibility", "session_smoke", "lint", "mutation"}
PACKAGES = ["python3-pytest", "python3-pil", "python3-pyflakes", "git", "xdotool", "xclip",
            "wl-clipboard", "scrot", "libglib2.0-bin"]


class RegressionError(RuntimeError):
    """Fixture or regression evidence is incomplete or contradictory."""


def read_json(path: Path, limit: int = 1024 * 1024) -> dict:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise RegressionError("unsafe fixture JSON")
        content = bytearray()
        while len(content) <= limit:
            chunk = os.read(descriptor, min(65536, limit + 1 - len(content)))
            if not chunk:
                break
            content.extend(chunk)
        if len(content) > limit:
            raise RegressionError("oversized fixture JSON")
        value = json.loads(content)
        if not isinstance(value, dict):
            raise RegressionError("fixture JSON is not an object")
        return value
    finally:
        os.close(descriptor)


def duration_us(value: str) -> int:
    if value.isdigit():
        return int(value)
    units = {"us": 1, "ms": 1000, "s": 10**6, "min": 60 * 10**6, "h": 3600 * 10**6}
    tokens = re.findall(r"([0-9]+(?:\.[0-9]{1,6})?)(us|ms|s|min|h)", value)
    if not tokens or " ".join(number + unit for number, unit in tokens) != value:
        raise RegressionError("unverified finite runtime limit")
    return int(sum(Decimal(number) * units[unit] for number, unit in tokens))


def fixture_guard(nonce: str, revision: str, phase: str, *, worker: bool = False) -> dict:
    expected_uid = UID if worker else 0
    if (os.getuid() != expected_uid or not re.fullmatch(r"[0-9a-f]{32}", nonce)
            or not re.fullmatch(r"[0-9a-f]{40}", revision)
            or not Path("/.dockerenv").is_file() or Path("/proc/1/comm").read_text().strip() != "systemd"):
        raise RegressionError("not the disposable systemd core fixture")
    marker_path = FIXTURE / "fixture.json"
    marker_stat = marker_path.lstat()
    marker = read_json(marker_path, 4096)
    if (not stat.S_ISREG(marker_stat.st_mode) or marker_stat.st_uid != 0
            or stat.S_IMODE(marker_stat.st_mode) != 0o444
            or set(marker) != {"version", "nonce", "revision", "uid", "kind", "bundle_sha256"}
            or marker.get("version") != 1 or marker.get("nonce") != nonce
            or marker.get("revision") != revision or marker.get("uid") != UID
            or marker.get("kind") != "core-full-regression"):
        raise RegressionError("private fixture marker does not match")
    release = dict(line.split("=", 1) for line in Path("/etc/os-release").read_text().splitlines() if "=" in line)
    if release.get("ID", "").strip('"') != "ubuntu" or release.get("VERSION_ID", "").strip('"') != "24.04":
        raise RegressionError("Ubuntu 24.04 fixture required")
    unit = f"aterm-core-{phase}-{nonce}.service"
    group_line = Path("/proc/self/cgroup").read_text().strip()
    if not group_line.startswith("0::/") or "\n" in group_line:
        raise RegressionError("unified cgroup placement required")
    group = group_line[3:]
    parts = Path(group).parts
    if (".." in parts or str(Path(group)) != group or Path(group).name != unit
            or "init.scope" in parts or any("spawn-" in part for part in parts)):
        raise RegressionError("heavy fixture must run outside init/pane scopes")
    directory = Path("/sys/fs/cgroup") / group.removeprefix("/")
    kernel_limits = {}
    for name, maximum in (("memory.max", 1792 * 1024**2), ("pids.max", 448)):
        value = (directory / name).read_text().strip()
        if not value.isdigit() or not 0 < int(value) <= maximum:
            raise RegressionError("fixture kernel limits are unavailable")
        kernel_limits[name] = int(value)
    if (directory / "memory.swap.max").read_text().strip() != "0" or (directory / "memory.oom.group").read_text().strip() != "1":
        raise RegressionError("fixture swap/OOM group protection is unavailable")
    runtime = None
    if not worker:
        content = subprocess.check_output(["systemctl", "show", "--property=Id,MainPID,RuntimeMaxUSec,KillMode,SendSIGKILL,OOMPolicy",
                                           "--", unit], text=True, timeout=5)
        values = dict(line.split("=", 1) for line in content.splitlines() if "=" in line)
        runtime = duration_us(values.get("RuntimeMaxUSec", ""))
        if (values.get("Id") != unit or values.get("MainPID") != str(os.getpid())
                or values.get("KillMode") != "control-group" or values.get("SendSIGKILL") != "yes"
                or values.get("OOMPolicy") != "kill"
                or not 0 < runtime <= (600 if phase == "prepare" else 900) * 10**6):
            raise RegressionError("root service runtime and ownership are unverified")
    if phase == "root" and set(os.listdir("/sys/class/net")) != {"lo"}:
        raise RegressionError("tests require all external network interfaces disconnected")
    return {"unit": unit, "cgroup": group, "uid": expected_uid, "nonce": nonce, "revision": revision,
            "kernel_limits": kernel_limits, "swap_max": 0, "oom_group": 1, "runtime_max_us": runtime,
            "external_network_disconnected": phase == "root"}


def private_environment(base: Path) -> dict[str, str]:
    base.mkdir(mode=0o700)
    environment = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1",
                   "PYTHONPATH": str(SOURCE), "ATERM_NO_SCOPE": "1", "NO_AT_BRIDGE": "1",
                   "GTK_A11Y": "none", "GSETTINGS_BACKEND": "memory", "GIO_USE_VFS": "local",
                   "GTK_USE_PORTAL": "0", "G_DEBUG": "fatal-criticals"}
    for variable, name in (("HOME", "home"), ("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"),
                           ("XDG_STATE_HOME", "state"), ("XDG_CACHE_HOME", "cache"),
                           ("XDG_RUNTIME_DIR", "runtime"), ("TMUX_TMPDIR", "tmux"), ("TMPDIR", "tmp")):
        path = base / name
        path.mkdir(mode=0o700)
        environment[variable] = str(path)
    environment["ATERM_TELEMETRY_RUNTIME"] = environment["XDG_RUNTIME_DIR"]
    return environment


def prepare(nonce: str, revision: str) -> None:
    proof = fixture_guard(nonce, revision, "prepare")
    EVIDENCE.mkdir(mode=0o700)
    os.chown(EVIDENCE, UID, UID)
    (EVIDENCE / "prepare-proof.json").write_text(json.dumps(proof, indent=2) + "\n")
    environment = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "DEBIAN_FRONTEND": "noninteractive"}
    subprocess.run(["apt-get", "-o", "Acquire::Retries=2", "-o", "Acquire::http::Timeout=15", "update"],
                   check=True, env=environment, timeout=180)
    subprocess.run(["apt-get", "-y", "--no-install-recommends", "-o", "Acquire::Retries=2",
                    "-o", "Acquire::http::Timeout=15", "install", *PACKAGES],
                   check=True, env=environment, timeout=240)
    try:
        account = pwd.getpwuid(UID)
    except KeyError:
        subprocess.run(["useradd", "--uid", str(UID), "--user-group", "--create-home", "--shell", "/bin/bash",
                        "core-regression"], check=True, timeout=10)
        account = pwd.getpwuid(UID)
    if account.pw_gid != UID:
        raise RegressionError("fixture UID/GID collision")
    BASE.mkdir(mode=0o700, exist_ok=True)
    if BASE.is_symlink():
        raise RegressionError("unsafe fixture user directory")
    BASE.chmod(0o700)
    os.chown(BASE, UID, UID)
    # The input bundle is immutable root-owned private fixture data, never a host mount.
    if hashlib.sha256((FIXTURE / "input.bundle").read_bytes()).hexdigest() != read_json(FIXTURE / "fixture.json")["bundle_sha256"]:
        raise RegressionError("frozen Git bundle digest differs")
    subprocess.run(["git", "-c", "protocol.ext.allow=never", "clone", "--no-hardlinks", "--no-checkout",
                    str(FIXTURE / "input.bundle"), str(SOURCE)], check=True, timeout=60)
    subprocess.run(["git", "checkout", "--detach", revision], cwd=SOURCE, check=True, timeout=20)
    if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=SOURCE, text=True, timeout=5).strip() != revision:
        raise RegressionError("checkout differs from exact revision")
    if subprocess.check_output(["git", "rev-parse", "--is-shallow-repository"], cwd=SOURCE, text=True, timeout=5).strip() != "false":
        raise RegressionError("schema compatibility requires full Git history")
    tree = ast.parse((SOURCE / "tests/acceptance/schema_compatibility.py").read_text())
    pins = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "RELEASES" for target in node.targets)]
    if len(pins) != 1 or not pins[0]:
        raise RegressionError("historical schema pins missing")
    for tag, _schema, commit in pins[0]:
        actual = subprocess.check_output(["git", "rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}"],
                                         cwd=SOURCE, text=True, timeout=5).strip()
        if actual != commit:
            raise RegressionError("historical schema tag differs from its pin")
    # All recursive source ownership work is inside the bounded preparation service.
    subprocess.run(["chown", "-R", f"{UID}:{UID}", str(SOURCE)], check=True, timeout=30)
    subprocess.run(["systemctl", "start", f"user@{UID}.service"], check=True, timeout=15)
    (EVIDENCE / "source.json").write_text(json.dumps({"revision": revision, "historical_pins": pins[0]}) + "\n")


def strict_junit(path: Path) -> dict:
    if path.is_symlink() or not 0 < path.stat().st_size <= 32 * 1024**2:
        raise RegressionError("missing, unsafe or oversized JUnit report")
    report = ET.parse(path)
    cases = report.findall(".//testcase")
    suites = report.findall(".//testsuite")
    if not cases or report.findall(".//skipped") or report.findall(".//failure") or report.findall(".//error"):
        raise RegressionError("JUnit has no cases, skips, failures or errors")
    if (not suites or any(not suite.get("tests", "").isdigit() for suite in suites)
            or sum(int(suite.get("tests")) for suite in suites) != len(cases)
            or any(suite.get(key, "0") != "0" for suite in suites for key in ("skipped", "failures", "errors"))):
        raise RegressionError("JUnit declared counts are incomplete or inconsistent")
    name = "test_clipboard_shortcuts_with_a_real_vte_and_tmux_pane"
    required = {f"{name}[tmux-mouse-off]", f"{name}[tmux-mouse-on]"}
    if not required <= {case.get("name") for case in cases}:
        raise RegressionError("live clipboard tests must run with tmux mouse both off and on")
    return {"tests": len(cases), "skipped": 0, "failures": 0, "errors": 0}


def schema_evidence(path: Path, revision: str, backend: str) -> dict:
    tree = ast.parse((SOURCE / "tests/acceptance/schema_compatibility.py").read_text())
    pins = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "RELEASES" for target in node.targets)]
    if len(pins) != 1 or not pins[0] or path.stat().st_size > 1024 * 1024:
        raise RegressionError("schema coverage pins or output missing")
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    expected = {commit for _tag, _schema, commit in pins[0]} | {revision}
    if (len(rows) != len(pins[0]) + 1 or any(not isinstance(row, dict) for row in rows)
            or {row.get("source_commit") for row in rows} != expected
            or any(row.get("target_commit") != revision or row.get("display") != backend
                   or not row.get("identity") for row in rows)):
        raise RegressionError("historical schema GUI coverage is incomplete")
    return {"rows": len(rows), "historical_tags": [pin[0] for pin in pins[0]], "display": backend}


def step(name: str, command: list[str], environment: dict[str, str], output: Path,
         seconds: int) -> dict:
    started = time.monotonic()
    result = {"passed": False, "returncode": None, "timeout": False}
    with (output / (name + ".log")).open("xb") as log:
        process = subprocess.Popen(command, cwd=SOURCE, env=environment, stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            result["returncode"] = process.wait(timeout=seconds)
            result["passed"] = result["returncode"] == 0
        except subprocess.TimeoutExpired:
            result["timeout"] = True
            os.killpg(process.pid, signal.SIGKILL)  # Only the newly created private command session.
            process.wait(timeout=5)
    result["elapsed_seconds"] = round(time.monotonic() - started, 3)
    return result


def entrypoint_probe(backend: str, nonce: str, revision: str) -> int:
    """Observe the actual normal-entry Python child inside an already private bus."""

    fixture_guard(nonce, revision, "root", worker=True)
    output = EVIDENCE / backend
    command = ["/usr/bin/python3", "-m", "aterm"]
    path = output / "entrypoint_alive_only.log"
    with path.open("xb") as log:
        process = subprocess.Popen(command, cwd=SOURCE, env=dict(os.environ), stdin=subprocess.DEVNULL,
                                   stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            try:
                process.wait(timeout=8)
                survived = False
            except subprocess.TimeoutExpired:
                survived = True
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGTERM)
                try:
                    process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait(timeout=3)
    proof = {"passed": survived and path.stat().st_size == 0, "survived_seconds": 8 if survived else 0,
             "actual_entrypoint_pid": process.pid, "mapped_window_proven": False, "log_bytes": path.stat().st_size}
    (output / "entrypoint-proof.json").write_text(json.dumps(proof) + "\n")
    return 0 if proof["passed"] else 1


def alive_only(environment: dict[str, str], output: Path, backend: str, nonce: str, revision: str) -> dict:
    command = ["dbus-run-session", "--config-file=" + str(SOURCE / "tests/acceptance/isolated-session.conf"),
               "--", "/usr/bin/python3", str(Path(__file__).resolve()), "--entrypoint", backend,
               "--nonce", nonce, "--revision", revision]
    result = step("entrypoint_probe", command, environment, output, 20)
    try:
        proof = read_json(output / "entrypoint-proof.json", 4096)
        result["passed"] = (result["passed"] and proof.get("passed") is True
                            and proof.get("survived_seconds") == 8 and proof.get("log_bytes") == 0
                            and proof.get("mapped_window_proven") is False
                            and type(proof.get("actual_entrypoint_pid")) is int
                            and proof["actual_entrypoint_pid"] > 0)
        result["proof"] = proof
    except (OSError, ValueError, RegressionError):
        result["passed"] = False
    return result


def worker(backend: str, nonce: str, revision: str) -> int:
    proof = fixture_guard(nonce, revision, "root", worker=True)
    output = EVIDENCE / backend
    output.mkdir(mode=0o700)
    environment = private_environment(BASE / backend)
    environment.update(GDK_BACKEND=backend, XDG_SESSION_TYPE=backend, ATERM_CLIPBOARD_PROBE="1",
                       ATERM_TEST_CLIPBOARD_KEYS=backend)
    result = {"passed": False, "backend": backend, "actual_display": None, "proof": proof, "steps": {}}
    compositor = None
    compositor_log = None
    try:
        if backend == "x11":
            # displayfd gives a fresh server-selected private display; no host socket is mounted.
            read_fd, write_fd = os.pipe()
            compositor_log = (output / "xvfb.log").open("xb")
            compositor = subprocess.Popen(["Xvfb", "-displayfd", str(write_fd), "-screen", "0", "1600x1000x24",
                                            "-nolisten", "tcp", "-noreset"], env=environment,
                                           stdout=compositor_log, stderr=subprocess.STDOUT, pass_fds=(write_fd,))
            os.close(write_fd)
            import select
            try:
                if not select.select([read_fd], [], [], 8)[0]:
                    raise RegressionError("private Xvfb did not become ready")
                display = os.read(read_fd, 32).decode().strip()
                if not display.isdigit() or compositor.poll() is not None:
                    raise RegressionError("invalid private Xvfb display")
                environment["DISPLAY"] = ":" + display
            finally:
                os.close(read_fd)
        elif backend == "wayland":
            module = BASE / backend / "keyboard.so"
            flags = subprocess.check_output(["pkg-config", "--cflags", "--libs", "libweston-13", "wayland-server"],
                                            text=True, timeout=10)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared",
                            str(SOURCE / "tests/acceptance/weston_keyboard.c"), "-o", str(module), *shlex.split(flags)],
                           check=True, env=environment, timeout=30)
            environment["WAYLAND_DISPLAY"] = "aterm-core-private"
            environment["ATERM_WESTON_KEY_FIFO"] = str(BASE / backend / "runtime/keyboard")
            environment["ATERM_WESTON_POINTER_FIFO"] = str(BASE / backend / "runtime/pointer")
            os.mkfifo(environment["ATERM_WESTON_KEY_FIFO"], 0o600)
            os.mkfifo(environment["ATERM_WESTON_POINTER_FIFO"], 0o600)
            compositor_log = (output / "weston-stderr.log").open("xb")
            compositor = subprocess.Popen(["weston", "--backend=headless", "--renderer=pixman", "--shell=kiosk",
                                           "--no-config", "--idle-time=0", "--width=1600", "--height=1000",
                                           "--socket=aterm-core-private", "--modules=" + str(module),
                                           "--log=" + str(output / "weston.log")], env=environment,
                                          stdout=compositor_log, stderr=subprocess.STDOUT)
            deadline = time.monotonic() + 8
            while not (BASE / backend / "runtime/aterm-core-private").is_socket():
                if compositor.poll() is not None or time.monotonic() >= deadline:
                    raise RegressionError("private native Weston did not become ready")
                time.sleep(0.05)
        else:
            raise RegressionError("unexpected display backend")
        bus = ["dbus-run-session", "--config-file=" + str(SOURCE / "tests/acceptance/isolated-session.conf"), "--"]
        probe = ["/usr/bin/python3", "-c", "import gi;gi.require_version('Gdk','3.0');from gi.repository import Gdk;"
                 "Gdk.init([]);d=Gdk.Display.get_default();print(d.__gtype__.name if d else 'missing')"]
        result["steps"]["actual_display"] = step("actual_display", bus + probe, environment, output, 10)
        actual = (output / "actual_display.log").read_text().strip()
        expected = {"x11": "GdkX11Display", "wayland": "GdkWaylandDisplay"}[backend]
        result["actual_display"] = actual
        result["steps"]["actual_display"]["passed"] &= actual == expected
        result["steps"]["entrypoint_alive_only"] = alive_only(environment, output, backend, nonce, revision)
        commands = (
            ("mapped_window", bus + ["/usr/bin/python3", "tests/acceptance/window_probe.py"], 20),
            ("pytest", bus + ["/usr/bin/python3", "-m", "pytest", "-q", "-p", "no:cacheprovider",
                              # Unix socket fixtures need room beneath Linux's
                              # sockaddr_un limit after pytest adds case names.
                              "--basetemp=/tmp/qa-" + backend, "--junitxml=" + str(output / "pytest.xml")], 240),
            ("schema_compatibility", ["/usr/bin/python3", "tests/acceptance/schema_compatibility.py"], 160),
            ("session_smoke", bus + ["/usr/bin/python3", "tests/acceptance/session_smoke.py"], 45),
            ("lint", ["/usr/bin/python3", "-m", "pyflakes", "aterm"], 30),
            ("mutation", ["/usr/bin/python3", "scripts/mutation_check.py"], 60),
        )
        for name, command, seconds in commands:
            result["steps"][name] = step(name, command, environment, output, seconds)
            if name == "pytest":
                try:
                    result["steps"][name]["junit"] = strict_junit(output / "pytest.xml")
                except (OSError, ValueError, ET.ParseError, RegressionError):
                    result["steps"][name]["passed"] = False
                    result["steps"][name]["junit_error"] = "missing, empty, failing or skipped test evidence"
            elif name == "schema_compatibility":
                try:
                    result["steps"][name]["coverage"] = schema_evidence(output / (name + ".log"), revision, backend)
                except (OSError, ValueError, RegressionError):
                    result["steps"][name]["passed"] = False
            elif name == "mapped_window":
                text = (output / (name + ".log")).read_text()
                result["steps"][name]["passed"] &= "window mapped: True" in text and "display backend: " + backend in text
            elif name == "session_smoke":
                text = (output / (name + ".log")).read_text()
                result["steps"][name]["passed"] &= "Mapped and attached twice; GUI SIGKILL preserved server, pane and PID:" in text
            elif name == "mutation":
                text = (output / (name + ".log")).read_text()
                restored = subprocess.run(['git', 'diff', '--quiet', '--'], cwd=SOURCE,
                                          env=environment, timeout=5).returncode == 0
                result["steps"][name]["passed"] &= "7/7 documented mutations caught" in text and restored
                result["steps"][name]["source_restored"] = restored
        result["passed"] = (set(result["steps"]) == REQUIRED_STEPS
                            and all(value["passed"] for value in result["steps"].values()))
    except (OSError, ValueError, RegressionError, subprocess.SubprocessError) as error:
        result["error"] = type(error).__name__
    finally:
        if compositor is not None and compositor.poll() is None:
            compositor.terminate()
            try:
                compositor.wait(timeout=4)
            except subprocess.TimeoutExpired:
                compositor.kill()
                compositor.wait(timeout=3)
        if compositor_log is not None:
            compositor_log.close()
        (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return 0 if result["passed"] else 1


def root(nonce: str, revision: str) -> int:
    proof = fixture_guard(nonce, revision, "root")
    summary = {"version": 1, "nonce": nonce, "revision": revision, "passed": False,
               "proof": proof, "displays": {}}
    for backend in ("x11", "wayland"):
        with (EVIDENCE / (backend + "-worker.log")).open("xb") as log:
            completed = subprocess.run(["setpriv", "--reuid=" + str(UID), "--regid=" + str(UID), "--init-groups",
                                        "/usr/bin/python3", "-I", str(Path(__file__).resolve()), "--worker", backend,
                                        "--nonce", nonce, "--revision", revision], stdin=subprocess.DEVNULL,
                                       stdout=log, stderr=subprocess.STDOUT, timeout=425)
        try:
            result = read_json(EVIDENCE / backend / "result.json")
        except (OSError, ValueError, RegressionError):
            result = {"passed": False, "error": "missing worker evidence"}
        result["worker_returncode"] = completed.returncode
        result["passed"] = bool(result.get("passed") is True and completed.returncode == 0
                                and set(result.get("steps", {})) == REQUIRED_STEPS
                                and all(step.get("passed") is True for step in result.get("steps", {}).values()))
        summary["displays"][backend] = result
        (EVIDENCE / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    summary["passed"] = all(value["passed"] for value in summary["displays"].values())
    (EVIDENCE / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return 0 if summary["passed"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--prepare", action="store_true")
    modes.add_argument("--root", action="store_true")
    modes.add_argument("--worker", choices=("x11", "wayland"))
    modes.add_argument("--entrypoint", choices=("x11", "wayland"))
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args(argv)
    try:
        if args.prepare:
            prepare(args.nonce, args.revision)
            return 0
        if args.root:
            return root(args.nonce, args.revision)
        if args.entrypoint:
            return entrypoint_probe(args.entrypoint, args.nonce, args.revision)
        return worker(args.worker, args.nonce, args.revision)
    except (OSError, ValueError, RegressionError, subprocess.SubprocessError) as error:
        detail = str(error) if isinstance(error, RegressionError) else type(error).__name__
        print("Private core fixture failed: " + detail, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
