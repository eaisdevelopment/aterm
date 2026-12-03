import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import GLib, Gtk

from aterm.app import create_application
from aterm.model import AppState, Group, Project, Terminal
from aterm.state import TerminalState
from aterm.tmux import CommandResult, Discovery


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class FakeFuture:
    def __init__(self, result):
        self._result = result

    def result(self):
        return self._result


class FakeTab:
    def __init__(self):
        self.widget = Gtk.Label(label="terminal")
        self._state = "terminal"
        self.ended_reason = None
        self.reattach_callback = None
        self.reattached = 0
        self.disconnected = 0

    def state(self):
        return self._state

    def grab_focus(self):
        return None

    def destroy(self):
        return None

    def disconnect_handlers(self):
        self.disconnected += 1

    def show_detached(self, callback, message=None):
        self._state = "detached"
        self.reattach_callback = callback
        self.detached_message = message

    def show_unknown(self, callback, message=None):
        self._state = "unknown"
        self.reattach_callback = callback
        self.unknown_message = message

    def show_ended(self, reason):
        self._state = "ended"
        self.ended_reason = reason
        self.reattach_callback = None

    def reattach(self):
        self.reattached += 1


def _app_with_state():
    app = create_application("/home/dev/.local/bin/tmux")
    project = Project(
        id="p_1",
        name="One",
        path="/tmp/one",
        terminals=[
            Terminal(id="t_1", name="Terminal 1"),
            Terminal(id="t_2", name="Terminal 2"),
        ],
    )
    app.state = AppState(
        groups=[Group(id="g_1", name="A", projects=[project])]
    )
    return app, project


def _live(terminal):
    return Discovery(True, {terminal.session_name: False}, None)


def test_live_session_after_client_exit_shows_detached_and_reattaches():
    app, project = _app_with_state()
    terminal = project.terminals[0]
    tab = FakeTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )

    app._finish_state_check(
        FakeFuture(_live(terminal)), project, terminal, tab, None
    )

    assert tab.state() == "detached"
    tab.reattach_callback()
    assert tab.reattached == 1


@pytest.mark.parametrize("server_present", [True, False])
def test_absent_session_after_client_exit_shows_ended(server_present):
    app, project = _app_with_state()
    terminal = project.terminals[0]
    tab = FakeTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )

    app._finish_state_check(
        FakeFuture(Discovery(server_present, {}, None)), project, terminal, tab, None
    )

    assert tab.state() == "ended"
    assert "not recovered" in (tab.ended_reason or "").lower()
    assert "Use + in the project view to start a new terminal." in tab.ended_reason
    assert ("could not find its tmux server" in tab.ended_reason) == (not server_present)


@pytest.mark.parametrize("discovery", [
    Discovery(False, {}, "Permission denied"),
    Discovery(True, {}, complete=False),
])
def test_unverified_state_shows_unknown(discovery):
    app, project = _app_with_state()
    terminal = project.terminals[0]
    tab = FakeTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )

    app._finish_state_check(
        FakeFuture(discovery),
        project,
        terminal,
        tab,
        None,
    )

    assert tab.state() == "unknown"
    assert tab.reattach_callback is not None


def test_dead_pane_is_ended_even_when_has_session_would_succeed():
    app, project = _app_with_state()
    terminal = project.terminals[0]
    tab = FakeTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )

    app._finish_state_check(
        FakeFuture(Discovery(True, {terminal.session_name: True}, None)),
        project,
        terminal,
        tab,
        None,
    )

    assert tab.state() == "ended"


def test_nonzero_client_exit_with_live_session_is_detached_with_reason():
    app, project = _app_with_state()
    terminal = project.terminals[0]
    tab = FakeTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )

    app._finish_state_check(
        FakeFuture(_live(terminal)),
        project,
        terminal,
        tab,
        "Attachment client exited (exit 7)",
    )

    assert tab.state() == "detached"
    assert "exit 7" in (tab.detached_message or "")


def test_stale_state_check_does_not_touch_a_replaced_tab():
    app, project = _app_with_state()
    terminal = project.terminals[0]
    stale = FakeTab()
    current = FakeTab()
    app.workspace.add_terminal(
        project, terminal, current, on_close=lambda *_: None
    )

    app._finish_state_check(
        FakeFuture(_live(terminal)), project, terminal, stale, None
    )

    assert stale.state() == "terminal"
    assert current.state() == "terminal"


