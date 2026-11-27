"""Lazy, on-demand project file tree.

Directory entries are read only when a row is expanded (and re-read on every
expansion). Symbolic links are shown but never followed for directory
expansion. No recursive scan, index, or project-wide monitor exists.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib  # noqa: E402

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

_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="aterm-files")


class FileScanError(Exception):
    """A directory could not be listed."""


@dataclass(frozen=True)
class FileEntry:
    name: str
    path: str
    is_dir: bool
    is_symlink: bool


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
        self._submit = submit or _EXECUTOR.submit
        self._generation = 0
        self._token_counter = 0
        self._root: str | None = None
        self._restoring_expansion = False

        self.store = Gtk.TreeStore(str, str, str, int)
        self.view = Gtk.TreeView(model=self.store)
        self.view.set_headers_visible(False)
        renderer = Gtk.CellRendererText()
        self.view.append_column(Gtk.TreeViewColumn("Files", renderer, text=COL_NAME))
        self.view.get_selection().set_mode(Gtk.SelectionMode.SINGLE)
        self.view.connect("row-expanded", self._on_row_expanded)
        self.view.connect("row-activated", self._on_row_activated)
        # A single click on a folder expands it; waiting for a double-click is
        # unreliable for users and for slow double-click settings.
        self.view.connect("button-press-event", self._on_button_press)

        self.add(self.view)
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.show_all()

    def set_root(self, path: str | None) -> None:
        self._generation += 1
        self._root = path
        self.store.clear()
        if not path:
            return
        self.store.append(None, ["Loading…", "", KIND_LOADING, 0])
        self._submit_scan(self._generation, path, None, None)

    def _submit_scan(
        self,
        generation: int,
        path: str,
        parent_path: str | None,
        token: int | None,
    ) -> None:
        future = self._submit(lambda: scan_directory(path))
        future.add_done_callback(
            lambda completed: GLib.idle_add(
                self._apply_scan,
                generation,
                path,
                parent_path,
                token,
                completed,
            )
        )

    def _apply_scan(
        self,
        generation: int,
        path: str,
        parent_path: str | None,
        token: int | None,
        future,
    ) -> bool:
        if generation != self._generation:
            return False

        parent_iter = None
        if parent_path is not None:
            parent_iter = self._find_iter(parent_path)
            if parent_iter is None:
                return False
            if (
                token is not None
                and self.store.get_value(parent_iter, COL_TOKEN) != token
            ):
                return False

        try:
            entries = future.result()
        except Exception as exc:  # noqa: BLE001
            if parent_iter is None:
                self.store.clear()
            else:
                self._clear_children(parent_iter)
            self.store.append(
                parent_iter, [f"⚠ {exc}", "", KIND_ERROR, 0]
            )
            return False

        if parent_iter is None:
            self.store.clear()
        else:
            node_path = self.store.get_path(parent_iter)
            was_expanded = self.view.row_expanded(node_path)
            self._clear_children(parent_iter)
            self._populate(parent_iter, entries)
            if was_expanded and self.store.iter_n_children(parent_iter):
                self._restoring_expansion = True
                try:
                    self.view.expand_row(node_path, False)
                finally:
                    self._restoring_expansion = False
            return False
        self._populate(parent_iter, entries)
        return False

    def _populate(self, parent_iter, entries: list[FileEntry]) -> None:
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

    def _on_row_expanded(self, view, model_iter, path) -> None:
        if self._restoring_expansion:
            return
        if self.store.get_value(model_iter, COL_KIND) != KIND_DIR:
            return
        node_path = self.store.get_value(model_iter, COL_PATH)
        self._token_counter += 1
        token = self._token_counter
        self.store.set_value(model_iter, COL_TOKEN, token)
        # Keep the existing placeholder/children while the scan runs. Removing
        # them inside row-expanded makes GTK collapse the row immediately.
        self._submit_scan(self._generation, node_path, node_path, token)

    def _expand_directory(self, path) -> None:
        if not self.view.row_expanded(path):
            self.view.expand_row(path, False)

    def _on_button_press(self, view, event) -> bool:
        if event.button != 1:
            return False
        info = view.get_path_at_pos(int(event.x), int(event.y))
        if info is None:
            return False
        path = info[0]
        model_iter = self.store.get_iter(path)
        if self.store.get_value(model_iter, COL_KIND) == KIND_DIR:
            self._expand_directory(path)
        return False

    def _on_row_activated(self, view, path, column) -> None:
        model_iter = self.store.get_iter(path)
        kind = self.store.get_value(model_iter, COL_KIND)
        node_path = self.store.get_value(model_iter, COL_PATH)
        if kind in (KIND_FILE, KIND_SYMLINK):
            self._on_open_file(node_path)
        elif kind == KIND_DIR:
            self._expand_directory(path)

    def _clear_children(self, model_iter) -> None:
        while True:
            child = self.store.iter_children(model_iter)
            if child is None:
                break
            self.store.remove(child)

    def _find_iter(self, path: str):
        def walk(parent):
            model_iter = self.store.iter_children(parent)
            while model_iter is not None:
                if self.store.get_value(model_iter, COL_PATH) == path:
                    return model_iter
                found = walk(model_iter)
                if found is not None:
                    return found
                model_iter = self.store.iter_next(model_iter)
            return None

        return walk(None)
