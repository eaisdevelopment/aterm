"""Lazy, on-demand project file tree.

Directory entries are read only when a row is expanded (and re-read on every
expansion). Symbolic links are shown but never followed for directory
expansion. No recursive scan, index, or project-wide monitor exists.
"""

from __future__ import annotations

import os
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, TypeVar

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from aterm import clipboard, dialogs, tabmenu  # noqa: E402
from aterm.file_operations import copy_into, create_child  # noqa: E402
from aterm.ui_style import palette, role  # noqa: E402

COL_NAME = 0
COL_PATH = 1
COL_KIND = 2
COL_TOKEN = 3

KIND_DIR = "dir"
KIND_FILE = "file"
KIND_SYMLINK = "symlink"
KIND_ERROR = "error"
KIND_LOADING = "loading"
KIND_PLACEHOLDER = "placeholder"
KIND_MORE = "more"

DIRECTORY_ROW_LIMIT = 2_000
ROWS_PER_BATCH = 500
# A directory can add a placeholder row. Reserve one row for the cap notice.
ENTRIES_PER_BATCH = (ROWS_PER_BATCH - 1) // 2

_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="aterm-files")
T = TypeVar("T")


def submit_file_task(work: Callable[[], T]) -> Future[T]:
    """Run a filesystem task away from GTK and the tmux executor."""
    return _EXECUTOR.submit(work)


class FileScanError(Exception):
    """A directory could not be listed."""


@dataclass(frozen=True)
class FileEntry:
    name: str
    path: str
    is_dir: bool
    is_symlink: bool


@dataclass(frozen=True)
class _TreePosition:
    selected: str | None
    top_row: str | None
    top_y: int
    horizontal: float
    vertical: float


@dataclass
class _TreeState:
    expanded: set[str]
    show_all: set[str]
    position: _TreePosition


@dataclass
class _Restoration:
    state: _TreeState
    scans: int = 0
    selected: Gtk.TreeRowReference | None = None
    top_row: Gtk.TreeRowReference | None = None
    restore_position: bool = True


def scan_directory(path: str) -> list[FileEntry]:
    """List one directory: directories first, then files, case-insensitive."""
    try:
        with os.scandir(path) as entries:
            result: list[FileEntry] = []
            for entry in entries:
                try:
                    is_symlink = entry.is_symlink()
                    is_dir = entry.is_dir(follow_symlinks=False) and not is_symlink
                except OSError:
                    continue
                result.append(
                    FileEntry(
                        name=entry.name,
                        path=os.path.join(path, entry.name),
                        is_dir=is_dir,
                        is_symlink=is_symlink,
                    )
                )
    except OSError as exc:
        raise FileScanError(f"{path}: {exc.strerror or exc}") from exc
    result.sort(key=lambda item: (not item.is_dir, item.name.lower()))
    return result


