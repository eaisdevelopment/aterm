"""Run trusted test commands in a verified bounded service outside the invoking cgroup.

No workload runs until the service worker proves its cgroup placement and active
kernel/manager limits. There is no inline or scope fallback. This is resource
containment for cooperative tests, not a sandbox against a hostile same-UID program.
"""

from __future__ import annotations

import argparse
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
import uuid

# -I deliberately excludes the checkout and inherited PYTHONPATH. Only this
# script's adjacent, reviewed helper is added for the isolated service worker.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _test_safety import (
    SafetyError, capture, directory_fd, group_path, manager_environment, process_identity,
    query_unit, read_at, read_file, unit_name,
)


SLICE = "aterm-tests.slice"
INHERITABLE = frozenset(("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR",
                         "LANG", "LC_ALL", "TERM", "PYTEST_ADDOPTS", "PYTHONPATH",
                         "PYTHONHASHSEED", "PYTHONDONTWRITEBYTECODE", "PYTEST_DISABLE_PLUGIN_AUTOLOAD",
                         "GDK_BACKEND", "G_DEBUG", "GSETTINGS_BACKEND", "GIO_USE_VFS", "GTK_USE_PORTAL",
                         "GTK_A11Y", "NO_AT_BRIDGE", "XDG_SESSION_TYPE", "ATERM_CLIPBOARD_PROBE",
                         "ATERM_TEST_CLIPBOARD_KEYS", "ATERM_WESTON_KEY_FIFO"))
STOP_SECONDS = 3
STARTUP_SECONDS = 15
SAFETY_EXIT = 125


def limits(memory_mib: int, tasks: int, seconds: int) -> dict[str, int]:
    """Keep accidental overrides finite and conservative; larger runs need review."""

    if (type(memory_mib) is not int or not 64 <= memory_mib <= 4096
            or type(tasks) is not int or not 8 <= tasks <= 512
            or type(seconds) is not int or not 1 <= seconds <= 1800):
        raise SafetyError("limits require 64..4096 MiB, 8..512 tasks and 1..1800 seconds")
    return {"memory_mib": memory_mib, "tasks": tasks, "seconds": seconds}


def command_arguments(command: list[str]) -> list[str]:
    if (not command or len(command) > 256 or not all(isinstance(arg, str) for arg in command)
            or not Path(command[0]).is_absolute() or any("\x00" in arg for arg in command)
            or sum(len(arg.encode()) + 1 for arg in command) > 65536):
        raise SafetyError("provide a bounded argv beginning with an absolute executable path")
    return command


def safe_path(path: Path) -> str:
    value = str(path.absolute())
    if (".." in path.parts or "%" in value or len(value) > 4096
            or any(ord(char) < 32 for char in value)):
        raise SafetyError("unsupported launch path")
    return value


def private_directory(path: Path) -> int:
    descriptor = directory_fd(path)
    info = os.fstat(descriptor)
    if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        os.close(descriptor)
        raise SafetyError("launch directory must be owned mode 0700")
    return descriptor


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    value = {}
    for key, entry in pairs:
        if key in value:
            raise SafetyError("duplicate launch record key")
        value[key] = entry
    return value


def load_record(directory: int, name: str) -> dict:
    value = json.loads(read_at(directory, name, 131072, private=True), object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise SafetyError("invalid launch record")
    return value


def save_record(directory: int, name: str, value: dict) -> None:
    encoded = (json.dumps(value, sort_keys=True) + "\n").encode()
    if len(encoded) > 131072:
        raise SafetyError("launch/result record exceeds its byte limit")
    descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                         0o600, dir_fd=directory)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(encoded)


