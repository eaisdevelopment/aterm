"""Exercise acceptance scope teardown on a real tmux server and PTY wrappers."""

from __future__ import annotations

import json
import os
import select
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path

from isolation import require_isolated_environment, require_process_scope

HERE = Path(__file__).resolve().parent
EXIT_CODES = {"success": 0, "failure": 7, "cancel": 143, "timeout": 124}


def wait_for_file(path: Path, seconds: float) -> None:
    deadline = time.monotonic() + seconds
    while not path.is_file():
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Fixture did not write {path.name}")
        time.sleep(0.02)


def cgroup(pid: int) -> str:
    return Path(f"/proc/{pid}/cgroup").read_text().strip().removeprefix("0::")


def worker(root: Path, mode: str) -> int:
    require_isolated_environment(__file__)
    require_process_scope()

    def tmux(*args: str) -> str:
        return subprocess.check_output(
            ["tmux", "-S", str(root / "tmux" / "socket"), *args],
            text=True, timeout=3,
        ).strip()

    wrapped = shlex.join(["script", "-qef", "-I", str(root / "input"), "-c", "sleep 12"])
    tmux("-f", "/dev/null", "new-session", "-d", "-s", "wrapped", wrapped)
    tmux("new-session", "-d", "-s", "direct", "sleep", "12")
    server, wrapper = map(int, tmux(
        "display-message", "-p", "-t", "=wrapped:", "#{pid}:#{pane_pid}",
    ).split(":"))
    direct = int(tmux("display-message", "-p", "-t", "=direct:", "#{pane_pid}"))
    children = Path(f"/proc/{wrapper}/task/{wrapper}/children")
    deadline = time.monotonic() + 2
    while not children.read_text().split():
        if time.monotonic() >= deadline:
            raise RuntimeError("The PTY wrapper did not start its child")
        time.sleep(0.02)
    child = int(children.read_text().split()[0])
    pids = {"server": server, "wrapper": wrapper, "wrapped_child": child, "direct_child": direct}
    group = cgroup(os.getpid())
    if any(cgroup(pid) != group for pid in pids.values()):
        raise RuntimeError("A test fixture escaped the acceptance scope")
    ready = root / "ready.json"
    temporary = root / "ready.tmp"
    temporary.write_text(json.dumps({"pids": pids, "group": group}))
    temporary.replace(ready)

    wait_for_file(root / "finish", 9)
    tmux("kill-server")
    return EXIT_CODES[mode]


def exercise(mode: str) -> None:
    with tempfile.TemporaryDirectory(prefix="aterm-containment-") as directory:
        root = Path(directory)
        for name in ("tmux", "config", "data", "runtime"):
            (root / name).mkdir(mode=0o700)
        env = os.environ | {
            "XDG_CONFIG_HOME": str(root / "config"),
            "XDG_DATA_HOME": str(root / "data"),
            "TMUX_TMPDIR": str(root / "tmux"),
            "SHELL": "/bin/sh",
        }
        for name in ("TMUX", "TMUX_PANE", "BASH_ENV", "ENV"):
            env.pop(name, None)
        command = [
            sys.executable, str(HERE / "run_contained.py"), "--",
            "env", f"XDG_RUNTIME_DIR={root / 'runtime'}",
            "dbus-run-session", f"--config-file={HERE / 'isolated-session.conf'}", "--",
            sys.executable, str(Path(__file__).resolve()), "--worker", str(root), mode,
        ]
        if mode == "timeout":
            command = ["timeout", "--foreground", "--kill-after=4s", "3s", *command]
        group = ""
        with ExitStack() as stack:
            runner = subprocess.Popen(command, env=env, cwd=root, start_new_session=True)
            try:
                ready = root / "ready.json"
                wait_for_file(ready, 2)
                info = json.loads(ready.read_text())
                group = info["group"]
                descriptors = {}
                for name, pid in info["pids"].items():
                    descriptor = os.pidfd_open(pid)
                    stack.callback(os.close, descriptor)
                    descriptors[name] = descriptor
                if mode == "cancel":
                    runner.terminate()
                elif mode != "timeout":
                    (root / "finish").touch()
                status = runner.wait(timeout=7)
                survivors = [
                    name for name, fd in descriptors.items() if not select.select([fd], [], [], 0)[0]
                ]
                print(json.dumps({
                    "mode": mode, "status": status, "survivors": survivors, "scope": Path(group).name,
                }), flush=True)
                if status != EXIT_CODES[mode] or survivors:
                    raise RuntimeError(f"Teardown verification failed for {mode}")
            finally:
                try:
                    if runner.poll() is None:
                        runner.terminate()
                        runner.wait(timeout=8)
                finally:
                    if group:
                        events = Path("/sys/fs/cgroup") / group.removeprefix("/") / "cgroup.events"
                        try:
                            populated = "populated 1" in events.read_text().splitlines()
                        except FileNotFoundError:
                            populated = False
                        if populated:
                            subprocess.run(
                                ["systemctl", "--user", "stop", Path(group).name],
                                check=True, timeout=8,
                            )


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--worker":
        raise SystemExit(worker(Path(sys.argv[2]), sys.argv[3]))
    for case in EXIT_CODES:
        exercise(case)
