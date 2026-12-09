import os
import stat
import time
from concurrent.futures import Future

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gdk, Gio, GLib, Gtk

from gui_helpers import build_test_window, wait_for_listed_file
from tests.acceptance.workspace_recovery_choice import respond_to_workspace_recovery
from display_marker import needs_display
from test_updates import release_source  # noqa: F401 - synthetic release fixture

from tests.waiting import iterate_gtk, wait_until

from aterm import dialogs
from aterm.app import (
    APP_ID,
    CONFIG_RECOVERY_URL,
    create_application,
)
from aterm.config import load_config, save_config
from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal
from aterm.sets import save_set
from aterm.resource_monitor import LifecycleEvent, Process, Sample
from aterm.viewer import ViewerTab


pytestmark = needs_display



def test_session_file_menu_round_trip_guards_dirty_viewers_and_restores_file_tabs(tmp_path, monkeypatch):
    from aterm.workspace_document import decode_workspace
    from aterm.workspace_backups import WorkspaceHistory
    window_type = Gtk.ApplicationWindow
    monkeypatch.setattr(Gtk, "ApplicationWindow", lambda *, application, **props: window_type(**props))
    app = create_application()
    app.config_path = tmp_path / 'settings' / 'config.json'
    project = Project('p_session', 'Session project', str(tmp_path), [Terminal('t_session', 'Session')])
    save_config(app.config_path, AppState([Group('g_session', 'Session group', [project])]))
    path, exported = tmp_path / 'note.txt', tmp_path / 'chosen-workspace.json'
    path.write_text('original\n')
    app.do_activate()
    try:
        app.navigator.select_project(project.id)
        app.viewers.open_file(str(path))
        assert wait_until(lambda: app.workspace.tab_for_viewer(project.id, str(path)) is not None,
                          iterate=iterate_gtk)
        tab = app.workspace.tab_for_viewer(project.id, str(path))
        tab.text_view.get_buffer().insert_at_cursor('unsaved\n')
        assert tab.is_dirty()
        menu = {item.get_label(): item for item in app.menu_bar.get_children()[0].get_submenu().get_children()}
        assert {'Save Session As…', 'Load Session…'} <= menu.keys()
        monkeypatch.setattr(dialogs, 'ask_session_path', lambda *_args, **_kwargs: str(exported))
        monkeypatch.setattr(dialogs, 'confirm', lambda *_args: True)
        menu['Save Session As…'].activate()
        saved = decode_workspace(exported.read_bytes())
        assert saved.layout.selected_project_id == project.id
        assert ('file', str(path)) in saved.tabs[project.id]
        assert b'unsaved' not in exported.read_bytes() and path.read_text() == 'original\n'
        assert app.layout_editor.add_group('Later')
        before = app.config_path.read_bytes()
        monkeypatch.setattr(dialogs, 'ask_save_changes', lambda *_args: 'cancel')
        menu['Load Session…'].activate()
        assert app.config_path.read_bytes() == before and tab.is_dirty()
        assert app.workspace.tab_for_viewer(project.id, str(path)) is tab
        monkeypatch.setattr(dialogs, 'ask_save_changes', lambda *_args: 'discard')
        menu['Load Session…'].activate()
        assert [group.name for group in app.state.groups] == ['Session group']
        assert app.state.selected_project_id == project.id and app.workspace.visible_project_id() == project.id
        assert wait_until(lambda: (restored := app.workspace.tab_for_viewer(project.id, str(path))) is not None
                          and restored is not tab, iterate=iterate_gtk)
        assert app.workspace.tab_for_viewer(project.id, str(path)).text() == 'original\n'
        assert path.read_text() == 'original\n'
        history = WorkspaceHistory(app.config_path)
        assert wait_until(lambda: history.inspect().latest is not None and
                          len(decode_workspace(history.inspect().latest).layout.groups) == 1,
                          iterate=iterate_gtk)
        app.on_quit()
        assert wait_until(lambda: app.window is None, iterate=iterate_gtk)
    finally:
        if app.window is not None:
            app.window.destroy()


def test_context_menu_renames_the_clicked_inactive_terminal(tmp_path, monkeypatch):
    app = create_application()
    app.config_path = tmp_path / "config.json"
    first, second = Terminal("t_first", "First"), Terminal("t_second", "Second")
    project = Project("p_context", "Context", str(tmp_path), [first, second])
    app.state = AppState([Group("g_menu", "Menu", [project])])
    app.window = build_test_window(app)
    app.navigator.load(app.state)
    app.navigator.select_project(project.id)
    app.attachment.show_unknown(project, first)
    app.attachment.show_unknown(project, second)

    notebook = app.workspace.notebook_for(project.id)
    notebook.set_current_page(1)
    handlers = []
    monkeypatch.setattr(Gtk.Menu, "popup_at_pointer", lambda menu, event: handlers.append(menu))
    tab_widget = notebook.get_tab_label(notebook.get_nth_page(0)).get_children()[0]
    event = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
    event.button = Gdk.BUTTON_SECONDARY
    try:
        assert tab_widget.emit("button-press-event", event)
        menu, = handlers
        rename = next(item for item in menu.get_children() if item.get_label() == "Rename Terminal…")
        answers = iter([None, "Renamed first"])
        monkeypatch.setattr(dialogs, "ask_display_name", lambda *_args: next(answers))
        rename.activate()
        assert first.name == "First"
        rename.activate()
        assert first.name == "Renamed first"
        assert second.name == "Second"
        assert first.session_name == "aterm_t_first"
        assert notebook.get_current_page() == 1
        assert load_config(app.config_path).groups[0].projects[0].terminals[0].name == first.name
    finally:
        app.window.destroy()


def test_application_id_is_valid_and_handles_command_line():
    assert Gio.Application.id_is_valid(APP_ID)
    app = create_application()
    assert app.get_application_id() == APP_ID
    assert GLib.get_prgname() == APP_ID
    assert app.get_flags() & Gio.ApplicationFlags.HANDLES_COMMAND_LINE


