"""Require the actual normal launcher child to map its own native main window.

Never calls create_application/build_window/do_activate. An alive stalled
GApplication is a failure here. Queries address only the private display and
explicit newly created child PID; output contains no process command lines.
"""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import shlex
import subprocess
import time

from common import fixture_guard
from safety import SafetyError, process_identity, read_file


def startup_diagnostics(pid: int, identity, tree: dict | None, returncode) -> dict:
    """Read only the explicit child identity, never arguments or environment."""
    result = {"pid": pid, "identity": identity, "returncode": returncode,
              "private_compositor_tree": tree, "process": {}}
    try:
        if process_identity(pid) != identity:
            raise SafetyError("child identity changed before diagnostics")
        fields = {"State", "Threads", "FDSize", "VmRSS"}
        result["process"] = {
            line.split(":", 1)[0]: line.split(":", 1)[1].strip()
            for line in read_file(Path(f"/proc/{pid}/status"), 16384).splitlines()
            if line.split(":", 1)[0] in fields}
        result["process"]["wchan"] = read_file(Path(f"/proc/{pid}/wchan"), 256).strip()
        if process_identity(pid) != identity:
            raise SafetyError("child identity changed during diagnostics")
    except (OSError, ValueError, SafetyError) as error:
        result["process"] = {"unavailable": type(error).__name__}
    return result


def native_windows(tree: dict, pid: int, app_id: str, title: str) -> list[dict]:
    pending, found, count = [tree], [], 0
    while pending:
        node = pending.pop()
        count += 1
        if not isinstance(node, dict) or count > 5000:
            raise SafetyError("unexpected private compositor tree")
        pending.extend(node.get("nodes", []))
        pending.extend(node.get("floating_nodes", []))
        rect = node.get("rect", {})
        if (node.get("pid") == pid and node.get("app_id") == app_id and node.get("name") == title
                and node.get("shell") == "xdg_shell" and node.get("focused") is True
                and rect.get("width", 0) > 0 and rect.get("height", 0) > 0):
            found.append({"id": node["id"], "pid": pid, "app_id": app_id, "shell": "xdg_shell", "rect": rect})
    return found


def x11_windows(pid: int, app_id: str, title: str) -> list[dict]:
    search = subprocess.run(["xdotool", "search", "--onlyvisible", "--pid", str(pid)],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, timeout=2)
    found = []
    for xid in search.stdout.splitlines()[:20]:
        if not xid.isdigit():
            raise SafetyError("unexpected private X11 window ID")
        props = subprocess.check_output(["xprop", "-id", xid, "_NET_WM_PID", "_GTK_APPLICATION_ID"], text=True, timeout=2)
        name = subprocess.check_output(["xdotool", "getwindowname", xid], text=True, timeout=2).strip()
        info = subprocess.check_output(["xwininfo", "-id", xid], text=True, timeout=2)
        if (f"_NET_WM_PID(CARDINAL) = {pid}" in props
                and f'_GTK_APPLICATION_ID(UTF8_STRING) = "{app_id}"' in props
                and name == title and "Map State: IsViewable" in info):
            found.append({"id": xid, "pid": pid, "app_id": app_id, "viewable": True, "title": name})
    return found


def main() -> int:
    fixture_guard(os.environ["ATERM_REPLAY_NONCE"], os.environ["ATERM_REPLAY_SHA"], scope=os.environ["ATERM_ACCEPTANCE_SCOPE"])
    source = Path(os.environ["ATERM_REPLAY_SOURCE"])
    constants = {}
    for node in ast.parse((source / "aterm/app.py").read_text()).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id in ("APP_ID", "WINDOW_TITLE"):
                constants[node.targets[0].id] = ast.literal_eval(node.value)
    if set(constants) != {"APP_ID", "WINDOW_TITLE"}:
        raise SafetyError("normal launcher identity constants unavailable")
    backend = os.environ["GDK_BACKEND"]
    complete = True
    for kind, command in (("module", ["/usr/bin/python3", "-m", "aterm"]),
                           ("source-bin", [str(source / "bin/aterm")])):
        path = Path(os.environ["ATERM_REPLAY_ROOT"]) / "newer" / f"{backend}-normal-{kind}.log"
        windows, identity, error, last_tree = [], None, None, None
        diagnosis = path.with_suffix('.json')
        with path.open("xb") as log:
            child = subprocess.Popen(command, cwd=source, env=os.environ, stdin=subprocess.DEVNULL,
                                     stdout=log, stderr=subprocess.STDOUT)
            try:
                identity = process_identity(child.pid)
                deadline = time.monotonic() + 18
                while child.poll() is None and time.monotonic() < deadline:
                    if backend == "x11":
                        windows = x11_windows(child.pid, constants["APP_ID"], constants["WINDOW_TITLE"])
                    else:
                        argv = [*shlex.split(os.environ["AD_TEST_FOCUS"]), "-t", "get_tree", "-r"]
                        raw = subprocess.check_output(argv, text=True, timeout=2)
                        if len(raw.encode()) > 1024 * 1024:
                            raise SafetyError("oversized private compositor tree")
                        last_tree = json.loads(raw)
                        windows = native_windows(last_tree, child.pid, constants["APP_ID"], constants["WINDOW_TITLE"])
                    if windows:
                        if process_identity(child.pid) != identity:
                            raise SafetyError("normal launcher PID changed identity")
                        break
                    time.sleep(0.1)
            except (OSError, ValueError, SafetyError, subprocess.SubprocessError) as exception:
                error = type(exception).__name__
            finally:
                try:
                    if not windows:
                        with diagnosis.open('x') as output:
                            json.dump(startup_diagnostics(child.pid, identity, last_tree, child.poll()), output)
                            output.write('\n')
                except (OSError, ValueError) as exception:
                    error = type(exception).__name__
                finally:
                    if child.poll() is None:
                        child.terminate()
                        try:
                            child.wait(timeout=3)
                        except subprocess.TimeoutExpired:
                            child.kill()
                            child.wait(timeout=3)
        passed = bool(windows) and error is None
        complete &= passed
        print(json.dumps({"check": "normal.launcher-mapped", "pass": passed, "kind": kind,
                          "backend": backend, "pid": child.pid, "start_identity": identity,
                          "windows": windows, "error": error, "app_log": str(path),
                          "diagnostics": str(diagnosis) if diagnosis.exists() else None,
                          "api_activation_used": False, "alive_only_accepted": False}), flush=True)
    return 0 if complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
