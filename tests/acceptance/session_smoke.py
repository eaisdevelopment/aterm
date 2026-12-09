"""Check that a real activated GUI reattaches to the same private tmux pane.

Run from the repository root under Xvfb and a private bus without desktop
service activation. Both launches use the same disposable config, tmux and
private telemetry runtime.

    xvfb-run -a dbus-run-session \\
      --config-file=tests/acceptance/isolated-session.conf -- \\
      env PYTHONPATH=. GIO_USE_VFS=local GTK_USE_PORTAL=0 NO_AT_BRIDGE=1 \\
      python3 tests/acceptance/session_smoke.py
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

from isolation import require_isolated_environment

from aterm.config import resolve_config_path, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.tmux import TMUX_SERVER, create_session_argv, resolve_tmux_path
from tests.waiting import wait_until


def tmux_output(argv: list[str]) -> str:
    result = subprocess.run(argv, capture_output=True, text=True, timeout=5)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or f"{argv!r}: exit {result.returncode}")
    return result.stdout.strip()


def wait_for_attach(app: subprocess.Popen, log: Path, tmux: list[str], name: str) -> int:
    client_pid: int | None = None

    def attached() -> bool:
        nonlocal client_pid
        output = log.read_text(errors="replace")
        if app.poll() is not None or "ERROR:" in output:
            raise RuntimeError(f"ATerm startup failed (exit {app.returncode}):\n{output}")
        clients = tmux_output([*tmux, "list-clients", "-t", "=" + name, "-F", "#{client_pid}"])
        if clients.isdecimal() and "window mapped" in output:
            client_pid = int(clients)
            return True
        return False

    if wait_until(attached, timeout=12, interval=0.05):
        assert client_pid is not None
        return client_pid
    raise RuntimeError(f"ATerm did not map and attach to {name}:\n{log.read_text(errors='replace')}")


def launch(
    root: Path, phase: str, tmux: list[str], name: str, *, crash: bool = False,
    recover_workspace: bool = False,
) -> int:
    log = root / f"{phase}.log"
    launcher = Path(__file__).with_name("gui_launcher.py")
    with log.open("wb") as output:
        app = subprocess.Popen(
            [sys.executable, str(launcher), "--smoke", *(["--recover-workspace"] if recover_workspace else [])],
            stdout=output, stderr=subprocess.STDOUT,
        )
    try:
        client = wait_for_attach(app, log, tmux, name)
        if crash:
            app.kill()
            status = app.wait(timeout=5)
            if status != -signal.SIGKILL:
                raise RuntimeError(f"GUI was expected to exit on SIGKILL, got {status}")
        return client
    finally:
        if app.poll() is None:
            app.terminate()
            try:
                app.wait(timeout=5)
            except subprocess.TimeoutExpired:
                app.kill()
                app.wait(timeout=5)


def smoke(root: Path) -> None:
    binary = resolve_tmux_path()
    if binary is None:
        raise RuntimeError("tmux is required for the session smoke test")
    tmux = [binary, "-L", TMUX_SERVER]
    directory = root / "project"
    directory.mkdir()
    terminal = Terminal("t_smoke", "Smoke terminal")
    project = Project("p_smoke", "Smoke project", str(directory), [terminal])
    state = AppState(groups=[Group("g_smoke", "Smoke group", [project])])
    save_config(resolve_config_path(), state)
    name = terminal.session_name
    pane_query = [*tmux, "display-message", "-p", "-t", f"={name}:",
                  "#{pid} #{pane_id} #{pane_pid}"]
    try:
        tmux_output(create_session_argv(binary, name, str(directory)))
        original = tmux_output(pane_query)
        server_pid, pane_id, pane_pid = original.split()
        if not (server_pid.isdecimal() and pane_id.startswith("%") and pane_pid.isdecimal()):
            raise RuntimeError(f"Could not establish the seeded pane identity: {original!r}")
        first = launch(root, "initial", tmux, name, crash=True)
        if tmux_output(pane_query) != original:
            raise RuntimeError("the seeded server or pane changed after GUI SIGKILL")
        second = launch(root, "relaunch", tmux, name, recover_workspace=True)
        if first == second or tmux_output(pane_query) != original:
            raise RuntimeError("the relaunched GUI did not reattach to the same live pane")
        print(f"Mapped and attached twice; GUI SIGKILL preserved server, pane and PID: {original}")
    finally:
        subprocess.run([*tmux, "kill-server"], capture_output=True, timeout=5)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="aterm-session-smoke-") as path:
        root = Path(path)
        for variable, leaf in (
            ("XDG_CONFIG_HOME", "config"),
            ("TMUX_TMPDIR", "tmux"),
            ("ATERM_TELEMETRY_RUNTIME", "telemetry-runtime"),
        ):
            directory = root / leaf
            directory.mkdir(mode=0o700)
            os.environ[variable] = str(directory)
        os.environ.pop("TMUX", None)
        os.environ.pop("TMUX_PANE", None)
        require_isolated_environment(__file__)
        smoke(root)
