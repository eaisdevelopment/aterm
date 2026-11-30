"""A failed creation is not proof the session is absent (STB-07).

`new-session` can time out after the server accepted it, or tmux can be
unreachable. Removing the persisted terminal on any exception loses a live
session's record; the completion path asks the server exactly, off the GTK
thread, and only a definite miss removes anything.
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm import dialogs
from aterm.app import create_application
from aterm.config import load_config, save_config
from aterm.model import AppState, Group, Project, Terminal, find_terminal
from aterm.tmux import TmuxError


def _display_available() -> bool:
    result = Gtk.init_check()
    return isinstance(result, tuple) and bool(result[0]) or bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class _Future:
    def __init__(self, value=None, error=None):
        self._value, self._error = value, error

    def result(self):
        if self._error:
            raise self._error
        return self._value


class _Result:
    def __init__(self, returncode=0, stderr=""):
        self.returncode = returncode
        self.stderr = stderr
        self.stdout = ""


def _app(tmp_path, monkeypatch):
    app = create_application("/usr/bin/true")
    app.tmux_path = "/usr/bin/true"
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    app.state.selected_project_id = project.id
    save_config(app.config_path, app.state)
    app.window = object()
    monkeypatch.setattr(dialogs, "show_error", lambda *args, **kwargs: None)
    scheduled = []
    monkeypatch.setattr(
        app,
        "_run_background",
        lambda work, done, *args: scheduled.append((work, done, args)),
    )
    return app, project, scheduled


def _failed_creation(app, project, scheduled):
    """Run a creation that raises, then hand its failure to the completion."""
    app._create_terminal_tab(None)
    created = project.terminals[0].id
    _work, done, args = scheduled.pop(0)
    failure = TmuxError("tmux command timed out after 5s")
    done(_Future(error=failure), *args)
    return created


def _run_probe(scheduled, result=None, error=None):
    """Run the has-session probe the completion scheduled, with this answer."""
    work, done, args = scheduled.pop(0)
    return work, done, args


def _stored_terminals(app):
    return [
        terminal.id
        for group in load_config(app.config_path).groups
        for project in group.projects
        for terminal in project.terminals
    ]


def test_a_creation_timeout_keeps_the_record_and_offers_retry(
    tmp_path, monkeypatch
):
    app, project, scheduled = _app(tmp_path, monkeypatch)

    created = _failed_creation(app, project, scheduled)

    assert scheduled, "the completion must ask the server instead of deleting"
    assert _stored_terminals(app) == [created], "the record must survive a timeout"

    _work, done, args = _run_probe(scheduled)
    done(_Future(error=TmuxError("timed out again")), *args)

    assert _stored_terminals(app) == [created]
    tab = app.workspace.tab_for("p_1", created)
    assert tab is not None
    assert tab.state() == "unknown"
    assert tab.reattach_visible() is True


def test_an_exact_miss_removes_the_record(tmp_path, monkeypatch):
    app, project, scheduled = _app(tmp_path, monkeypatch)

    _failed_creation(app, project, scheduled)
    _work, done, args = _run_probe(scheduled)
    done(_Future(_Result(1, "can't find session: aterm_t_x")), *args)

    assert _stored_terminals(app) == []


def test_an_unreachable_server_keeps_the_record(tmp_path, monkeypatch):
    app, project, scheduled = _app(tmp_path, monkeypatch)

    created = _failed_creation(app, project, scheduled)
    _work, done, args = _run_probe(scheduled)
    done(_Future(_Result(1, "no server running on /tmp/tmux-1000/aterm")), *args)

    assert _stored_terminals(app) == [created]
    tab = app.workspace.tab_for("p_1", created)
    assert tab is not None and tab.state() == "unknown"
