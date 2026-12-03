import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest

from gui_helpers import wait_for_listed_file
from monitor_probe import REASON, host_delivers_monitor_events
from gi.repository import GLib, Gtk

from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


def _pump(milliseconds=600):
    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")

# QLT-53: the reload tests need the host to deliver file-monitor events.
monitor_gate = pytest.mark.skipif(
    not host_delivers_monitor_events(), reason=REASON
)


def _app(tmp_path):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    project = Project(id="p_1", name="One", path=str(project_dir))
    other = Project(id="p_2", name="Two", path=str(tmp_path / "other"))
    (tmp_path / "other").mkdir()
    app.state = AppState(
        groups=[Group(id="g_1", name="A", projects=[project, other])]
    )
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    return app, project


def test_opening_a_file_creates_a_viewer_and_deduplicates(tmp_path):
    app, project = _app(tmp_path)
    path = os.path.join(project.path, "readme.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("hello")

    app.on_project_selected(project.id)
    app.on_open_file(path)
    _pump()

    viewer = app.workspace.tab_for_viewer(project.id, os.path.abspath(path))
    assert viewer is not None
    assert viewer.text() == "hello"
    assert app.workspace.notebook_for(project.id).get_n_pages() == 1

    app.on_open_file(path)
    _pump(300)
    assert app.workspace.notebook_for(project.id).get_n_pages() == 1


@monitor_gate
def test_viewer_reloads_after_an_external_change(tmp_path):
    app, project = _app(tmp_path)
    path = os.path.join(project.path, "readme.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("one")

    app.on_project_selected(project.id)
    app.on_open_file(path)
    _pump()
    viewer = app.workspace.tab_for_viewer(project.id, os.path.abspath(path))

    with open(path, "w", encoding="utf-8") as handle:
        handle.write("two")
    _pump(700)
    assert viewer.text() == "two"


def test_binary_file_opens_an_error_tab_without_crashing(tmp_path):
    app, project = _app(tmp_path)
    path = os.path.join(project.path, "binary.bin")
    with open(path, "wb") as handle:
        handle.write(b"a\x00b")

    app.on_project_selected(project.id)
    app.on_open_file(path)
    _pump()

    viewer = app.workspace.tab_for_viewer(project.id, os.path.abspath(path))
    assert viewer is not None
    assert viewer.text() == ""
    assert viewer.status_label.get_text()


def test_closing_a_viewer_stops_monitoring_and_keeps_terminals(tmp_path):
    app, project = _app(tmp_path)
    path = os.path.join(project.path, "readme.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("one")

    app.on_project_selected(project.id)
    app.on_open_file(path)
    _pump()
    key = os.path.abspath(path)
    viewer = app.workspace.tab_for_viewer(project.id, key)

    app.close_viewer(project, key)
    assert app.workspace.tab_for_viewer(project.id, key) is None
    count = viewer.reload_count
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("two")
    _pump(500)
    assert viewer.reload_count == count


class _Future:
    def __init__(self, value):
        self._value = value

    def result(self):
        return self._value


def test_late_file_open_does_not_switch_the_selected_project(tmp_path):
    app, project = _app(tmp_path)
    other = app.state.groups[0].projects[1]
    app.on_project_selected(other.id)
    key = os.path.join(project.path, "late.txt")

    app._finish_open_file(_Future("late content"), project, key)

    assert app.workspace.visible_project_id() == other.id
    assert app.workspace.tab_for_viewer(project.id, key) is not None


def test_project_selection_reroots_the_file_tree_and_workspace(tmp_path):
    app, project = _app(tmp_path)

    first = tmp_path / "project" / "first.txt"
    second = tmp_path / "other" / "second.txt"
    first.touch()
    second.touch()

    app.on_project_selected("p_1")
    assert wait_for_listed_file(app, str(first))
    assert app.workspace.visible_project_id() == "p_1"

    app.on_project_selected("p_2")
    assert wait_for_listed_file(app, str(second))
    assert app.workspace.visible_project_id() == "p_2"


def test_refresh_file_tree_reroots_only_with_a_selected_project(tmp_path):
    app, project = _app(tmp_path)
    app.on_project_selected(project.id)
    calls = []
    app.file_tree.set_root = lambda path, project_id=None: calls.append((path, project_id))

    app.refresh_file_tree()
    assert calls == [(project.path, project.id)]

    app.on_project_selected(None)
    calls.clear()
    app.refresh_file_tree()
    assert calls == []


def test_refresh_button_tracks_project_selection(tmp_path):
    app, project = _app(tmp_path)
    app.refresh_files_button = Gtk.Button()

    app.on_project_selected(None)
    assert not app.refresh_files_button.get_sensitive()

    app.on_project_selected(project.id)
    assert app.refresh_files_button.get_sensitive()