def validate_record(record: dict, nonce: str) -> None:
    if (set(record) != {"version", "unit", "nonce", "origin", "guard_pid", "guard_start",
                        "limits", "command", "environment", "directory"}
            or type(record["version"]) is not int or record["version"] != 1
            or not re.fullmatch(r"[0-9a-f]{32}", nonce) or record["nonce"] != nonce
            or record["unit"] != f"aterm-test-{nonce}.service"):
        raise SafetyError("invalid launch identity")
    unit_name(record["unit"])
    group_path(record["origin"])
    if (type(record["guard_pid"]) is not int or not 1 <= record["guard_pid"] <= 2**31 - 1
            or type(record["guard_start"]) is not int or record["guard_start"] < 0):
        raise SafetyError("invalid guard process identity")
    if not isinstance(record["limits"], dict) or set(record["limits"]) != {"memory_mib", "tasks", "seconds"}:
        raise SafetyError("invalid launch limits")
    limits(**record["limits"])
    if not isinstance(record["command"], list):
        raise SafetyError("invalid launch argv")
    command_arguments(record["command"])
    if not isinstance(record["directory"], str) or safe_path(Path(record["directory"])) != record["directory"]:
        raise SafetyError("invalid working directory")
    environment = record["environment"]
    allowed = INHERITABLE | {"PATH", "HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME",
                             "XDG_DATA_HOME", "TMUX_TMPDIR", "ATERM_TEST_ISOLATED", "ATERM_NO_SCOPE",
                             "ATERM_TELEMETRY_RUNTIME"}
    if (not isinstance(environment, dict) or not set(environment) <= allowed
            or not all(isinstance(value, str) and "\x00" not in value for value in environment.values())
            or sum(len(key) + len(value) for key, value in environment.items()) > 32768
            or environment.get("ATERM_NO_SCOPE") != "1"):
        raise SafetyError("invalid workload environment")


def placement(group: str, origin: str, unit: str) -> None:
    actual, invoking = group_path(group), group_path(origin)
    if (actual.name != unit or actual.parent.name != SLICE
            or actual.is_relative_to(invoking) or invoking.is_relative_to(actual)
            or any(re.fullmatch(r"(?:tmux|vte)-spawn-.*\.scope", part) for part in actual.parts)):
        raise SafetyError("test service is not outside the invoking pane cgroup")


def owned_unit(values: dict[str, str], record: dict, *, missing: bool = False) -> bool:
    if missing and (values.get("LoadState") == "not-found"
                    and values.get("ActiveState") == "inactive" and not values.get("ControlGroup")):
        return False
    if (values.get("Id") != record["unit"] or values.get("Transient") != "yes"
            or values.get("Slice") != SLICE
            or values.get("Description") != "ATerm bounded test " + record["nonce"]):
        raise SafetyError("manager unit ownership is unverified")
    if values.get("ControlGroup"):
        placement(values["ControlGroup"], record["origin"], record["unit"])
    return True


def duration_us(value: str) -> int:
    """Parse systemctl's finite timespan rendering, including e.g. '1min 30s'."""

    if value.isdigit():
        return int(value)
    units = {"us": 1, "ms": 1000, "s": 1000000, "min": 60000000,
             "h": 3600000000, "d": 86400000000}
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,6})?(?:us|ms|s|min|h|d)(?: [0-9]+(?:\.[0-9]{1,6})?(?:us|ms|s|min|h|d))*", value):
        raise SafetyError("unverified service timespan")
    total = sum(Decimal(number) * units[unit] for number, unit in re.findall(
        r"([0-9]+(?:\.[0-9]{1,6})?)(us|ms|s|min|h|d)", value))
    if total != int(total):
        raise SafetyError("unsupported service timespan precision")
    return int(total)


def verify_service(record: dict, *, proc: Path = Path("/proc"),
                   cgroups: Path = Path("/sys/fs/cgroup")) -> dict:
    """Require the actual running service and kernel limits before any workload fork."""

    _start, group = process_identity(os.getpid(), proc)
    placement(group, record["origin"], record["unit"])
    values = query_unit(record["unit"], ownership=True)
    owned_unit(values, record)
    bound = record["limits"]
    if (values.get("ControlGroup") != group or values.get("MainPID") != str(os.getpid())
            or values.get("LoadState") != "loaded"
            or values.get("ActiveState") not in ("activating", "active")
            or values.get("KillMode") != "control-group" or values.get("OOMPolicy") != "kill"
            or values.get("SendSIGKILL") != "yes"
            or values.get("Restart") != "no" or values.get("Type") != "exec"
            or not re.fullmatch(r"[0-9a-f]{32}", values.get("InvocationID", ""))):
        raise SafetyError("active service identity or stop policy is unverified")
    for key, maximum in (("RuntimeMaxUSec", bound["seconds"] * 1000000),
                         ("TimeoutStopUSec", STOP_SECONDS * 1000000)):
        value = values.get(key, "")
        if not 0 < duration_us(value) <= maximum:
            raise SafetyError("service runtime/stop deadline is absent or too large")
    directory = directory_fd(cgroups / group.removeprefix("/"))
    try:
        actual = {}
        for filename, maximum in (("memory.max", bound["memory_mib"] * 1024 * 1024),
                                  ("pids.max", bound["tasks"])):
            text = read_at(directory, filename, 64).decode().strip()
            if not text.isdigit() or not 0 < int(text) <= maximum:
                raise SafetyError("kernel memory/task limit is absent or too large")
            actual[filename] = int(text)
        for filename, expected in (("memory.swap.max", "0"), ("memory.oom.group", "1")):
            if read_at(directory, filename, 64).decode().strip() != expected:
                raise SafetyError("kernel swap/OOM containment is unverified")
    finally:
        os.close(directory)
    return {"cgroup": group, "invocation_id": values["InvocationID"], "kernel_limits": actual}