def test_gui_activation_publishes_private_heartbeat_and_quit_removes_it(tmp_path, monkeypatch):
    from pathlib import Path
    from aterm.telemetry_registration import read_registration
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    monkeypatch.setenv("ATERM_TELEMETRY_RUNTIME", str(runtime))
    window_type = Gtk.ApplicationWindow
    monkeypatch.setattr(Gtk, "ApplicationWindow", lambda *, application, **properties: window_type(**properties))
    app = create_application()
    app.config_path = tmp_path / "config.json"
    app.do_activate()
    try:
        assert wait_until(lambda: read_registration(runtime), timeout=3, iterate=iterate_gtk)
        record = read_registration(runtime)
        assert record.pid == os.getpid() and record.start_ticks > 0
        assert record.observed_at.tzinfo is not None
        app.on_quit()
        assert wait_until(lambda: app.window is None, timeout=3, iterate=iterate_gtk)
        assert wait_until(lambda: read_registration(runtime) is None, timeout=3, iterate=iterate_gtk)
    finally:
        if app.window is not None:
            app.window.destroy()


@pytest.mark.parametrize("runtime_kind", ["absent", "unsafe-directory", "regular-file"])
def test_optional_telemetry_storage_cannot_prevent_normal_gui_use(tmp_path, monkeypatch, runtime_kind):
    monkeypatch.delenv("ATERM_TELEMETRY_RUNTIME", raising=False)
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    runtime = tmp_path / "optional-runtime"
    if runtime_kind == "unsafe-directory":
        runtime.mkdir(mode=0o755)
        runtime.chmod(0o755)
    elif runtime_kind == "regular-file":
        runtime.write_text("preserve this unrelated file")
    if runtime_kind != "absent":
        monkeypatch.setenv("ATERM_TELEMETRY_RUNTIME", str(runtime))
        before = runtime.stat().st_mode
    window_type = Gtk.ApplicationWindow
    monkeypatch.setattr(Gtk, "ApplicationWindow", lambda *, application, **properties: window_type(**properties))
    app = create_application()
    app.config_path = tmp_path / "config.json"
    app.do_activate()
    try:
        assert wait_until(lambda: app.window.get_mapped(), timeout=3, iterate=iterate_gtk)
        # Complete a later public worker job so registration's earlier failure
        # has been processed without blocking or failing the GTK activation.
        completed = app.work.file_runner.submit_callable(lambda: True)
        assert wait_until(completed.done, timeout=3, iterate=iterate_gtk)
        assert completed.result() is True and app.window.get_mapped()
        if runtime_kind != "absent":
            assert runtime.stat().st_mode == before
            if runtime_kind == "regular-file":
                assert runtime.read_text() == "preserve this unrelated file"
            else:
                assert not list(runtime.iterdir())
        app.on_quit()
        assert wait_until(lambda: app.window is None, timeout=3, iterate=iterate_gtk)
    finally:
        if app.window is not None:
            app.window.destroy()


@pytest.mark.parametrize("backup", [None, b"invalid"])
def test_startup_error_without_a_readable_config_backup(tmp_path, monkeypatch, backup):
    app = create_application()
    app.config_path = tmp_path / "config.json"
    app.config_path.write_bytes(b"broken")
    backup_path = tmp_path / "config.json.bak"
    if backup is not None:
        backup_path.write_bytes(backup)
    messages = []
    monkeypatch.setattr(dialogs, "show_error", lambda *args, **kwargs: messages.append((args, kwargs)))

    app.do_activate()

    assert len(messages) == 1
    args, kwargs = messages[0]
    assert args[1] == "Cannot read configuration"
    assert "ATerm found no readable configuration copies." in args[2]
    assert str(backup_path) not in args[2]
    assert kwargs["help_link"] == (CONFIG_RECOVERY_URL, "Configuration recovery guide")
    assert app.config_path.read_bytes() == b"broken"


def test_invalid_config_dialog_lists_readable_copies_without_writing(tmp_path):
    app = create_application()
    directory = tmp_path / "aterm"
    directory.mkdir(mode=0o750)
    directory.chmod(0o750)
    app.config_path = directory / "config.json"
    app.config_path.write_bytes(b"broken")
    rolling = directory / "config.json.bak"
    pre_v2 = directory / "config.json.pre-v2"
    invalid = directory / "config.json.pre-v3"
    pipe = directory / "config.json.pre-v4"
    project = Project("p_one", "Project", str(tmp_path), [Terminal("t_one", "Shell")])
    retained = OutsideTerminal(Terminal("t_two", "Hidden"), "p_two", "Older project")
    save_config(rolling, AppState(groups=[Group("g_one", "Group", [project])],
                                   outside_layout=[retained]))
    pre_v2.write_bytes(b'{"groups": []}')
    invalid.write_bytes(b'{"version": 99, "groups": []}')
    os.mkfifo(pipe)
    paths = (app.config_path, rolling, pre_v2, invalid)
    original_bytes = {path: path.read_bytes() for path in paths}
    original_names = set(directory.iterdir())
    seen = []

    def inspect_dialog():
        dialog = next((window for window in Gtk.Window.list_toplevels()
                       if isinstance(window, Gtk.MessageDialog) and window.get_visible()), None)
        if dialog is None:
            return GLib.SOURCE_CONTINUE
        links = [child for child in dialog.get_message_area().get_children()
                 if isinstance(child, Gtk.LinkButton)]
        restore = dialog.get_widget_for_response(Gtk.ResponseType.APPLY)
        seen.append((dialog.props.secondary_text, [link.get_uri() for link in links],
                     restore.get_sensitive()))
        dialog.response(Gtk.ResponseType.CLOSE)
        return GLib.SOURCE_REMOVE

    GLib.timeout_add(10, inspect_dialog)
    app.do_activate()

    detail, links, restore_sensitive = seen[0]
    assert f"{rolling}\nVersion 5 · Groups 1 · Projects 1 · Terminals 1 · Outside layout 1" in detail
    assert f"{pre_v2}\nVersion 1 · Groups 0 · Projects 0 · Terminals 0 · Outside layout 0" in detail
    assert str(invalid) not in detail
    assert str(pipe) not in detail
    assert detail.count("Modified ") == 2
    assert links == [CONFIG_RECOVERY_URL]
    assert not restore_sensitive
    assert {path: path.read_bytes() for path in paths} == original_bytes
    assert set(directory.iterdir()) == original_names
    assert stat.S_IMODE(directory.stat().st_mode) == 0o750


