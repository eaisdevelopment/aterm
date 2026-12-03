import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import GLib, Gtk

from gui_helpers import make_viewer_controller

from aterm import dialogs
from aterm.model import AppState, Group, Project
from aterm.viewer import SaveRefusedError


def _display_available() -> bool:
    result = Gtk.init_check()
    return isinstance(result, tuple) and bool(result[0]) or bool(result)


def _pump(milliseconds=600):
    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _open_viewer(tmp_path, text="hello\n"):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    project = Project(id="p_1", name="One", path=str(project_dir))
    state = AppState(
        groups=[Group(id="g_1", name="A", projects=[project])],
        selected_project_id=project.id,
    )
    viewers = make_viewer_controller(state)
    path = os.path.join(project.path, "notes.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    viewers.open_file(path)
    key = os.path.abspath(path)
    tab = viewers.workspace.tab_for_viewer(project.id, key)
    return viewers, project, key, tab


def _type(tab, addition="more\n"):
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), addition)


def test_editing_marks_the_tab_label(tmp_path):
    viewers, project, key, tab = _open_viewer(tmp_path)

    _type(tab)

    assert viewers.workspace.viewer_label_text(project.id, key).startswith("●")
    assert tab.is_dirty() is True


def test_cancelling_the_close_prompt_keeps_the_dirty_tab(tmp_path, monkeypatch):
    viewers, project, key, tab = _open_viewer(tmp_path)
    _type(tab)
    monkeypatch.setattr(dialogs, "ask_save_changes", lambda *a, **k: "cancel")

    viewers.close(project, key)

    assert viewers.workspace.tab_for_viewer(project.id, key) is tab
    assert open(key, encoding="utf-8").read() == "hello\n"


def test_discarding_closes_the_tab_without_writing(tmp_path, monkeypatch):
    viewers, project, key, tab = _open_viewer(tmp_path)
    _type(tab)
    monkeypatch.setattr(dialogs, "ask_save_changes", lambda *a, **k: "discard")

    viewers.close(project, key)

    assert viewers.workspace.tab_for_viewer(project.id, key) is None
    assert open(key, encoding="utf-8").read() == "hello\n"


def test_choosing_save_writes_the_file_then_closes(tmp_path, monkeypatch):
    viewers, project, key, tab = _open_viewer(tmp_path)
    _type(tab)
    monkeypatch.setattr(dialogs, "ask_save_changes", lambda *a, **k: "save")

    viewers.close(project, key)

    assert open(key, encoding="utf-8").read() == "hello\nmore\n"
    assert viewers.workspace.tab_for_viewer(project.id, key) is None


def test_a_save_conflict_asks_and_overwrite_wins(tmp_path, monkeypatch):
    viewers, project, key, tab = _open_viewer(tmp_path)
    _type(tab)
    with open(key, "w", encoding="utf-8") as handle:
        handle.write("changed elsewhere\n")
    monkeypatch.setattr(dialogs, "ask_conflict", lambda *a, **k: "overwrite")

    assert viewers.save(project.id, key) is True

    assert open(key, encoding="utf-8").read() == "hello\nmore\n"
    assert tab.is_dirty() is False


def test_save_refusal_is_announced_with_its_reason(tmp_path, monkeypatch):
    viewers, project, key, tab = _open_viewer(tmp_path)
    announcements = []
    errors = []

    def refuse():
        raise SaveRefusedError("The file is read-only.")

    monkeypatch.setattr(tab, "save", refuse)
    monkeypatch.setattr(
        "aterm.viewer_controller.announce", lambda _, text, *, urgent: announcements.append((text, urgent))
    )
    monkeypatch.setattr(dialogs, "show_error", lambda _, title, detail: errors.append((title, detail)))
    assert viewers.save(project.id, key) is False
    assert announcements == [("This file cannot be saved. The file is read-only.", True)]
    assert errors == [("This file cannot be saved", "The file is read-only.")]


def test_a_save_conflict_can_reload_instead(tmp_path, monkeypatch):
    viewers, project, key, tab = _open_viewer(tmp_path)
    _type(tab)
    with open(key, "w", encoding="utf-8") as handle:
        handle.write("changed elsewhere\n")
    monkeypatch.setattr(dialogs, "ask_conflict", lambda *a, **k: "reload")

    assert viewers.save(project.id, key) is True
    _pump(300)

    assert tab.text() == "changed elsewhere\n"
    assert open(key, encoding="utf-8").read() == "changed elsewhere\n"


def test_save_as_moves_the_tab_to_the_new_path(tmp_path, monkeypatch):
    """Regression: the tab stayed keyed by the old path after Save As."""
    viewers, project, key, tab = _open_viewer(tmp_path)
    destination = tmp_path / "project" / "copy.txt"
    monkeypatch.setattr(dialogs, "ask_save_path", lambda *a, **k: str(destination))
    _type(tab)

    assert viewers.save_as(project.id, key) is True

    new_key = os.path.abspath(str(destination))
    assert viewers.workspace.tab_for_viewer(project.id, key) is None, (
        "the old path must no longer be registered to the tab"
    )
    assert viewers.workspace.tab_for_viewer(project.id, new_key) is not None
    assert destination.read_text(encoding="utf-8") == "hello\nmore\n"


def test_reopening_the_original_file_after_save_as_opens_a_new_tab(tmp_path, monkeypatch):
    viewers, project, key, tab = _open_viewer(tmp_path)
    destination = tmp_path / "project" / "copy.txt"
    monkeypatch.setattr(dialogs, "ask_save_path", lambda *a, **k: str(destination))
    _type(tab)
    viewers.save_as(project.id, key)
    viewers.open_file(key)

    fresh = viewers.workspace.tab_for_viewer(project.id, key)
    assert fresh is not None
    assert fresh is not tab
    assert fresh.text() == "hello\n"
