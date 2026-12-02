import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gio, Gtk

from aterm import dialogs
from aterm.app import (
    APP_ID,
    build_window,
    create_application,
    next_terminal_name,
)
from aterm.model import AppState, Group, Project, Terminal


def _display_available() -> bool:
    # PyGObject 3.48 binds Gtk.init_check() as (initialized, argv).
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def test_application_id_is_valid_and_handles_command_line():
    assert Gio.Application.id_is_valid(APP_ID)
    app = create_application()
    assert app.get_application_id() == APP_ID
    assert app.get_flags() & Gio.ApplicationFlags.HANDLES_COMMAND_LINE


@pytest.mark.parametrize("backup", [None, b'invalid', b'{"groups": []}'])
def test_startup_error_names_only_a_readable_config_backup(tmp_path, monkeypatch, backup):
    app = create_application()
    app.config_path = tmp_path / "config.json"
    app.config_path.write_bytes(b"broken")
    backup_path = tmp_path / "config.json.bak"
    if backup is not None:
        backup_path.write_bytes(backup)
    messages = []
    monkeypatch.setattr(dialogs, "show_error", lambda *_args: messages.append(_args))

    app.do_activate()

    assert len(messages) == 1
    assert messages[0][1] == "Cannot read configuration"
    assert (str(backup_path) in messages[0][2]) == (backup == b'{"groups": []}')
    assert app.config_path.read_bytes() == b"broken"


def test_window_layout_is_nested_panes_with_navigator_and_workspace():
    app = create_application()
    window = build_window(app)

    assert window.get_title() == "ATerm"
    assert window.get_default_size() == (1000, 700)

    root = window.get_child()
    assert isinstance(root, Gtk.Box)
    menu_bar, outer = root.get_children()
    assert isinstance(menu_bar, Gtk.MenuBar)
    assert isinstance(outer, Gtk.Paned)
    assert outer.get_orientation() == Gtk.Orientation.HORIZONTAL

    left = outer.get_child1()
    assert isinstance(left, Gtk.Paned)
    assert left.get_orientation() == Gtk.Orientation.VERTICAL
    assert isinstance(left.get_child1(), Gtk.Box)  # add-project + navigator
    file_pane = left.get_child2()
    assert isinstance(file_pane, Gtk.Box)  # refresh button + file tree
    assert any(child is app.file_tree for child in file_pane.get_children())
    assert app.refresh_files_button is not None

    workspace_pane = outer.get_child2()
    assert isinstance(workspace_pane, Gtk.Box)
    assert any(
        child is app.workspace for child in workspace_pane.get_children()
    )
    assert app.add_terminal_button is not None
    assert app.add_terminal_button.get_sensitive() is False

    window.destroy()


def test_selecting_a_project_shows_it_and_enables_new_terminal():
    app = create_application()
    app.state = AppState(
        groups=[
            Group(
                id="g_1",
                name="A",
                projects=[Project(id="p_1", name="One", path="/tmp/one")],
            )
        ]
    )
    app.navigator.load(app.state)
    window = build_window(app)

    app.navigator.select_project("p_1")

    assert app.add_terminal_button.get_sensitive() is True
    assert app.workspace.visible_project_id() == "p_1"

    window.destroy()


def test_window_destroy_disconnects_tabs_without_killing_sessions():
    class FakeTab:
        def __init__(self):
            self.widget = Gtk.Label(label="terminal")
            self.disconnected = 0

        def grab_focus(self) -> None:
            return None

        def destroy(self) -> None:
            return None

        def disconnect_handlers(self) -> None:
            self.disconnected += 1

    app = create_application()
    project = Project(id="p_1", name="One", path="/tmp/one")
    terminal = Terminal(id="t_1", name="Terminal 1")
    tab = FakeTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )

    app._on_window_destroyed()

    assert tab.disconnected == 1


def test_next_terminal_name_fills_the_first_gap():
    project = Project(
        id="p_1",
        name="One",
        path="/tmp/one",
        terminals=[
            Terminal(id="t_1", name="Terminal 1"),
            Terminal(id="t_2", name="Terminal 3"),
        ],
    )
    assert next_terminal_name(project) == "Terminal 2"


def test_navigator_pane_reserves_room_for_several_projects():
    app = create_application()
    window = build_window(app)
    root = window.get_child()
    outer = root.get_children()[1]
    left = outer.get_child1()
    navigator_pane = left.get_child1()
    assert navigator_pane.get_size_request()[1] >= 200
    window.destroy()


def _pump_app(milliseconds=500):
    import time

    from gi.repository import GLib

    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)
    time.sleep(0.01)


def _left_panes(window):
    root = window.get_child()
    outer = root.get_children()[1]
    return outer.get_child1()


def test_each_left_pane_is_labelled():
    app = create_application()
    window = build_window(app)
    left = _left_panes(window)

    top_title = left.get_child1().get_children()[0]
    bottom_title = left.get_child2().get_children()[0]

    assert isinstance(top_title, Gtk.Label)
    assert top_title.get_text() == "PROJECTS"
    assert isinstance(bottom_title, Gtk.Label)
    assert bottom_title.get_text() == "FILES"
    window.destroy()


def test_the_left_panes_share_the_height_equally():
    app = create_application()
    window = build_window(app)
    window.show_all()
    _pump_app()
    left = _left_panes(window)

    height = left.get_allocated_height()
    assert height > 200, "the window did not allocate the panes"
    top = left.get_child1().get_allocated_height()
    bottom = left.get_child2().get_allocated_height()
    assert abs(top - bottom) <= 40, f"panes are {top} and {bottom}, not equal"
    window.destroy()