def test_empty_workspace_add_project_uses_the_normal_folder_chooser(tmp_path, monkeypatch):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    folder = tmp_path / "Project folder"
    folder.mkdir()
    window = build_test_window(app)
    app.window = window
    choosers = []

    class ChooseFolder:
        def __init__(self, **kwargs):
            choosers.append(kwargs)

        def run(self):
            return Gtk.ResponseType.ACCEPT

        def get_filename(self):
            return str(folder)

        def destroy(self):
            pass

    monkeypatch.setattr(Gtk, "FileChooserNative", ChooseFolder)
    window.show_all()
    try:
        blank = app.workspace.get_visible_child()
        button = next(child for child in blank.get_children() if isinstance(child, Gtk.Button))
        assert button.get_label() == "Add Project"
        assert button.get_mapped()
        button.clicked()
        assert len(choosers) == 1
        assert choosers[0]["action"] == Gtk.FileChooserAction.SELECT_FOLDER
        assert wait_until(lambda: app.workspace.visible_project_id() is not None, iterate=iterate_gtk)
        assert app.state.groups[0].projects[0].path == str(folder)
        assert app.config_path.is_file()
    finally:
        window.destroy()


def test_window_layout_is_nested_panes_with_navigator_and_workspace():
    app = create_application()
    window = build_test_window(app)

    assert window.get_title() == "ATerm"
    assert window.get_default_size() == (1440, 700)

    root = window.get_child()
    assert isinstance(root, Gtk.Box)
    menu_bar, update_area, outer = root.get_children()
    assert isinstance(menu_bar, Gtk.MenuBar)
    assert isinstance(update_area, Gtk.Box)
    assert not update_area.get_children()  # no startup banner until a check needs one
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

    center_and_right = outer.get_child2()
    assert isinstance(center_and_right, Gtk.Paned)
    assert center_and_right.get_child2() is app.right_panel
    workspace_pane = center_and_right.get_child1()
    assert isinstance(workspace_pane, Gtk.Box)
    assert app.all_terminals in workspace_pane.get_children()
    assert app.all_terminals.get_visible_child() is app.workspace
    assert app.add_terminal_button is not None
    assert app.add_terminal_button.get_sensitive() is False

    window.destroy()


def test_reactivation_presents_without_reshowing_hidden_viewer_widgets(tmp_path, monkeypatch):
    app = create_application()
    window = build_test_window(app)
    app.window = window
    project = Project("p_open", "Project", str(tmp_path))
    path = tmp_path / "file.txt"
    path.write_text("original", encoding="utf-8")
    viewer = ViewerTab(str(path), "original")
    app.workspace.add_viewer(project, str(path), viewer, path.name, on_close=lambda *_: None)
    try:
        window.show_all()
        viewer.set_show_line_numbers(True)
        viewer.set_show_line_numbers(False)
        watch_warning_was_visible = viewer.watch_warning.get_visible()
        assert watch_warning_was_visible == bool(viewer.watch_warning.get_text())
        calls = []
        monkeypatch.setattr(window, "show_all", lambda: calls.append("show_all"))
        present = window.present

        def present_window():
            calls.append("present")
            present()

        monkeypatch.setattr(window, "present", present_window)
        app.do_activate()
        assert calls == ["present"]
        assert not viewer.show_line_numbers()
        assert not viewer.warning_label.get_visible()
        assert not viewer.status_label.get_visible()
        assert viewer.watch_warning.get_visible() == watch_warning_was_visible
    finally:
        viewer.disconnect_handlers()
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
    window = build_test_window(app)

    app.navigator.select_project("p_1")

    assert app.add_terminal_button.get_sensitive() is True
    assert app.workspace.visible_project_id() == "p_1"

    window.destroy()


def test_project_selection_and_refresh_use_the_selected_file_root(tmp_path, monkeypatch):
    app = create_application()
    app.config_path = tmp_path / "config.json"
    first_dir = tmp_path / "first"
    second_dir = tmp_path / "second"
    first_dir.mkdir()
    second_dir.mkdir()
    first = first_dir / "first.txt"
    second = second_dir / "second.txt"
    first.touch()
    second.touch()
    app.state = AppState([Group("g_files", "Work", [
        Project("p_first", "First", str(first_dir)),
        Project("p_second", "Second", str(second_dir)),
    ])])
    window = build_test_window(app)
    app.window = window
    app.navigator.load(app.state)
    try:
        assert not app.refresh_files_button.get_sensitive()
        app.navigator.select_project("p_first")
        assert wait_for_listed_file(app, str(first))
        assert app.workspace.visible_project_id() == "p_first"
        assert app.refresh_files_button.get_sensitive()

        app.navigator.select_project("p_second")
        assert wait_for_listed_file(app, str(second))
        assert app.workspace.visible_project_id() == "p_second"

        new_file = second_dir / "after-refresh.txt"
        new_file.touch()
        app.refresh_files_button.clicked()
        assert wait_for_listed_file(app, str(new_file))
        assert app.workspace.visible_project_id() == "p_second"

        app.on_project_selected(None)
        assert not app.refresh_files_button.get_sensitive()
        roots = []
        monkeypatch.setattr(app.file_tree, "set_root", roots.append)
        app.refresh_file_tree()
        assert roots == []
    finally:
        window.destroy()


def test_add_project_button_checks_directory_and_selects_saved_project(tmp_path, monkeypatch):
    app = create_application()
    app.config_path = tmp_path / "config.json"
    directory = tmp_path / "workspace"
    directory.mkdir()

    class Chooser:
        def run(self):
            return Gtk.ResponseType.ACCEPT

        def get_filename(self):
            return str(directory)

        def destroy(self):
            pass

    monkeypatch.setattr(Gtk, "FileChooserNative", lambda **_options: Chooser())
    window = build_test_window(app)
    app.window = window
    try:
        app.add_project_button.clicked()
        assert wait_until(
            lambda: app.workspace.visible_project_id() is not None,
            timeout=3,
            iterate=iterate_gtk,
        )
        project = load_config(app.config_path).groups[0].projects[0]
        assert project.path == str(directory)
        assert app.workspace.visible_project_id() == project.id
    finally:
        window.destroy()


