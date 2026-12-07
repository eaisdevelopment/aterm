"""Bound the read-only Supervisor protocol independently of GTK and collection."""

from __future__ import annotations

import json
import math
import os
import socket
import stat
import struct
import time
from collections.abc import Callable
from pathlib import Path


VERSION = 1
MAX_REQUEST_BYTES = 2048
MAX_RESPONSE_BYTES = 65536
CLIENT_TIMEOUT_SECONDS = 1.0
ERROR_CODES = frozenset({
    "invalid_request", "unsupported_version", "unsupported_operation", "unavailable",
})


class TelemetryError(Exception):
    """Expose a bounded protocol code without leaking source or transport details."""

    def __init__(self, code: str = "unavailable") -> None:
        self.code = code if code in ERROR_CODES else "unavailable"
        super().__init__(self.code)


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field")
        result[key] = value
    return result


def _finite_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError("Nonfinite JSON number")
    return parsed


def _decode(frame: bytes, maximum: int) -> dict:
    if len(frame) > maximum or not frame.endswith(b"\n") or b"\n" in frame[:-1]:
        raise ValueError("Invalid frame")
    value = json.loads(
        frame.decode("utf-8"), object_pairs_hook=_unique_object,
        parse_constant=lambda value: _finite_float(value), parse_float=_finite_float,
    )
    if not isinstance(value, dict):
        raise ValueError("Expected object")
    return value


def decode_request(frame: bytes) -> dict:
    """Reject unsupported operations and fields before invoking any source."""

    try:
        request = _decode(frame, MAX_REQUEST_BYTES)
        if type(request.get("version")) is not int:
            raise ValueError("Expected version")
        if request["version"] != VERSION:
            raise TelemetryError("unsupported_version")
        operation = request.get("operation")
        if operation not in ("snapshot", "events"):
            raise TelemetryError("unsupported_operation")
        allowed = {"version", "operation"}
        if operation == "events":
            allowed.update({"cursor", "limit"})
            limit = request.get("limit", 64)
            if type(limit) is not int or not 1 <= limit <= 64:
                raise ValueError("Invalid event limit")
            if "cursor" in request:
                validate_cursor(request["cursor"])
        if request.keys() - allowed:
            raise ValueError("Unknown field")
        return request
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise TelemetryError("invalid_request") from None


def validate_cursor(cursor: object) -> None:
    """Require an explicit instance and nonnegative sequence for event recovery."""

    if not isinstance(cursor, dict) or cursor.keys() != {"instance_id", "sequence"}:
        raise ValueError("Invalid cursor")
    instance = cursor["instance_id"]
    sequence = cursor["sequence"]
    if not isinstance(instance, str) or not 1 <= len(instance) <= 128:
        raise ValueError("Invalid instance")
    if type(sequence) is not int or not 0 <= sequence <= 2**63 - 1:
        raise ValueError("Invalid sequence")


def encode_response(result: dict | None = None, *, error: str | None = None) -> bytes:
    """Emit a bounded envelope or the bounded unavailable error on source failure."""

    if error is not None:
        value = {"version": VERSION, "ok": False, "error": TelemetryError(error).code}
    elif isinstance(result, dict):
        value = {"version": VERSION, "ok": True, "result": result}
    else:
        return encode_response(error="unavailable")
    try:
        frame = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":")).encode() + b"\n"
    except (ValueError, TypeError, RecursionError):
        return encode_response(error="unavailable")
    if len(frame) > MAX_RESPONSE_BYTES:
        return encode_response(error="unavailable")
    return frame


def decode_response(frame: bytes) -> dict:
    """Validate the transport envelope before a consumer interprets its projection."""

    try:
        value = _decode(frame, MAX_RESPONSE_BYTES)
        if type(value.get("version")) is not int or value["version"] != VERSION:
            raise ValueError("Invalid version")
        if value.get("ok") is True and value.keys() == {"version", "ok", "result"}:
            if isinstance(value["result"], dict):
                return value["result"]
        if value.get("ok") is False and value.keys() == {"version", "ok", "error"}:
            if isinstance(value["error"], str) and value["error"] in ERROR_CODES:
                raise TelemetryError(value["error"])
        raise ValueError("Invalid envelope")
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise TelemetryError() from None


def peer_uid(connection: socket.socket) -> int:
    """Authenticate the kernel-reported UID before reading client bytes."""

    credentials = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
    return struct.unpack("3i", credentials)[1]


def read_frame(connection: socket.socket, maximum: int, deadline: float) -> bytes:
    """Bound total elapsed time even when a peer sends one byte at a time."""

    frame = bytearray()
    while len(frame) <= maximum:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Telemetry deadline")
        connection.settimeout(remaining)
        chunk = connection.recv(min(4096, maximum + 1 - len(frame)))
        if not chunk:
            raise TelemetryError()
        frame.extend(chunk)
        if b"\n" in chunk:
            if len(frame) <= maximum and frame.endswith(b"\n") and b"\n" not in frame[:-1]:
                return bytes(frame)
            raise TelemetryError()
    raise TelemetryError()


def supervisor_socket(runtime_directory: Path) -> Path:
    """Resolve the fixed endpoint through private directories owned by this user."""

    if not runtime_directory.is_absolute() or runtime_directory.resolve() != runtime_directory:
        raise TelemetryError()
    directory = runtime_directory / "aterm-telemetry"
    for path in (runtime_directory, directory):
        details = path.lstat()
        if not stat.S_ISDIR(details.st_mode) or details.st_uid != os.getuid():
            raise TelemetryError()
        if stat.S_IMODE(details.st_mode) != 0o700:
            raise TelemetryError()
    path = directory / "supervisor.sock"
    details = path.lstat()
    if not stat.S_ISSOCK(details.st_mode) or details.st_uid != os.getuid():
        raise TelemetryError()
    if stat.S_IMODE(details.st_mode) != 0o600:
        raise TelemetryError()
    return path


def read_projection(runtime_directory: Path, request: dict) -> dict:
    """Read one authorized local projection without any process-control interface."""

    try:
        frame = json.dumps(request, allow_nan=False, separators=(",", ":")).encode() + b"\n"
        decode_request(frame)
        path = supervisor_socket(runtime_directory)
        deadline = time.monotonic() + CLIENT_TIMEOUT_SECONDS
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(CLIENT_TIMEOUT_SECONDS)
            connection.connect(os.fspath(path))
            if peer_uid(connection) != os.getuid():
                raise TelemetryError()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TelemetryError()
            connection.settimeout(remaining)
            connection.sendall(frame)
            response = read_frame(connection, MAX_RESPONSE_BYTES, deadline)
        return decode_response(response)
    except (OSError, ValueError, TypeError, RecursionError):
        raise TelemetryError() from None


def serve_projection(connection: socket.socket, project: Callable[[dict], dict]) -> None:
    """Serve one same-user read against the collector's already captured state."""

    deadline = time.monotonic() + CLIENT_TIMEOUT_SECONDS
    try:
        if peer_uid(connection) != os.getuid():
            return
        try:
            frame = read_frame(connection, MAX_REQUEST_BYTES, deadline)
            request = decode_request(frame)
            response = encode_response(project(request))
        except TelemetryError as error:
            response = encode_response(error=error.code)
        except Exception:
            # Source errors cross the local boundary through one bounded code.
            response = encode_response(error="unavailable")
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        connection.settimeout(remaining)
        connection.sendall(response)
    except OSError:
        return