def permit(directory: int, original: dict, *, proc: Path = Path("/proc")) -> None:
    if load_record(directory, "launch.json") != original:
        raise SafetyError("test launch permit changed")
    if process_identity(original["guard_pid"], proc) != (original["guard_start"], original["origin"]):
        raise SafetyError("invoking guard is no longer the recorded process")


def worker(state: Path, nonce: str) -> int:
    directory = private_directory(state)
    try:
        record = load_record(directory, "launch.json")
        validate_record(record, nonce)
        permit(directory, record)
        proof = verify_service(record)
        # Revoke-before-stop also covers a service whose start was queued late.
        permit(directory, record)
        save_record(directory, "verified.json", {"version": 1, "unit": record["unit"], **proof})
        process = subprocess.Popen(record["command"], cwd=record["directory"],
                                   env=record["environment"], stdin=subprocess.DEVNULL)
        code = process.wait()
        save_record(directory, "result.json", {"version": 1, "unit": record["unit"],
                                               "returncode": code})
        return code if code >= 0 else min(255, 128 - code)
    finally:
        os.close(directory)


def service_command(record: dict, state: Path) -> list[str]:
    bound = record["limits"]
    properties = {
        "Type": "exec", "MemoryMax": str(bound["memory_mib"] * 1024 * 1024),
        "MemorySwapMax": "0", "TasksMax": str(bound["tasks"]),
        "RuntimeMaxSec": str(bound["seconds"]) + "s", "TimeoutStartSec": str(STARTUP_SECONDS) + "s",
        "TimeoutStopSec": str(STOP_SECONDS) + "s", "KillMode": "control-group", "OOMPolicy": "kill",
        "Restart": "no", "SendSIGKILL": "yes", "UMask": "0077", "CPUAccounting": "yes",
        "MemoryAccounting": "yes", "TasksAccounting": "yes",
    }
    return ["/usr/bin/systemd-run", "--user", "--wait", "--pipe", "--no-ask-password",
            "--expand-environment=no", "--unit=" + record["unit"], "--slice=" + SLICE,
            "--description=ATerm bounded test " + record["nonce"],
            *("--property=" + key + "=" + value for key, value in properties.items()),
            "--", "/usr/bin/python3", "-I", safe_path(Path(__file__)), "--worker",
            safe_path(state), record["nonce"]]


def empty_group(group: str, cgroups: Path = Path("/sys/fs/cgroup")) -> bool:
    path = cgroups / str(group_path(group)).removeprefix("/") / "cgroup.events"
    try:
        lines = read_file(path, 256).splitlines()
    except FileNotFoundError:
        return True
    states = [line for line in lines if line.startswith("populated ")]
    if states not in (["populated 0"], ["populated 1"]):
        raise SafetyError("cgroup population evidence is unavailable")
    return states == ["populated 0"]


