import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")

gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gdk, Gtk

from gui_helpers import build_test_window, wait_for_listed_file
from display_marker import needs_display

from tests.waiting import iterate_gtk, wait_until

import aterm.app as app_module
from aterm.app import create_application
from aterm.config import save_config
from aterm.files import COL_PATH
from aterm.model import AppState, Group, Project, Terminal
from aterm.navigator import KIND_PROJECT

pytestmark = needs_display


class _Click:
    """A left-button press event, as GTK would hand it to the handler."""

    def __init__(self, button: int = 1):
        self.button = button
        self.x = self.y = 1


def _press_pointer(app, monkeypatch, project_id="p_2"):
    """Drive the button handler with the selected fixture row under the pointer."""
    with monkeypatch.context() as click:
        node = (KIND_PROJECT, project_id) if project_id else (None, None)
        click.setattr(app.navigator, "node_at", lambda *_: node)
        app._on_navigator_button(app.navigator.view, _Click(1))


def _pump_until(condition, milliseconds=600):
    """Run the main loop until ``condition`` holds, or the bound expires.

    Terminal focus is deferred to the idle queue on purpose (C-01), and other
    windows built earlier in the same process keep that queue busy, so a fixed
    sleep is a race. The bound keeps a real failure failing.
    """
    from gi.repository import GLib

    loop = GLib.MainLoop()

    def check():
        if condition():
            loop.quit()
            return False
        return True

    GLib.timeout_add(10, check)
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()

def _pump_until_idle(milliseconds=2000):
    """Drain the idle queue instead of sleeping for a fixed time.

    Focus is deferred to the idle queue, and a window built by an earlier test
    can still have work there. A marker queued now runs after everything queued
    before it, so waiting for the marker proves the deferred focus either ran or
    is not coming - which is what makes the negative assertion meaningful.
    """
    from gi.repository import GLib

    done = []

    def mark():
        done.append(True)
        return False

    GLib.idle_add(mark)
    _pump_until(lambda: bool(done), milliseconds)
    return bool(done)

def _pump(milliseconds=50):
    """Let the idle queue run: terminal focus is deferred on purpose (C-01)."""
    from gi.repository import GLib

    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()

class FakeTab:
    def __init__(self):
        self.widget = Gtk.Label(label="tab")
        self.focus_count = 0
        self.destroyed = 0

    def grab_focus(self):
        self.focus_count += 1

    def destroy(self):
        self.destroyed += 1

    def disconnect_handlers(self):
        return None

def _app(tmp_path):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    p1 = tmp_path / "one"
    p2 = tmp_path / "two"
    p1.mkdir()
    p2.mkdir()
    project1 = Project(id="p_1", name="One", path=str(p1))
    project2 = Project(id="p_2", name="Two", path=str(p2))
    app.state = AppState(
        groups=[Group(id="g_1", name="A", projects=[project1, project2])]
    )
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    return app, project1, project2

def test_switching_projects_preserves_terminal_tabs_and_aligns_the_tree(tmp_path):
    app, project1, project2 = _app(tmp_path)
    first = tmp_path / "one" / "first.txt"
    second = tmp_path / "two" / "second.txt"
    first.touch()
    second.touch()
    tab1 = FakeTab()
    tab2 = FakeTab()
    app.workspace.add_terminal(
        project1,
        Terminal(id="t_1", name="Terminal 1"),
        tab1,
        on_close=lambda *_: None,
    )
    app.workspace.add_terminal(
        project2,
        Terminal(id="t_2", name="Terminal 2"),
        tab2,
        on_close=lambda *_: None,
    )

    app.on_project_selected("p_1")
    assert app.workspace.visible_project_id() == "p_1"
    assert wait_for_listed_file(app, str(first))
    _pump()
    assert tab1.focus_count >= 1
    assert app.workspace.notebook_for("p_1").get_n_pages() == 1
    assert app.workspace.notebook_for("p_2").get_n_pages() == 1

    app.on_project_selected("p_2")
    _pump()
    assert app.workspace.visible_project_id() == "p_2"
    assert wait_for_listed_file(app, str(second))
    assert app.workspace.notebook_for("p_1").get_n_pages() == 1

    app.on_project_selected("p_1")
    _pump()
    assert app.workspace.visible_project_id() == "p_1"
    assert app.workspace.notebook_for("p_2").get_n_pages() == 1
    assert tab2.focus_count >= 1

def test_switching_projects_does_not_call_tmux(tmp_path, monkeypatch):
    app, project1, project2 = _app(tmp_path)
    app.tmux_path = "/unused/tmux"

    def unexpected_tmux(*_args, **_kwargs):
        pytest.fail("Selecting a project scheduled tmux work")

    monkeypatch.setattr(app.runner, "submit", unexpected_tmux)
    monkeypatch.setattr(app.runner, "submit_callable", unexpected_tmux)
    app.on_project_selected(project1.id)
    app.on_project_selected(project2.id)
    app.on_project_selected(None)

