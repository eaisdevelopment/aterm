"""A server ATerm starts itself must already carry ATerm's options (STB-08).

The options were only applied during startup reconciliation, and only when a
server happened to exist. The first terminal a user opens creates the server,
so it ran on tmux defaults until the next launch.
"""

from __future__ import annotations

import os
import shutil
import subprocess

import pytest

from aterm.tmux import TMUX_SERVER, create_session_argv, resolve_tmux_path

tmux = shutil.which("tmux") or resolve_tmux_path()
if not tmux:
    pytest.skip("tmux is not installed", allow_module_level=True)

EXPECTED = (
    ("escape-time", "10"),
    ("status", "off"),
    ("history-limit", "10000"),
)


def test_a_server_aterm_starts_already_has_its_options(tmp_path):
    socket_dir = tmp_path / "sock"
    socket_dir.mkdir()
    env = {"TMUX_TMPDIR": str(socket_dir), "PATH": "/usr/bin:/bin"}
    created = subprocess.run(
        create_session_argv(tmux, "aterm_t_fresh", str(tmp_path)),
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
    )
    try:
        assert created.returncode == 0, created.stderr
        # No ensure_server_options call here: this is the creation path alone.
        #
        # The pane's own limit, not the global default. history-limit applies to
        # panes created after it is set, so a server whose options are applied
        # after new-session has a first pane at 2000 while the global reads
        # 10000 - which is exactly the defect the audit found.
        pane = subprocess.run(
            [tmux, "-L", TMUX_SERVER, "display", "-p", "-t", "=aterm_t_fresh:",
             "#{history_limit}"],
            capture_output=True, text=True, env=env, timeout=10,
        )
        assert pane.stdout.strip() == "10000", (
            f"the first pane keeps {pane.stdout.strip()} lines of history, expected 10000"
        )
        for option, expected in EXPECTED:
            shown = subprocess.run(
                [tmux, "-L", TMUX_SERVER, "show-options", "-gv", option],
                capture_output=True,
                text=True,
                env=env,
                timeout=10,
            )
            assert shown.stdout.strip() == expected, (
                f"{option} is {shown.stdout.strip()!r} on a freshly created server, "
                f"expected {expected!r}"
            )
    finally:
        subprocess.run(
            [tmux, "-L", TMUX_SERVER, "kill-server"],
            capture_output=True,
            env=env,
            timeout=10,
        )
