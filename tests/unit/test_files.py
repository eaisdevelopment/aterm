from collections import deque

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

import pytest
from gi.repository import Gdk, Gtk

from display_marker import needs_display

from aterm import files, tabmenu
from aterm.files import FileEntry, FileTree, FileScanError, scan_directory
from tests.waiting import iterate_gtk, wait_until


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


@needs_display
def test_tree_loads_root_entries_on_demand(tmp_path):
    (tmp_path / "dir").mkdir()
    (tmp_path / "file.txt").write_text("x", encoding="utf-8")
    tree = FileTree(lambda path: None, submit=_submit)

    tree.set_root(str(tmp_path))
    _pump()

    assert _child_names(tree) == ["dir", "file.txt"]


@needs_display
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


@needs_display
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


@needs_display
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


@needs_display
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


@needs_display
def test_refresh_restores_open_folders_and_selection_without_scanning_siblings(
    tmp_path, monkeypatch
):
    root = tmp_path / "project"
    expanded = root / "a" / "b"
    expanded.mkdir(parents=True)
    (expanded / "closed" / "deeper").mkdir(parents=True)
    (root / "c" / "unread").mkdir(parents=True)
    selected = expanded / "selected.txt"
    selected.touch()
    reads = []

    def scan(path):
        reads.append(path)
        return scan_directory(path)

    monkeypatch.setattr(files, "scan_directory", scan)
    tree = FileTree(lambda path: None, submit=_submit)
    tree.set_root(str(root), "first")
    _pump()
    for folder in (expanded.parent, expanded):
        row = tree.store.get_path(_find_iter(tree, str(folder)))
        tree.view.expand_row(row, False)
        _pump()
    tree.view.get_selection().select_iter(_find_iter(tree, str(selected)))

    reads.clear()
    tree.set_root(str(root), "first")
    _pump()

    assert reads == [str(root), str(expanded.parent), str(expanded)]
    assert tree.view.row_expanded(tree.store.get_path(_find_iter(tree, str(expanded))))
    model, selected_iter = tree.view.get_selection().get_selected()
    assert model.get_value(selected_iter, files.COL_PATH) == str(selected)

    # A second project can use the same directory fixture without inheriting
    # the first project's selection or scheduling its child reads.
    reads.clear()
    tree.set_root(str(root), "second")
    _pump()
    assert reads == [str(root)]
    assert tree.view.get_selection().count_selected_rows() == 0

    # Refresh resolves against newly read rows. A deleted selection and a
    # directory replaced with a symlink cannot be resurrected or followed.
    selected.unlink()
    (expanded / "closed" / "deeper").rmdir()
    (expanded / "closed").rmdir()
    expanded.rmdir()
    expanded.symlink_to(root / "c", target_is_directory=True)
    reads.clear()
    tree.set_root(str(root), "first")
    _pump()
    assert reads == [str(root), str(expanded.parent)]
    assert tree.view.get_selection().count_selected_rows() == 0


@needs_display
def test_refresh_restores_the_same_scroll_anchor_after_rows_are_inserted(tmp_path):
    for number in range(80):
        (tmp_path / f"file-{number:02}.txt").touch()
    tree = FileTree(lambda path: None, submit=_submit)
    window = Gtk.Window()
    window.set_default_size(240, 180)
    window.add(tree)
    window.show_all()

    def top_position():
        visible = tree.view.get_visible_range()
        if visible:
            row, _ = visible
            return tree.store[row][files.COL_PATH], tree.view.get_background_area(row).y
        return None

    try:
        tree.set_root(str(tmp_path), "project")
        adjustment = tree.get_vadjustment()
        assert wait_until(
            lambda: tree.view.get_mapped()
            and 0 < adjustment.get_page_size() < adjustment.get_upper()
            and tree.view.get_visible_range() is not None,
            iterate=iterate_gtk,
        )
        row = tree.store.get_path(_find_iter(tree, str(tmp_path / "file-39.txt")))
        tree.view.scroll_to_cell(row, None, True, 0.37, 0.0)

        def has_scrolled_to_row():
            visible = tree.view.get_visible_range()
            if visible is None:
                return False
            first, last = visible
            return first.get_indices()[0] > 0 and first.compare(row) <= 0 <= last.compare(row)

        assert wait_until(has_scrolled_to_row, iterate=iterate_gtk)
        before = top_position()
        assert before is not None
        added = tmp_path / "earlier.txt"
        added.touch()
        tree.set_root(str(tmp_path), "project")
        assert wait_until(
            lambda: _find_iter(tree, str(added)) is not None and top_position() == before,
            iterate=iterate_gtk,
        )
    finally:
        window.destroy()


