"""Run the telemetry collector for one local consumer.

The service binds the socket the protocol module documents, under
``XDG_RUNTIME_DIR``, and serves the collector's captured state. It is a
supervisor-side process: it reads procfs and the dedicated tmux server's
metadata, and it has no interface that writes to either.

    python3 -m aterm.telemetry_service [--app-pid PID] [--tmux PATH]
"""

from __future__ import annotations

import argparse
import os
import signal
import shutil
import sys
from pathlib import Path

from aterm.telemetry_collector import Collector, _validate_runtime, serve, validate_tmux_root
from aterm.telemetry_registration import read_registration


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aterm.telemetry_service")
    parser.add_argument("--app-pid", type=int, default=None)
    parser.add_argument("--tmux", default=shutil.which("tmux"), help="tmux executable to read")
    parser.add_argument("--interval", type=float, default=5.0)
    parser.add_argument("--stale", type=float, default=15.0)
    parser.add_argument(
        "--runtime",
        default=None,
        help="private runtime directory; defaults to XDG_RUNTIME_DIR",
    )
    parser.add_argument("--tmux-tmpdir", default=None, help="explicit metadata server socket root")
    options = parser.parse_args(argv)

    runtime = options.runtime or os.environ.get("ATERM_TELEMETRY_RUNTIME") or os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        print("no runtime directory: pass --runtime or set XDG_RUNTIME_DIR", file=sys.stderr)
        return 2
    try:
        runtime = _validate_runtime(runtime)
        if options.tmux_tmpdir is not None:
            validate_tmux_root(options.tmux_tmpdir)
    except (ValueError, OSError):
        print("telemetry_runtime_unavailable", file=sys.stderr)
        return 2

    try:
        collector = Collector(
            runtime_directory=runtime,
            tmux_path=options.tmux,
            tmux_tmpdir=options.tmux_tmpdir,
            app_pid=options.app_pid,
            interval_seconds=options.interval,
            stale_seconds=options.stale,
            app_source=None if options.app_pid is not None else lambda: read_registration(Path(runtime)),
        )
    except (ValueError, OSError):
        print("telemetry_configuration_unavailable", file=sys.stderr)
        return 2

    stopping = {"stop": False}

    def request_stop(_signum=None, _frame=None) -> None:
        stopping["stop"] = True

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)
    try:
        serve(collector, stop=lambda: stopping["stop"])
    except (RuntimeError, OSError, ValueError):
        print("telemetry_service_unavailable", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
