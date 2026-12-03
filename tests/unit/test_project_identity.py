"""Project identity is checked on the file executor and displayed in the tree."""

from concurrent.futures import ThreadPoolExecutor
from threading import current_thread
from unittest.mock import Mock

import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import GLib, Gtk

from aterm import dialogs, layout_editor
from aterm.config import load_config, save_config
from aterm.model import AppState, Group, Project, project_path_context
from aterm.navigator import COL_NAME, Navigator
from aterm.state import StateStore


_initialized = Gtk.init_check()
_display_available = _initialized[0] if isinstance(_initialized, tuple) else _initialized
requires_display = pytest.mark.skipif(not _display_available, reason="no display available")


@pytest.fixture
def project_layout(tmp_path, monkeypatch):
    config_path = tmp_path / "aterm" / "config.json"
    path = tmp_path / "backend" / "api"
    path.mkdir(parents=True)
    project = Project(id="p_1", name="api", path=str(path))
    store = StateStore(AppState([Group(id="g_1", name="Work", projects=[project])]))
    save_config(config_path, store.layout)
    errors = []
    pending = []
    monkeypatch.setattr(dialogs, "show_error", lambda _parent, *args: errors.append(args))
    editor = layout_editor.LayoutEditor(
        store,
        Mock(),
        Mock(),
        persist=lambda layout: save_config(config_path, layout),
        window=lambda: None,
        closing=lambda: False,
        submit=lambda *args: pending.append(args),
    )
    return editor, store, config_path, path, pending, errors


def _finish(request) -> None:
    work, done, *args = request
    with ThreadPoolExecutor(max_workers=1) as worker:
        done(worker.submit(work), *args)


@pytest.mark.parametrize("symlink", [False, True])
def test_existing_directory_is_refused_with_the_project_name(
    tmp_path, project_layout, symlink,
):
    editor, _store, config_path, path, pending, errors = project_layout
    candidate = path
    if symlink:
        candidate = tmp_path / "alias"
        candidate.symlink_to(path, target_is_directory=True)

    assert editor.add_project_path(str(candidate))
    _finish(pending.pop())

    assert [project.id for project in load_config(config_path).groups[0].projects] == ["p_1"]
    assert errors[0][0] == "Project already added"
    assert str(path) in errors[0][1]
    assert "'api'" in errors[0][1] and "'Work'" in errors[0][1]


def test_directory_and_realpath_checks_run_on_the_file_worker(project_layout, monkeypatch):
    editor, _store, _config_path, path, pending, _errors = project_layout
    calling_thread = current_thread()
    calls = []

    def watch(method, label):
        def observed(value, *args, **kwargs):
            if value == str(path):
                calls.append((label, current_thread()))
            return method(value, *args, **kwargs)
        return observed

    for method in ("isdir", "realpath"):
        original = getattr(layout_editor.os.path, method)
        monkeypatch.setattr(layout_editor.os.path, method, watch(original, method))

    assert editor.add_project_path(str(path))
    assert calls == []
    _finish(pending.pop())

    assert {label for label, _thread in calls} == {"isdir", "realpath"}
    assert all(thread is not calling_thread for _label, thread in calls)


def test_simultaneous_adds_of_two_aliases_persist_once(tmp_path, project_layout):
    editor, _store, config_path, _path, pending, errors = project_layout
    target = tmp_path / "directory"
    target.mkdir()
    links = (tmp_path / "alias1", tmp_path / "alias2")
    for link in links:
        link.symlink_to(target, target_is_directory=True)
        assert editor.add_project_path(str(link))

    completed = []
    with ThreadPoolExecutor(max_workers=1) as worker:
        for work, done, *args in pending:
            future = worker.submit(work)
            assert future.result() is None
            completed.append((future, done, args))
    pending.clear()
    for future, done, args in completed:
        done(future, *args)

    assert len(pending) == 1
    _finish(pending.pop())
    stored = load_config(config_path).groups[0].projects
    assert [project.path for project in stored[1:]] == [str(links[0])]
    assert errors[0][0] == "Project already added"


def test_a_missing_directory_is_reported_and_never_persisted(tmp_path, project_layout):
    editor, _store, config_path, _path, pending, errors = project_layout
    missing = tmp_path / "missing"
    original = config_path.read_bytes()

    assert editor.add_project_path(str(missing))
    _finish(pending.pop())

    assert errors[0][0] == "Directory unavailable"
    assert str(missing) in errors[0][1]
    assert config_path.read_bytes() == original


def test_a_result_from_a_previous_layout_is_discarded(tmp_path, project_layout):
    editor, store, _config_path, _path, pending, errors = project_layout
    new = tmp_path / "new"
    new.mkdir()
    assert editor.add_project_path(str(new))

    store.bump_generation()
    store.replace_layout(AppState())
    _finish(pending.pop())

    assert not store.layout.groups
    assert pending == []
    assert errors == []


@pytest.fixture
def navigator():
    widget = Navigator(lambda _project_id: None)
    try:
        yield widget
    finally:
        widget.destroy()


@requires_display
def test_same_name_rows_show_distinct_parent_directories(tmp_path, project_layout, navigator):
    _, store, _, _, _, _ = project_layout
    other = Project(id="p_2", name="api", path=str(tmp_path / "gateway" / "api"))
    store.layout.groups[0].projects.append(other)

    navigator.load(store.layout)

    labels = [row[COL_NAME] for row in navigator.store[0].iterchildren()]
    assert labels == ["api — backend", "api — gateway"]
    other.path = str(tmp_path / "clients" / "backend" / "api")
    contexts = project_path_context(store.layout)
    assert contexts == {"p_1": store.layout.groups[0].projects[0].path, "p_2": other.path}


@requires_display
def test_tooltip_escapes_the_absolute_project_path(project_layout, navigator):
    _, store, _, _, _, _ = project_layout
    project = store.layout.groups[0].projects[0]
    project.path = "/tmp/Research & <Dev>/api"
    navigator.load(store.layout)
    row = navigator.store.get_iter("0:0")
    tree_path = navigator.store.get_path(row)

    class View:
        def get_tooltip_context(self, x, y, _keyboard_tip):
            return True, x, y, navigator.store, tree_path, row

        def set_tooltip_row(self, _tooltip, path):
            assert path == tree_path

    class Tooltip:
        def set_markup(self, markup):
            self.markup = markup

    tooltip = Tooltip()
    assert navigator._on_project_tooltip(View(), 0, 0, False, tooltip)
    assert tooltip.markup == GLib.markup_escape_text(project.path)
