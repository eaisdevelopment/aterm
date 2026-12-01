"""A session ATerm ended itself must not keep a saved record (SEC-11)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm import dialogs
from aterm.app import create_application
from aterm.config import load_config, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.terminal import TerminalDiscardedError


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class _Future:
    def __init__(self, error=None):
        self._error = error

    def result(self):
        raise self._error


def _app(tmp_path):
    app = create_application("/usr/bin/true")
    app.tmux_path = "/usr/bin/true"
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="$HOME", path=str(tmp_path))
    terminal = Terminal(id="t_1", name="Only", session_name="aterm_t_1")
    project.terminals.append(terminal)
    app.state = AppState(groups=[Group(id="g_1", name="G", projects=[project])])
    save_config(app.config_path, app.state)
    app.window = object()
    return app, project, terminal


def test_the_only_terminal_of_a_project_is_forgotten_when_aterm_ended_it(tmp_path, monkeypatch):
    app, project, terminal = _app(tmp_path)
    monkeypatch.setattr(dialogs, "show_error", lambda *a, **k: None)
    probed = []
    monkeypatch.setattr(
        "aterm.app.run_metadata", lambda *a, **k: probed.append(True)
    )

    app._finish_terminal_creation(
        _Future(error=TerminalDiscardedError("started in /tmp, ended")),
        project,
        terminal,
    )

    stored = [
        t.id
        for g in load_config(app.config_path).groups
        for p in g.projects
        for t in p.terminals
    ]
    assert stored == [], "the record must go with the session"
    assert probed == [], "no probe: killing the last session stops the server"