def test_window_destroy_disconnects_tabs_without_killing_sessions(tmp_path, monkeypatch):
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
    app.config_path = tmp_path / "config.json"
    window = Gtk.Window()
    window.add(app.workspace)
    monkeypatch.setattr("aterm.app.build_window", lambda _app: window)
    app.do_activate()
    project = Project(id="p_1", name="One", path=str(tmp_path))
    terminal = Terminal(id="t_1", name="Terminal 1")
    tab = FakeTab()
    app.workspace.add_terminal(
        project, terminal, tab, on_close=lambda *_: None
    )

    effects = []
    monkeypatch.setattr(
        "aterm.tmux.subprocess.run", lambda *args, **kwargs: effects.append(("tmux", args)),
    )
    monkeypatch.setattr("aterm.app.save_config", lambda *args: effects.append(("save", args)))

    window.destroy()

    assert app.window is None
    assert tab.disconnected == 1
    assert not effects


def test_creation_timeout_shows_a_retryable_tab(tmp_path, monkeypatch):
    from aterm.tmux import TmuxError

    app = create_application("/usr/bin/true")
    app.config_path = tmp_path / "config.json"
    project = Project("p_create", "Creation", str(tmp_path))
    app.state = AppState([Group("g_create", "Work", [project])], project.id)
    window = build_test_window(app)
    app.window = window
    app.navigator.load(app.state)
    app.on_project_selected(project.id)
    errors = []

    def timeout(_work):
        future = Future()
        future.set_exception(TmuxError("timed out"))
        return future

    monkeypatch.setattr(app.runner, "submit_callable", timeout)
    monkeypatch.setattr(dialogs, "show_error", lambda *args: errors.append(args))
    try:
        app.add_terminal_button.clicked()
        terminal = project.terminals[0]
        assert wait_until(
            lambda: app.workspace.tab_for(project.id, terminal.id) is not None,
            timeout=3,
            iterate=iterate_gtk,
        )
        tab = app.workspace.tab_for(project.id, terminal.id)
        assert tab.state() == "unknown"
        assert tab.reattach_visible()
        assert errors
    finally:
        window.destroy()


def test_create_close_and_load_share_the_lifecycle_slot(tmp_path, monkeypatch):
    from aterm.terminal_process_close import CloseTarget
    from aterm.tmux import Discovery, SessionIdentity

    app = create_application("/usr/bin/true")
    app.config_path = tmp_path / "config.json"
    saved_terminal = Terminal("t_saved", "Saved terminal")
    first = Project("p_first", "First", str(tmp_path), [saved_terminal])
    app.state = AppState([Group("g_first", "Current", [first])], first.id)
    window = build_test_window(app)
    app.window = window
    app.navigator.load(app.state)
    app.navigator.select_project(first.id)
    jobs = []
    errors = []
    attached = []
    ended = []
    monkeypatch.setattr(app.work, "submit_session", lambda *job: jobs.append(job))
    monkeypatch.setattr(dialogs, "confirm_close", lambda *args, **kwargs: True)
    monkeypatch.setattr(dialogs, "show_error", lambda _window, *message: errors.append(message))
    monkeypatch.setattr(app.attachment, "attach", lambda _project, record, **_: attached.append(record.id))
    monkeypatch.setattr(
        app.attachment, "show_ended", lambda _project, record, _reason, **_: ended.append(record.id)
    )

    def finish(job, value=None):
        _work, done, *args = job
        future = Future()
        future.set_result(value)
        done(future, *args)

    destination = Project("p_saved", "Saved", str(tmp_path), [saved_terminal])
    layout = save_set(app.config_path, "Other", AppState([Group("g_saved", "Other", [destination])]))
    try:
        app.add_terminal_button.clicked()
        saved, first_terminal = first.terminals
        assert saved is saved_terminal
        finish(jobs.pop(0))
        assert attached == [first_terminal.id]

        app.close_terminal(first, first_terminal)
        target = CloseTarget(SessionIdentity(first_terminal.session_name, 1, 2, "$3"), 1, ())
        finish(jobs.pop(0), (target, ["bash"]))
        assert len(jobs) == 1
        assert not app.layouts.load(layout.id)
        assert "closing a terminal" in errors[0][1]
        assert load_config(app.config_path).groups[0].projects[0].id == first.id

        finish(jobs.pop(0), False)
        assert first.terminals == [saved_terminal]
        app.reconciliation.start()
        old_discovery = jobs.pop(0)

        assert app.layouts.load(layout.id)
        assert load_config(app.config_path).groups[0].projects[0].id == destination.id
        finish(old_discovery, Discovery(False, {}))
        assert not ended

        finish(jobs.pop(0), Discovery(False, {}))
        assert ended == [saved_terminal.id]
        assert app.navigator.select_project(destination.id)
        app.add_terminal_button.clicked()
        finish(jobs.pop(0))
        terminals = load_config(app.config_path).groups[0].projects[0].terminals
        assert [record.id for record in terminals] == [saved_terminal.id, attached[-1]]
        assert len(attached) == 2
        assert not jobs
        assert len(errors) == 1
    finally:
        window.destroy()
        app.work.close()


def test_discovery_retry_recovers_without_blocking_the_window(tmp_path, monkeypatch):
    from aterm.tmux import Discovery

    app = create_application("/usr/bin/true")
    app.config_path = tmp_path / "config.json"
    terminal = Terminal("t_retry", "Retry")
    project = Project("p_retry", "Discovery", str(tmp_path), [terminal])
    app.state = AppState([Group("g_retry", "Work", [project])], project.id)
    window = build_test_window(app)
    app.window = window
    errors = []
    results = iter([Discovery(False, {}, error="tmux is unreachable"), Discovery(False, {})])

    def discover(_work):
        future = Future()
        future.set_result(next(results))
        return future

    monkeypatch.setattr(app.runner, "submit_callable", discover)
    monkeypatch.setattr(dialogs, "show_error", lambda *args: errors.append(args))
    try:
        app.reconciliation.start()
        assert wait_until(lambda: app.info_bar is not None, timeout=3, iterate=iterate_gtk)
        assert app.info_bar.get_visible()
        tab = app.workspace.tab_for(project.id, terminal.id)
        assert tab.state() == "unknown"
        assert tab.reattach_visible()
        assert not errors

        app.info_bar.emit("response", Gtk.ResponseType.OK)
        assert wait_until(lambda: app.info_bar is None, timeout=3, iterate=iterate_gtk)
        assert app.workspace.tab_for(project.id, terminal.id) is tab
        assert tab.state() == "ended"
        assert not errors
    finally:
        window.destroy()


