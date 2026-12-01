"""The suite must never reach the owner's real tmux server (fix/QLT-test-isolation).

On 2026-12-01 an unisolated `pytest` run ended the owner's real server and every
terminal in it. These tests pin the floor that prevents a repeat: the session's
env is private before collection, whatever the launching shell looked like.
"""

from __future__ import annotations

import os
import shutil

import pytest

from aterm.tmux import TMUX_SERVER, create_session_argv, resolve_tmux_path


def test_the_session_env_points_at_a_private_root():
    root = os.environ.get("ATERM_TEST_ISOLATED")
    assert root, "the conftest must isolate the session at import time"
    assert os.environ["TMUX_TMPDIR"].startswith(root)
    assert os.environ["XDG_CONFIG_HOME"].startswith(root)
    assert "TMUX" not in os.environ, "an inherited TMUX would target the caller's server"


def test_a_session_a_test_creates_uses_the_private_socket(tmp_path):
    tmux = shutil.which("tmux") or resolve_tmux_path()
    if not tmux:
        pytest.skip("tmux is not installed")
    import subprocess

    created = subprocess.run(
        create_session_argv(tmux, "aterm_t_isolation", str(tmp_path)),
        capture_output=True,
        text=True,
        timeout=10,
    )
    try:
        assert created.returncode == 0, created.stderr
        # tmux nests a per-user directory inside TMUX_TMPDIR.
        socket = os.path.join(
            os.environ["TMUX_TMPDIR"], f"tmux-{os.getuid()}", TMUX_SERVER
        )
        assert os.path.exists(socket), "the session must be on the private socket"
    finally:
        subprocess.run(
            [tmux, "-L", TMUX_SERVER, "kill-server"],
            capture_output=True,
            timeout=10,
        )