@needs_display
def test_right_click_copies_the_clicked_file_and_folder_without_opening(tmp_path, monkeypatch):
    selected = tmp_path / "already-selected.txt"
    clicked = tmp_path / "copy me #.txt"
    directory = tmp_path / "my folder"
    selected.touch()
    clicked.touch()
    directory.mkdir()

    opened, copied, menus = [], [], []
    monkeypatch.setattr(files.clipboard, "copy_text", copied.append)
    monkeypatch.setattr(Gtk.Menu, "popup_at_pointer", lambda menu, event: menus.append(menu))
    tree = FileTree(opened.append, submit=_submit)
    tree.set_root(str(tmp_path), "project")
    window = Gtk.Window(default_width=400, default_height=240)
    window.add(tree)
    window.show_all()
    expected_labels = [action.label for action in tabmenu.copy_path_actions()]

    def secondary_click(row):
        area = tree.view.get_cell_area(row, tree.view.get_column(0))
        event = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
        event.window = tree.view.get_bin_window()
        event.set_device(window.get_display().get_default_seat().get_pointer())
        event.button = Gdk.BUTTON_SECONDARY
        event.x = area.x + 10
        event.y = area.y + area.height // 2
        hit = tree.view.get_path_at_pos(int(event.x), int(event.y))
        assert hit is not None and hit[0].compare(row) == 0
        return tree.view.emit("button-press-event", event)

    try:
        _pump()
        selected_iter = _find_iter(tree, str(selected))
        tree.view.get_selection().select_iter(selected_iter)
        for clicked_path in (clicked, directory):
            row = tree.store.get_path(_find_iter(tree, str(clicked_path)))
            for index in range(len(expected_labels)):
                assert secondary_click(row)
                menu = menus.pop()
                items = menu.get_children()
                # WM-02/03 add explicit file operations before the path-copy section.
                operations = (["Copy", "Paste", "Add new folder", "Add new file"]
                              if clicked_path == directory else ["Copy"])
                assert [item.get_label() for item in items] == operations + [""] + expected_labels
                next(item for item in items if item.get_label() == expected_labels[index]).activate()
                menu.destroy()

            assert not tree.view.row_expanded(row)
            model, restored_selection = tree.view.get_selection().get_selected()
            assert model.get_value(restored_selection, files.COL_PATH) == str(selected)
            assert opened == []

        for kind in (files.KIND_LOADING, files.KIND_ERROR, files.KIND_PLACEHOLDER, files.KIND_MORE):
            model_iter = tree.store.append(None, ["Synthetic row", str(tmp_path), kind, 0])
            _pump()
            secondary_click(tree.store.get_path(model_iter))
        assert not menus and not opened
        assert copied == [
            clicked.name, clicked.name, str(clicked), str(tmp_path), clicked.as_uri(),
            directory.name, directory.name, str(directory), str(tmp_path), directory.as_uri(),
        ]
    finally:
        window.destroy()


@needs_display
def test_missing_root_shows_an_error_row(tmp_path):
    tree = FileTree(lambda path: None, submit=_submit)
    tree.set_root(str(tmp_path / "missing"))
    _pump()

    names = _child_names(tree)
    assert len(names) == 1
    assert "missing" in names[0]


@needs_display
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


