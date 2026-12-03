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


def _app(tmp_path, *, seed=True):
    app = create_application("/usr/bin/true")
    app.tmux_path = "/usr/bin/true"
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    terminal = Terminal(id="t_1", name="T1", session_name="aterm_t_1")
    if seed:
        project.terminals.append(terminal)
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    save_config(app.config_path, app.state)
    app.window = object()
    return app, project, terminal


def test_reconciliation_skips_a_terminal_whose_creation_is_in_flight(tmp_path, monkeypatch):
    app, project, _terminal = _app(tmp_path)
    shown = []
    monkeypatch.setattr(app.attachment, "show_ended", lambda p, t, reason: shown.append(t.id))
    monkeypatch.setattr(app.attachment, "show_unknown", lambda p, t: shown.append(t.id))
    monkeypatch.setattr(app.terminal_creation, "is_pending", lambda _terminal_id: True)

    app.reconciliation.reconcile(Discovery(True, {}))

    assert shown == [], "an in-flight creation must not be reported as ended"


def test_a_terminal_in_flight_is_shown_once_its_creation_finishes(tmp_path, monkeypatch):
    app, project, _terminal = _app(tmp_path)
    shown = []
    monkeypatch.setattr(app.attachment, "show_ended", lambda p, t, reason: shown.append(t.id))

    app.reconciliation.reconcile(Discovery(True, {}))

    assert shown == ["t_1"]


class _Future:
    def __init__(self, value=None, error=None):
        self._value, self._error = value, error

    def result(self):
        if self._error:
            raise self._error
        return self._value


def _inline(app, monkeypatch):
    """Run the scheduled work and its completion, as the real runner would."""

    def runner(work, done, *args):
        try:
            value = work()
        except Exception as exc:  # noqa: BLE001
            done(_Future(error=exc), *args)
            return
        done(_Future(value=value), *args)

    monkeypatch.setattr(app.work, "submit_session", runner)


def test_closing_an_ended_tab_reattaches_when_the_session_is_alive(tmp_path, monkeypatch):
    """The tab said End; the server says alive; the record stays and we attach."""
    from aterm.config import load_config

    app, project, terminal = _app(tmp_path)
    tab = _Tab(state="ended")
    app.workspace.add_terminal(project, terminal, tab, on_close=lambda *_: None)
    monkeypatch.setattr(
        "aterm.terminal_close.run_metadata", lambda argv, timeout=5.0: CommandResult(0, "", "")
    )
    attached = []
    monkeypatch.setattr(app.attachment, "attach", lambda p, t: attached.append(t.id))
    dialogs_seen = []
    monkeypatch.setattr(
        dialogs, "confirm_close", lambda *a, **k: dialogs_seen.append(a) or True
    )
    _inline(app, monkeypatch)

    app.close_terminal(project, terminal)

    assert attached == ["t_1"]
    assert dialogs_seen == [], "a live session must not reach the ended dialog"
    assert terminal in project.terminals
    stored = load_config(app.config_path)
    assert [t.id for g in stored.groups for pr in g.projects for t in pr.terminals] == ["t_1"]


def test_closing_an_ended_tab_asks_before_deleting_when_the_session_is_gone(tmp_path, monkeypatch):
    app, project, terminal = _app(tmp_path)
    tab = _Tab(state="ended")
    app.workspace.add_terminal(project, terminal, tab, on_close=lambda *_: None)
    monkeypatch.setattr(
        "aterm.terminal_close.run_metadata",
        lambda argv, timeout=5.0: CommandResult(1, "", "can't find session: aterm_t_1\n"),
    )
    seen = []
    monkeypatch.setattr(
        dialogs, "confirm_close", lambda *a, **k: seen.append(a) or True
    )
    _inline(app, monkeypatch)

    app.close_terminal(project, terminal)

    assert seen, "a gone session must be confirmed before the record is deleted"
    assert terminal not in project.terminals


def test_an_unresolved_check_keeps_the_record_and_shows_no_ended_dialog(tmp_path, monkeypatch):
    """A timeout is not proof of End (STB-17)."""
    from aterm.tmux import TmuxError

    app, project, terminal = _app(tmp_path)
    tab = _Tab(state="ended")
    app.workspace.add_terminal(project, terminal, tab, on_close=lambda *_: None)

    def timed_out(argv, timeout=5.0):
        raise TmuxError("tmux command timed out after 5s")

    monkeypatch.setattr("aterm.terminal_close.run_metadata", timed_out)
    dialogs_seen = []
    monkeypatch.setattr(
        dialogs, "confirm_close", lambda *a, **k: dialogs_seen.append(a) or True
    )
    messages = []
    monkeypatch.setattr(
        dialogs, "show_error", lambda *a, **k: messages.append(a)
    )
    _inline(app, monkeypatch)

    app.close_terminal(project, terminal)

    assert dialogs_seen == [], "an unresolved check must not claim the session ended"
    assert messages, "the operator is told why nothing happened"
    assert terminal in project.terminals
    assert app.workspace.tab_for("p_1", "t_1") is tab


def test_a_creation_interleaved_with_reconciliation_ends_attached(tmp_path, monkeypatch):
    """Acceptance 1: in flight during reconciliation, attached when it finishes."""
    app, project, _terminal = _app(tmp_path, seed=False)
    ended = []
    monkeypatch.setattr(
        app.attachment, "show_ended", lambda p, t, reason: ended.append(t.id)
    )
    attached = []
    monkeypatch.setattr(app.attachment, "attach", lambda p, t: attached.append(t.id))
    pending = []
    monkeypatch.setattr(app.work, "submit_session", lambda *job: pending.append(job))
    app.state.selected_project_id = project.id
    app.on_add_terminal()
    terminal_id = project.terminals[0].id
    _work, done, *args = pending.pop(0)

    app.reconciliation.reconcile(Discovery(True, {}))
    done(_Future(), *args)

    assert ended == []
    assert attached == [terminal_id]
