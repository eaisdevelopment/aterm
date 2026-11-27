import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

from aterm.files import FileTree, FileScanError, scan_directory


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


class ImmediateFuture:
    def __init__(self, result=None, error=None):
        self._result = result
        self._error = error

    def add_done_callback(self, callback):
        callback(self)

    def result(self):
        if self._error is not None:
            raise self._error
        return self._result


def _submit(function):
    try:
        return ImmediateFuture(function())
    except Exception as exc:  # noqa: BLE001
        return ImmediateFuture(error=exc)


def _pump():
    while Gtk.events_pending():
        Gtk.main_iteration()


def _find_iter(tree, path):
    def walk(parent):
        model_iter = tree.store.iter_children(parent)
        while model_iter is not None:
            if tree.store.get_value(model_iter, 1) == path:
                return model_iter
            found = walk(model_iter)
            if found is not None:
                return found
            model_iter = tree.store.iter_next(model_iter)
        return None

    return walk(None)


def _child_names(tree, parent=None):
    names = []
    model_iter = tree.store.iter_children(parent)
    while model_iter is not None:
        names.append(tree.store.get_value(model_iter, 0))
        model_iter = tree.store.iter_next(model_iter)
    return names


def test_scan_sorts_directories_first_and_does_not_follow_symlink_dirs(tmp_path):
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    (tmp_path / "a").mkdir()
    (tmp_path / "c").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "a", target_is_directory=True)

    entries = scan_directory(str(tmp_path))

    assert [entry.name for entry in entries] == ["a", "c", "b.txt", "link"]
    assert entries[-1].is_symlink is True
    assert entries[-1].is_dir is False


def test_scan_missing_directory_raises_a_readable_error(tmp_path):
    with pytest.raises(FileScanError) as excinfo:
        scan_directory(str(tmp_path / "missing"))
    assert "missing" in str(excinfo.value)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def test_tree_loads_root_entries_on_demand(tmp_path):
    (tmp_path / "dir").mkdir()
    (tmp_path / "file.txt").write_text("x", encoding="utf-8")
    tree = FileTree(lambda path: None, submit=_submit)

    tree.set_root(str(tmp_path))
    _pump()

    assert _child_names(tree) == ["dir", "file.txt"]


def test_expanding_a_directory_rereads_it_every_time(tmp_path):
    target = tmp_path / "dir"
    target.mkdir()
    (target / "first.txt").write_text("1", encoding="utf-8")
    tree = FileTree(lambda path: None, submit=_submit)
    tree.set_root(str(tmp_path))
    _pump()

    model_iter = _find_iter(tree, str(target))
    tree.view.expand_row(tree.store.get_path(model_iter), False)
    _pump()
    assert _child_names(tree, model_iter) == ["first.txt"]

    (target / "second.txt").write_text("2", encoding="utf-8")
    tree.view.collapse_row(tree.store.get_path(model_iter))
    tree.view.expand_row(tree.store.get_path(model_iter), False)
    _pump()
    assert _child_names(tree, model_iter) == ["first.txt", "second.txt"]


def test_symlinked_directory_is_not_expandable(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (real / "inside.txt").write_text("x", encoding="utf-8")
    (tmp_path / "link").symlink_to(real, target_is_directory=True)
    tree = FileTree(lambda path: None, submit=_submit)
    tree.set_root(str(tmp_path))
    _pump()

    model_iter = _find_iter(tree, str(tmp_path / "link"))
    assert tree.store.iter_has_child(model_iter) is False


def test_activating_a_file_calls_the_opener(tmp_path):
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")
    opened = []
    tree = FileTree(opened.append, submit=_submit)
    tree.set_root(str(tmp_path))
    _pump()

    model_iter = _find_iter(tree, str(file_path))
    tree._on_row_activated(
        tree.view, tree.store.get_path(model_iter), None
    )
    assert opened == [str(file_path)]


def test_root_load_does_not_scan_nested_directories(tmp_path, monkeypatch):
    import aterm.files as files_module

    nested = tmp_path / "a" / "b"
    nested.mkdir(parents=True)
    (nested / "deep.txt").write_text("x", encoding="utf-8")
    calls = []
    real_scan = files_module.scan_directory

    def spy(path):
        calls.append(path)
        return real_scan(path)

    monkeypatch.setattr(files_module, "scan_directory", spy)
    tree = FileTree(lambda path: None, submit=_submit)
    tree.set_root(str(tmp_path))
    _pump()

    assert calls == [str(tmp_path)]


def test_missing_root_shows_an_error_row(tmp_path):
    tree = FileTree(lambda path: None, submit=_submit)
    tree.set_root(str(tmp_path / "missing"))
    _pump()

    names = _child_names(tree)
    assert len(names) == 1
    assert "missing" in names[0]


def test_activating_a_directory_expands_and_never_collapses(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "file.txt").write_text("x", encoding="utf-8")
    tree = FileTree(lambda path: None, submit=_submit)
    tree.set_root(str(tmp_path))
    _pump()

    model_iter = tree.store.iter_children(None)
    while tree.store.get_value(model_iter, 0) != "sub":
        model_iter = tree.store.iter_next(model_iter)
    path = tree.store.get_path(model_iter)

    tree._on_row_activated(tree.view, path, None)
    _pump()
    assert tree.view.row_expanded(path)

    tree._on_row_activated(tree.view, path, None)
    assert tree.view.row_expanded(path)