def test_on_terminal_exit_schedules_a_discovery_query(monkeypatch):
    app, project = _app_with_state()
    terminal = project.terminals[0]
    tab = FakeTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )
    calls = []
    app._run_background = lambda fn, cb, *args: calls.append((fn, cb, args))

    app._on_terminal_exit(project, terminal, 7)

    assert calls and calls[0][1].__name__ == "_finish_state_check"
    assert any("exit 7" in arg for arg in calls[0][2] if isinstance(arg, str))


def test_reconcile_attaches_live_and_marks_missing_ended():
    app, project = _app_with_state()
    calls = []
    app._attach_terminal = lambda p, t: calls.append(("attach", t.id))
    app._show_ended_terminal = lambda p, t, reason: calls.append(("ended", t.id))

    discovery = Discovery(True, {"aterm_t_1": False}, None)
    app.reconciliation.reconcile(discovery)

    assert calls == [("attach", "t_1"), ("ended", "t_2")]


def test_reconnect_announces_once_after_attachment_finishes(monkeypatch):
    app, _ = _app_with_state()
    messages = []
    app.window = Gtk.Window()

    def record_announcement(widget, text):
        if widget is app.window:
            messages.append(text)

    monkeypatch.setattr("aterm.app.announce", record_announcement)
    monkeypatch.setattr(
        app, "_attach_terminal",
        lambda _, terminal: app._store.set_terminal_state(terminal.id, TerminalState.CONNECTING),
    )

    def flush():
        loop = GLib.MainLoop()
        GLib.idle_add(loop.quit)
        loop.run()

    try:
        app.reconciliation.reconcile(Discovery(True, {"aterm_t_1": False}))
        flush()
        assert messages == []
        app._store.set_terminal_state("t_1", TerminalState.ATTACHED)
        flush()
        app._sync_terminal_overview()
        flush()
        assert messages == ["Terminal reconnect. 1 attached, 1 ended."]
    finally:
        app.window.destroy()


def test_reconcile_with_discovery_error_creates_unknown_tabs():
    app, project = _app_with_state()
    calls = []
    app._show_unknown_terminal = lambda p, t: calls.append(("unknown", t.id))
    app._attach_terminal = lambda p, t: calls.append(("attach", t.id))
    app._show_ended_terminal = lambda p, t, reason: calls.append(("ended", t.id))

    app.reconciliation.reconcile(Discovery(False, {}, "Permission denied"))

    assert calls == [("unknown", "t_1"), ("unknown", "t_2")]


def test_reconcile_with_absent_server_marks_all_ended():
    app, project = _app_with_state()
    calls = []
    app._attach_terminal = lambda p, t: calls.append(("attach", t.id))
    app._show_ended_terminal = lambda p, t, reason: calls.append((t.id, reason))

    app.reconciliation.reconcile(Discovery(False, {}, None))

    assert [entry[0] for entry in calls] == ["t_1", "t_2"]
    assert all("could not find its tmux server" in reason for _, reason in calls)
    assert all("Use + in the project view to start a new terminal." in reason for _, reason in calls)
    assert app.workspace.visible_project_id() is None


def test_attach_is_idempotent_when_a_tab_already_exists(monkeypatch):
    import aterm.app as app_module

    app, project = _app_with_state()
    terminal = project.terminals[0]
    app.workspace.add_terminal(
        project, terminal, FakeTab(), on_close=lambda *_: None
    )

    def fail(*args, **kwargs):
        raise AssertionError("must not create a second TerminalTab")

    monkeypatch.setattr(app_module, "TerminalTab", fail)
    app._attach_terminal(project, terminal)


def test_window_destroy_does_not_touch_tmux_or_save_state(monkeypatch):
    import aterm.app as app_module

    app, project = _app_with_state()
    terminal = project.terminals[0]
    tab = FakeTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )

    calls = []
    monkeypatch.setattr(
        app_module,
        "run_metadata",
        lambda *args, **kwargs: calls.append(("tmux", args)),
    )
    monkeypatch.setattr(
        app_module,
        "save_config",
        lambda *args, **kwargs: calls.append(("save", args)),
    )

    app._on_window_destroyed()

    assert calls == []
    assert tab.disconnected == 1


