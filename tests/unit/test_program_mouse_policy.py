"""Native program wheel input must survive fresh servers and startup repair."""

import os
from pathlib import Path
import subprocess
import time

import pytest

from aterm.tmux import create_session_argv, ensure_server_options


@pytest.mark.parametrize("phase", ["fresh-server", "existing-server", "server-recreated"])
def test_program_mouse_policy_survives_server_lifecycle(tmp_path, phase):
    """Observe real tmux state consumed by full-screen programs, not argv alone."""
    root = Path(os.environ["ATERM_TEST_ISOLATED"])
    assert Path(os.environ["TMUX_TMPDIR"]).is_relative_to(root)
    assert "TMUX" not in os.environ
    tmux = "/usr/bin/tmux"
    name = "aterm_t_mouse_policy"

    def run(argv, *, timeout=5.0):
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)

    def create():
        result = run(create_session_argv(tmux, name, str(tmp_path)))
        assert result.returncode == 0, result.stderr

    def option():
        result = run([tmux, "-L", "aterm", "show-options", "-Av", "-t", "=" + name + ":", "mouse"])
        assert result.returncode == 0, result.stderr
        return result.stdout.strip()

    try:
        create()
        if phase == "existing-server":
            changed = run([tmux, "-L", "aterm", "set-option", "-g", "mouse", "off"])
            assert changed.returncode == 0, changed.stderr
            assert option() == "off"
            result = ensure_server_options(tmux, run=run)
            assert result.returncode == 0, result.stderr
        elif phase == "server-recreated":
            identity = run([tmux, "-L", "aterm", "display-message", "-p", "#{pid}"])
            assert identity.returncode == 0, identity.stderr
            server = Path("/proc") / identity.stdout.strip() / "stat"
            stopped = run([tmux, "-L", "aterm", "kill-server"])
            assert stopped.returncode == 0, stopped.stderr
            # kill-server acknowledges the command before the daemon exits.
            # Wait for that actual exit before exercising a new server birth;
            # do not retry or mask a failed production creation command.
            deadline = time.monotonic() + 5.0
            while server.exists():
                try:
                    if server.read_text().rsplit(")", 1)[1].split()[0] == "Z":
                        break
                except FileNotFoundError:
                    break
                assert time.monotonic() < deadline, "private tmux server did not exit"
                time.sleep(0.01)
            create()
        assert option() == "on", "full-screen applications must not disable their native wheel route"
    finally:
        run([tmux, "-L", "aterm", "kill-server"])