def test_navigator_pane_reserves_room_for_several_projects():
    app = create_application()
    window = build_test_window(app)
    root = window.get_child()
    outer = next(child for child in root.get_children() if isinstance(child, Gtk.Paned))
    left = outer.get_child1()
    navigator_pane = left.get_child1()
    assert navigator_pane.get_size_request()[1] >= 200
    window.destroy()


def _left_panes(window):
    root = window.get_child()
    outer = next(child for child in root.get_children() if isinstance(child, Gtk.Paned))
    return outer.get_child1()


def test_each_left_pane_is_labelled():
    app = create_application()
    window = build_test_window(app)
    left = _left_panes(window)

    top_title = left.get_child1().get_children()[0]
    bottom_title = left.get_child2().get_children()[0]

    assert isinstance(top_title, Gtk.MenuButton)
    assert top_title.get_child().get_text() == "PROJECTS · A–Z ▾"
    assert [item.get_label() for item in top_title.get_popup().get_children()] == [
        "Alphabetical (A–Z)", "Manual order",
    ]
    assert isinstance(bottom_title, Gtk.Label)
    assert bottom_title.get_text() == "FILES"
    window.destroy()


def test_the_left_panes_share_the_height_equally():
    app = create_application()
    window = build_test_window(app)
    window.show_all()
    left = _left_panes(window)
    top, bottom = left.get_child1(), left.get_child2()
    try:
        assert wait_until(
            lambda: left.get_allocated_height() > 200
            and abs(top.get_allocated_height() - bottom.get_allocated_height()) <= 40,
            iterate=iterate_gtk,
        ), f"pane heights were {top.get_allocated_height()} and {bottom.get_allocated_height()}"
    finally:
        window.destroy()


def test_file_menu_loads_readable_layout_and_disables_unreadable_one(
    tmp_path, monkeypatch, write_non_utf8_layout,
):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    current = Project("p_current", "Current", str(tmp_path))
    app.state = AppState([Group("g_1", "Group", [current])])
    app.navigator.load(app.state)
    target = AppState([Group("g_1", "Group", [Project("p_good", "Good", str(tmp_path))])])
    saved = save_set(app.config_path, "Good", target)
    write_non_utf8_layout(saved.path.parent / "set_ffffffffffffffff.json")
    window = build_test_window(app)
    try:
        app.navigator.select_project(current.id)
        file_menu = app.menu_bar.get_children()[0].get_submenu()
        load_item = next(item for item in file_menu.get_children() if item.get_label() == "Load Layout")
        entries = {item.get_label(): item for item in load_item.get_submenu().get_children()}
        broken = entries["set_ffffffffffffffff (unreadable)"]
        assert not broken.get_sensitive()
        assert "could not be read" in (broken.get_tooltip_text() or "")

        monkeypatch.setattr(dialogs, "ask_load_layout", lambda *_: "load")
        good = entries["Good"]
        assert good.get_sensitive()
        good.activate()

        assert app.state == target
        assert load_config(app.config_path) == target
        assert app.workspace.visible_project_id() is None
        app.navigator.select_project("p_good")
        assert app.workspace.visible_project_id() == "p_good"
    finally:
        window.destroy()


def test_discovery_of_absent_server_builds_ended_tabs_with_no_project_selected(tmp_path):
    from aterm.tmux import Discovery

    app = create_application("/usr/bin/true")
    app.config_path = tmp_path / "config.json"
    first = Project("p_a", "One", str(tmp_path), [Terminal("t_a", "Alpha")])
    second = Project("p_b", "Two", str(tmp_path), [Terminal("t_b", "Beta")])
    app.state = AppState([Group("g_a", "Work", [first, second])])
    window = build_test_window(app)
    app.window = window
    try:
        app.reconciliation.reconcile(Discovery(False, {}))

        for project in (first, second):
            tab = app.workspace.tab_for(project.id, project.terminals[0].id)
            assert tab.state() == "ended"
            assert "not recovered" in tab.status_text()
        assert app.workspace.visible_project_id() is None
    finally:
        window.destroy()


def test_reconnect_announces_once_after_attachment_finishes(tmp_path, monkeypatch):
    from aterm.state import TerminalState
    from aterm.tmux import Discovery

    app = create_application("/usr/bin/true")
    app.config_path = tmp_path / "config.json"
    project = Project("p_notice", "Work", str(tmp_path), [
        Terminal("t_a", "Alpha"), Terminal("t_b", "Beta"),
    ])
    app.state = AppState([Group("g_notice", "Work", [project])])
    window = build_test_window(app)
    app.window = window
    messages = []

    def record_announcement(widget, message):
        if widget is window:
            messages.append(message)

    monkeypatch.setattr("aterm.app.announce", record_announcement)
    monkeypatch.setattr("aterm.terminal_attachment.TerminalTab.attach", lambda self: None)
    try:
        app.reconciliation.reconcile(Discovery(True, {"aterm_t_a": False}))
        iterate_gtk()
        assert messages == []
        tab = app.workspace.tab_for(project.id, "t_a")
        tab.on_state_changed(TerminalState.ATTACHED)
        assert wait_until(lambda: bool(messages), timeout=3, iterate=iterate_gtk)
        tab.on_state_changed(TerminalState.ATTACHED)
        iterate_gtk()
        assert messages == ["Terminal reconnect. 1 attached, 1 ended."]
    finally:
        window.destroy()


