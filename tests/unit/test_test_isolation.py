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
    assert os.environ["ATERM_TELEMETRY_RUNTIME"].startswith(root)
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


REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_the_parent_conftest_covers_every_entry_point():
    """Isolation must not depend on which directory pytest was pointed at."""
    assert os.path.exists(os.path.join(REPO, "tests", "conftest.py"))


def test_the_reuse_path_repairs_a_polluted_environment(tmp_path):
    """A nested pytest inherits the root, but not the rest of the env."""
    import subprocess
    import sys

    root = tmp_path / "root"
    (root / "tmux").mkdir(parents=True)
    (root / "config").mkdir()
    env = {
        key: value
        for key, value in os.environ.items()
        if key not in ("ATERM_TEST_ISOLATED", "TMUX")
    }
    env["ATERM_TEST_ISOLATED"] = str(root)
    env["TMUX_TMPDIR"] = "/tmp"  # what an unisolated shell looks like
    env["XDG_CONFIG_HOME"] = "/tmp"
    env["TMUX"] = "/tmp/tmux-1000/default,123,0"
    code = (
        "import os, sys; sys.path.insert(0, 'tests'); import conftest;"
        "print(os.environ['TMUX_TMPDIR']);"
        "print(os.environ['XDG_CONFIG_HOME']);"
        "print('TMUX' in os.environ)"
    )

    completed = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=REPO,
        env=env,
        timeout=60,
    )

    assert completed.returncode == 0, completed.stderr
    lines = completed.stdout.split()
    assert lines[0] == str(root / "tmux")
    assert lines[1] == str(root / "config")
    assert lines[2] == "False", "an inherited TMUX must not survive"


def test_cleanup_kills_the_private_server_before_removing_the_tree(tmp_path):
    """A stray server without a socket directory is unreachable for ever."""
    import importlib.util
    import subprocess

    tmux = shutil.which("tmux") or resolve_tmux_path()
    if not tmux:
        pytest.skip("tmux is not installed")
    root = tmp_path / "root"
    (root / "tmux").mkdir(parents=True)
    (root / "config").mkdir()
    env = {key: value for key, value in os.environ.items() if key != "TMUX"}
    env["TMUX_TMPDIR"] = str(root / "tmux")
    started = subprocess.run(
        [
            tmux, "-L", TMUX_SERVER, "new-session", "-d",
            "-s", "aterm_t_cleanup", "-c", str(tmp_path),
        ],
        capture_output=True, text=True, env=env, timeout=10,
    )
    assert started.returncode == 0, started.stderr

    spec = importlib.util.spec_from_file_location(
        "aterm_tests_conftest", os.path.join(REPO, "tests", "conftest.py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module._cleanup(str(root))

    assert not root.exists()
    gone = subprocess.run(
        [tmux, "-L", TMUX_SERVER, "has-session", "-t", "=aterm_t_cleanup"],
        capture_output=True, text=True, env=env, timeout=10,
    )
    assert gone.returncode != 0, "the private server outlived its directory"
