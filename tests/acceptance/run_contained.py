"""Run an acceptance command in a private, verified systemd user scope.

Start this runner on the systemd user bus. Put the private D-Bus session,
display and test paths inside COMMAND. ATerm's tmux server then stays in
the same scope as the test, including programs launched through script(1).
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import uuid
from pathlib import Path


def clean_scope(unit: str) -> None:
    details = subprocess.check_output(
        ["systemctl", "--user", "show", "--property=ActiveState,ControlGroup", unit],
        text=True, timeout=8,
    )
    properties = dict(line.split("=", 1) for line in details.splitlines() if "=" in line)
    group = properties.get("ControlGroup", "")
    if group:
        path = Path(group)
        if not path.is_absolute() or path.name != unit or ".." in path.parts:
            raise RuntimeError(f"Unexpected control group for {unit}: {group}")
        events = Path("/sys/fs/cgroup") / path.relative_to("/") / "cgroup.events"
        stop = subprocess.run(
            ["systemctl", "--user", "stop", unit], capture_output=True, text=True, timeout=8,
        )
        try:
            populated = "populated 1" in events.read_text().splitlines()
        except FileNotFoundError:
            populated = False
        if populated:
            stop.check_returncode()
            raise RuntimeError(f"Test scope {unit} still contains processes")
    elif properties.get("ActiveState") != "inactive":
        raise RuntimeError(f"Missing control group for {unit}")
    print(f"Verified empty test scope {unit}", file=sys.stderr, flush=True)


def run(command: list[str]) -> int:
    unit = f"aterm-accept-{uuid.uuid4()}.scope"
    env = os.environ | {"ATERM_NO_SCOPE": "1", "ATERM_ACCEPTANCE_SCOPE": unit}
    interrupted = 0

    def request_stop(signum: int, _frame: object) -> None:
        nonlocal interrupted
        if not interrupted:
            interrupted = signum

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    runner = subprocess.Popen(
        [
            "systemd-run", "--user", "--scope", "--collect", "--quiet", f"--unit={unit}",
            "--property=TimeoutStopSec=2s", "--expand-environment=no", "--", *command,
        ],
        env=env, start_new_session=True,
    )
    try:
        while not interrupted:
            try:
                runner.wait(timeout=0.1)
                break
            except subprocess.TimeoutExpired:
                continue
    finally:
        try:
            # Stop the launcher first so cancellation during startup cannot
            # start the command after the scope cleanup has already run.
            if runner.poll() is None:
                pidfd = os.pidfd_open(runner.pid)
                try:
                    signal.pidfd_send_signal(pidfd, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                finally:
                    os.close(pidfd)
                runner.wait(timeout=2)
        finally:
            clean_scope(unit)

    if interrupted:
        return 128 + interrupted
    return runner.returncode if runner.returncode >= 0 else 128 - runner.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("a command is required")
    try:
        return run(command)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Acceptance containment failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
