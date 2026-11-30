"""The lifecycle slot must be released by every path that takes it (ARC-50).

A token that is claimed and never released does not fail visibly: the next
create, close and load are each refused with "Wait for the current operation",
so the app looks broken after the first terminal.
"""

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
from aterm.sets import save_set


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class _Future:
    def __init__(self, value=None, error=None):
        self._value, self._error = value, error

    def result(self):
        if self._error:
            raise self._error
        return self._value


def _app(tmp_path):
    app = create_application("/usr/bin/true")
    app.tmux_path = "/usr/bin/true"
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    app.state.selected_project_id = project.id
    save_config(app.config_path, app.state)
    app.window = object()
    return app, project


def _inline(app, monkeypatch):
    def runner(work, done, *args):
        try:
            value = work()
        except Exception as exc:  # noqa: BLE001
            done(_Future(error=exc), *args)
            return
        done(_Future(value=value), *args)

    monkeypatch.setattr(app, "_run_background", runner)


def test_create_close_load_create_all_succeed_in_sequence(tmp_path, monkeypatch):
    app, project = _app(tmp_path)
    _inline(app, monkeypatch)
    monkeypatch.setattr(dialogs, "show_error", lambda *a, **k: None)
    monkeypatch.setattr(dialogs, "confirm_close", lambda *a, **k: True)
    monkeypatch.setattr(app, "_confirm_dirty_viewers", lambda *a, **k: True)
    # creation persists the identity, then "attaches"
    from aterm.model import Terminal as _Terminal

    def register(proj, name, **kwargs):
        terminal = _Terminal(id="t_new", name=name)
        proj.terminals.append(terminal)
        return terminal

    monkeypatch.setattr("aterm.app.register_terminal", register)
    monkeypatch.setattr(app, "_attach_terminal", lambda *a, **k: None)

    app._create_terminal_tab(None)
    assert app._lifecycle_op is None, "creation left the slot claimed"

    terminal = project.terminals[0]
    app.close_terminal(project, terminal)
    assert app._lifecycle_op is None, "close left the slot claimed"

    other = save_set(
        app.config_path,
        "Other",
        AppState(
            groups=[
                Group(
                    id="g_2",
                    name="B",
                    projects=[Project(id="p_9", name="New", path=str(tmp_path))],
                )
            ]
        ),
    )
    assert app.load_named_set(other.id) is True
    assert app._lifecycle_op is None, "load left the slot claimed"

    project = app.state.groups[0].projects[0]
    app.state.selected_project_id = project.id
    app._create_terminal_tab(None)
    assert app._lifecycle_op is None, "the second creation was refused or leaked"


def test_a_refused_operation_does_not_hold_the_slot(tmp_path, monkeypatch):
    app, project = _app(tmp_path)
    _inline(app, monkeypatch)
    monkeypatch.setattr(dialogs, "show_error", lambda *a, **k: None)
    app._lifecycle_op = "loading a layout"

    app._create_terminal_tab(None)

    assert app._lifecycle_op == "loading a layout", "a refusal must not clear another's slot"
