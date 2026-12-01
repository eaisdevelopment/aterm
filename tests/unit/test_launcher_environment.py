"""ATerm must not leak its own PYTHONPATH into the sessions it creates (SEC-12).

The launcher put the repository on PYTHONPATH and exported it, so every tmux
server ATerm started carried that variable into each project's shell - a
project could then import ATerm's modules by accident, or fail to import its
own. The launcher now puts the repository on sys.path without exporting
anything, and the server keeps whatever the caller had.
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess

import pytest

from aterm.tmux import TMUX_SERVER, create_session_argv, resolve_tmux_path

SOURCE = pathlib.Path(__file__).resolve().parents[2]

tmux = shutil.which("tmux") or resolve_tmux_path()
pytestmark = pytest.mark.skipif(tmux is None, reason="tmux is not installed")


def _run(argv, env):
    return subprocess.run(argv, capture_output=True, text=True, env=env, timeout=10)


def test_the_launcher_does_not_export_pythonpath():
    text = (SOURCE / "bin" / "aterm").read_text(encoding="utf-8")
    assert "export PYTHONPATH" not in text
    assert "PYTHONPATH=" not in text


def _server_environment(tmp_path, extra_env, name):
    socket_dir = tmp_path / "sock"
    socket_dir.mkdir(exist_ok=True)
    env = {"TMUX_TMPDIR": str(socket_dir), "PATH": "/usr/bin:/bin"}
    env.update(extra_env)
    created = _run(create_session_argv(tmux, name, str(tmp_path)), env)
    assert created.returncode == 0, created.stderr
    try:
        return _run(
            [tmux, "-L", TMUX_SERVER, "show-environment", "-g", "PYTHONPATH"], env
        )
    finally:
        _run([tmux, "-L", TMUX_SERVER, "kill-server"], env)


def test_a_session_keeps_the_launching_pythonpath(tmp_path):
    shown = _server_environment(tmp_path, {"PYTHONPATH": "/caller/sentinel"}, "aterm_t_pp1")

    assert shown.returncode == 0, shown.stderr
    assert shown.stdout.strip() == "PYTHONPATH=/caller/sentinel"


def test_an_unset_pythonpath_stays_unset(tmp_path):
    shown = _server_environment(tmp_path, {}, "aterm_t_pp2")

    # tmux reports "unknown variable" and exits non-zero when it is not set.
    assert shown.returncode != 0 or "unknown variable" in (shown.stdout + shown.stderr)
    assert "PYTHONPATH=" not in shown.stdout
