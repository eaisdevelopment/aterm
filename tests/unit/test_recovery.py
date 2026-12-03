"""A Retry that succeeds must actually recover the tabs it promised (STB-04 audit).

acodex failed this in the real app: the bar's Retry ran a new discovery, which
succeeded, and both tabs stayed Unknown because reconciliation skips terminals
that already have a tab. A tab's own Retry had the mirror problem - it left the
bar up and needed a second click.
"""

from __future__ import annotations

from concurrent.futures import Future

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from gui_helpers import build_test_window
from tests.waiting import iterate_gtk, visible_dialog, wait_until

from aterm import app as app_module
from aterm.app import create_application
from aterm.config import ConfigError, load_config, save_config
from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal
from aterm.recovery import RecoveryDialog
from aterm import recovery_controller
from aterm.sets import SetError
from aterm.tmux import CommandResult, Discovery, SessionIdentity


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class _UnknownTab:
    """The state page a terminal shows when its session could not be verified."""

    def __init__(self):
        self.widget = Gtk.Label(label="unknown")
        self.reattached = 0
        self.ended = []
        self._state = "unknown"

    def state(self):
        return self._state

    def reattach(self):
        self.reattached += 1
        self._state = "terminal"

    def show_ended(self, reason):
        self._state = "ended"
        self.ended.append(reason)

    def show_detached(self, on_reattach, message=None):
        self._state = "detached"
        self.retry = on_reattach

    def show_unknown(self, on_retry, message=None):
        self._state = "unknown"
        self.retry = on_retry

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
    terminal = Terminal(id="t_1", name="Planner", session_name="aterm_t_1")
    project = Project(id="p_1", name="One", path=str(tmp_path), terminals=[terminal])
    app.state = AppState(groups=[Group(id="g_1", name="G", projects=[project])])
    app.state.selected_project_id = project.id
    save_config(app.config_path, app.state)
    app.window = build_test_window(app)
    tab = _UnknownTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )
    return app, project, terminal, tab


def test_a_successful_discovery_upgrades_an_unknown_tab(tmp_path):
    app, project, terminal, tab = _app(tmp_path)
    try:
        app.reconciliation.reconcile(Discovery(True, {"aterm_t_1": False}))

        assert tab.reattached == 1, "the Unknown tab must be attached"
    finally:
        app.window.destroy()


def test_a_discovery_that_proves_the_session_gone_ends_the_unknown_tab(tmp_path):
    app, project, terminal, tab = _app(tmp_path)
    try:
        app.reconciliation.reconcile(Discovery(True, {}))

        assert tab.state() == "ended"
        assert "not recovered" in tab.ended[0]
    finally:
        app.window.destroy()


def test_a_failed_discovery_leaves_the_unknown_tab_alone(tmp_path):
    app, project, terminal, tab = _app(tmp_path)
    try:
        app.reconciliation.reconcile(Discovery(False, {}, error="timed out"))

        assert tab.reattached == 0
        assert tab.state() == "unknown"
    finally:
        app.window.destroy()


def test_the_tab_retry_attaches_and_clears_a_bar_with_nothing_left_to_say(
    tmp_path, monkeypatch
):
    """Drive the tab's own Retry: probe, then attach in the same click."""
    app, project, terminal, tab = _app(tmp_path)
    try:
        app.show_info_bar("Could not inspect tmux sessions")
        assert app.info_bar is not None

        class _Done:
            def __init__(self, value):
                self._value = value

            def result(self):
                return self._value

        monkeypatch.setattr(
            app.work, "submit_session", lambda work, done, *args: done(_Done(work()), *args)
        )
        monkeypatch.setattr(
            "aterm.terminal_attachment.discover_sessions", lambda path: Discovery(True, {"aterm_t_1": False})
        )

        app.attachment.check(terminal.id, tab, retry=True)

        assert tab.reattached == 1, "Retry must attach, not offer another click"
        assert app.info_bar is None, "nothing is left to warn about"
    finally:
        app.window.destroy()


class _Done:
    def __init__(self, value=None, error=None):
        self._value, self._error = value, error

    def result(self):
        if self._error:
            raise self._error
        return self._value


def test_the_bar_retry_keeps_the_warning_until_the_tabs_recover(tmp_path, monkeypatch):
    """acodex in the real app: bar Retry cleared the bar while both tabs stayed Unknown."""
    app, project, terminal, tab = _app(tmp_path)
    try:
        app.reconciliation.reconcile(None)
        app.show_info_bar("Could not inspect tmux sessions", on_retry=app.reconciliation.start)
        # A retry whose upgrade cannot take effect: the tab stays Unknown.
        monkeypatch.setattr(tab, "reattach", lambda: None)
        monkeypatch.setattr(
            app.work, "submit_session", lambda work, done, *args: done(_Done(work()), *args)
        )
        monkeypatch.setattr(
            "aterm.session_reconciliation.ensure_server_options",
            lambda path: CommandResult(0, "", ""),
        )

        monkeypatch.setattr(
            "aterm.session_reconciliation.discover_sessions",
            lambda _path: Discovery(True, {"aterm_t_1": False}),
        )
        app.info_bar.emit("response", Gtk.ResponseType.OK)

        assert tab.state() == "unknown"
        assert app.info_bar is not None, "the bar must not clear while a tab is Unknown"
    finally:
        app.window.destroy()


