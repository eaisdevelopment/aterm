import os
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest

from gui_helpers import make_viewer_controller
from monitor_probe import REASON, host_delivers_monitor_events
from gi.repository import GLib, Gtk

from aterm.model import AppState, Group, Project, Terminal
from aterm.terminal import TerminalTab
from aterm.viewer import SaveConflictError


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


def _project_layout(tmp_path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    project = Project(id="p_1", name="One", path=str(project_dir))
    other = Project(id="p_2", name="Two", path=str(tmp_path / "other"))
    (tmp_path / "other").mkdir()
    state = AppState(
        groups=[Group(id="g_1", name="A", projects=[project, other])],
        selected_project_id=project.id,
    )
    return state, project


def test_opening_a_file_creates_a_viewer_and_deduplicates(tmp_path):
    state, project = _project_layout(tmp_path)
    viewers = make_viewer_controller(state)
    path = os.path.join(project.path, "readme.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("hello")

    viewers.open_file(path)

    viewer = viewers.workspace.tab_for_viewer(project.id, os.path.abspath(path))
    assert viewer is not None
    assert viewer.text() == "hello"
    assert viewers.workspace.notebook_for(project.id).get_n_pages() == 1

    viewers.open_file(path)
    assert viewers.workspace.notebook_for(project.id).get_n_pages() == 1


@monitor_gate
def test_viewer_reloads_after_an_external_change(tmp_path):
    state, project = _project_layout(tmp_path)
    viewers = make_viewer_controller(state)
    path = os.path.join(project.path, "readme.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("one")

    viewers.open_file(path)
    viewer = viewers.workspace.tab_for_viewer(project.id, os.path.abspath(path))

    with open(path, "w", encoding="utf-8") as handle:
        handle.write("two")
    _pump(700)
    assert viewer.text() == "two"


def test_binary_file_opens_an_error_tab_without_crashing(tmp_path):
    state, project = _project_layout(tmp_path)
    viewers = make_viewer_controller(state)
    path = os.path.join(project.path, "binary.bin")
    with open(path, "wb") as handle:
        handle.write(b"a\x00b")

    viewers.open_file(path)

    viewer = viewers.workspace.tab_for_viewer(project.id, os.path.abspath(path))
    assert viewer is not None
    assert viewer.text() == ""
    assert viewer.status_label.get_text()


def test_closing_a_viewer_stops_monitoring_and_keeps_terminals(tmp_path):
    state, project = _project_layout(tmp_path)
    viewers = make_viewer_controller(state)
    path = os.path.join(project.path, "readme.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("one")

    terminal = Terminal("t_keep", "Keeps running")
    project.terminals.append(terminal)
    terminal_tab = TerminalTab(project, terminal, "/usr/bin/true")
    terminal_tab.show_ended("Fixture terminal")
    viewers.workspace.add_terminal(project, terminal, terminal_tab, on_close=lambda *_args: None)

    viewers.open_file(path)
    key = os.path.abspath(path)
    viewer = viewers.workspace.tab_for_viewer(project.id, key)

    viewers.close(project, key)
    assert viewers.workspace.tab_for_viewer(project.id, key) is None
    count = viewer.reload_count
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("two")
    _pump(500)
    assert viewer.reload_count == count
    assert viewers.workspace.tab_for(project.id, terminal.id) is terminal_tab
    viewers.workspace.reset()
    viewers.workspace.destroy()


class _Future:
    def __init__(self, value):
        self._value = value

    def result(self):
        return self._value


def test_late_file_open_does_not_switch_the_selected_project(tmp_path):
    state, project = _project_layout(tmp_path)
    other = state.groups[0].projects[1]
    pending = []
    viewers = make_viewer_controller(state, submit=lambda *args: pending.append(args))
    key = os.path.join(project.path, "late.txt")
    Path(key).write_text("late content", encoding="utf-8")

    viewers.open_file(key)
    state.selected_project_id = other.id
    viewers.workspace.ensure_project(other)
    viewers.workspace.show_project(other.id)
    read, completed, *args = pending.pop()
    completed(_Future(read()), *args)

    assert viewers.workspace.visible_project_id() == other.id
    assert viewers.workspace.tab_for_viewer(project.id, key) is not None


def test_edit_after_atomic_replacement_between_open_and_monitor_is_a_conflict(tmp_path):
    state, project = _project_layout(tmp_path)
    pending = []
    viewers = make_viewer_controller(state, submit=lambda *args: pending.append(args))
    target = Path(project.path) / "readme.txt"
    target.write_text("disk one", encoding="utf-8")
    key = str(target)
    viewers.open_file(key)
    read, completed, *args = pending.pop()
    snapshot = read()
    previous = target.stat()
    replacement = tmp_path / "replacement"
    replacement.write_text("disk two", encoding="utf-8")
    os.utime(replacement, ns=(previous.st_atime_ns, previous.st_mtime_ns))
    replacement.replace(target)
    completed(_Future(snapshot), *args)
    tab = viewers.workspace.tab_for_viewer(project.id, key)

    try:
        assert tab.text() == "disk one"
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), " my edit")
        with pytest.raises(SaveConflictError):
            tab.save()
        assert target.read_text(encoding="utf-8") == "disk two"
        assert tab.text() == "disk one my edit"
        assert tab.is_dirty()
    finally:
        tab.destroy()


def test_old_file_read_cannot_open_or_unqueue_the_same_file_in_a_new_layout(tmp_path):
    state, project = _project_layout(tmp_path)
    pending = []
    viewers = make_viewer_controller(state, submit=lambda *request: pending.append(request))
    target = Path(project.path) / "readme.txt"
    target.write_text("old read", encoding="utf-8")
    key = str(target)

    try:
        viewers.open_file(key)
        first_read, first_done, *first_args = pending.pop()
        old_snapshot = first_read()
        viewers.clear_pending()
        viewers.workspace.reset()
        replacement = Project(project.id, "Restored project", project.path)
        state.groups[0].projects[0] = replacement
        target.write_text("new read", encoding="utf-8")

        viewers.open_file(key)
        current_read, current_done, *current_args = pending.pop()
        first_done(_Future(old_snapshot), *first_args)

        assert viewers.workspace.tab_for_viewer(project.id, key) is None
        viewers.open_file(key)
        assert not pending, "the old result must not remove the current request"
        current_done(_Future(current_read()), *current_args)

        viewer = viewers.workspace.tab_for_viewer(project.id, key)
        assert viewer.text() == "new read"
        assert viewers.workspace.ensure_project(replacement).project is replacement
    finally:
        viewers.workspace.reset()
        viewers.workspace.destroy()