def finish_service(record: dict) -> dict[str, str]:
    """Stop/reset only a positively bound generated service, never its slice or caller."""

    validate_record(record, record.get("nonce", ""))
    unit = record["unit"]
    values = query_unit(unit, ownership=True)
    if not owned_unit(values, record, missing=True):
        return {"Result": "unknown: unit not found at snapshot"}
    result = {key: values[key] for key in ("Result", "ExecMainCode", "ExecMainStatus",
                                           "MemoryPeak", "CPUUsageNSec") if key in values}
    group = values.get("ControlGroup", "")
    if values.get("ActiveState") not in ("inactive", "failed"):
        code, _ = capture(["/usr/bin/systemctl", "--user", "stop", "--", unit], timeout=6)
        if code:
            raise SafetyError("exact test service stop failed")
        values = query_unit(unit, ownership=True)
        if not owned_unit(values, record, missing=True):
            if group and not empty_group(group):
                raise SafetyError("retired test service still has processes")
            return result
    if values.get("ActiveState") not in ("inactive", "failed"):
        raise SafetyError("test service has not stopped")
    if group and not empty_group(group):
        raise SafetyError("test service still has processes")
    if values.get("ActiveState") == "failed":
        code, _ = capture(["/usr/bin/systemctl", "--user", "reset-failed", "--", unit])
        if code:
            raise SafetyError("exact test service failure reset failed")
    return result


def workload_environment(state: Path, inherit: list[str]) -> dict[str, str]:
    if not set(inherit) <= INHERITABLE:
        raise SafetyError("unsupported inherited environment variable")
    paths = {key: state / name for key, name in (
        ("HOME", "home"), ("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state"),
        ("XDG_CACHE_HOME", "cache"), ("XDG_DATA_HOME", "data"), ("XDG_RUNTIME_DIR", "runtime"),
        ("TMUX_TMPDIR", "tmux"), ("ATERM_TEST_ISOLATED", "isolation"))}
    for path in paths.values():
        path.mkdir(mode=0o700)
    environment = {key: str(value) for key, value in paths.items()}
    environment.update(PATH="/usr/bin:/bin", LANG="C.UTF-8", ATERM_NO_SCOPE="1")
    # A private compositor may need its existing XDG runtime inherited, but
    # optional app registration must always remain in the guard-owned root.
    environment['ATERM_TELEMETRY_RUNTIME'] = str(paths['XDG_RUNTIME_DIR'])
    for name in inherit:
        if name in os.environ:
            environment[name] = os.environ[name]
    return environment


def remove_launch_state(directory: int, state: Path) -> str | None:
    """Do no recursive workload-file cleanup in the invoking pane's cgroup."""

    for name in ("launch.json", "result.json", "verified.json"):
        try:
            os.unlink(name, dir_fd=directory)
        except FileNotFoundError:
            pass
    for name in ("home", "config", "state", "cache", "data", "runtime", "tmux", "isolation"):
        try:
            os.rmdir(name, dir_fd=directory)
        except OSError:
            pass  # Retain populated test artifacts; never walk them from the caller.
    try:
        state.rmdir()
    except OSError:
        return str(state)
    return None


