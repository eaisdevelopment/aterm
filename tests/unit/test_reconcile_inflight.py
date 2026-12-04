"""A creation in flight is not a lost session, and End is not proof (STB-17)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

from gi.repository import GLib, Gtk

from display_marker import needs_display
from gui_helpers import build_test_window

from aterm import dialogs
from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.tmux import CommandResult, Discovery


pytestmark = needs_display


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
    monkeypatch.setattr(app, "_show_ended_terminal", lambda p, t, reason, **_: shown.append(t.id))
    monkeypatch.setattr(app, "_show_unknown_terminal", lambda p, t, **_: shown.append(t.id))
    app._creating_terminals = {terminal.id}

    app._reconcile(Discovery(True, {}))

    assert shown == [], "an in-flight creation must not be reported as ended"


def test_a_terminal_in_flight_is_shown_once_its_creation_finishes(tmp_path, monkeypatch):
    app, project, terminal = _app(tmp_path)
    shown = []
    monkeypatch.setattr(app, "_show_ended_terminal", lambda p, t, reason, **_: shown.append(t.id))
    app._creating_terminals = set()

    app._reconcile(Discovery(True, {}))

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

    monkeypatch.setattr(app, "_run_background", runner)


def test_closing_an_ended_tab_reattaches_when_the_session_is_alive(tmp_path, monkeypatch):
    """The tab said End; the server says alive; the record stays and we attach."""
    from aterm.config import load_config

    app, project, terminal = _app(tmp_path)
    tab = _Tab(state="ended")
    app.workspace.add_terminal(project, terminal, tab, on_close=lambda *_: None)
    monkeypatch.setattr(
        "aterm.app.run_metadata", lambda argv, timeout=5.0: CommandResult(0, "", "")
    )
    attached = []
    monkeypatch.setattr(app, "_attach_terminal", lambda p, t, **kwargs: attached.append(t.id))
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


def test_late_revival_preserves_the_terminal_chosen_in_the_switcher(tmp_path, monkeypatch):
    app, project, terminal = _app(tmp_path)
    target = Terminal("t_target", "Target")
    other = Project("p_other", "Other", str(tmp_path), [target])
    app.state.groups[0].projects.append(other)
    app._store.index_layout()
    app.window = build_test_window(app)
    app.window.show_all()
    app.navigator.load(app.state)

    class AttachedTab(_Tab):
        def __init__(self):
            super().__init__(state="terminal")
            self.widget = Gtk.Entry()
            self.attached = False

        def attach(self):
            self.attached = True

        def grab_focus(self):
            self.widget.grab_focus()

    ended, chosen, revived = _Tab(), AttachedTab(), AttachedTab()
    app.workspace.add_terminal(project, terminal, ended, on_close=lambda *_: None)
    app.workspace.add_terminal(other, target, chosen, on_close=lambda *_: None)
    app.navigator.select_project(project.id)
    jobs = []

    def defer(_work, callback, *args):
        jobs.append((callback, args))

    def flush():
        context = GLib.MainContext.default()
        while context.pending():
            context.iteration(False)

    monkeypatch.setattr(app, "_run_background", defer)
    monkeypatch.setattr("aterm.app.TerminalTab", lambda *_: revived)

    try:
        app.close_terminal(project, terminal)
        app.lookup_action("go-to-terminal").activate(None)
        dialog = app._terminal_switcher
        assert dialog is not None
        dialog.get_focus().set_text(target.name)
        dialog.response(Gtk.ResponseType.ACCEPT)
        flush()
        assert app.workspace.visible_project_id() == other.id
        assert app.window.get_focus() is chosen.widget

        callback, args = jobs.pop()
        callback(_Future(value=CommandResult(0, "", "")), *args)
        flush()

        assert app.workspace.tab_for(project.id, terminal.id) is revived
        assert revived.attached
        assert app.workspace.visible_project_id() == other.id
        assert app.workspace.current_terminal_id(other.id) == target.id
        assert app.window.get_focus() is chosen.widget
    finally:
        app.window.destroy()
        app.runner.close()
        app.file_runner.close()


def test_closing_an_ended_tab_asks_before_deleting_when_the_session_is_gone(tmp_path, monkeypatch):
    app, project, terminal = _app(tmp_path)
    tab = _Tab(state="ended")
    app.workspace.add_terminal(project, terminal, tab, on_close=lambda *_: None)
    monkeypatch.setattr(
        "aterm.app.run_metadata",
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

    monkeypatch.setattr("aterm.app.run_metadata", timed_out)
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
    app, project, terminal = _app(tmp_path)
    ended = []
    monkeypatch.setattr(
        app, "_show_ended_terminal", lambda p, t, reason, **_: ended.append(t.id)
    )
    attached = []
    monkeypatch.setattr(app, "_attach_terminal", lambda p, t, **kwargs: attached.append(t.id))
    app._creating_terminals = {terminal.id}

    app._reconcile(Discovery(True, {}))
    app._creating_terminals.discard(terminal.id)
    app._finish_terminal_creation(_Future(value=terminal), project, terminal)

    assert ended == []
    assert attached == ["t_1"]
