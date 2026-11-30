"""Shared fixtures: every test runs against a private config and tmux server.

QLT-01. A test that touches the owner's `~/.config/aterm` or the real
`aterm` tmux server is a test that can corrupt a working setup or pass
because of state it did not create. These fixtures make the private
environment the default for anything that asks for it, and the live-tmux
fixture skips visibly (QLT-02) when tmux is not installed.
"""

from __future__ import annotations

import os
import shutil

import pytest

from aterm.tmux import TMUX_SERVER, create_session_argv, resolve_tmux_path


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """Point XDG_CONFIG_HOME and TMUX_TMPDIR at throwaway directories.

    Nothing outside ``tmp_path`` is touched: no real configuration, no real
    tmux socket. The previous values are restored by ``monkeypatch``.
    """
    config_home = tmp_path / "config"
    tmux_dir = tmp_path / "tmux"
    config_home.mkdir()
    tmux_dir.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config_home))
    monkeypatch.setenv("TMUX_TMPDIR", str(tmux_dir))
    monkeypatch.delenv("TMUX", raising=False)
    return config_home, tmux_dir


@pytest.fixture
def tmux_binary():
    """The tmux executable, or a visible skip saying why there is none.

    Resolution follows the application: ``shutil.which`` first, then the
    installer's fallback locations. Stripping ``PATH`` therefore does not force
    a skip while tmux sits in one of those locations - the skip fires only when
    no tmux is resolvable at all, which is the condition the application itself
    would hit.
    """
    path = shutil.which("tmux") or resolve_tmux_path()
    if not path:
        pytest.skip("tmux is not installed, so the live-tmux tests cannot run")
    return path


@pytest.fixture
def live_server(isolated_env, tmux_binary):
    """A private, disposable server on the dedicated socket.

    Yields the executable path. On teardown the server is killed with the same
    TMUX_TMPDIR it was started under, so a failed test cannot leave a socket
    behind for the next run.
    """
    import subprocess

    tmux = tmux_binary
    started = []

    class Server:
        def __init__(self):
            self.tmux = tmux

        def new_session(self, name: str, directory: str) -> list[str]:
            argv = create_session_argv(tmux, name, directory)
            completed = subprocess.run(argv, capture_output=True, text=True, timeout=10)
            assert completed.returncode == 0, completed.stderr
            started.append(name)
            return argv

        def run(self, *args: str, timeout: float = 10.0):
            return subprocess.run(
                [tmux, "-L", TMUX_SERVER, *args],
                capture_output=True,
                text=True,
                timeout=timeout,
                env=dict(os.environ),
            )

        def raw(self, argv, timeout: float = 5.0):
            """Runner with the signature ensure_server_options expects."""
            return subprocess.run(
                argv, capture_output=True, text=True, timeout=timeout,
                env=dict(os.environ),
            )

        def has_session(self, name: str) -> bool:
            return self.run("has-session", "-t", "=" + name).returncode == 0

        def pane_pid(self, name: str) -> int:
            completed = self.run("list-panes", "-t", "=" + name, "-F", "#{pane_pid}")
            assert completed.returncode == 0, completed.stderr
            return int(completed.stdout.strip())

    server = Server()
    try:
        yield server
    finally:
        for name in started:
            server.run("kill-session", "-t", "=" + name)
        server.run("kill-server")