def test_normal_quit_restores_file_tabs_by_project(tmp_path, monkeypatch):
    window_type = Gtk.ApplicationWindow
    monkeypatch.setattr(
        Gtk, "ApplicationWindow", lambda *, application, **properties: window_type(**properties),
    )

    def launch(config_path):
        app = create_application()
        app.config_path = config_path
        with respond_to_workspace_recovery(Gtk.ResponseType.YES):
            app.do_activate()
        return app

    config_path = tmp_path / "config.json"
    projects = []
    for number in range(2):
        directory = tmp_path / f"project{number}"
        directory.mkdir()
        projects.append(Project(f"p_{number}", f"Project {number}", str(directory)))
    save_config(config_path, AppState([Group("g_main", "Main", projects)]))
    expected = []
    for project in projects:
        for number in range(2):
            path = os.path.join(project.path, f"note{number}.txt")
            with open(path, "w", encoding="utf-8") as file:
                file.write(f"note {number}\n")
            expected.append((project.id, path))

    app = launch(config_path)
    try:
        for project_id, path in expected:
            app.navigator.select_project(project_id)
            app.viewers.open_file(path)
            assert wait_until(
                lambda: app.workspace.tab_for_viewer(project_id, path) is not None,
                timeout=2, iterate=iterate_gtk,
            )
        app.on_quit()
        assert wait_until(lambda: app.window is None, timeout=3, iterate=iterate_gtk)
    finally:
        if app.window is not None:
            app.window.destroy()

    os.unlink(expected[0][1])
    reopened = launch(config_path)
    try:
        def reopened_at_right_projects():
            paths = {}
            for project_id, key, _viewer in reopened.workspace.viewer_entries():
                paths.setdefault(project_id, []).append(key)
            return paths == {project.id: [path for pid, path in expected if project.id == pid]
                             for project in projects}

        assert wait_until(reopened_at_right_projects, timeout=3, iterate=iterate_gtk)
        assert reopened.state.selected_project_id == projects[-1].id
        remaining = reopened.workspace.tab_for_viewer(*expected[-1])
        assert remaining.text() == "note 1\n"
    finally:
        if reopened.window is not None:
            reopened.window.destroy()


@pytest.mark.skipif(not os.environ.get("ATERM_TEST_CLIPBOARD_KEYS"),
                    reason="needs isolated native keyboard fixture")
def test_native_update_choices_preserve_focus_input_and_the_same_live_pane(
    release_source, live_server, tmp_path, monkeypatch,
):
    import threading
    from pathlib import Path
    import sys
    from aterm import updates
    from test_live_clipboard import _KEY_CODES, _press, _RECORDER

    terminal = Terminal("t_update_live", "Running work")
    project = Project("p_update_live", "Update probe", str(tmp_path), [terminal])
    trace = tmp_path / "terminal-input"
    started = live_server.run("new-session", "-d", "-s", terminal.session_name,
                              sys.executable, "-c", _RECORDER, str(trace))
    assert started.returncode == 0, started.stderr

    def identity():
        result = live_server.run("list-panes", "-t", "=" + terminal.session_name, "-F",
                                 "#{pid}|#{session_id}|#{window_id}|#{pane_id}|#{pane_pid}")
        assert result.returncode == 0, result.stderr
        fields = result.stdout.strip().split("|")
        assert len(fields) == 5 and fields[-1].isdigit(), fields
        ticks = Path(f"/proc/{fields[-1]}/stat").read_text().rsplit(")", 1)[1].split()[19]
        return fields + [ticks]

    before = identity()
    gate = threading.Event()
    check = updates.check_for_update

    def slow_check():
        if not gate.wait(10):
            raise AssertionError("private update fixture did not release its worker")
        return check()

    monkeypatch.setattr("aterm.update_controller.check_for_update", slow_check)
    monkeypatch.delenv("ATERM_DISABLE_UPDATE_CHECK", raising=False)
    window_type = Gtk.ApplicationWindow
    monkeypatch.setattr(Gtk, "ApplicationWindow", lambda *, application, **kw: window_type(**kw))
    monkeypatch.setitem(_KEY_CODES, "space", 57)
    monkeypatch.setitem(_KEY_CODES, "k", 37)
    restarted = []
    monkeypatch.setattr("aterm.app.schedule_restart", restarted.append)
    config = tmp_path / "config.json"
    save_config(config, AppState([Group("g_update_live", "Work", [project])],
                                selected_project_id=project.id))
    app = create_application(live_server.tmux)
    app.config_path = config
    app.do_activate()
    app.navigator.select_project(project.id)
    again = None
    until = lambda predicate: wait_until(predicate, timeout=8, iterate=iterate_gtk)
    try:
        assert until(lambda: app.workspace.tab_for(project.id, terminal.id) is not None)
        tab = app.workspace.tab_for(project.id, terminal.id)
        assert until(lambda: tab.state() == "terminal" and trace.exists())
        assert until(lambda: tab._vte is not None and tab._vte.get_mapped())
        tab.grab_focus()
        assert until(lambda: tab._vte.is_focus())
        app.window.present()
        assert until(app.window.is_active), "native input requires compositor keyboard focus"
        _press(app.window, "k")
        assert until(lambda: trace.read_bytes() == b"k"), {
            "active": app.window.is_active(), "probe_input": trace.read_bytes()[:64].hex(),
        }  # typing works while HTTP is pending
        gate.set()
        assert until(lambda: app.updates.bar is not None)
        assert app.window.get_focus() is tab._vte

        def button_named(name):
            return next((child for child in app.updates.bar.get_action_area().get_children()
                         if isinstance(child, Gtk.Button) and child.get_label() == name), None)

        def choose(name):
            button = button_named(name)
            assert button is not None
            button.grab_focus()
            assert until(button.is_focus)
            _press(app.window, "space")

        choose("Later")  # native key, no installation
        assert until(lambda: not app.updates.bar.get_visible())
        assert not (tmp_path / "data/aterm/v1.4.0").exists()
        app.updates.check(manual=True)
        assert until(lambda: button_named("Install update") is not None)
        choose("Install update")  # real verified export/desktop installer
        assert until(lambda: button_named("Restart now") is not None)
        installed = tmp_path / "data/aterm/v1.4.0"
        entry = tmp_path / "data/applications/io.github.aterm.Aterm.desktop"
        assert str(installed / "bin/aterm") in entry.read_text()
        assert identity() == before and trace.read_bytes() == b"k"
        choose("Restart now")  # normal dirty/snapshot/GUI close path
        assert until(lambda: app.window is None)
        assert restarted == [installed] and identity() == before

        monkeypatch.setenv("ATERM_DISABLE_UPDATE_CHECK", "1")
        again = create_application(live_server.tmux)
        again.config_path = config
        with respond_to_workspace_recovery(Gtk.ResponseType.YES) as recovery_choices:
            again.do_activate()
        assert len(recovery_choices) == 1
        again.navigator.select_project(project.id)
        assert until(lambda: again.workspace.tab_for(project.id, terminal.id) is not None)
        new_tab = again.workspace.tab_for(project.id, terminal.id)
        assert until(lambda: new_tab.state() == "terminal")
        assert identity() == before and trace.read_bytes() == b"k"
    finally:
        gate.set()
        for value in (again, app):
            if value is not None and value.window is not None:
                value.on_quit()
                assert until(lambda: value.window is None)


