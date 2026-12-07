"""Bounded Linux evidence reads; never inspect arguments, environment or terminals."""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
import re
import selectors
import stat
import subprocess
import time


class SafetyError(RuntimeError):
    """Required evidence is missing, unsafe, ambiguous or outside its bound."""


UNIT_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:@-]{0,190}\.(?:service|scope)\Z")
UNIT_PROPERTIES = (
    "Id", "LoadState", "ActiveState", "SubState", "Transient", "ControlGroup", "Slice",
    "MainPID", "Result", "ExecMainCode", "ExecMainStatus", "InvocationID", "MemoryCurrent",
    "MemoryPeak", "TasksCurrent", "CPUUsageNSec", "OOMPolicy", "RuntimeMaxUSec",
    "TimeoutStopUSec", "KillMode", "SendSIGKILL", "Restart", "Type",
)


def unit_name(value: str) -> str:
    """Accept one literal service/scope name, never patterns, slices or options."""

    if not isinstance(value, str) or not UNIT_PATTERN.fullmatch(value) or ".." in value:
        raise SafetyError("expected one literal .service or .scope unit")
    return value


def group_path(value: str) -> PurePosixPath:
    if (not isinstance(value, str) or not value.startswith("/") or len(value) > 4096 or "\x00" in value
            or any(ord(char) < 32 for char in value)):
        raise SafetyError("invalid cgroup path")
    path = PurePosixPath(value)
    if ".." in path.parts or str(path) != value:
        raise SafetyError("noncanonical cgroup path")
    return path


def directory_fd(path: Path) -> int:
    """Walk a literal absolute path without symlink traversal."""

    path = path.absolute()
    if ".." in path.parts:
        raise SafetyError("parent traversal is unsupported")
    descriptor = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
    try:
        for name in path.parts[1:]:
            child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                            dir_fd=descriptor)
            os.close(descriptor)
            descriptor = child
        return descriptor
    except BaseException:
        os.close(descriptor)
        raise


def read_at(directory: int, name: str, limit: int = 16384, *, private: bool = False) -> bytes:
    if "/" in name or name in ("", ".", ".."):
        raise SafetyError("invalid evidence filename")
    descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode):
            raise SafetyError("evidence is not a regular file")
        if private and (info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o600
                        or info.st_nlink != 1):
            raise SafetyError("launch record is not an owned private file")
        content = bytearray()
        while len(content) <= limit:
            chunk = os.read(descriptor, min(4096, limit + 1 - len(content)))
            if not chunk:
                break
            content.extend(chunk)
        if len(content) > limit:
            raise SafetyError("evidence exceeds its byte limit")
        return bytes(content)
    finally:
        os.close(descriptor)


def read_file(path: Path, limit: int = 16384) -> str:
    directory = directory_fd(path.parent)
    try:
        return read_at(directory, path.name, limit).decode("utf-8", errors="strict")
    finally:
        os.close(directory)


def unified_group(content: str) -> str:
    lines = content.splitlines()
    if len(lines) != 1 or not lines[0].startswith("0::"):
        raise SafetyError("a unified cgroup v2 hierarchy is required")
    return str(group_path(lines[0][3:]))


def process_identity(pid: int, proc: Path = Path("/proc")) -> tuple[int, str]:
    """Read a PID/start-time pair and cgroup, rechecking PID reuse around the read."""

    if type(pid) is not int or not 1 <= pid <= 2**31 - 1:
        raise SafetyError("invalid explicit PID")
    directory = directory_fd(proc / str(pid))
    try:
        def start() -> int:
            # comm can contain spaces and parentheses; it is never emitted.
            text = read_at(directory, "stat").decode()
            prefix, separator, tail = text.rpartition(") ")
            fields = tail.split()
            if (not separator or not prefix.startswith(f"{pid} (") or len(fields) < 20
                    or not fields[19].isdigit()):
                raise SafetyError("unreadable process identity")
            return int(fields[19])

        before = start()
        group = unified_group(read_at(directory, "cgroup").decode())
        if start() != before:
            raise SafetyError("process identity changed during evidence read")
        return before, group
    finally:
        os.close(directory)


def manager_environment() -> dict[str, str]:
    """Address only this UID's local user manager, ignoring inherited bus overrides."""

    runtime = f"/run/user/{os.getuid()}"
    return {"PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C",
            "XDG_RUNTIME_DIR": runtime, "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus",
            "SYSTEMD_COLORS": "0", "SYSTEMD_PAGER": "cat"}


def capture(command: list[str], timeout: float = 3, limit: int = 32768) -> tuple[int, str]:
    """Bound both manager response bytes and wall time, including inherited pipe writers."""

    process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, env=manager_environment())
    deadline = time.monotonic() + timeout
    content = bytearray()
    try:
        with selectors.DefaultSelector() as selector:
            os.set_blocking(process.stdout.fileno(), False)
            selector.register(process.stdout, selectors.EVENT_READ)
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise SafetyError("manager query exceeded its deadline")
                for key, _ in selector.select(min(remaining, 0.1)):
                    data = os.read(key.fd, min(4096, limit + 1 - len(content)))
                    if not data:
                        selector.unregister(key.fileobj)
                    else:
                        content.extend(data)
                        if len(content) > limit:
                            raise SafetyError("manager response exceeds its byte limit")
            return process.wait(timeout=max(0.01, deadline - time.monotonic())), content.decode()
    except (subprocess.TimeoutExpired, UnicodeError) as error:
        raise SafetyError("manager response unavailable") from error
    finally:
        process.stdout.close()
        if process.poll() is None:
            process.kill()  # Only our short-lived client, never a service or a caller PID.
        process.wait(timeout=1)


def query_unit(unit: str, *, ownership: bool = False) -> dict[str, str]:
    unit_name(unit)
    properties = UNIT_PROPERTIES + (("Description",) if ownership else ())
    code, content = capture(["/usr/bin/systemctl", "--user", "show", "--no-pager",
                             "--property=" + ",".join(properties), "--", unit])
    values = {}
    for line in content.splitlines():
        key, separator, value = line.partition("=")
        if not separator or key not in properties or key in values or len(value) > 4096:
            raise SafetyError("malformed unit evidence")
        values[key] = value
    if values.get("Id") != unit:
        raise SafetyError("manager returned a different unit identity")
    if code != 0 and not (code == 1 and values.get("LoadState") == "not-found"
                          and values.get("ActiveState") == "inactive" and not values.get("ControlGroup")):
        raise SafetyError("exact unit query failed")
    if values.get("ControlGroup"):
        group_path(values["ControlGroup"])
    return values
