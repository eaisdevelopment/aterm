"""A session that exists after a reported timeout is kept and attached (STB-07).

Runs a real tmux on a private socket through the app's own completion path: the
creation reports a timeout, the completion asks the server, and the answer
decides. Only the attach itself is stubbed, because a VTE client needs a display
session this test does not own.
"""

import shutil
import subprocess

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import GLib, Gtk

from aterm import dialogs
from aterm.app import create_application
from aterm.config import load_config, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.tmux import (
    TMUX_SERVER,
    TmuxError,
    create_session_argv,
    resolve_tmux_path,
)


def _display_available() -> bool:
    result = Gtk.init_check()
    return isinstance(result, tuple) and bool(result[0]) or bool(result)


pytestmark = pytest.mark.skipif(
    not _display_available(), reason="no display available"
)

tmux = shutil.which("tmux") or resolve_tmux_path()
if not tmux:
    pytestmark = pytest.mark.skip(reason="tmux is not installed")


class _Future:
    def result(self):
        raise TmuxError("tmux command timed out after 5s")


def _pump(milliseconds=3000, until=None):
    loop = GLib.MainLoop()
    if until is not None:
        def tick():
            if until():
                loop.quit()
                return False
            return True
        GLib.timeout_add(25, tick)
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


def test_a_live_session_is_kept_and_attached_after_a_reported_timeout(
    tmp_path, monkeypatch
):
    socket_dir = tmp_path / "sock"
    socket_dir.mkdir()
    monkeypatch.setenv("TMUX_TMPDIR", str(socket_dir))
    env = {"TMUX_TMPDIR": str(socket_dir), "PATH": "/usr/bin:/bin"}

    app = create_application(tmux)
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    app.state.selected_project_id = project.id
    terminal = Terminal(id="t_live", name="Live")
    project.terminals.append(terminal)
    save_config(app.config_path, app.state)
    monkeypatch.setattr(dialogs, "show_error", lambda *args, **kwargs: None)
    attached = []
    monkeypatch.setattr(
        app, "_attach_terminal", lambda _project, term: attached.append(term.id)
    )

    created = subprocess.run(
        create_session_argv(tmux, terminal.session_name, str(tmp_path)),
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
    )
    try:
        assert created.returncode == 0, created.stderr

        app._finish_terminal_creation(_Future(), project, terminal)
        _pump(until=lambda: bool(attached))

        assert attached == ["t_live"], "the existing session must be attached"
        stored = [
            term.id
            for group in load_config(app.config_path).groups
            for proj in group.projects
            for term in proj.terminals
        ]
        assert stored == ["t_live"], "the record must survive a reported timeout"
    finally:
        subprocess.run(
            [tmux, "-L", TMUX_SERVER, "kill-server"],
            capture_output=True,
            env=env,
            timeout=10,
        )