def _activate_update_test_app(tmp_path, monkeypatch):
    window_type = Gtk.ApplicationWindow
    monkeypatch.setattr(Gtk, "ApplicationWindow", lambda *, application, **kw: window_type(**kw))
    app = create_application()
    app.config_path = tmp_path / "config.json"
    app.do_activate()
    return app


def test_restart_cancel_leaves_the_window_and_current_install_running(tmp_path, monkeypatch):
    from pathlib import Path
    app = _activate_update_test_app(tmp_path, monkeypatch)
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda: False)
    try:
        app.on_restart_updated(Path("/new"))
        assert app.window is not None and app.restart_target is None and app.window.get_sensitive()
    finally:
        app.window.destroy()


def test_failed_workspace_snapshot_aborts_restart_and_keeps_window_open(tmp_path, monkeypatch):
    from pathlib import Path
    app = _activate_update_test_app(tmp_path, monkeypatch)
    jobs, errors = [], []
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda: True)
    monkeypatch.setattr(app.work, "submit_file", lambda work, done: jobs.append((work, done)))
    monkeypatch.setattr("aterm.app.dialogs.show_error", lambda *args: errors.append(args))
    monkeypatch.setattr("aterm.app.schedule_restart", lambda *_: pytest.fail("snapshot failed"))
    try:
        app.on_restart_updated(Path("/new"))
        _, done = jobs.pop()
        result = Future()
        result.set_exception(OSError("disk full"))
        done(result)
        assert errors and app.window is not None and app.window.get_sensitive()
        assert app.restart_target is None
        app.on_restart_updated(Path("/new"))
        assert len(jobs) == 1  # a retry remains possible through the public action
    finally:
        app.window.destroy()


def test_restart_saves_workspace_and_schedules_waiter_before_normal_gui_close(tmp_path, monkeypatch):
    from pathlib import Path
    app = _activate_update_test_app(tmp_path, monkeypatch)
    targets = []
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda: True)
    monkeypatch.setattr("aterm.app.schedule_restart", targets.append)
    app.on_restart_updated(Path("/new"))
    assert wait_until(lambda: app.window is None, timeout=3, iterate=iterate_gtk)
    assert targets == [Path("/new")]

def test_production_sidebar_is_visible_even_split_and_reversible(tmp_path):
    app = create_application()
    app.config_path = tmp_path / 'config.json'
    app.window = build_test_window(app)
    try:
        app.window.show_all()
        assert app.right_panel.get_visible()
        assert app.supervisor in app.right_panel.get_children()
        # D6 keeps enlarged readouts reachable through a vertical viewport.
        assert app.resources.is_ancestor(app.right_panel)
        assert isinstance(app.right_panel.get_child2(), Gtk.ScrolledWindow)
        assert app.right_panel.get_child1() is app.supervisor
        view = next(item for item in app.menu_bar.get_children() if item.get_label() == 'View')
        toggle = next(item for item in view.get_submenu().get_children()
                      if item.get_label() == 'Supervisor and Resources')
        toggle.set_active(False)
        assert not app.right_panel.get_visible()
        toggle.set_active(True)
        assert app.right_panel.get_visible()
    finally:
        app.window.destroy()


def test_supervisor_ownership_cannot_be_recovered_as_a_duplicate_project_tab():
    from aterm.supervisor_state import register_supervisor
    from aterm.tmux import Discovery, SessionIdentity

    app = create_application()
    terminal = register_supervisor(app.state, lambda _: None)
    identity = SessionIdentity(terminal.session_name, 10, 22, '$1')
    discovery = Discovery(True, {terminal.session_name: False}, identities={terminal.session_name: identity})
    rows = []

    class Listing:
        def show_listing(self, observed, _projects, _message):
            rows.extend(observed)

        def set_busy(self, _busy):
            pass

    app.recovery._show_recovery_listing(Listing(), discovery)
    assert len(rows) == 1
    assert rows[0].identity == identity
    assert 'already in the Supervisor panel' in rows[0].unavailable
    app.resources.close()
    app.supervisor.close()
    app.work.close()


