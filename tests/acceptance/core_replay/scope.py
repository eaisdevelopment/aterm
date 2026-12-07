"""Bound one fresh replay attempt, revoke late starts, and record actual exact-scope cleanup."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import fixture_guard, load_json, save_json
from safety import SafetyError, capture, group_path, process_identity, query_unit, read_file


def clean(unit: str, nonce: str, *, launcher_settled: bool) -> dict:
    values = query_unit(unit, ownership=True)
    print(json.dumps({'core_replay_cleanup_state': 1, 'unit': unit,
                      'state': {name: values.get(name) for name in
                                ('Id', 'LoadState', 'ActiveState', 'SubState', 'Transient',
                                 'Slice', 'ControlGroup', 'Result')}}), flush=True)
    group = values.get("ControlGroup", "")
    if values.get("LoadState") == "not-found" and values.get("ActiveState") == "inactive" and not group:
        # A killed client may have submitted a start which has not appeared
        # yet. Revocation denies late work, but absence alone cannot prove its
        # cleanup. Only a successfully completed foreground launch settles it.
        return {"unit": unit, "empty": launcher_settled, "unit_absent": True,
                "verified": launcher_settled, "scope_failed": False,
                "scope_result": "unknown: unit absent", "launcher_settled": launcher_settled}
    if (values.get("Id") != unit or values.get("Transient") != "yes"
            or values.get("Description") != "ATerm core replay " + nonce
            or values.get("Slice") != "aterm-replay.slice"):
        raise SafetyError("refusing cleanup of an unverified replay scope")
    if group:
        path = group_path(group)
        if path.name != unit or path.parent.name != "aterm-replay.slice":
            raise SafetyError("unexpected exact replay cgroup")
    result = values.get("Result", "unknown")
    failed = values.get("ActiveState") == "failed" or result not in ("success", "unknown", "")
    code, _ = capture(["/usr/bin/systemctl", "--user", "stop", "--", unit], timeout=6)
    absent_after_stop = False
    if code:
        after = query_unit(unit, ownership=True)
        absent_after_stop = (after.get('LoadState') == 'not-found'
                             and after.get('ActiveState') == 'inactive' and not after.get('ControlGroup'))
        print(json.dumps({'core_replay_stop_state': 1, 'unit': unit, 'returncode': code,
                          'launcher_settled': launcher_settled,
                          'state': {key: after.get(key) for key in
                                    ('Id', 'LoadState', 'ActiveState', 'ControlGroup', 'Result')}}), flush=True)
        if not launcher_settled or not absent_after_stop:
            raise SafetyError("exact replay scope stop failed without confirmed settled absence")
    if group:
        try:
            events = read_file(Path("/sys/fs/cgroup") / group.removeprefix("/") / "cgroup.events", 256)
        except FileNotFoundError:
            events = "populated 0\n"
        if [line for line in events.splitlines() if line.startswith("populated ")] != ["populated 0"]:
            raise SafetyError("replay scope still has processes")
    return {"unit": unit, "empty": True, "unit_absent": absent_after_stop,
            "verified": True, "scope_failed": failed, "scope_result": result,
            "launcher_settled": launcher_settled, "stop_returncode": code}


def inside(args: argparse.Namespace) -> int:
    proof = fixture_guard(args.nonce, args.sha, scope=args.unit)
    permit = load_json(args.permit, 4096)
    info = args.permit.lstat()
    if (info.st_uid != 12345 or info.st_mode & 0o777 != 0o600 or info.st_nlink != 1
            or permit.get("attempt") != args.attempt or permit.get("candidate") != args.sha
            or permit.get("nonce") != args.nonce
            or process_identity(permit["pid"]) != (permit["start"], permit["origin"])):
        raise SafetyError("late or stale replay start permit")
    print(json.dumps({"core_replay_scope": 1, "attempt": args.attempt, **proof}), flush=True)
    os.execvpe(args.command[0], args.command, os.environ)
    return 125


def run(args: argparse.Namespace) -> int:
    proof = fixture_guard(args.nonce, args.sha)
    unit = "aterm-accept-" + str(uuid.uuid4()) + ".scope"
    start, origin = process_identity(os.getpid())
    save_json(args.permit, {"attempt": args.attempt, "candidate": args.sha, "nonce": args.nonce,
                            "pid": os.getpid(), "start": start, "origin": origin})
    args.permit.chmod(0o600)
    previous = {}
    interrupted = [0]
    process = None
    code = 125
    launcher_settled = False
    cleanup = None

    def cancel(number: int, _frame: object) -> None:
        interrupted[0] = interrupted[0] or number

    try:
        for number in (signal.SIGINT, signal.SIGTERM):
            previous[number] = signal.signal(number, cancel)
        child = ["/usr/bin/python3", str(Path(__file__).resolve()), "--inside", "--unit", unit,
                 "--nonce", args.nonce, "--sha", args.sha, "--permit", str(args.permit),
                 "--attempt", args.attempt, "--", *args.command]
        process = subprocess.Popen([
            # Keep failed transient scopes observable until cleanup; --collect
            # would discard their OOM/resource Result before it can be read.
            "/usr/bin/systemd-run", "--user", "--scope", "--quiet", "--no-ask-password",
            "--expand-environment=no", "--unit=" + unit, "--slice=aterm-replay.slice",
            "--description=ATerm core replay " + args.nonce,
            "--property=MemoryMax=1536M", "--property=MemorySwapMax=0", "--property=TasksMax=384",
            "--property=RuntimeMaxSec=750", "--property=TimeoutStopSec=3", "--property=OOMPolicy=kill",
            "--property=KillMode=control-group", "--property=SendSIGKILL=yes", "--", *child,
        ], env=os.environ | {"ATERM_ACCEPTANCE_SCOPE": unit}, stdin=subprocess.DEVNULL,
            start_new_session=True)
        deadline = time.monotonic() + 775
        while not interrupted[0]:
            if time.monotonic() >= deadline:
                raise SafetyError("replay scope launcher exceeded deadline")
            try:
                code = process.wait(timeout=0.1)
                launcher_settled = code == 0
                break
            except subprocess.TimeoutExpired:
                pass
    finally:
        args.permit.unlink(missing_ok=True)
        try:
            if process is not None:
                if process.poll() is None:
                    process.kill()  # Own systemd-run client only; never a process group or slice.
                    process.wait(timeout=2)
                cleanup = clean(unit, args.nonce, launcher_settled=launcher_settled)
                print(json.dumps({"core_replay_cleanup": 1, "attempt": args.attempt,
                                  "candidate": args.sha, "version": os.environ["ATERM_REPLAY_VERSION"],
                                  "nonce": args.nonce, **cleanup}), flush=True)
        finally:
            for number, handler in previous.items():
                signal.signal(number, handler)
    if interrupted[0]:
        return 128 + interrupted[0]
    if cleanup is None or not cleanup["verified"] or cleanup["scope_failed"]:
        return 125
    return code if code >= 0 else 128 - code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--nonce", required=True)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--attempt", required=True)
    parser.add_argument("--permit", type=Path, required=True)
    parser.add_argument("--inside", action="store_true")
    parser.add_argument("--unit")
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    args.command = args.command[1:] if args.command[:1] == ["--"] else args.command
    try:
        if not args.command or not Path(args.command[0]).is_absolute():
            raise SafetyError("absolute replay command required")
        return inside(args) if args.inside else run(args)
    except (OSError, ValueError, KeyError, SafetyError, subprocess.SubprocessError) as error:
        detail = str(error) if isinstance(error, SafetyError) else type(error).__name__
        print("Replay scope failed: " + detail, file=sys.stderr)
        return 125


if __name__ == "__main__":
    raise SystemExit(main())