def _open_listed_file(app, project_id, path):
    assert wait_for_listed_file(app, path)
    row = next(row for row in app.file_tree.store if row[COL_PATH] == path)
    view = app.file_tree.view
    view.row_activated(row.path, view.get_column(0))
    assert wait_until(
        lambda: app.workspace.tab_for_viewer(project_id, path) is not None,
        timeout=3, iterate=iterate_gtk,
    )
    return app.workspace.tab_for_viewer(project_id, path)


def test_switching_away_and_back_keeps_viewer_tabs(tmp_path):
    app, project1, project2 = _app(tmp_path)
    path = project1.path + "/readme.txt"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("hello")

    app.on_project_selected(project1.id)
    tab = _open_listed_file(app, project1.id, path)

    app.on_project_selected(project2.id)
    assert app.workspace.tab_for_viewer(project1.id, path) is tab
    app.on_project_selected(project1.id)
    assert app.workspace.tab_for_viewer(project1.id, path) is tab


def test_window_delete_is_blocked_when_a_dirty_viewer_cancels(tmp_path, monkeypatch):
    app, project, _other = _app(tmp_path)
    path = project.path + "/notes.txt"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("original")
    window = build_test_window(app)
    app.window = window
    try:
        app.on_project_selected(project.id)
        tab = _open_listed_file(app, project.id, path)
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "unsaved")
        monkeypatch.setattr(app_module.dialogs, "ask_save_changes", lambda *_: "cancel")

        assert window.emit("delete-event", Gdk.Event.new(Gdk.EventType.DELETE))
        assert tab.is_dirty()
    finally:
        window.destroy()


def _focus_counts(app, project1, project2):
    tab1 = FakeTab()
    tab2 = FakeTab()
    app.workspace.add_terminal(
        project1,
        Terminal(id="t_1", name="Terminal 1"),
        tab1,
        on_close=lambda *_: None,
    )
    app.workspace.add_terminal(
        project2,
        Terminal(id="t_2", name="Terminal 2"),
        tab2,
        on_close=lambda *_: None,
    )
    build_test_window(app).show_all()
    app.navigator.select_project("p_1")
    # Drain whatever the setup queued on the idle loop, *then* zero the
    # counters: otherwise a callback left over from setup focuses the tab
    # during the test's own pump and the assertion passes for the wrong
    # reason (C-01 audit).
    _pump()
    tab1.focus_count = 0
    tab2.focus_count = 0
    return app.navigator.view, tab1, tab2

def _move_cursor_to(app, project_id):
    """Change the selection the way an Up/Down cursor move does.

    A raw key event needs window-manager focus, which neither Xvfb nor this
    desktop gives a test window, so the selection change itself is driven;
    GTK moves the cursor by selecting the next row, and a pointer press takes
    the same path. What differs — and what the app decides — is whether a
    press came first.
    """
    navigator = app.navigator
    model_iter = navigator._find_project_iter(project_id)
    navigator.view.get_selection().select_iter(model_iter)

def test_browsing_the_tree_with_arrow_keys_keeps_focus_out_of_the_terminal(
    tmp_path, monkeypatch
):
    app, project1, project2 = _app(tmp_path)
    _view, _tab1, tab2 = _focus_counts(app, project1, project2)
    # A cursor move: no press reaches the handler before the selection changes.

    # Down moves the cursor to the next project; with an agent waiting at a
    # permission prompt, the following Enter would answer it (UI-01).
    _move_cursor_to(app, "p_2")
    # Focus is deferred to the idle queue, so the test waits for the queue to be
    # drained rather than for a fixed time: with a sleep, a slow machine could
    # assert before the (absent) focus had a chance to run, and a stray callback
    # from an earlier test could fire during the sleep instead.
    assert _pump_until_idle(), "the idle queue never drained"

    assert app.state.selected_project_id == "p_2"
    assert tab2.focus_count == 0

def test_clicking_a_project_hands_its_terminal_the_keyboard(tmp_path, monkeypatch):
    """C-01: a click chooses a project, so its terminal takes the keyboard.

    A pointer press marks the selection as a choice. Focus is deferred until
    the tree's selection handlers have finished.
    """
    app, project1, project2 = _app(tmp_path)
    view, _tab1, tab2 = _focus_counts(app, project1, project2)
    press = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
    press.window = view.get_bin_window()
    press.button = 1
    press.x = press.y = 1
    monkeypatch.setattr(app.navigator, "node_at", lambda *_: (KIND_PROJECT, project2.id))
    pointer = view.get_display().get_default_seat().get_pointer()
    if pointer is not None:
        press.set_device(pointer)
    # Let the application handle the press. Drive the row selection below.
    selection_handled = view.connect("button-press-event", lambda *_args: True)
    try:
        view.emit("button-press-event", press)
    finally:
        view.disconnect(selection_handled)

    _move_cursor_to(app, "p_2")

    assert app.state.selected_project_id == "p_2"
    _pump_until(lambda: tab2.focus_count >= 1)
    assert tab2.focus_count >= 1

