"""Pinned replay inputs and fail-closed boundaries for the private Docker fixture."""

from __future__ import annotations

from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess

from safety import SafetyError, capture, directory_fd, group_path, read_at, read_file


HERE = Path(__file__).resolve().parent
MARKER = Path("/opt/aterm-core-replay/fixture.json")
BACKENDS = ("x11", "wayland")
DISPLAY_NAMES = {"x11": "X11", "wayland": "Wayland"}
NEW_IDS = {f"016/SC-{i:03d}" for i in range(1, 7)} | {
    "008/SC-006", "009/SC-006", "BL-A3/Type-ahead", "BL-D3/Viewer navigation",
    "BL-D12/Viewer wrap", "BL-P2/Startup restore",
}
MILESTONE_IDS = {f"019/WM-{i:02d}" for i in range(1, 12)} | {"020/UI-01"}


def unique(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise SafetyError("duplicate replay JSON key")
        result[key] = value
    return result


def load_json(path: Path, maximum: int = 4 * 1024**2):
    directory = directory_fd(path.parent)
    try:
        return json.loads(read_at(directory, path.name, maximum), object_pairs_hook=unique)
    finally:
        os.close(directory)


def save_json(path: Path, value) -> None:
    encoded = (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode()
    pending = path.with_name(path.name + ".pending")
    with pending.open("xb") as stream:
        stream.write(encoded)
    pending.replace(path)


def digest(path: Path, maximum: int = 32 * 1024**2) -> str:
    directory = directory_fd(path.parent)
    try:
        return hashlib.sha256(read_at(directory, path.name, maximum)).hexdigest()
    finally:
        os.close(directory)


def timespan(value: str) -> int:
    if value.isdigit():
        return int(value)
    units = {"us": 1, "ms": 1000, "s": 10**6, "min": 60 * 10**6, "h": 3600 * 10**6}
    tokens = re.findall(r"([0-9]+(?:\.[0-9]{1,6})?)(us|ms|s|min|h)", value)
    if not tokens or " ".join(number + unit for number, unit in tokens) != value:
        raise SafetyError("finite runtime evidence is required")
    return int(sum(Decimal(number) * units[unit] for number, unit in tokens))


def fixture_guard(nonce: str, candidate: str, *, scope: str | None = None) -> dict:
    """Refuse host execution before consulting any manager, app or display."""
    if (os.getuid() != 12345 or not re.fullmatch(r"[0-9a-f]{32}", nonce)
            or not re.fullmatch(r"[0-9a-f]{40}", candidate)
            or not Path("/.dockerenv").is_file() or read_file(Path("/proc/1/comm"), 64).strip() != "systemd"):
        raise SafetyError("private systemd Docker UID 12345 required")
    info = MARKER.lstat()
    marker = load_json(MARKER, 4096)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or stat.S_IMODE(info.st_mode) != 0o444
            or not isinstance(marker, dict) or set(marker) != {"version", "kind", "nonce", "revision", "uid"}
            or type(marker["version"]) is not int or marker["version"] != 1
            or marker["kind"] != "core-integrated-replay" or marker["nonce"] != nonce
            or marker["revision"] != candidate or marker["uid"] != 12345):
        raise SafetyError("root-owned private replay marker mismatch")
    if set(os.listdir("/sys/class/net")) != {"lo"}:
        raise SafetyError("replay requires disconnected external networks")
    root = Path("/sys/fs/cgroup")
    for name, maximum in (("memory.max", 2 * 1024**3), ("pids.max", 512)):
        value = read_file(root / name, 64).strip()
        if not value.isdigit() or not 0 < int(value) <= maximum:
            raise SafetyError("container resource ceiling is unverified")
    cpu = read_file(root / "cpu.max", 64).split()
    if (len(cpu) != 2 or not all(value.isdigit() for value in cpu)
            or not 0 < int(cpu[0]) <= 2 * int(cpu[1])):
        raise SafetyError("container must have at most two CPUs")
    if read_file(root / "memory.swap.max", 64).strip() != "0":
        raise SafetyError("container swap must be disabled")
    own = read_file(Path(f"/proc/{os.getpid()}/cgroup"), 4096).splitlines()
    if len(own) != 1 or not own[0].startswith("0::"):
        raise SafetyError("unified cgroup v2 required")
    group = str(group_path(own[0][3:]))
    path = Path(group)
    if scope is None:
        unit = f"aterm-core-replay-{nonce}.service"
        maximum_memory, maximum_tasks, maximum_seconds = 1792 * 1024**2, 448, 900
        mode = "--system"
    else:
        if not re.fullmatch(r"aterm-accept-[0-9a-f-]{36}\.scope", scope):
            raise SafetyError("invalid generated replay scope")
        unit = scope
        maximum_memory, maximum_tasks, maximum_seconds = 1536 * 1024**2, 384, 750
        mode = "--user"
        if path.parent.name != "aterm-replay.slice":
            raise SafetyError("replay scope is outside its dedicated slice")
    if path.name != unit or "init.scope" in path.parts or any("spawn-" in part for part in path.parts):
        raise SafetyError("replay must run outside init and operator pane scopes")
    code, output = capture(["/usr/bin/systemctl", mode, "show", "--no-pager",
                            "--property=Id,Transient,ControlGroup,RuntimeMaxUSec,KillMode,SendSIGKILL,OOMPolicy,Description",
                            "--", unit])
    values = dict(line.split("=", 1) for line in output.splitlines() if "=" in line)
    if (code != 0 or values.get("Id") != unit or values.get("Transient") != "yes"
            or values.get("ControlGroup") != group or values.get("KillMode") != "control-group"
            or values.get("SendSIGKILL") != "yes" or values.get("OOMPolicy") != "kill"
            or not 0 < timespan(values.get("RuntimeMaxUSec", "")) <= maximum_seconds * 10**6
            or (scope is not None and values.get("Description") != "ATerm core replay " + nonce)):
        raise SafetyError("replay unit identity/runtime/stop policy is unverified")
    directory = root / group.removeprefix("/")
    limits = {}
    for name, maximum in (("memory.max", maximum_memory), ("pids.max", maximum_tasks)):
        value = read_file(directory / name, 64).strip()
        if not value.isdigit() or not 0 < int(value) <= maximum:
            raise SafetyError("actual replay unit kernel limit is unverified")
        limits[name] = int(value)
    if (read_file(directory / "memory.swap.max", 64).strip() != "0"
            or read_file(directory / "memory.oom.group", 64).strip() != "1"):
        raise SafetyError("actual replay unit swap/OOM containment is unverified")
    return {"uid": 12345, "unit": unit, "cgroup": group, "kernel_limits": limits,
            "nonce": nonce, "candidate": candidate, "external_network": "disconnected"}


def git(source: Path, *arguments: str) -> str:
    environment = {"PATH": "/usr/bin:/bin", "LANG": "C", "HOME": "/nonexistent/core-replay",
                   "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
                   "GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1"}
    value = subprocess.check_output(["git", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
                                      "-c", "safe.directory=" + str(source), "-C", str(source), *arguments],
                                     env=environment, text=True, timeout=15)
    if len(value.encode()) > 2 * 1024**2:
        raise SafetyError("Git evidence response exceeds its bound")
    return value.strip()


def check_checkout(source: Path, candidate: str, version: str) -> None:
    if not source.is_absolute() or source.resolve() != source or not re.fullmatch(r"[0-9a-f]{40}", candidate):
        raise SafetyError("literal checkout root and full candidate SHA required")
    if (Path(git(source, "rev-parse", "--show-toplevel")) != source
            or git(source, "rev-parse", "HEAD") != candidate
            or git(source, "status", "--porcelain", "--untracked-files=all")):
        raise SafetyError("candidate checkout must remain clean at the exact SHA")
    package = git(source, "show", candidate + ":aterm/__init__.py")
    match = re.search(r'^__version__ = "([^"]+)"$', package, re.M)
    if not match or match[1] != version:
        raise SafetyError("candidate source version differs")


def manifest_rows(source: Path, candidate: str) -> set[str]:
    mvp = git(source, "show", candidate + ":docs/specification/ATerm_MVP_Specification.md")
    questions = git(source, "show", candidate + ":tests/acceptance/comprehension.md")
    extra = json.loads(git(source, "show", candidate + ":tests/acceptance/release-rows.json"))
    required = set(re.findall(r"^\|\s*([A-F][0-9]+)\s*\|", mvp, re.M)) | set(
        re.findall(r"^## (C-[0-9]+)\b", questions, re.M)) | set(extra)
    if (len(required) != 98 or not (NEW_IDS | MILESTONE_IDS) <= required
            or len(required - NEW_IDS - MILESTONE_IDS) != 74):
        raise SafetyError("expected 74 inherited, 12 newer and 12 workspace/readability release IDs")
    return required
