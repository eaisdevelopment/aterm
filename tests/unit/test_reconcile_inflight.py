"""A creation in flight is not a lost session, and End is not proof (STB-17)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm import dialogs
from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.tmux import CommandResult, Discovery


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class _Tab:
    def __init__(self, state="ended"):
        self.widget = Gtk.Label(label="tab")
        self._state = state

    def state(self):
        return self._state

    def grab_focus(self):
        return None

    def destroy(self):
        return None

    def disconnect_handlers(self):
        return None


def _app(tmp_path):
    app = create_application("/usr/bin/true")
    app.tmux_path = "/usr/bin/true"
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    terminal = Terminal(id="t_1", name="T1", session_name="aterm_t_1")
    project.terminals.append(terminal)
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    save_config(app.config_path, app.state)
    app.window = object()
    return app, project, terminal


def test_reconciliation_skips_a_terminal_whose_creation_is_in_flight(tmp_path, monkeypatch):
    app, project, terminal = _app(tmp_path)
    shown = []
    monkeypatch.setattr(app, "_show_ended_terminal", lambda p, t: shown.append(t.id))
    monkeypatch.setattr(app, "_show_unknown_terminal", lambda p, t: shown.append(t.id))
    app._creating_terminals = {terminal.id}

    app._reconcile(Discovery(True, {}))

    assert shown == [], "an in-flight creation must not be reported as ended"


def test_a_terminal_in_flight_is_shown_once_its_creation_finishes(tmp_path, monkeypatch):
    app, project, terminal = _app(tmp_path)
    shown = []
    monkeypatch.setattr(app, "_show_ended_terminal", lambda p, t: shown.append(t.id))
    app._creating_terminals = set()

    app._reconcile(Discovery(True, {}))

    assert shown == ["t_1"]


def test_closing_an_ended_tab_checks_the_session_before_removing_it(tmp_path, monkeypatch):
    app, project, terminal = _app(tmp_path)
    tab = _Tab(state="ended")
    app.workspace.add_terminal(project, terminal, tab, on_close=lambda *_: None)
    # The session is alive despite the tab showing End.
    monkeypatch.setattr(
        "aterm.app.run_metadata", lambda argv, timeout=5.0: CommandResult(0, "", "")
    )
    attached = []
    monkeypatch.setattr(app, "_attach_terminal", lambda p, t: attached.append(t.id))
    scheduled = []
    monkeypatch.setattr(app, "_run_background", lambda work, done, *a: scheduled.append(work))

    app.close_terminal(project, terminal)

    assert scheduled, "the close must ask the server before deleting anything"