def test_single_click_on_highlighted_project_focuses_its_terminal(tmp_path, monkeypatch, request):
    app, project1, project2 = _app(tmp_path)
    view, _tab1, tab2 = _focus_counts(app, project1, project2)
    request.addfinalizer(view.get_toplevel().destroy)
    _move_cursor_to(app, "p_2")
    view.grab_focus()
    assert _pump_until_idle()
    assert tab2.focus_count == 0

    # The row is already selected, so GTK will not emit selection-changed.
    _press_pointer(app, monkeypatch, "p_2")

    _pump_until(lambda: tab2.focus_count >= 1)
    assert tab2.focus_count == 1

def test_click_in_empty_navigator_does_not_mark_the_next_selection(tmp_path, monkeypatch, request):
    app, project1, project2 = _app(tmp_path)
    view, _tab1, tab2 = _focus_counts(app, project1, project2)
    request.addfinalizer(view.get_toplevel().destroy)
    _press_pointer(app, monkeypatch, None)
    _move_cursor_to(app, "p_2")

    assert _pump_until_idle()
    assert app.state.selected_project_id == "p_2"
    assert tab2.focus_count == 0

def test_renaming_a_terminal_does_not_move_the_file_tree_or_the_grid(
    tmp_path, monkeypatch
):
    """A metadata edit must not re-send the selection the user already has."""
    app, project1, _project2 = _app(tmp_path)
    terminal = Terminal(id="t_1", name="Terminal 1")
    project1.terminals.append(terminal)
    save_config(app.config_path, app.state)
    tab = FakeTab()
    app.workspace.add_terminal(
        project1,
        terminal,
        tab,
        on_close=lambda *_: None,
    )
    app.navigator.select_project("p_1")
    roots = []
    exited = []
    monkeypatch.setattr(
        app.file_tree, "set_root", lambda path: roots.append(path)
    )
    monkeypatch.setattr(
        app.workspace, "exit_grid", lambda: exited.append(True)
    )

    name = "Deployment checks"
    assert app.rename_terminal(project1, terminal, name) is True
    notebook = app.workspace.notebook_for(project1.id)
    tab_box = notebook.get_tab_label(tab.widget.get_parent())
    label = tab_box.get_children()[0]
    assert label.get_text() == name
    text_width, _height = label.create_pango_layout(name).get_pixel_size()
    assert label.get_preferred_width().natural_width >= text_width

    assert roots == []
    assert exited == []

def test_a_click_outrun_by_another_switch_does_not_steal_focus(tmp_path, monkeypatch):
    """C-01 audit: the deferred focus must check what is on screen now.

    The notebook of a project that is no longer shown still reports a current
    page, so the notebook check alone lets a click that the user has already
    moved past take the keyboard - possibly in a terminal they cannot see.
    """
    app, project1, project2 = _app(tmp_path)
    _view, _tab1, tab2 = _focus_counts(app, project1, project2)
    _press_pointer(app, monkeypatch)

    _move_cursor_to(app, "p_2")  # a click selects p_2; its focus is deferred
    app.workspace.show_project("p_1")  # the user moves on before the idle runs
    _pump()

    assert tab2.focus_count == 0

def test_a_click_outrun_by_the_grid_does_not_steal_focus(tmp_path, monkeypatch):
    app, project1, project2 = _app(tmp_path)
    _view, _tab1, tab2 = _focus_counts(app, project1, project2)
    _press_pointer(app, monkeypatch)

    _move_cursor_to(app, "p_2")
    app.show_group_grid("g_1")  # the grid takes over before the idle runs
    _pump()

    assert tab2.focus_count == 0


def test_a_click_then_an_arrow_key_does_not_hand_focus_to_a_terminal(tmp_path, monkeypatch):
    """A deferred focus from a click must not fire after the user moved on.

    The click on B queues focus; the arrow that moves the selection has already
    happened by the time the idle runs, so the terminal of a project the user
    has left must not take the keyboard (C-01/UI-01 race).
    """
    app, project1, project2 = _app(tmp_path)
    tab1 = FakeTab()
    tab2 = FakeTab()
    app.workspace.add_terminal(
        project1,
        Terminal(id="t_1", name="Terminal 1"),
        tab1,
        on_close=lambda *_: None,
    )
    app.workspace.add_terminal(
        project2,
        Terminal(id="t_2", name="Terminal 2"),
        tab2,
        on_close=lambda *_: None,
    )
    app.navigator.select_project("p_1")
    tab1.focus_count = 0
    tab2.focus_count = 0

    _press_pointer(app, monkeypatch)
    _move_cursor_to(app, "p_2")  # the click's selection change queues focus
    _move_cursor_to(app, "p_1")  # an arrow key moves away before the idle runs

    _pump_until_idle()

    assert tab2.focus_count == 0
    assert tab1.focus_count == 0


def test_open_terminal_at_refuses_a_missing_directory(tmp_path, monkeypatch):
    app, _project, _other = _app(tmp_path)
    missing = str(tmp_path / "does-not-exist")
    errors = []
    monkeypatch.setattr(
        app_module.dialogs, "show_error", lambda _parent, title, detail: errors.append((title, detail))
    )

    app.open_terminal_at(missing)

    assert errors == [("Directory unavailable", f"{missing} is not an accessible directory.")]
