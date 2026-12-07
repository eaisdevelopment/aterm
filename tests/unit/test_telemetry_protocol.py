"""Exercise the Supervisor boundary using private sockets and adversarial frames."""

import json
import os
import socket
import subprocess
import sys
import threading
import time
from unittest.mock import Mock, patch

import pytest

from aterm import telemetry_protocol as protocol


@pytest.mark.parametrize("frame, code", [
    (b'{"version":1,"operation":"stop"}\n', "unsupported_operation"),
    (b'{"version":2,"operation":"snapshot"}\n', "unsupported_version"),
    (b'{"version":true,"operation":"snapshot"}\n', "invalid_request"),
    (b'{"version":1,"operation":"snapshot","input":"pwd"}\n', "invalid_request"),
    (b'{"version":1,"operation":"snapshot","limit":1}\n', "invalid_request"),
    (b'{"version":1,"version":1,"operation":"snapshot"}\n', "invalid_request"),
    (b'{"version":1,"operation":"events","limit":true}\n', "invalid_request"),
    (b'{"version":1,"operation":"events","limit":65}\n', "invalid_request"),
    (b'{"version":1,"operation":"events","cursor":null}\n', "invalid_request"),
    (b'{"version":1,"operation":"events","cursor":{"instance_id":"run","sequence":-1}}\n', "invalid_request"),
    (b'{}\n{}\n', "invalid_request"),
    (b'{}', "invalid_request"),
    (b' ' * 2048 + b'\n', "invalid_request"),
    (b'{"version":1,"operation":NaN}\n', "invalid_request"),
])
def test_refuses_invalid_requests_before_collection(frame, code):
    with pytest.raises(protocol.TelemetryError) as result:
        protocol.decode_request(frame)
    assert result.value.code == code


def test_read_operations_and_restart_cursor_are_preserved():
    request = {
        "version": 1, "operation": "events", "limit": 12,
        "cursor": {"instance_id": "prior-instance", "sequence": 42},
    }
    assert protocol.decode_request(json.dumps(request).encode() + b"\n") == request
    assert protocol.decode_request(b'{"version":1,"operation":"snapshot"}\n') == {
        "version": 1, "operation": "snapshot",
    }
    result = {
        "instance_id": "new-instance", "gap": True, "events": [],
        "next_cursor": {"instance_id": "new-instance", "sequence": 0},
        "has_more": False,
    }
    assert protocol.decode_response(protocol.encode_response(result)) == result


@pytest.mark.parametrize("frame", [
    b'{"version":true,"ok":true,"result":{}}\n',
    b'{"version":2,"ok":true,"result":{}}\n',
    b'{"version":1,"ok":1,"result":{}}\n',
    b'{"version":1,"ok":true,"result":[],"extra":1}\n',
    b'{"version":1,"ok":true,"result":{"cpu":1e400}}\n',
    b'{"version":1,"ok":true,"result":{},"result":{}}\n',
    b'{"version":1,"ok":false,"error":"raw private path"}\n',
    b'{"version":1,"ok":true,"result":{}}\n{}\n',
])
def test_malformed_responses_are_unavailable(frame):
    with pytest.raises(protocol.TelemetryError, match="unavailable"):
        protocol.decode_response(frame)


@pytest.mark.parametrize("result", [{"large": "x" * 65536}, {"cpu": float("nan")}, {"value": object()}])
def test_response_encoding_falls_back_to_bounded_error(result):
    encoded = protocol.encode_response(result)
    assert len(encoded) < 128
    with pytest.raises(protocol.TelemetryError, match="unavailable"):
        protocol.decode_response(encoded)


@pytest.fixture
def private_endpoint(tmp_path):
    runtime = tmp_path / "runtime"
    directory = runtime / "aterm-telemetry"
    runtime.mkdir(mode=0o700)
    directory.mkdir(mode=0o700)
    path = directory / "supervisor.sock"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
        server.bind(os.fspath(path))
        path.chmod(0o600)
        server.listen(1)
        server.settimeout(2)
        yield runtime, path, server


def test_actual_socket_reads_only_one_projection(private_endpoint):
    runtime, _, server = private_endpoint
    seen = []
    result = {"instance_id": "test-run", "service": {"version": "1.3.0", "status": "ready"}}

    def serve():
        with server.accept()[0] as connection:
            def project(request):
                seen.append(request)
                return result
            protocol.serve_projection(connection, project)

    worker = threading.Thread(target=serve)
    worker.start()
    try:
        actual = protocol.read_projection(runtime, {"version": 1, "operation": "snapshot"})
    finally:
        worker.join(timeout=3)
    assert not worker.is_alive()
    assert actual == result
    assert seen == [{"version": 1, "operation": "snapshot"}]


