"""Read the Supervisor service from a terminal without importing GTK."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from aterm.telemetry_protocol import TelemetryError, encode_response, read_projection


def main() -> int:
    """Print one protocol envelope and return failure when telemetry is unavailable."""

    parser = argparse.ArgumentParser(description="Read ATerm application telemetry")
    parser.add_argument("operation", choices=("snapshot", "events"))
    parser.add_argument("--cursor", nargs=2, metavar=("INSTANCE", "SEQUENCE"))
    parser.add_argument("--limit", type=int)
    arguments = parser.parse_args()
    request = {"version": 1, "operation": arguments.operation}
    try:
        if arguments.cursor is not None:
            instance, sequence = arguments.cursor
            request["cursor"] = {"instance_id": instance, "sequence": int(sequence)}
        if arguments.limit is not None:
            request["limit"] = arguments.limit
        runtime = Path(os.environ.get("XDG_RUNTIME_DIR", ""))
        result = read_projection(runtime, request)
        response = encode_response(result)
        status = 0
    except (TelemetryError, ValueError) as error:
        code = error.code if isinstance(error, TelemetryError) else "invalid_request"
        response = encode_response(error=code)
        status = 1
    print(response.decode("utf-8"), end="")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
