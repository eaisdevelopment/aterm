import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gdk, Gtk

import aterm.app as app_module
from aterm.app import build_window, create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project, Terminal


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class _FakePointer:
    """A seat pointer that reports a chosen button mask."""

    def __init__(self, mask):
        self.mask = mask


class _FakeWindow:
    def __init__(self, pointer):
        self._pointer = pointer

    def get_device_position(self, pointer):
        return (None, 0, 0, pointer.mask)


class _FakeSeat:
    def __init__(self, pointer):
        self._pointer = pointer

    def get_pointer(self):
        return self._pointer


class _FakeDisplay:
    def __init__(self, pointer):
        self._seat = _FakeSeat(pointer)

    def get_default_seat(self):
        return self._seat


def _pointer_mask(monkeypatch, app, mask):
    """Report a button mask at the GTK boundary, leaving the app's guard real.

    A headless test cannot hold a mouse button down. Faking the pointer at the
    Gdk call site keeps ``_pointer_is_down`` and the decision it feeds under
    test; stubbing that method would test nothing but the stub.
    """
    pointer = _FakePointer(mask)
    window = _FakeWindow(pointer)
    display = _FakeDisplay(pointer)
    view_type = type(app.navigator.view)
    monkeypatch.setattr(view_type, "get_window", lambda self: window, raising=False)
    monkeypatch.setattr(view_type, "get_display", lambda self: display, raising=False)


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
    assert app.file_tree._root == project1.path
    _pump()
    assert tab1.focus_count >= 1
    assert app.workspace.notebook_for("p_1").get_n_pages() == 1
    assert app.workspace.notebook_for("p_2").get_n_pages() == 1

    app.on_project_selected("p_2")
    _pump()
    assert app.workspace.visible_project_id() == "p_2"
    assert app.file_tree._root == project2.path
    assert app.workspace.notebook_for("p_1").get_n_pages() == 1

    app.on_project_selected("p_1")
    _pump()
    assert app.workspace.visible_project_id() == "p_1"
    assert app.workspace.notebook_for("p_2").get_n_pages() == 1
    assert tab2.focus_count >= 1


def test_switching_projects_does_not_call_tmux(tmp_path, monkeypatch):
    app, project1, project2 = _app(tmp_path)
    calls = []
    monkeypatch.setattr(
        app_module,
        "run_metadata",
        lambda *args, **kwargs: calls.append(args),
    )

    app.on_project_selected("p_1")
    app.on_project_selected("p_2")
    app.on_project_selected(None)

    assert calls == []


def test_switching_away_and_back_keeps_viewer_tabs(tmp_path):
    app, project1, project2 = _app(tmp_path)
    path = project1.path + "/readme.txt"
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("hello")

    app.on_project_selected("p_1")
    app.on_open_file(path)
    from gi.repository import GLib

    loop = GLib.MainLoop()
    GLib.timeout_add(600, loop.quit)
    loop.run()
    key = __import__("os").path.abspath(path)
    assert app.workspace.tab_for_viewer("p_1", key) is not None

    app.on_project_selected("p_2")
    assert app.workspace.tab_for_viewer("p_1", key) is not None
    app.on_project_selected("p_1")
    assert app.workspace.tab_for_viewer("p_1", key) is not None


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
    build_window(app).show_all()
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
    # A cursor move: no mouse button is held when the selection changes.
    _pointer_mask(monkeypatch, app, Gdk.ModifierType(0))

    # Down moves the cursor to the next project; with an agent waiting at a
    # permission prompt, the following Enter would answer it (UI-01).
    _move_cursor_to(app, "p_2")
    # Focus is deferred to the idle queue, so a cursor move must be allowed to
    # reach it before the absence of focus means anything (C-01 audit).
    _pump()

    assert app.state.selected_project_id == "p_2"
    assert tab2.focus_count == 0


def test_clicking_a_project_hands_its_terminal_the_keyboard(tmp_path, monkeypatch):
    """C-01: a click chooses a project, so its terminal takes the keyboard.

    The app decides from the pointer's button mask, because GTK changes the
    selection inside its own handler and a flag set by ours arrives too late.
    A headless test cannot hold a real button down, so the mask is injected
    here - the guard and the assertion are unchanged - and the real pointer is
    proven separately by the xdotool acceptance run under X11.
    """
    app, project1, project2 = _app(tmp_path)
    _view, _tab1, tab2 = _focus_counts(app, project1, project2)
    # A click: the button is down when GTK changes the selection.
    _pointer_mask(monkeypatch, app, Gdk.ModifierType.BUTTON1_MASK)

    # GTK selects the row on the press; the focus is taken from the idle queue
    # so the tree's own handler, which grabs focus back, cannot undo it.
    _move_cursor_to(app, "p_2")

    assert app.state.selected_project_id == "p_2"
    _pump_until(lambda: tab2.focus_count >= 1)
    assert tab2.focus_count >= 1


def test_renaming_a_terminal_does_not_move_the_file_tree_or_the_grid(
    tmp_path, monkeypatch
):
    """A metadata edit must not re-send the selection the user already has."""
    app, project1, _project2 = _app(tmp_path)
    terminal = Terminal(id="t_1", name="Terminal 1")
    project1.terminals.append(terminal)
    save_config(app.config_path, app.state)
    app.workspace.add_terminal(
        project1,
        terminal,
        FakeTab(),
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

    assert app.rename_terminal(project1, terminal, "Planner") is True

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
    _pointer_mask(monkeypatch, app, Gdk.ModifierType.BUTTON1_MASK)

    _move_cursor_to(app, "p_2")  # a click selects p_2; its focus is deferred
    app.workspace.show_project("p_1")  # the user moves on before the idle runs
    _pump()

    assert tab2.focus_count == 0


def test_a_click_outrun_by_the_grid_does_not_steal_focus(tmp_path, monkeypatch):
    app, project1, project2 = _app(tmp_path)
    _view, _tab1, tab2 = _focus_counts(app, project1, project2)
    _pointer_mask(monkeypatch, app, Gdk.ModifierType.BUTTON1_MASK)

    _move_cursor_to(app, "p_2")
    app.show_group_grid("g_1")  # the grid takes over before the idle runs
    _pump()

    assert tab2.focus_count == 0
