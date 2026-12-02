import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import GLib, Gtk

from gui_helpers import make_viewer_controller

from aterm import clipboard, dialogs, tabmenu
from aterm.model import AppState, Group, Project


def _display_available() -> bool:
    result = Gtk.init_check()
    return isinstance(result, tuple) and bool(result[0]) or bool(result)


def _pump(milliseconds=500):
    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _open_viewers(tmp_path, files=("notes.txt",)):
    project_dir = tmp_path / "project" / "src"
    project_dir.mkdir(parents=True)
    project = Project(id="p_1", name="One", path=str(tmp_path / "project"))
    state = AppState(
        groups=[Group(id="g_1", name="A", projects=[project])],
        selected_project_id=project.id,
    )
    viewers = make_viewer_controller(state)
    for name in files:
        path = project_dir / name
        path.write_text(f"content of {name}\n", encoding="utf-8")
        viewers.open_file(str(path))
    return viewers, project, project_dir


def _key(directory, name):
    return os.path.abspath(str(directory / name))


@pytest.fixture
def copied(monkeypatch):
    record = []
    monkeypatch.setattr(clipboard, "copy_text", record.append)
    return record


def test_copy_file_name_ignores_the_dirty_marker_in_the_label(tmp_path, copied):
    viewers, project, directory = _open_viewers(tmp_path)
    key = _key(directory, "notes.txt")
    tab = viewers.workspace.tab_for_viewer(project.id, key)
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), "edited\n")
    assert viewers.workspace.viewer_label_text(project.id, key).startswith("●")

    viewers.run_action(project.id, key, tabmenu.COPY_FILE_NAME)

    assert copied == ["notes.txt"]


def test_copy_relative_absolute_directory_and_uri(tmp_path, copied):
    viewers, project, directory = _open_viewers(tmp_path)
    key = _key(directory, "notes.txt")

    for action in (
        tabmenu.COPY_RELATIVE,
        tabmenu.COPY_ABSOLUTE,
        tabmenu.COPY_DIRECTORY,
        tabmenu.COPY_URI,
    ):
        viewers.run_action(project.id, key, action)

    assert copied[0] == "src/notes.txt"
    assert copied[1] == key
    assert copied[2] == os.path.dirname(key)
    assert copied[3] == "file://" + key


def test_copy_all_text_includes_unsaved_edits(tmp_path, copied):
    viewers, project, directory = _open_viewers(tmp_path)
    key = _key(directory, "notes.txt")
    tab = viewers.workspace.tab_for_viewer(project.id, key)
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), "unsaved\n")

    viewers.run_action(project.id, key, tabmenu.COPY_TEXT)

    assert copied and copied[0].endswith("unsaved\n")


def test_close_other_tabs_keeps_the_current_one(tmp_path):
    viewers, project, directory = _open_viewers(tmp_path, files=("a.txt", "b.txt", "c.txt"))
    current = _key(directory, "b.txt")

    viewers.close_others(project.id, current)

    assert viewers.workspace.tab_for_viewer(project.id, current) is not None
    assert viewers.workspace.tab_for_viewer(project.id, _key(directory, "a.txt")) is None
    assert viewers.workspace.tab_for_viewer(project.id, _key(directory, "c.txt")) is None


def test_line_numbers_toggle_flips_the_tab_state(tmp_path):
    viewers, project, directory = _open_viewers(tmp_path)
    key = _key(directory, "notes.txt")
    tab = viewers.workspace.tab_for_viewer(project.id, key)
    assert tab.show_line_numbers() is False

    viewers.run_action(project.id, key, tabmenu.LINE_NUMBERS)
    assert tab.show_line_numbers() is True

    viewers.run_action(project.id, key, tabmenu.LINE_NUMBERS)
    assert tab.show_line_numbers() is False


def test_discard_and_reload_replaces_the_buffer_after_confirmation(tmp_path, monkeypatch):
    viewers, project, directory = _open_viewers(tmp_path)
    key = _key(directory, "notes.txt")
    tab = viewers.workspace.tab_for_viewer(project.id, key)
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), "unsaved\n")
    with open(key, "w", encoding="utf-8") as handle:
        handle.write("from disk\n")
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)

    viewers.run_action(project.id, key, tabmenu.DISCARD_RELOAD)
    _pump(300)

    assert tab.text() == "from disk\n"
    assert tab.is_dirty() is False
