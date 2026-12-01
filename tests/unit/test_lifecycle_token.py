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


def _app_with_live_terminal(tmp_path):
    from aterm.model import Terminal as _Terminal

    app, project = _app(tmp_path)
    terminal = _Terminal(id="t_1", name="T1", session_name="aterm_t_1")
    project.terminals.append(terminal)
    save_config(app.config_path, app.state)
    return app, project, terminal


def test_a_load_attempted_while_a_kill_is_in_flight_is_refused(tmp_path, monkeypatch):
    """The close token is held through the kill, not released before it (ARC-50)."""
    app, project, terminal = _app_with_live_terminal(tmp_path)
    pending = []
    monkeypatch.setattr(
        app, "_run_background", lambda work, done, *args: pending.append((work, done, args))
    )
    monkeypatch.setattr(dialogs, "confirm_close", lambda *a, **k: True)
    errors = []
    monkeypatch.setattr(dialogs, "show_error", lambda *a, **k: errors.append(a))
    class _LiveTab:
        def state(self):
            return "terminal"

    tab = _LiveTab()
    monkeypatch.setattr(app.workspace, "tab_for", lambda pid, tid: tab)

    app.close_terminal(project, terminal)
    # The process query is in flight; run it to reach the confirmation.
    work, done, args = pending.pop(0)
    app._finish_process_query(_Future(["bash"]), *args)
    assert app._lifecycle_op == "closing a terminal"
    assert pending, "the kill must have been started"

    from aterm.sets import save_set

    saved = save_set(
        app.config_path,
        "Other",
        AppState(groups=[Group(id="g_2", name="N", projects=[Project(id="p_9", name="New", path=str(tmp_path))])]),
    )
    app.load_named_set(saved.id)

    assert errors, "the load must be refused while the kill is in flight"
    assert [p.name for p in app.state.groups[0].projects] == ["One"]

    # The kill completion is what releases the slot.
    kill_work, kill_done, kill_args = pending.pop(0)
    from aterm.tmux import CommandResult

    app._finish_close(_Future(CommandResult(0, "", "")), *kill_args)
    assert app._lifecycle_op is None


class _EndedTab:
    """A tab that reports the session as ended, so the record is re-checked."""

    def __init__(self):
        self.widget = Gtk.Label(label="ended")

    def state(self):
        return "ended"

    def grab_focus(self):
        return None

    def destroy(self):
        return None

    def disconnect_handlers(self):
        return None


def _app_with_ended_tab(tmp_path):
    app, project = _app(tmp_path)
    terminal = Terminal(id="t_1", name="T1", session_name="aterm_t_1")
    project.terminals.append(terminal)
    save_config(app.config_path, app.state)
    app.workspace.add_terminal(
        project, terminal, _EndedTab(), on_close=lambda *_: None
    )
    return app, project, terminal


def test_an_unresolved_ended_check_keeps_the_record_and_releases_the_slot(
    tmp_path, monkeypatch
):
    """A timeout says nothing about the session; it must not leave the slot held."""

    def timed_out(argv, timeout=5.0):
        raise RuntimeError("tmux command timed out after 5s")

    app, project, terminal = _app_with_ended_tab(tmp_path)
    _inline(app, monkeypatch)
    monkeypatch.setattr("aterm.app.run_metadata", timed_out)
    monkeypatch.setattr(dialogs, "show_error", lambda *a, **k: None)

    app.close_terminal(project, terminal)

    assert app._lifecycle_op is None, "the unresolved path left the slot claimed"
    assert terminal in project.terminals, "an unresolved check must not delete"


def test_an_ended_tab_hands_the_slot_on_and_a_cancel_releases_it(tmp_path, monkeypatch):
    app, project, terminal = _app_with_ended_tab(tmp_path)
    _inline(app, monkeypatch)
    # The session is gone: the close hands the slot to the confirmation.
    monkeypatch.setattr(
        "aterm.app.run_metadata",
        lambda argv, timeout=5.0: type(
            "R", (), {"returncode": 1, "stdout": "", "stderr": "can't find session"}
        )(),
    )
    monkeypatch.setattr(dialogs, "confirm_close", lambda *a, **k: False)

    app.close_terminal(project, terminal)

    assert app._lifecycle_op is None, "a cancelled confirmation left the slot claimed"
    assert terminal in project.terminals


def test_an_ended_close_does_not_kill_after_the_layout_changed(tmp_path, monkeypatch):
    """The generation the close started under must reach the kill (ARC-50)."""
    app, project, terminal = _app_with_ended_tab(tmp_path)
    killed = []

    def runner(work, done, *args):
        try:
            value = work()
        except Exception as exc:  # noqa: BLE001
            done(_Future(error=exc), *args)
            return
        # A layout load lands between the check and its completion.
        app._lifecycle_generation += 1
        done(_Future(value=value), *args)

    monkeypatch.setattr(app, "_run_background", runner)
    monkeypatch.setattr(
        "aterm.app.run_metadata",
        lambda argv, timeout=5.0: (
            killed.append(argv)
            if any("kill-session" in part for part in argv)
            else type("R", (), {"returncode": 1, "stdout": "", "stderr": "gone"})()
        ),
    )
    monkeypatch.setattr(dialogs, "confirm_close", lambda *a, **k: True)
    monkeypatch.setattr(dialogs, "show_error", lambda *a, **k: None)
    removed = []
    monkeypatch.setattr(
        app, "_remove_terminal_and_persist", lambda *a, **k: removed.append(True)
    )

    app.close_terminal(project, terminal)

    assert killed == [], "a close must not kill across a layout change"
    assert removed == [], "a stale check must not delete a record either"
    assert app._lifecycle_op is None, "the stale close left the slot claimed"


def test_a_later_close_is_admitted_after_an_unresolved_ended_check(
    tmp_path, monkeypatch
):
    """End to end: the slot really is free again, not merely reported free."""
    app, project, terminal = _app_with_ended_tab(tmp_path)
    _inline(app, monkeypatch)
    monkeypatch.setattr(dialogs, "show_error", lambda *a, **k: None)
    calls = {"n": 0}

    def flaky(argv, timeout=5.0):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("tmux command timed out after 5s")
        return type("R", (), {"returncode": 1, "stdout": "", "stderr": "gone"})()

    monkeypatch.setattr("aterm.app.run_metadata", flaky)
    monkeypatch.setattr(dialogs, "confirm_close", lambda *a, **k: False)

    app.close_terminal(project, terminal)          # unresolved: keeps, releases
    app.close_terminal(project, terminal)          # admitted, cancelled at the dialog

    assert app._lifecycle_op is None
    assert calls["n"] == 2, "the second close never reached tmux"