def test_accepted_metadata_and_file_tabs_are_backed_up_without_manual_save(tmp_path, monkeypatch):
    from aterm import app as application
    from aterm.config import ConfigError
    from aterm.workspace_backups import WorkspaceHistory
    from aterm.workspace_document import decode_workspace
    window_type = Gtk.ApplicationWindow
    monkeypatch.setattr(Gtk, 'ApplicationWindow', lambda *, application, **kw: window_type(**kw))
    project = Project('p_one', 'Project', str(tmp_path))
    config = tmp_path / 'config.json'
    save_config(config, AppState([Group('g_one', 'Work', [project])]))
    file = tmp_path / 'note.txt'
    file.write_text('private contents are not workspace metadata')
    app = application.create_application()
    app.config_path = config
    app.do_activate()
    history = WorkspaceHistory(config)
    def latest():
        raw = history.inspect().latest
        return decode_workspace(raw) if raw is not None else None
    def until(predicate):
        return wait_until(predicate, timeout=5, iterate=iterate_gtk)
    try:
        assert until(lambda: latest() is not None)
        assert app.layout_editor.add_group('Added without Save')
        assert until(lambda: len(latest().layout.groups) == 2)
        assert app.navigator.select_project(project.id)
        app.viewers.open_file(str(file))
        assert until(lambda: ('file', str(file)) in latest().tabs.get(project.id, ()))
        assert b'private contents' not in history.inspect().latest
        previous = history.inspect().latest
        errors = []
        original_save = application.save_config
        def fail_save(*_args):
            raise ConfigError(config, 'injected configuration failure')
        monkeypatch.setattr(application, 'save_config', fail_save)
        monkeypatch.setattr(application.dialogs, 'show_error', lambda *args: errors.append(args))
        assert not app.layout_editor.add_group('Failed change')
        assert [group.name for group in app.state.groups] == ['Work', 'Added without Save']
        assert history.inspect().latest == previous and len(errors) == 1
        monkeypatch.setattr(application, 'save_config', original_save)
        app.on_quit()
        assert until(lambda: app.window is None)
        document = latest()
        assert document.layout.selected_project_id == project.id
        assert ('file', str(file)) in document.tabs[project.id]
        assert file.read_text() == 'private contents are not workspace metadata'
    finally:
        if app.window is not None:
            app.window.destroy()


# Owner-requested responsive sidebar: use the existing full-application module.
def mapped_window(width=1440, height=960, scale=100):
    app = create_application('/usr/bin/tmux')
    window = build_test_window(app)
    window.resize(width, height)
    window._aterm_chrome_style.set_text_scale(scale)
    result = Future()
    result.set_result(Sample(time.monotonic(), 12., (1., 2., 3.), 16 * 2**30, 8 * 2**30,
        0, 0, tuple(Process(1234567 + n, 1, 1, 'Synthetic Worker', 128 * 2**20, 0, 12.,
                           'p_one', 'Billing Worker / Tests') for n in range(20)), (), True, True,
        tuple(LifecycleEvent('13:30', 'Billing Worker / Tests', 'terminal detected') for _ in range(3)), ''))
    app.resources._finish(result)
    window.show_all()
    assert wait_until(lambda: window.get_mapped() and window.get_allocated_width() > 1,
                      iterate=iterate_gtk)
    return app, window


@pytest.mark.parametrize('width,height,scale,font', [(1440, 960, 100, 'Sans 10'),
    (1600, 1000, 125, 'Sans 10'), (1920, 1200, 200, 'Sans 10'),
    (1100, 900, 200, 'Sans 12')])
def test_sidebar_caps_width_and_stacks_complete_process_details(width, height, scale, font):
    settings = Gtk.Settings.get_default()
    previous_font = settings.get_property('gtk-font-name')
    settings.set_property('gtk-font-name', font)
    app, window = mapped_window(width, height, scale)
    try:
        scroll = app.resources._process_scroll
        assert wait_until(lambda: scroll.get_hadjustment().get_upper()
                          <= scroll.get_hadjustment().get_page_size() + 1, iterate=iterate_gtk), (
            'Compact process details must fit without horizontal scrolling')
        assert app.workspace_pane.get_allocated_width() >= 320
        assert wait_until(lambda: app.right_panel.get_allocated_width()
                          <= window.get_allocated_width() * 15 // 100, iterate=iterate_gtk)
        assert app.resources._process_stack.get_visible_child_name() == 'compact'
        view = app.resources
        row = view.model.get_iter_first()
        view._compact_column.cell_set_cell_data(view.model, row, False, False)
        details = view._compact_cell.get_property('text')
        assert all(str(value) in details for value in view.model[row])
        assert wait_until(lambda: all(button.get_mapped() for button in view._compact_sort.values()),
                          iterate=iterate_gtk)
        for button in [app.supervisor.button, *view._compact_sort.values()]:
            x, _y = button.translate_coordinates(app.right_panel, 0, 0)
            assert x >= 0 and x + button.get_allocated_width() <= app.right_panel.get_allocated_width()
        if window.get_display().__gtype__.name == 'GdkX11Display':
            assert window.get_size() == (width, height)
    finally:
        window.destroy()
        settings.set_property('gtk-font-name', previous_font)


def test_sidebar_adapts_to_resize_and_text_size_without_moving_focus():
    app, window = mapped_window()
    try:
        app.add_group_button.grab_focus()
        initial_text = app.resources.preferred_column_widths()
        window.resize(1800, 1100)
        window._aterm_chrome_style.set_text_scale(175)
        assert wait_until(lambda: app.resources.preferred_column_widths() != initial_text,
                          iterate=iterate_gtk), 'Text-size changes must update the compact layout'
        assert wait_until(lambda: app.right_panel.get_allocated_width()
                          <= window.get_allocated_width() * 15 // 100, iterate=iterate_gtk)
        assert window.get_focus() is app.add_group_button
        scroll = app.resources._process_scroll
        assert wait_until(lambda: scroll.get_hadjustment().get_upper()
                          <= scroll.get_hadjustment().get_page_size() + 1, iterate=iterate_gtk)
        assert window.get_focus() is app.add_group_button
    finally:
        window.destroy()


def test_manual_divider_width_survives_a_resource_refresh():
    app, window = mapped_window()
    try:
        split = app.right_panel.get_parent()
        cap = window.get_allocated_width() * 15 // 100
        assert wait_until(lambda: app.right_panel.get_allocated_width() <= cap, iterate=iterate_gtk)
        split.set_position(split.get_position() - 120)  # Attempt to exceed the owner cap.
        assert wait_until(lambda: app.right_panel.get_allocated_width() <= cap, iterate=iterate_gtk)
        split.set_position(split.get_position() + 30)  # A narrower manual choice is retained.
        assert wait_until(lambda: app.right_panel.get_allocated_width() <= cap - 25, iterate=iterate_gtk)
        position = split.get_position()
        app.resources._age()
        window.queue_resize()
        iterate_gtk()
        assert split.get_position() == position
    finally:
        window.destroy()