@pytest.fixture
def file_tree_idle_queue(monkeypatch):
    callbacks = deque()

    def add(callback, *args):
        callbacks.append((callback, args))
        return len(callbacks)

    monkeypatch.setattr(files.GLib, "idle_add", add)
    return callbacks


@needs_display
def test_file_tree_caps_large_directories_and_batches_show_all(
    tmp_path, monkeypatch, file_tree_idle_queue
):
    root = str(tmp_path)
    # Directory placeholders exercise the maximum number of rows per entry.
    entries = [FileEntry(f"dir-{i:04}", f"{root}/dir-{i:04}", True, False) for i in range(10_000)]
    monkeypatch.setattr(files, "scan_directory", lambda _path: entries)
    tree = FileTree(lambda path: None, submit=_submit)
    insertions = []
    tree.store.connect("row-inserted", lambda *_: insertions.append(True))

    def dispatch():
        fills = 0
        while file_tree_idle_queue:
            callback, args = file_tree_idle_queue.popleft()
            insertions.clear()
            if callback(*args):
                file_tree_idle_queue.append((callback, args))
            assert len(insertions) <= files.ROWS_PER_BATCH
            fills += bool(insertions)
        assert fills > 1

    tree.set_root(root)
    dispatch()
    names = _child_names(tree)
    assert names[:files.DIRECTORY_ROW_LIMIT] == [entry.name for entry in entries[:files.DIRECTORY_ROW_LIMIT]]
    assert names[-1] == "8,000 more (show all)"

    more = tree.store.iter_nth_child(None, files.DIRECTORY_ROW_LIMIT)
    tree._on_row_activated(tree.view, tree.store.get_path(more), None)
    dispatch()
    assert _child_names(tree) == [entry.name for entry in entries]


@needs_display
def test_batched_file_tree_fill_stops_when_root_changes(
    tmp_path, monkeypatch, file_tree_idle_queue
):
    old, new = str(tmp_path / "old"), str(tmp_path / "new")
    listings = {
        old: [FileEntry(f"old-{i}", f"{old}/{i}", False, False) for i in range(2_000)],
        new: [FileEntry("current", f"{new}/current", False, False)],
    }
    monkeypatch.setattr(files, "scan_directory", listings.__getitem__)
    tree = FileTree(lambda path: None, submit=_submit)
    tree.set_root(old)
    apply, args = file_tree_idle_queue.popleft()
    apply(*args)
    stale_fill, args = file_tree_idle_queue.popleft()
    assert _child_names(tree)[0] == "old-0"

    tree.set_root(new)
    assert not stale_fill(*args)
    apply, args = file_tree_idle_queue.popleft()
    apply(*args)
    assert _child_names(tree) == ["current"]
    assert not file_tree_idle_queue


@needs_display
def test_switching_during_restore_preserves_unloaded_expansions(
    tmp_path, file_tree_idle_queue
):
    first = tmp_path / "first"
    second = tmp_path / "second"
    nested = first / "a" / "b"
    nested.mkdir(parents=True)
    (nested / "keeps-folder-open").touch()
    second.mkdir()
    tree = FileTree(lambda path: None, submit=_submit)

    def dispatch():
        while file_tree_idle_queue:
            callback, args = file_tree_idle_queue.popleft()
            assert not callback(*args)

    tree.set_root(str(first), "first")
    dispatch()
    for folder in (nested.parent, nested):
        row = tree.store.get_path(_find_iter(tree, str(folder)))
        tree.view.expand_row(row, False)
        dispatch()
    tree.set_root(str(second), "second")
    dispatch()

    tree.set_root(str(first), "first")
    restore_root, args = file_tree_idle_queue.popleft()
    restore_root(*args)  # The first child read is outstanding when leaving.
    tree.set_root(str(second), "second")
    dispatch()
    assert _child_names(tree) == []

    tree.set_root(str(first), "first")
    dispatch()
    row = tree.store.get_path(_find_iter(tree, str(nested)))
    assert tree.view.row_expanded(row)