class FileTree(Gtk.ScrolledWindow):
    def __init__(
        self,
        on_open_file: Callable[[str], object],
        submit: Callable[[Callable[[], object]], object] | None = None,
    ) -> None:
        super().__init__()
        self._on_open_file = on_open_file
        self._submit = submit or submit_file_task
        self._generation = 0
        self._token_counter = 0
        self._restoring_expansion = False
        self._root: tuple[str | None, str] | None = None
        self._states: dict[tuple[str | None, str], _TreeState] = {}
        self._restoration: _Restoration | None = None
        self._show_all: set[str] = set()
        self._copy_source: str | None = None
        self._write_pending = False
        self._write_cancel = threading.Event()
        self._closed = False
        self.connect("destroy", self._on_destroy)

        self.store = Gtk.TreeStore(str, str, str, int)
        self.view = Gtk.TreeView(model=self.store)
        role(self.view, "list")
        self.view.set_headers_visible(False)
        renderer = Gtk.CellRendererText()
        column = Gtk.TreeViewColumn("Files", renderer, text=COL_NAME)
        column.set_cell_data_func(renderer, self._render_name)
        self.view.append_column(column)
        self.view.get_selection().set_mode(Gtk.SelectionMode.SINGLE)
        self.view.connect("row-expanded", self._on_row_expanded)
        self.view.connect("row-collapsed", self._on_row_collapsed)
        self.view.connect("row-activated", self._on_row_activated)
        # A single click on a folder expands it; waiting for a double-click is
        # unreliable for users and for slow double-click settings.
        self.view.connect("button-press-event", self._on_button_press)
        self.view.connect("move-cursor", self._on_position_input)
        self.connect("scroll-event", self._on_position_input)
        for scrollbar in (self.get_vscrollbar(), self.get_hscrollbar()):
            scrollbar.connect("button-press-event", self._on_position_input)

        self.add(self.view)
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.show_all()

    def _render_name(self, _column, renderer, model, row, _data) -> None:
        colors = palette(self.view)
        selected = self.view.get_selection().iter_is_selected(row)
        folder = model.get_value(row, COL_KIND) == KIND_DIR
        renderer.set_property("weight", 600 if folder else 400)
        renderer.set_property("foreground-set", bool(colors and folder and not selected))
        if colors and folder and not selected:
            renderer.set_property("foreground", colors.heading)

    def set_root(self, path: str | None, project_id: str | None = None) -> None:
        """Rebuild the tree, retaining view state for the previous project."""
        if self._root is not None:
            self._states[self._root] = self._capture_state()
        self._generation += 1
        self._root = (project_id, path) if path else None
        saved = self._states.pop(self._root, None) if self._root is not None else None
        self._restoration = _Restoration(saved) if saved is not None else None
        self._show_all = saved.show_all if saved is not None else set()
        self.store.clear()
        if not path:
            return
        self.store.append(None, ["Loading…", "", KIND_LOADING, 0])
        self._submit_scan(
            self._generation, path, None, None, show_all=path in self._show_all
        )

    def _capture_state(self) -> _TreeState:
        expanded = set()

        def remember(_view: Gtk.TreeView, row: Gtk.TreePath) -> None:
            model_iter = self.store.get_iter(row)
            if self.store.get_value(model_iter, COL_KIND) == KIND_DIR:
                expanded.add(self.store.get_value(model_iter, COL_PATH))

        self.view.map_expanded_rows(remember)
        restore = self._restoration
        if restore is not None:
            # A fast switch can leave before all remembered rows were listed.
            expanded.update(restore.state.expanded)
            if restore.restore_position:
                return _TreeState(expanded, self._show_all, restore.state.position)

        _, selected = self.view.get_selection().get_selected()
        visible_range = self.view.get_visible_range()
        top_row = visible_range[0] if visible_range else None
        top = self.store.get_iter(top_row) if top_row is not None else None
        position = _TreePosition(
            self._entry_path(selected),
            self._entry_path(top),
            self.view.get_background_area(top_row).y if top_row is not None else 0,
            self.get_hadjustment().get_value(),
            self.get_vadjustment().get_value(),
        )
        return _TreeState(expanded, self._show_all, position)

    def _entry_path(self, model_iter: Gtk.TreeIter | None) -> str | None:
        if model_iter is None:
            return None
        if self.store.get_value(model_iter, COL_KIND) in (KIND_DIR, KIND_FILE, KIND_SYMLINK):
            return self.store.get_value(model_iter, COL_PATH)
        return None

    def _on_destroy(self, _widget) -> None:
        self._closed = True
        self._write_cancel.set()
        self._generation += 1
        self._restoration = None

    def _submit_scan(
        self,
        generation: int,
        path: str,
        parent: Gtk.TreeRowReference | None,
        token: int | None,
        *,
        show_all: bool = False,
    ) -> None:
        if self._restoration is not None:
            self._restoration.scans += 1
        future = self._submit(lambda: scan_directory(path))
        future.add_done_callback(
            lambda completed: GLib.idle_add(
                self._apply_scan, generation, path, parent, token, show_all, completed
            )
        )

    def _current_parent(
        self, parent: Gtk.TreeRowReference | None, token: int | None
    ) -> Gtk.TreeIter | None:
        if parent is None or (path := parent.get_path()) is None:
            return None
        model_iter = self.store.get_iter(path)
        if self.store.get_value(model_iter, COL_TOKEN) == token:
            return model_iter
        return None

    def _apply_scan(
        self,
        generation: int,
        path: str,
        parent: Gtk.TreeRowReference | None,
        token: int | None,
        show_all: bool,
        future,
    ) -> bool:
        if generation != self._generation:
            return GLib.SOURCE_REMOVE
        parent_iter = self._current_parent(parent, token)
        if parent is not None and parent_iter is None:
            self._scan_finished()
            return GLib.SOURCE_REMOVE

        node_path = self.store.get_path(parent_iter) if parent_iter is not None else None
        was_expanded = node_path is not None and self.view.row_expanded(node_path)
        if parent_iter is None:
            self.store.clear()
        else:
            self._restoring_expansion = True
            try:
                self._clear_children(parent_iter)
            finally:
                self._restoring_expansion = False

        try:
            entries = future.result()
        except Exception as exc:  # noqa: BLE001
            self.store.append(parent_iter, [f"⚠ {exc}", "", KIND_ERROR, 0])
            self._restore_expansion(node_path, was_expanded)
            self._scan_finished()
            return GLib.SOURCE_REMOVE

        limit = len(entries) if show_all else min(len(entries), DIRECTORY_ROW_LIMIT)
        position = 0

        def fill() -> bool:
            nonlocal position
            if generation != self._generation:
                return GLib.SOURCE_REMOVE
            current_parent = self._current_parent(parent, token)
            if parent is not None and current_parent is None:
                self._scan_finished()
                return GLib.SOURCE_REMOVE
            end = min(position + ENTRIES_PER_BATCH, limit)
            rows = self._populate(current_parent, entries[position:end])
            if position == 0:
                self._restore_expansion(node_path, was_expanded)
            if self._restoration is not None:
                for child, entry_path, kind in rows:
                    self._restore_row(child, entry_path, kind)
            position = end
            if position < limit:
                return GLib.SOURCE_CONTINUE
            if limit < len(entries):
                self.store.append(current_parent, [
                    f"{len(entries) - limit:,} more (show all)", path, KIND_MORE, 0
                ])
            self._scan_finished()
            return GLib.SOURCE_REMOVE

        if fill():
            GLib.idle_add(fill)
        return GLib.SOURCE_REMOVE

    def _scan_finished(self) -> None:
        restore = self._restoration
        if restore is None:
            return
        restore.scans -= 1
        if restore.scans:
            return
        # Restoring a folder can start another scan. Wait for all its rows
        # before placing the cursor and scroll anchor.
        if restore.restore_position:
            if restore.selected is not None and (row := restore.selected.get_path()) is not None:
                self.view.set_cursor(row)
            if restore.top_row is not None and (row := restore.top_row.get_path()) is not None:
                self.view.scroll_to_cell(row, None, True, 0.0, 0.0)
        if self.view.get_realized():
            GLib.idle_add(self._restore_scroll, restore)
        else:
            self._restoration = None

    def _restore_scroll(self, restore: _Restoration) -> bool:
        if restore is not self._restoration or restore.scans:
            return GLib.SOURCE_REMOVE
        self._restoration = None
        if restore.restore_position:
            position = restore.state.position
            vertical = self.get_vadjustment()
            target = position.vertical
            if restore.top_row is not None and (row := restore.top_row.get_path()) is not None:
                # Align the same part of the top row after GTK recomputes its
                # geometry. scroll_to_cell alone can leave a preceding pixel.
                y = self.view.get_background_area(row).y
                target = vertical.get_value() + y - position.top_y
            vertical.set_value(target)
            self.get_hadjustment().set_value(position.horizontal)
        return GLib.SOURCE_REMOVE

    def _restore_expansion(self, node_path: Gtk.TreePath | None, was_expanded: bool) -> None:
        if not was_expanded:
            return
        self._restoring_expansion = True
        try:
            self.view.expand_row(node_path, False)
        finally:
            self._restoring_expansion = False

    def _populate(
        self, parent_iter: Gtk.TreeIter | None, entries: list[FileEntry]
    ) -> list[tuple[Gtk.TreeIter, str, str]]:
        rows = []
        for entry in entries:
            if entry.is_symlink:
                kind = KIND_SYMLINK
            elif entry.is_dir:
                kind = KIND_DIR
            else:
                kind = KIND_FILE
            child = self.store.append(
                parent_iter, [entry.name, entry.path, kind, 0]
            )
            if kind == KIND_DIR:
                self.store.append(
                    child, ["Loading…", "", KIND_PLACEHOLDER, 0]
                )
            if self._restoration is not None:
                rows.append((child, entry.path, kind))
        return rows

    def _restore_row(self, model_iter: Gtk.TreeIter, path: str, kind: str) -> None:
        restore = self._restoration
        expanded = path in restore.state.expanded
        position = restore.state.position
        needs_selection = restore.restore_position and path == position.selected
        anchors_scroll = restore.restore_position and path == position.top_row
        if not (expanded or needs_selection or anchors_scroll):
            return
        row = self.store.get_path(model_iter)
        if needs_selection:
            restore.selected = Gtk.TreeRowReference.new(self.store, row)
        if anchors_scroll:
            restore.top_row = Gtk.TreeRowReference.new(self.store, row)
        if expanded:
            restore.state.expanded.remove(path)
            if kind == KIND_DIR:
                self.view.expand_row(row, False)

    def _on_row_expanded(self, view, model_iter, path) -> None:
        if self._restoring_expansion:
            return
        if self.store.get_value(model_iter, COL_KIND) != KIND_DIR:
            return
        self._scan_child(model_iter)

    def _on_row_collapsed(self, _view, model_iter, _row) -> None:
        if self._restoration is None or self._restoring_expansion:
            return
        path = self.store.get_value(model_iter, COL_PATH)
        expanded = self._restoration.state.expanded
        expanded.difference_update(
            child for child in tuple(expanded) if child.startswith(path + os.sep)
        )

    def _scan_child(self, model_iter: Gtk.TreeIter) -> None:
        node_path = self.store.get_value(model_iter, COL_PATH)
        self._token_counter += 1
        token = self._token_counter
        self.store.set_value(model_iter, COL_TOKEN, token)
        parent = Gtk.TreeRowReference.new(self.store, self.store.get_path(model_iter))
        # Keep the placeholder and previous children until the scan returns.
        self._submit_scan(
            self._generation, node_path, parent, token, show_all=node_path in self._show_all
        )

    def _expand_directory(self, path) -> None:
        if not self.view.row_expanded(path):
            self.view.expand_row(path, False)

    def _on_button_press(self, view, event) -> bool:
        if event.button != Gdk.BUTTON_SECONDARY:
            self._on_position_input(view, event)
        if event.button not in (Gdk.BUTTON_PRIMARY, Gdk.BUTTON_SECONDARY):
            return False
        info = view.get_path_at_pos(int(event.x), int(event.y))
        if info is None:
            if event.button == Gdk.BUTTON_SECONDARY and self._root is not None:
                self._show_path_menu(self._root[1], self._root[1], event, kind=KIND_DIR)
                return True
            return False
        row = info[0]
        model_iter = self.store.get_iter(row)
        if event.button == Gdk.BUTTON_SECONDARY:
            path = self._entry_path(model_iter)
            if path is None or self._root is None:
                return False
            self._show_path_menu(path, self._root[1], event,
                                 kind=self.store.get_value(model_iter, COL_KIND))
            return True
        if self.store.get_value(model_iter, COL_KIND) == KIND_DIR:
            self._expand_directory(row)
        return False

    def _show_path_menu(self, path: str, project_root: str, event, *, kind: str | None = None) -> None:
        """Copy paths from the clicked row, independent of the tree selection."""
        def copy_path(_item, action_id: str) -> None:
            if (value := tabmenu.copy_path_value(action_id, path, project_root)) is not None:
                clipboard.copy_text(value)

        menu = Gtk.Menu()
        menu.attach_to_widget(self.view, None)
        menu.connect("selection-done", lambda widget: widget.destroy())
        # A file operation uses its own local selection, never terminal clipboard data.
        copy_item = Gtk.MenuItem(label="Copy")
        copy_item.set_sensitive(not self._write_pending)
        copy_item.connect("activate", lambda *_: setattr(self, "_copy_source", path))
        menu.append(copy_item)
        if kind == KIND_DIR:
            paste = Gtk.MenuItem(label="Paste")
            paste.set_sensitive(bool(self._copy_source) and not self._write_pending)
            paste.set_tooltip_text("Copy up to 100,000 entries / 16 GiB / 5 minutes. Links and special files are refused.")
            paste.connect("activate", lambda *_: self._paste_into(path))
            menu.append(paste)
            for title, folder in (("Add new folder", True), ("Add new file", False)):
                create = Gtk.MenuItem(label=title)
                create.set_sensitive(not self._write_pending)
                create.connect("activate", lambda _item, directory=path, folder=folder:
                               self._create_child(directory, folder))
                menu.append(create)
        menu.append(Gtk.SeparatorMenuItem())
        for action in tabmenu.copy_path_actions():
            item = Gtk.MenuItem(label=action.label)
            item.connect("activate", copy_path, action.id)
            menu.append(item)
        from aterm.ui_style import style_menu
        style_menu(menu, self.view)
        menu.show_all()
        menu.popup_at_pointer(event)

    def _create_child(self, directory: str, folder: bool) -> None:
        if self._closed or self._write_pending:
            return
        parent = self.get_toplevel()
        name = dialogs.ask_display_name(parent, "Add new folder" if folder else "Add new file", strip=False)
        if name is not None and not self._closed:
            self._run_write(lambda: create_child(directory, name, folder=folder))

    def _paste_into(self, directory: str) -> None:
        source = self._copy_source
        if source is not None and not self._closed and not self._write_pending:
            self._run_write(lambda: copy_into(source, directory, self._write_cancel))

    def _run_write(self, work: Callable[[], str]) -> None:
        if self._write_pending or self._closed:
            return
        self._write_pending = True
        self._write_cancel.clear()
        root = self._root
        try:
            future = self._submit(work)
            future.add_done_callback(lambda done: GLib.idle_add(self._finish_write, root, done))
        except Exception as error:
            self._write_pending = False
            dialogs.show_error(self.get_toplevel(), "File operation failed", str(error))

    def _finish_write(self, root, future: Future) -> bool:
        self._write_pending = False
        if self._closed:
            return GLib.SOURCE_REMOVE
        try:
            future.result()
        except Exception as error:
            dialogs.show_error(self.get_toplevel(), "File operation failed", str(error))
            return GLib.SOURCE_REMOVE
        if root == self._root and root is not None:
            self.set_root(root[1], root[0])
        return GLib.SOURCE_REMOVE

    def _on_position_input(self, _widget, *_args) -> bool:
        if self._restoration is not None:
            self._restoration.restore_position = False
        return False

    def _on_row_activated(self, view, path, column) -> None:
        model_iter = self.store.get_iter(path)
        kind = self.store.get_value(model_iter, COL_KIND)
        node_path = self.store.get_value(model_iter, COL_PATH)
        if kind in (KIND_FILE, KIND_SYMLINK):
            self._on_open_file(node_path)
        elif kind == KIND_DIR:
            self._expand_directory(path)
        elif kind == KIND_MORE:
            self._show_all.add(node_path)
            parent = self.store.iter_parent(model_iter)
            if parent is None:
                if self._root is not None:
                    self.set_root(node_path, self._root[0])
            else:
                self._scan_child(parent)

    def _clear_children(self, model_iter) -> None:
        while True:
            child = self.store.iter_children(model_iter)
            if child is None:
                break
            self.store.remove(child)