def test_the_bar_clears_once_every_tab_has_recovered(tmp_path):
    app, project, terminal, tab = _app(tmp_path)
    try:
        app.reconciliation.reconcile(None)
        app.show_info_bar("Could not inspect tmux sessions", on_retry=app.reconciliation.start)

        app.reconciliation.reconcile(Discovery(True, {"aterm_t_1": False}))

        assert tab.state() == "terminal"
        assert app.info_bar is None
    finally:
        app.window.destroy()


def _app_for_outside_layout(tmp_path, entry):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    app.state = AppState(
        [Group("g_1", "Group", [Project("p_1", "One", str(tmp_path))])],
        outside_layout=[entry],
    )
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    return app


def test_failed_ownership_cleanup_can_retry(tmp_path, monkeypatch):
    entry = OutsideTerminal(Terminal("t_outside", "Outside"), "p_other", "Other")
    app = _app_for_outside_layout(tmp_path, entry)
    original = app.config_path.read_bytes()
    discovery = Future()
    discovery.set_result(Discovery(False, {}))
    app.tmux_path = "/usr/bin/true"
    monkeypatch.setattr(app.reconciliation, "reconcile", lambda _result: None)
    monkeypatch.setattr(app.work, "submit_session", lambda _work, done, *args: done(discovery, *args))
    attempts = []

    def fail_first(path, proposed):
        attempts.append(path)
        if len(attempts) == 1:
            raise ConfigError(path, "Cannot write")
        save_config(path, proposed)

    monkeypatch.setattr(recovery_controller, "save_config", fail_first)
    app.reconciliation.start()
    assert len(app.state.outside_layout) == 1
    assert app.config_path.read_bytes() == original
    app.reconciliation.start()
    assert app.state.outside_layout == []
    assert load_config(app.config_path).outside_layout == []


def test_recovery_lists_session_identity_when_saved_names_cannot_be_read(tmp_path, monkeypatch):
    app = create_application("/usr/bin/true")
    app.config_path = tmp_path / "config.json"
    app.window = Gtk.Window()
    name = "aterm_t_recoverable"
    identity = SessionIdentity(name, 10, 11, "$0")
    shown = []
    show_listing = RecoveryDialog.show_listing

    def record_listing(dialog, rows, projects, message):
        shown.extend(rows)
        show_listing(dialog, rows, projects, message)

    def list_sessions(_work):
        result = Future()
        result.set_result(Discovery(True, {name: False}, identities={name: identity}))
        return result

    def fail_read(_work):
        result = Future()
        result.set_exception(SetError("Cannot read saved layouts"))
        return result

    monkeypatch.setattr(RecoveryDialog, "show_listing", record_listing)
    monkeypatch.setattr(app.runner, "submit_callable", list_sessions)
    monkeypatch.setattr(app.work.file_runner, "submit_callable", fail_read)
    try:
        app.show_terminal_recovery()

        assert wait_until(lambda: bool(shown), timeout=3, iterate=iterate_gtk)
        assert [(row.session_name, row.name, row.identity) for row in shown] == [
            (name, name, identity)
        ]
    finally:
        for window in Gtk.Window.list_toplevels():
            if isinstance(window, RecoveryDialog) and window.get_transient_for() is app.window:
                window.destroy()
        app.window.destroy()


@pytest.mark.parametrize("change", ["dismissed", "layout replaced", "session replaced"])
def test_recovery_discards_stale_or_dismissed_verification(tmp_path, monkeypatch, change):
    entry = OutsideTerminal(Terminal("t_outside", "Outside"), "p_1", "One")
    app = _app_for_outside_layout(tmp_path, entry)
    app.window = Gtk.Window()
    app.tmux_path = "/test/tmux"
    pending = []
    monkeypatch.setattr(
        app.work, "submit_session", lambda worker, callback, *args: pending.append((callback, args))
    )
    monkeypatch.setattr(app_module.dialogs, "show_info", lambda *_args: None)
    original = app.config_path.read_bytes()
    name = entry.terminal.session_name
    identity = SessionIdentity(name, 10, 11, "$0")
    try:
        app.show_terminal_recovery()
        listed, args = pending.pop()
        discovery = Future()
        discovery.set_result(Discovery(True, {name: False}, identities={name: identity}))
        listed(discovery, *args)
        dialog = visible_dialog(app.window, RecoveryDialog)
        assert dialog is not None
        dialog._views[0].get_selection().select_path(Gtk.TreePath.new_from_indices([0]))
        assert dialog._action.get_sensitive()
        dialog._action.clicked()
        callback, args = pending.pop()
        if change == "dismissed":
            dialog.destroy()
        elif change == "layout replaced":
            app.workspace.reset()
        future = Future()
        future.set_result(change != "session replaced")
        callback(future, *args)
        assert app.config_path.read_bytes() == original
        assert app.state.outside_layout == [entry]
        assert not app.state.groups[0].projects[0].terminals
        assert app.layouts.save("After recovery")
        saved, = app.layouts.list_saved()
        assert app.layouts.load(saved.id)
    finally:
        app.window.destroy()