def run(command: list[str], bound: dict[str, int], inherit: list[str]) -> int:
    command_arguments(command)
    limits(**bound)
    if not set(inherit) <= INHERITABLE:
        raise SafetyError("unsupported inherited environment variable")
    cwd = safe_path(Path.cwd())
    safe_path(Path(__file__))
    start, origin = process_identity(os.getpid())
    # Require cgroup v2 before asking the manager to create anything.
    read_file(Path("/sys/fs/cgroup/cgroup.controllers"), 4096)
    nonce = uuid.uuid4().hex
    record = {"version": 1, "unit": f"aterm-test-{nonce}.service", "nonce": nonce,
              "origin": origin, "guard_pid": os.getpid(), "guard_start": start,
              "limits": bound, "command": command, "directory": cwd}
    before = query_unit(record["unit"], ownership=True)
    if (before.get("LoadState") != "not-found" or before.get("ActiveState") != "inactive"
            or before.get("ControlGroup")):
        raise SafetyError("generated test unit already exists")
    state = Path(tempfile.mkdtemp(prefix="aterm-test-guard-", dir="/tmp"))
    directory = private_directory(state)
    process = None
    interrupted = 0
    timed_out = False
    cleanup_failed = False
    launcher_code = None
    result = None
    unit_result = {"Result": "unknown: service not submitted"}
    retained = None
    previous = {}

    def cancel(signum: int, _frame: object) -> None:
        nonlocal interrupted
        interrupted = interrupted or signum

    try:
        record["environment"] = workload_environment(state, inherit)
        validate_record(record, nonce)
        save_record(directory, "launch.json", record)
        for signum in (signal.SIGINT, signal.SIGTERM):
            previous[signum] = signal.signal(signum, cancel)
        process = subprocess.Popen(service_command(record, state), env=manager_environment(),
                                   stdin=subprocess.DEVNULL, start_new_session=True)
        deadline = time.monotonic() + bound["seconds"] + STARTUP_SECONDS + 10
        while not interrupted:
            if time.monotonic() >= deadline:
                timed_out = True
                break
            try:
                launcher_code = process.wait(timeout=0.1)
                break
            except subprocess.TimeoutExpired:
                pass
    finally:
        # No queued worker can obtain a permit after this unlink. If already running,
        # it is stopped by the exact service stop below, with a kernel limit throughout.
        try:
            os.unlink("launch.json", dir_fd=directory)
        except FileNotFoundError:
            pass
        try:
            if process is not None:
                if process.poll() is None:
                    process.kill()  # Only our systemd-run client; never its process group.
                    process.wait(timeout=2)
                unit_result = finish_service(record)
                if launcher_code is None and unit_result.get("Result", "").startswith("unknown:"):
                    # A killed client may have submitted a start that the manager has
                    # not dispatched yet. The revoked permit prevents work, but a
                    # missing snapshot cannot prove that no unit will appear later.
                    cleanup_failed = True
                try:
                    result = load_record(directory, "result.json")
                except FileNotFoundError:
                    pass
        except (OSError, ValueError, SafetyError, subprocess.SubprocessError):
            cleanup_failed = True
            unit_result = {"Result": "unknown: cleanup could not be verified"}
        finally:
            for signum, handler in previous.items():
                signal.signal(signum, handler)
            try:
                retained = remove_launch_state(directory, state)
            finally:
                os.close(directory)
    if result is not None and (set(result) != {"version", "unit", "returncode"}
                               or result.get("version") != 1 or result.get("unit") != record["unit"]
                               or type(result.get("returncode")) is not int
                               or not -64 <= result["returncode"] <= 255):
        raise SafetyError("invalid workload result")
    print(json.dumps({"version": 1, "unit": record["unit"], "unit_evidence": unit_result,
                      "workload_returncode": result["returncode"] if result else None,
                      "launcher_returncode": launcher_code, "interrupted": interrupted or None,
                      "deadline_exceeded": timed_out, "cleanup_verified": not cleanup_failed,
                      "retained_private_state": retained}),
          file=sys.stderr, flush=True)
    if cleanup_failed:
        return SAFETY_EXIT
    if interrupted:
        return 128 + interrupted
    if timed_out:
        return 124
    if result is not None:
        raw = result["returncode"]
        service_result = unit_result.get("Result", "")
        if raw == 0 and (launcher_code != 0 or (service_result and service_result != "success"
                                               and not service_result.startswith("unknown:"))):
            # A late service OOM/deadline must not be hidden by an earlier zero child exit.
            return launcher_code if launcher_code and launcher_code > 0 else SAFETY_EXIT
        return raw if raw >= 0 else 128 - raw
    # A refused worker, launch failure, cgroup OOM or systemd deadline must not become success.
    return launcher_code if launcher_code and launcher_code > 0 else SAFETY_EXIT


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--memory-mib", type=int, default=1024)
    parser.add_argument("--tasks", type=int, default=128)
    parser.add_argument("--seconds", type=int, default=300)
    parser.add_argument("--inherit-env", choices=sorted(INHERITABLE), action="append", default=[])
    parser.add_argument("--worker", nargs=2, metavar=("PRIVATE_DIRECTORY", "NONCE"), help=argparse.SUPPRESS)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    try:
        if args.worker:
            if args.command:
                raise SafetyError("worker does not accept a command on its command line")
            return worker(Path(args.worker[0]), args.worker[1])
        command = args.command[1:] if args.command[:1] == ["--"] else args.command
        return run(command, limits(args.memory_mib, args.tasks, args.seconds), args.inherit_env)
    except SafetyError as error:
        # SafetyError messages are fixed diagnostics, never external payload text.
        print(f"Bounded test execution refused: {error}; no inline fallback.", file=sys.stderr)
        return SAFETY_EXIT
    except (OSError, ValueError, subprocess.SubprocessError):
        # Do not expose launch records, argv, inherited environment or manager stderr.
        print("Bounded test execution refused or failed; no inline fallback.", file=sys.stderr)
        return SAFETY_EXIT


if __name__ == "__main__":
    raise SystemExit(main())
