"""A server that dies while ATerm runs shows Ended, not a silent Unknown (DOC-01).

The README says the affected tabs move to Ended with the attach client's note.
That rests on the state check: a discovery that reports *no server* is not an
error, so it classifies the terminal as ended. STB-07's creation probe is a
different path and may answer Unknown; this test keeps the two apart.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.tmux import Discovery


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class _Future:
    def __init__(self, value):
        self._value = value

    def result(self):
        return self._value


class _Tab:
    def __init__(self):
        self.widget = Gtk.Label(label="tab")
        self.state_name = "terminal"
        self.status = ""
        self.reattach = False

    def state(self):
        return self.state_name

    def show_ended(self, reason):
        self.state_name = "ended"
        self.status = reason

    def show_unknown(self, _retry, message=None):
        self.state_name = "unknown"
        self.status = message or ""

    def show_detached(self, _reattach, message=None):
        self.state_name = "detached"
        self.status = message or ""

    def grab_focus(self):
        return None

    def destroy(self):
        return None


def _app(tmp_path):
    app = create_application("/usr/bin/true")
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    terminal = Terminal(id="t_1", name="Planner", session_name="aterm_t_1")
    project.terminals.append(terminal)
    app.state = AppState(groups=[Group(id="g_1", name="G", projects=[project])])
    save_config(app.config_path, app.state)
    tab = _Tab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None, reveal=False
    )
    return app, project, terminal, tab


def test_a_lost_server_ends_the_tab_with_the_attach_note(tmp_path):
    app, project, terminal, _tab = _app(tmp_path)
    tab = app.workspace.tab_for(project.id, terminal.id)
    note = "Attachment client exited (exit 1)"

    app._finish_state_check(
        _Future(Discovery(server_present=False, sessions={}, error=None)),
        project,
        terminal,
        tab,
        note,
    )

    assert tab.state() == "ended"
    assert tab.status == (
        "ATerm could not find its tmux server. "
        "Attachment client exited (exit 1). The session has ended. "
        "Use + in the project view to start a new terminal."
    )


def test_a_discovery_error_stays_unknown_and_offers_retry(tmp_path):
    """No server is a fact; an unreachable server is not."""
    app, project, terminal, _tab = _app(tmp_path)
    tab = app.workspace.tab_for(project.id, terminal.id)

    app._finish_state_check(
        _Future(
            Discovery(
                server_present=False,
                sessions={},
                error="error connecting to /tmp/tmux-1000/aterm",
            )
        ),
        project,
        terminal,
        tab,
        None,
    )

    assert tab.state() == "unknown"
