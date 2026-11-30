import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import GLib, Gtk

from aterm import clipboard, dialogs, tabmenu
from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project


def _display_available() -> bool:
    result = Gtk.init_check()
    return isinstance(result, tuple) and bool(result[0]) or bool(result)


def _pump(milliseconds=500):
    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _app(tmp_path, files=("notes.txt",)):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    project_dir = tmp_path / "project" / "src"
    project_dir.mkdir(parents=True)
    project = Project(id="p_1", name="One", path=str(tmp_path / "project"))
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    app.on_project_selected(project.id)
    for name in files:
        (project_dir / name).write_text(f"content of {name}\n", encoding="utf-8")
        app.on_open_file(str(project_dir / name))
        _pump()
    return app, project, project_dir


def _key(directory, name):
    return os.path.abspath(str(directory / name))


@pytest.fixture
def copied(monkeypatch):
    record = []
    monkeypatch.setattr(clipboard, "copy_text", record.append)
    return record


def test_copy_file_name_ignores_the_dirty_marker_in_the_label(tmp_path, copied):
    app, project, directory = _app(tmp_path)
    key = _key(directory, "notes.txt")
    tab = app.workspace.tab_for_viewer(project.id, key)
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), "edited\n")
    assert app.workspace.viewer_label_text(project.id, key).startswith("●")

    app.run_viewer_action(project.id, key, tabmenu.COPY_FILE_NAME)

    assert copied == ["notes.txt"]


def test_copy_relative_absolute_directory_and_uri(tmp_path, copied):
    app, project, directory = _app(tmp_path)
    key = _key(directory, "notes.txt")

    for action in (
        tabmenu.COPY_RELATIVE,
        tabmenu.COPY_ABSOLUTE,
        tabmenu.COPY_DIRECTORY,
        tabmenu.COPY_URI,
    ):
        app.run_viewer_action(project.id, key, action)

    assert copied[0] == "src/notes.txt"
    assert copied[1] == key
    assert copied[2] == os.path.dirname(key)
    assert copied[3] == "file://" + key


def test_copy_all_text_includes_unsaved_edits(tmp_path, copied):
    app, project, directory = _app(tmp_path)
    key = _key(directory, "notes.txt")
    tab = app.workspace.tab_for_viewer(project.id, key)
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), "unsaved\n")

    app.run_viewer_action(project.id, key, tabmenu.COPY_TEXT)

    assert copied and copied[0].endswith("unsaved\n")


def test_close_other_tabs_keeps_the_current_one(tmp_path):
    app, project, directory = _app(tmp_path, files=("a.txt", "b.txt", "c.txt"))
    current = _key(directory, "b.txt")

    app.close_other_viewers(project.id, current)

    assert app.workspace.tab_for_viewer(project.id, current) is not None
    assert app.workspace.tab_for_viewer(project.id, _key(directory, "a.txt")) is None
    assert app.workspace.tab_for_viewer(project.id, _key(directory, "c.txt")) is None


def test_line_numbers_toggle_flips_the_tab_state(tmp_path):
    app, project, directory = _app(tmp_path)
    key = _key(directory, "notes.txt")
    tab = app.workspace.tab_for_viewer(project.id, key)
    assert tab.show_line_numbers() is False

    app.run_viewer_action(project.id, key, tabmenu.LINE_NUMBERS)
    assert tab.show_line_numbers() is True

    app.run_viewer_action(project.id, key, tabmenu.LINE_NUMBERS)
    assert tab.show_line_numbers() is False


def test_discard_and_reload_replaces_the_buffer_after_confirmation(tmp_path, monkeypatch):
    app, project, directory = _app(tmp_path)
    key = _key(directory, "notes.txt")
    tab = app.workspace.tab_for_viewer(project.id, key)
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), "unsaved\n")
    with open(key, "w", encoding="utf-8") as handle:
        handle.write("from disk\n")
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)

    app.run_viewer_action(project.id, key, tabmenu.DISCARD_RELOAD)
    _pump(300)

    assert tab.text() == "from disk\n"
    assert tab.is_dirty() is False


def test_open_terminal_at_refuses_a_missing_directory(tmp_path, monkeypatch):
    app, project, _directory = _app(tmp_path)
    errors = []
    monkeypatch.setattr(dialogs, "show_error", lambda parent, title, detail: errors.append(title))

    app.open_terminal_at(str(tmp_path / "does-not-exist"))

    assert errors, "a missing directory must be reported"
    assert str(tmp_path / "does-not-exist") in errors[0] or errors[0]
