"""Bulk close tells the truth and never kills a set the user did not confirm (STB-14)."""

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
from aterm.tmux import CommandResult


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
    group = Group(id="g_1", name="Group")
    projects = []
    for index, name in ((1, "Alpha"), (2, "Beta")):
        project = Project(id=f"p_{index}", name=name, path=str(tmp_path))
        project.terminals = [
            Terminal(
                id=f"t_{index}",
                name=f"{name} agent",
                session_name=f"aterm_t_{index}",
            )
        ]
        projects.append(project)
    group.projects = projects
    app.state = AppState(groups=[group])
    save_config(app.config_path, app.state)
    app.window = object()
    return app


def _inline(app, monkeypatch):
    def runner(work, done, *args):
        try:
            value = work()
        except Exception as exc:  # noqa: BLE001
            done(_Future(error=exc), *args)
            return
        done(_Future(value=value), *args)

    monkeypatch.setattr(app, "_run_background", runner)


def test_the_dialog_names_project_and_terminal_with_their_processes(tmp_path, monkeypatch):
    app = _app(tmp_path)
    _inline(app, monkeypatch)
    monkeypatch.setattr(
        dialogs,
        "confirm",
        lambda window, title, detail, label: _capture.append((title, detail)) or False,
    )
    monkeypatch.setattr(
        app,
        "_collect_session_processes",
        lambda terminals: {
            "aterm_t_1": ["claude", "node"],
            "aterm_t_2": None,
        },
    )
    _capture = []

    app.on_quit_and_close_sessions()

    title, detail = _capture[0]
    assert "Alpha agent: claude, node" in detail
    assert "process list unavailable" in detail
    assert "aterm_t_1" not in detail, "raw session names must not be shown"
    assert "every ATerm tmux session" not in detail


def test_a_changed_target_set_is_not_killed(tmp_path, monkeypatch):
    """What the user confirmed must still be what is killed."""
    app = _app(tmp_path)
    _inline(app, monkeypatch)
    killed = []
    monkeypatch.setattr(app, "_kill_sessions", lambda terminals: killed.append(terminals))
    monkeypatch.setattr(
        app, "_collect_session_processes", lambda terminals: {}
    )
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda *a, **k: True)

    def confirm_and_change(window, title, detail, label):
        # A terminal appears between the confirmation and the apply.
        app.state.groups[0].projects[0].terminals.append(
            Terminal(id="t_9", name="Late", session_name="aterm_t_9")
        )
        return True

    monkeypatch.setattr(dialogs, "confirm", confirm_and_change)
    messages = []
    monkeypatch.setattr(
        dialogs, "show_error", lambda *args, **kwargs: messages.append(args)
    )

    app.on_quit_and_close_sessions()

    assert killed == [], "a set that grew after confirmation must not be killed"
    assert messages


def test_a_timeout_on_one_kill_still_kills_the_others(tmp_path, monkeypatch):
    """One session refusing to die must not abandon the rest (STB-14)."""
    from aterm.tmux import TmuxError

    app = _app(tmp_path)
    third = Terminal(id="t_3", name="Gamma agent", session_name="aterm_t_3")
    app.state.groups[0].projects.append(
        Project(id="p_3", name="Gamma", path=str(tmp_path), terminals=[third])
    )
    calls = []

    def run(argv, timeout=5.0):
        calls.append(argv)
        if any("aterm_t_2" in part for part in argv):
            raise TmuxError("tmux command timed out after 5s")
        return CommandResult(0, "", "")

    monkeypatch.setattr("aterm.app.run_metadata", run)

    closed, failures = app._kill_sessions(app._owned_terminals())

    assert sorted(closed) == ["aterm_t_1", "aterm_t_3"]
    assert failures == ["aterm_t_2"]


class _Done:
    def __init__(self, value=None, error=None):
        self._value, self._error = value, error

    def result(self):
        if self._error:
            raise self._error
        return self._value


def test_the_dialog_holds_admission_and_every_exit_releases_it(tmp_path, monkeypatch):
    """A load, a creation or a close during the dialog would change the set."""
    app = _app(tmp_path)
    pending = []
    monkeypatch.setattr(app, "_run_background", lambda work, done, *a: pending.append(done))
    monkeypatch.setattr(app, "_collect_session_processes", lambda terminals: {})
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: False)
    monkeypatch.setattr(dialogs, "show_error", lambda *a, **k: None)
    created = []
    monkeypatch.setattr(
        "aterm.terminal_creation.register_terminal", lambda *a, **k: created.append(True)
    )

    app.on_quit_and_close_sessions()

    # The query has not returned: the guard is held and creation is refused.
    assert app._lifecycle_op is not None
    app.on_add_terminal()
    assert created == []

    # Cancelling the dialog releases it.
    pending[0](_Done({}), app._owned_terminals())
    assert app._lifecycle_op is None


def test_a_dirty_viewer_cancel_also_releases_the_guard(tmp_path, monkeypatch):
    app = _app(tmp_path)
    _inline(app, monkeypatch)
    monkeypatch.setattr(app, "_collect_session_processes", lambda terminals: {})
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda *a, **k: False)

    app.on_quit_and_close_sessions()

    assert app._lifecycle_op is None


def test_unrelated_callbacks_still_run_while_the_guard_is_held(tmp_path, monkeypatch):
    """The guard admits close operations only; a tab must still update."""
    app = _app(tmp_path)
    project = app.state.groups[0].projects[0]
    terminal = project.terminals[0]
    tab = object()
    monkeypatch.setattr(app.workspace, "tab_for", lambda pid, tid: tab)
    scheduled = []
    monkeypatch.setattr(
        app, "_run_background", lambda work, done, *args: scheduled.append(work)
    )
    app._lifecycle_op = "closing every terminal session"

    # A terminal exit reaches its state check, which reaches the worker.
    app._on_terminal_exit(project, terminal, 0)
    app._check_session_state(project, terminal, tab, None)

    assert len(scheduled) == 2, "both the exit and the check must still run"
    assert app._lifecycle_op is not None, "the guard is not released by a tab update"


def test_a_layout_load_is_refused_while_the_dialog_is_open(tmp_path, monkeypatch):
    """acodex: a programmatic load_named_set() rewrote the config mid-dialog."""
    app = _app(tmp_path)
    monkeypatch.setattr(dialogs, "show_error", lambda *a, **k: None)
    app._lifecycle_op = "closing every terminal session"
    loaded = []
    monkeypatch.setattr(
        "aterm.layouts_controller.load_set", lambda *a, **k: loaded.append(True) or ("s", app.state)
    )

    assert app.layouts.load("set_123") is False
    assert loaded == [], "a load must not even read the target while the guard is held"
