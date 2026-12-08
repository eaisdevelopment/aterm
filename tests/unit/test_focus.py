"""Focus follows an explicit choice, and only a widget that can receive it (STB-02).

UI-01 stopped a cursor move from handing the keyboard to a terminal. What is
left is the other half: no focus call may target a widget that is not mapped
(CRIT-08), and a background action - a reattach or a file opened in another
project - must not move the active input target.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")

from gi.repository import Gdk, GLib, Gtk

from gui_helpers import build_test_window
from display_marker import needs_display

from tests.waiting import iterate_gtk, wait_until

from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.terminal_switcher import TerminalSwitcher


pytestmark = needs_display


def test_sidebar_focus_fences_older_workspace_completions():
    app = create_application()
    app.window = build_test_window(app)
    try:
        app.window.show_all()
        epoch = app.workspace.focus_epoch
        app.supervisor.button.grab_focus()
        assert app.window.get_focus() is app.supervisor.button
        assert not app.workspace.allows_automatic_focus(epoch)
        assert not app.workspace.allows_automatic_focus()
        app.add_group_button.grab_focus()
        assert app.workspace.allows_automatic_focus()
        assert not app.workspace.allows_automatic_focus(epoch)
        assert app.workspace._focus_suspensions == 0
    finally:
        app.window.destroy()


class _Tab:
    """A terminal tab stand-in that records whether it was mapped at the call."""

    def __init__(self, name, mapped=True):
        self.widget = Gtk.Label(label=name)
        self.mapped = mapped
        self.calls = 0

    def grab_focus(self):
        self.calls += 1
        self.mapped_at_call = self.widget.get_mapped()

    def destroy(self):
        self.widget.destroy()

    def disconnect_handlers(self):
        pass

    def state(self):
        return "terminal"


def _pump():
    """Drain the idle queue: focus is deferred there since C-01."""
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)

def _app(tmp_path):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    one = tmp_path / "one"
    two = tmp_path / "two"
    one.mkdir()
    two.mkdir()
    p1 = Project(id="p_1", name="One", path=str(one))
    p2 = Project(id="p_2", name="Two", path=str(two))
    app.state = AppState(groups=[Group(id="g_1", name="G", projects=[p1, p2])])
    save_config(app.config_path, app.state)
    app.window = build_test_window(app)
    app.window.show_all()
    app.navigator.load(app.state)
    app.navigator.select_project(p1.id)
    tab1 = _Tab("one")
    app.workspace.add_terminal(p1, Terminal(id="t_1", name="One"), tab1, on_close=lambda *_: None)
    return app, p1, p2, tab1


def test_keyboard_browsing_makes_no_focus_call_and_enter_makes_one(tmp_path):
    app, _p1, p2, tab1 = _app(tmp_path)
    tab2 = _Tab("two")
    app.workspace.add_terminal(p2, Terminal(id="t_2", name="Two"), tab2, on_close=lambda *_: None)
    tab1.calls = tab2.calls = 0

    # A cursor move selects the next project without choosing its terminal.
    app.navigator.select_project(p2.id) if False else None  # selection change only
    model_iter = app.navigator._find_project_iter(p2.id)
    app.navigator.view.get_selection().select_iter(model_iter)
    _pump()

    assert tab2.calls == 0, "browsing must not focus a terminal"

    # Enter on the row is a choice: exactly one call.
    app.navigator.view.emit(
        "row-activated", app.navigator.store.get_path(model_iter), None
    )
    _pump()
    assert tab2.calls == 1


def test_no_focus_call_targets_an_unmapped_widget(tmp_path):
    """CRIT-08: grid entry and exit reparent widgets; an unmapped one cannot take focus."""
    app, p1, _p2, tab1 = _app(tmp_path)
    tab1.mapped_at_call = None

    app.show_group_grid("g_1")
    app.workspace.exit_grid()
    _pump()

    assert tab1.mapped_at_call in (None, True), (
        "grab_focus was called on a widget that was not mapped"
    )


def test_a_background_file_open_does_not_move_the_focus(tmp_path):
    app, p1, p2, tab1 = _app(tmp_path)
    _pump()
    tab1.calls = 0
    path = p2.path + "/notes.txt"
    open(path, "w").write("hello\n")

    app.viewers.open_in_project(p2, path)
    assert wait_until(
        lambda: app.workspace.tab_for_viewer(p2.id, path) is not None,
        iterate=iterate_gtk,
    )
    _pump()

    assert tab1.calls == 0, "a file opened in another project must not steal focus"


def test_a_background_reattach_does_not_move_the_focused_widget(tmp_path):
    """Acceptance 3: reconciliation and a Retry in another project stay quiet."""
    from aterm.model import Terminal as ModelTerminal

    app, p1, p2, tab1 = _app(tmp_path)
    _pump()  # the setup's own deferred focus, before the counter is reset
    tab1.calls = 0
    background = _Tab("two")
    # A reattach in a project that is not on screen: reconciliation adds the
    # tab without revealing it.
    app.workspace.add_terminal(
        p2,
        ModelTerminal(id="t_2", name="Two"),
        background,
        on_close=lambda *_: None,
        reveal=False,
    )
    _pump()

    assert background.calls == 0, "a background reattach must not take focus"
    assert tab1.calls == 0, "it must not disturb the focused terminal either"
    assert app.workspace.visible_project_id() == p1.id

    # Retrying a tab in that background project is a choice inside its own
    # project, not a move of the visible one.
    app.attachment.show_unknown(p2, p2.terminals[0]) if p2.terminals else None
    _pump()
    assert app.workspace.visible_project_id() == p1.id


def test_type_ahead_never_focuses_a_terminal(tmp_path):
    """Typing a letter jumps to a matching project; it must not take the keyboard.

    GTK's interactive search resolves a typed prefix to a row and selects it,
    which is the same selection change a cursor move makes - but it arrives
    with a key press in front of it, and that press must clear any stale
    pointer flag, or a click followed by type-ahead would hand the terminal
    the next keystroke.
    """
    app, _p1, p2, tab1 = _app(tmp_path)
    tab2 = _Tab("two")
    app.workspace.add_terminal(
        p2, Terminal(id="t_2", name="Two"), tab2, on_close=lambda *_: None
    )
    view = app.navigator.view
    tab1.calls = tab2.calls = 0

    # A pointer press marks the next selection change as a choice...
    app.navigator.note_pointer_selection(p2.id)
    # ...then the user types instead: the key press clears that mark.
    event = Gdk.Event.new(Gdk.EventType.KEY_PRESS)
    event.window = view.get_window()
    event.keyval = Gdk.KEY_t
    event.set_device(view.get_display().get_default_seat().get_keyboard())
    view.emit("key-press-event", event)
    # The search selects the matching row, exactly as GTK does for type-ahead.
    model_iter = app.navigator._find_project_iter(p2.id)
    view.get_selection().select_iter(model_iter)
    _pump()

    assert tab2.calls == 0, "type-ahead must not focus the matched project's terminal"
    assert app.state.selected_project_id == p2.id


def test_attaching_while_the_grid_is_open_focuses_the_grid(tmp_path, monkeypatch):
    """A tab the grid does not show must not take the keyboard (STB-02)."""
    from aterm.app import create_application
    from aterm.config import save_config
    from aterm.model import AppState, Group, Project, Terminal

    app = create_application("/usr/bin/true")
    project = Project(id="p_1", name="One", path=str(tmp_path), terminals=[])
    group = Group(id="g_1", name="G", projects=[project])
    app.state = AppState(groups=[group])
    app.state.selected_project_id = project.id
    save_config(app.config_path, app.state) if False else None
    app.show_group_grid(group.id)
    terminal = Terminal(id="t_new", name="New", session_name="aterm_t_new")
    project.terminals.append(terminal)
    focused = []
    monkeypatch.setattr(
        app.workspace, "focus_grid_available", lambda tab=None: focused.append(tab)
    )
    monkeypatch.setattr("aterm.terminal_attachment.TerminalTab", _FakeTerminalTab)

    app.attachment.attach(project, terminal)

    assert focused and focused[0].terminal.id == "t_new"


class _FakeTerminalTab:
    def __init__(self, project, terminal, tmux_path, on_exit=None, on_spawn_failed=None):
        self.project = project
        self.terminal = terminal
        self.widget = Gtk.Label(label=terminal.name)
        self.on_spawn_failed = on_spawn_failed

    def attach(self):
        return None

    def grab_focus(self):
        return None

    def state(self):
        return "terminal"

    def destroy(self):
        return None

    def disconnect_handlers(self):
        return None


def _switcher_dialog(window):
    return next((dialog for dialog in Gtk.Window.list_toplevels()
                 if isinstance(dialog, TerminalSwitcher)
                 and dialog.get_transient_for() is window), None)


def test_switcher_cancels_a_pending_viewer_focus_request(tmp_path, monkeypatch):
    """A file opened before the switcher must not steal the restored keyboard."""
    from concurrent.futures import Future
    from pathlib import Path

    app, project, _other, _tab = _app(tmp_path)
    project.terminals.append(Terminal(id="t_1", name="One"))
    _pump()
    original = app.navigator.view
    original.grab_focus()
    queued = []

    def hold_file_read(worker, completed, *args):
        queued.append((worker, completed, args))

    monkeypatch.setattr(app.viewers, "_submit", hold_file_read)
    path = Path(project.path) / "pending.txt"
    path.write_text("Pending file contents\n", encoding="utf-8")

    try:
        app.viewers.open_file(str(path))
        app.lookup_action("go-to-terminal").activate(None)
        dialog = _switcher_dialog(app.window)
        assert dialog is not None
        dialog.response(Gtk.ResponseType.CANCEL)
        assert app.window.get_focus() is original

        worker, completed, args = queued.pop()
        result = Future()
        result.set_result(worker())
        completed(result, *args)
        _pump()

        assert app.window.get_focus() is original
        assert app.workspace.current_terminal_id(project.id) == "t_1"
        viewer = app.workspace.tab_for_viewer(project.id, str(path))
        assert viewer is not None
        viewer.destroy()
    finally:
        app.window.destroy()
        app.work.close()


def test_switcher_refuses_a_replacement_tab_with_the_same_id(tmp_path):
    app, project, _other, first = _app(tmp_path)
    terminal = Terminal(id="t_1", name="One")
    project.terminals.append(terminal)
    _pump()

    try:
        app.lookup_action("go-to-terminal").activate(None)
        dialog = _switcher_dialog(app.window)
        assert dialog is not None
        assert app.workspace.remove_terminal(project.id, terminal.id) is first
        app.workspace.add_terminal(
            project, terminal, _Tab("Replacement"), on_close=lambda *_: None,
            reveal=False,
        )
        dialog.response(Gtk.ResponseType.ACCEPT)
        assert _switcher_dialog(app.window) is dialog
        assert not dialog.switched
        dialog.response(Gtk.ResponseType.CANCEL)
    finally:
        app.window.destroy()
        app.work.close()


def test_switcher_preserves_focus_when_an_older_terminal_creation_finishes(tmp_path, monkeypatch):
    from concurrent.futures import Future

    class AttachingTab(_Tab):
        def __init__(self, _project, terminal, _tmux, **_):
            super().__init__(terminal.name)
            self.attached = False

        def state(self):
            return "terminal"

        def attach(self):
            self.attached = True

    app, project, _other, _tab = _app(tmp_path)
    project.terminals.append(Terminal(id="t_1", name="One"))
    app.tmux_path = "/unused-in-test"
    _pump()
    original = app.navigator.view
    original.grab_focus()
    queued = []

    def hold_creation(_worker, completed, *args):
        queued.append((completed, args))

    monkeypatch.setattr("aterm.terminal_attachment.TerminalTab", AttachingTab)
    monkeypatch.setattr(app.work, "submit_session", hold_creation)
    try:
        app.on_add_terminal()
        completed, args = queued.pop()
        created = project.terminals[-1]
        app.lookup_action("go-to-terminal").activate(None)
        dialog = _switcher_dialog(app.window)
        assert dialog is not None
        dialog.response(Gtk.ResponseType.CANCEL)

        result = Future()
        result.set_result(None)
        completed(result, *args)
        _pump()

        assert app.workspace.tab_for(project.id, created.id).attached
        assert app.workspace.current_terminal_id(project.id) == "t_1"
        assert app.window.get_focus() is original
    finally:
        app.window.destroy()
        app.work.close()


def test_retry_finishing_after_switcher_cancel_preserves_input(tmp_path, monkeypatch):
    from concurrent.futures import Future

    from aterm.tmux import CommandResult, Discovery

    app, project, _other, _tab = _app(tmp_path)
    current = Terminal("t_1", "One")
    missing = Terminal("t_missing", "Missing")
    project.terminals.extend((current, missing))
    app.tmux_path = "/unused-in-test"
    _pump()
    original = app.navigator.view
    original.grab_focus()
    queued = []
    monkeypatch.setattr(app.work, "submit_session", lambda *job: queued.append(job))

    def complete(value):
        _, callback, *args = queued.pop(0)
        result = Future()
        result.set_result(value)
        callback(result, *args)

    try:
        app.show_info_bar("Retry session discovery", on_retry=app.reconciliation.start)
        app.info_bar.emit("response", Gtk.ResponseType.OK)
        app.lookup_action("go-to-terminal").activate(None)
        dialog = _switcher_dialog(app.window)
        assert dialog is not None
        dialog.response(Gtk.ResponseType.CANCEL)
        assert app.window.get_focus() is original

        complete(Discovery(True, {current.session_name: False}))
        complete(CommandResult(0, "", ""))
        _pump()

        assert app.workspace.tab_for(project.id, missing.id).state() == "ended"
        assert app.workspace.current_terminal_id(project.id) == current.id
        assert app.window.get_focus() is original
    finally:
        app.window.destroy()
        app.work.close()


def test_late_revival_preserves_the_terminal_chosen_in_the_switcher(tmp_path, monkeypatch):
    from concurrent.futures import Future

    from aterm.tmux import CommandResult

    class FocusableTab(_Tab):
        def __init__(self, name):
            super().__init__(name)
            self.widget = Gtk.Entry()
            self.attached = False

        def attach(self):
            self.attached = True

        def grab_focus(self):
            self.widget.grab_focus()

    app, project, other, ended = _app(tmp_path)
    current = Terminal("t_1", "One")
    target = Terminal("t_target", "Target")
    project.terminals.append(current)
    other.terminals.append(target)
    ended.state = lambda: "ended"
    app.tmux_path = "/unused-in-test"
    chosen, revived = FocusableTab(target.name), FocusableTab(current.name)
    app.workspace.add_terminal(other, target, chosen, on_close=lambda *_: None)
    app.navigator.select_project(project.id)
    queued = []
    monkeypatch.setattr(app.work, "submit_session", lambda *job: queued.append(job))
    monkeypatch.setattr("aterm.terminal_attachment.TerminalTab", lambda *_, **__: revived)

    try:
        app.close_terminal(project, current)
        app.lookup_action("go-to-terminal").activate(None)
        dialog = _switcher_dialog(app.window)
        assert dialog is not None
        dialog.get_focus().set_text(target.name)
        dialog.response(Gtk.ResponseType.ACCEPT)
        _pump()
        assert app.workspace.visible_project_id() == other.id
        assert app.window.get_focus() is chosen.widget

        _, callback, *args = queued.pop(0)
        result = Future()
        result.set_result(CommandResult(0, "", ""))
        callback(result, *args)
        _pump()

        assert app.workspace.tab_for(project.id, current.id) is revived
        assert revived.attached
        assert app.workspace.visible_project_id() == other.id
        assert app.workspace.current_terminal_id(other.id) == target.id
        assert app.window.get_focus() is chosen.widget
    finally:
        app.window.destroy()
        app.work.close()