def test_ended_close_removes_without_tmux(monkeypatch):
    """Without tmux there is nothing to ask, so the record is removed directly."""
    import aterm.app as app_module

    app, project = _app_with_state()
    app.tmux_path = None
    terminal = project.terminals[0]
    tab = FakeTab()
    tab._state = "ended"
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )
    monkeypatch.setattr(
        app_module.dialogs, "confirm_close", lambda *args, **kwargs: True
    )
    tmux_calls = []
    monkeypatch.setattr(
        app_module,
        "run_metadata",
        lambda *args, **kwargs: tmux_calls.append(args),
    )
    monkeypatch.setattr(app_module, "save_config", lambda *args, **kwargs: None)

    app.close_terminal(project, terminal)

    assert tmux_calls == []
    assert terminal not in project.terminals
    assert app.workspace.tab_for("p_1", terminal.id) is None


def test_live_close_names_processes_then_kills(monkeypatch):
    import aterm.app as app_module

    app, project = _app_with_state()
    terminal = project.terminals[0]
    tab = FakeTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )
    recorded = {}

    def confirm(parent, name, session, processes=(), live=True):
        recorded["processes"] = list(processes)
        recorded["live"] = live
        return True

    monkeypatch.setattr(app_module.dialogs, "confirm_close", confirm)
    monkeypatch.setattr(app_module, "save_config", lambda *args, **kwargs: None)
    scheduled = []
    app._run_background = lambda fn, cb, *args: scheduled.append((fn, cb, args))

    app.close_terminal(project, terminal)

    assert scheduled and scheduled[0][1].__name__ == "_finish_process_query"
    app._finish_process_query(
        FakeFuture(["bash", "sleep"]), *scheduled[0][2]
    )
    assert recorded == {"processes": ["bash", "sleep"], "live": True}
    assert len(scheduled) == 2
    assert scheduled[1][1].__name__ == "_finish_close"


def test_query_processes_walks_the_pane_tree(monkeypatch):
    import aterm.app as app_module

    app, project = _app_with_state()
    terminal = project.terminals[0]
    responses = [
        CommandResult(0, "123\n", ""),
        CommandResult(0, "  123   1 bash\n  124 123 sleep\n", ""),
    ]
    monkeypatch.setattr(
        app_module, "run_metadata", lambda *args, **kwargs: responses.pop(0)
    )

    assert app._query_processes(terminal.session_name) == ["bash", "sleep"]


def test_finish_close_success_removes_tab_and_association(monkeypatch):
    import aterm.app as app_module

    app, project = _app_with_state()
    terminal = project.terminals[0]
    tab = FakeTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )
    monkeypatch.setattr(app_module, "save_config", lambda *args, **kwargs: None)

    app._finish_close(FakeFuture(CommandResult(0, "", "")), project, terminal)

    assert terminal not in project.terminals
    assert app.workspace.tab_for("p_1", terminal.id) is None


def test_finish_close_treats_a_missing_session_as_already_gone(monkeypatch):
    import aterm.app as app_module

    app, project = _app_with_state()
    terminal = project.terminals[0]
    tab = FakeTab()
    tab._state = "detached"
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )
    monkeypatch.setattr(app_module, "save_config", lambda *args, **kwargs: None)
    errors = []
    monkeypatch.setattr(
        app_module.dialogs,
        "show_error",
        lambda *args, **kwargs: errors.append(args),
    )

    app._finish_close(
        FakeFuture(CommandResult(1, "", "can't find session: x")),
        project,
        terminal,
    )

    assert errors == []
    assert terminal not in project.terminals
    assert app.workspace.tab_for("p_1", terminal.id) is None


def test_reconcile_skips_terminals_that_already_have_tabs():
    app, project = _app_with_state()
    first = project.terminals[0]
    app.workspace.add_terminal(
        project, first, FakeTab(), on_close=lambda *_: None
    )
    calls = []
    app._attach_terminal = lambda p, t: calls.append(("attach", t.id))
    app._show_ended_terminal = lambda p, t, reason: calls.append(("ended", t.id))

    app.reconciliation.reconcile(Discovery(True, {"aterm_t_1": False, "aterm_t_2": False}, None))

    assert calls == [("attach", "t_2")]