def test_reference_command_reads_restart_gap_from_actual_socket(private_endpoint):
    runtime, _, server = private_endpoint
    seen = []
    result = {
        "instance_id": "new-instance", "gap": True, "events": [],
        "next_cursor": {"instance_id": "new-instance", "sequence": 0},
        "has_more": False,
    }

    def serve():
        with server.accept()[0] as connection:
            def project(request):
                seen.append(request)
                return result
            protocol.serve_projection(connection, project)

    worker = threading.Thread(target=serve)
    worker.start()
    try:
        process = subprocess.run(
            [sys.executable, "-m", "aterm.telemetry_client", "events",
             "--cursor", "old-instance", "7", "--limit", "12"],
            env={**os.environ, "XDG_RUNTIME_DIR": str(runtime)},
            capture_output=True, timeout=3, check=False,
        )
    finally:
        worker.join(timeout=3)
    assert not worker.is_alive()
    assert process.returncode == 0, process.stderr.decode()
    assert protocol.decode_response(process.stdout) == result
    assert seen == [{
        "version": 1, "operation": "events", "limit": 12,
        "cursor": {"instance_id": "old-instance", "sequence": 7},
    }]


def test_reference_command_reports_missing_service(tmp_path):
    process = subprocess.run(
        [sys.executable, "-m", "aterm.telemetry_client", "snapshot"],
        env={**os.environ, "XDG_RUNTIME_DIR": str(tmp_path / "missing")},
        capture_output=True, timeout=3, check=False,
    )
    assert process.returncode == 1 and not process.stderr
    with pytest.raises(protocol.TelemetryError, match="unavailable"):
        protocol.decode_response(process.stdout)


def test_mutation_request_never_connects(private_endpoint):
    runtime, _, _ = private_endpoint
    with patch.object(protocol.socket, "socket") as connect:
        with pytest.raises(protocol.TelemetryError, match="unsupported_operation"):
            protocol.read_projection(runtime, {"version": 1, "operation": "input"})
    connect.assert_not_called()


@pytest.mark.parametrize("unsafe", ["runtime", "directory", "socket", "symlink"])
def test_refuses_unsafe_endpoint_before_connect(private_endpoint, tmp_path, unsafe):
    runtime, path, _ = private_endpoint
    if unsafe == "runtime":
        runtime.chmod(0o755)
    elif unsafe == "directory":
        path.parent.chmod(0o755)
    elif unsafe == "socket":
        path.chmod(0o666)
    else:
        alias = tmp_path / "alias"
        alias.symlink_to(runtime, target_is_directory=True)
        runtime = alias
    with patch.object(protocol.socket, "socket") as connect:
        with pytest.raises(protocol.TelemetryError):
            protocol.read_projection(runtime, {"version": 1, "operation": "snapshot"})
    connect.assert_not_called()


def test_foreign_service_uid_receives_zero_request_bytes(private_endpoint):
    runtime, _, server = private_endpoint
    with patch.object(protocol, "peer_uid", return_value=os.getuid() + 1):
        with pytest.raises(protocol.TelemetryError):
            protocol.read_projection(runtime, {"version": 1, "operation": "snapshot"})
    with server.accept()[0] as connection:
        assert connection.recv(2048) == b""


@pytest.mark.parametrize("frame, expected, calls", [
    (b'{"version":1,"operation":"snapshot"}\n', None, 1),
    (b'{"version":1,"operation":"write","bytes":"input"}\n', "unsupported_operation", 0),
    (b'{"version":1,"operation":"snapshot","version":1}\n', "invalid_request", 0),
])
def test_server_dispatch_validates_before_projecting(frame, expected, calls):
    reader, writer = socket.socketpair()
    with reader, writer, patch.object(protocol, "peer_uid", return_value=os.getuid()):
        writer.sendall(frame)
        project = Mock(return_value={"instance_id": "fixture"})
        protocol.serve_projection(reader, project)
        assert project.call_count == calls
        response = writer.recv(4096)
        if expected:
            with pytest.raises(protocol.TelemetryError, match=expected):
                protocol.decode_response(response)
        else:
            assert protocol.decode_response(response) == {"instance_id": "fixture"}


def test_server_rejects_foreign_peer_before_read_or_source_call():
    with patch.object(protocol, "peer_uid", return_value=os.getuid() + 1):
        connection = Mock()
        source = Mock()
        protocol.serve_projection(connection, source)
        connection.recv.assert_not_called()
        connection.sendall.assert_not_called()
        source.assert_not_called()


def test_slow_response_obeys_total_deadline():
    reader, writer = socket.socketpair()
    with reader, writer:
        writer.sendall(b"{")
        started = time.monotonic()
        with pytest.raises(TimeoutError):
            protocol.read_frame(reader, 64, started + 0.04)
        assert time.monotonic() - started < 0.5


@pytest.mark.parametrize("frame", [b"x" * 65, b"{}\n{}\n", b"{}"])
def test_transport_rejects_overlong_multiple_and_unterminated_frames(frame):
    reader, writer = socket.socketpair()
    with reader, writer:
        writer.sendall(frame)
        writer.shutdown(socket.SHUT_WR)
        with pytest.raises(protocol.TelemetryError):
            protocol.read_frame(reader, 64, time.monotonic() + 1)
