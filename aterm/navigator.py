"""Project navigator: groups and their projects in a native tree.

Only project rows can be selected; selecting a group must not desynchronise
the file tree and workspace. All lookups use stable ids, never names or paths.
"""

from __future__ import annotations

import os

from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from aterm.model import AppState  # noqa: E402

COL_KIND = 0
COL_ID = 1
COL_NAME = 2
COL_ICON = 3
COL_PATH = 4

GRID_ICON = "view-grid-symbolic"

KIND_GROUP = "group"
KIND_PROJECT = "project"


class _GridCellRenderer(Gtk.CellRendererPixbuf):
    """A clickable icon cell; GTK renders the icon, we handle the click."""

    __gtype_name__ = "AtermGridCellRenderer"

    def __init__(self, on_activate) -> None:
        super().__init__()
        self._on_activate = on_activate
        self.set_property("mode", Gtk.CellRendererMode.ACTIVATABLE)

    def do_activate(self, event, widget, path, background_area, cell_area, flags):
        if isinstance(path, str):
            path = Gtk.TreePath.new_from_string(path)
        self._on_activate(path)
        return True


class Navigator(Gtk.ScrolledWindow):
    def __init__(
        self,
        on_project_selected: Callable[[str | None, bool], object] | None = None,
        on_show_grid: Callable[[str], object] | None = None,
    ) -> None:
        super().__init__()
        self._on_project_selected = on_project_selected or (
            lambda project_id, focus_terminal: None
        )
        self._on_show_grid = on_show_grid or (lambda group_id: None)
        self._selected_project_id: str | None = None
        self._suppress_selection = False

        self.store = Gtk.TreeStore(str, str, str, str, str)
        self.view = Gtk.TreeView(model=self.store)
        self.view.set_headers_visible(False)
        # The absolute path of every project, shown on hover: two projects can
        # share a name, never a path (UX-13).
        self.view.set_tooltip_column(COL_PATH)

        renderer = Gtk.CellRendererText()
        renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
        name_column = Gtk.TreeViewColumn("Projects", renderer, text=COL_NAME)
        # The name column owns the leftover width; otherwise the fixed icon
        # column below absorbs it and every name ellipsizes to "…".
        name_column.set_expand(True)
        self.view.append_column(name_column)

        # A click target on the group row itself: "show this group's terminals
        # tiled". Project rows leave the icon name empty, so nothing appears.
        self.grid_renderer = _GridCellRenderer(self.activate_grid_at)
        grid_column = Gtk.TreeViewColumn("Grid", self.grid_renderer, icon_name=COL_ICON)
        grid_column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        grid_column.set_fixed_width(28)
        grid_column.set_min_width(28)
        grid_column.set_max_width(28)
        self.view.append_column(grid_column)

        # A pointer click moves the selection, so the chosen terminal may take
        # focus; an arrow key only moves the cursor. `_pointer_selecting` is
        # set by the click handler and cleared by any key press, so a stale
        # flag can never make keyboard browsing focus the terminal (UI-01).
        self._pointer_selecting = False
        selection = self.view.get_selection()
        selection.set_mode(Gtk.SelectionMode.SINGLE)
        selection.set_select_function(self._select_allowed)
        selection.connect("changed", self._on_selection_changed)
        self.view.connect("row-activated", self._on_row_activated)
        self.view.connect("key-press-event", self._on_key_press)

        self.add(self.view)
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.show_all()

    def load(self, state: AppState, preserve_selection: bool = True) -> None:
        """Rebuild groups and projects.

        ``state.selected_project_id`` wins. When it is absent, the current
        selection is preserved only if ``preserve_selection`` is true.
        """
        expanded = self._expanded_group_ids()
        self._suppress_selection = True
        try:
            self.store.clear()
            counts: dict[str, int] = {}
            for group in state.groups:
                for project in group.projects:
                    counts[project.name] = counts.get(project.name, 0) + 1
            for group in state.groups:
                group_iter = self.store.append(
                    None, [KIND_GROUP, group.id, group.name, GRID_ICON, ""]
                )
                for project in group.projects:
                    label = project.name
                    if counts[project.name] > 1:
                        # Same basename, different directory: say which one.
                        label = f"{project.name} — {os.path.basename(os.path.dirname(os.path.normpath(project.path))) or project.path}"
                    self.store.append(
                        group_iter,
                        [
                            KIND_PROJECT,
                            project.id,
                            label,
                            "",
                            # The tooltip column is Pango markup: a path with
                            # "&" or "<" is invalid markup, warns, and shows
                            # nothing, so it is escaped on the way in (UX-13).
                            GLib.markup_escape_text(project.path),
                        ],
                    )
        finally:
            self._suppress_selection = False
        for group_id in expanded:
            model_iter = self._find_group_iter(group_id)
            if model_iter is not None:
                self.view.expand_row(self.store.get_path(model_iter), False)

        target = state.selected_project_id
        if target is None and preserve_selection:
            target = self._selected_project_id
        if target is None:
            self._selected_project_id = None
            return
        if not self.select_project(target):
            self._selected_project_id = None

    def grid_icon_at(self, path) -> str:
        """The icon shown for the row at ``path`` (empty for projects)."""
        model_iter = self.store.get_iter(path)
        return self.store.get_value(model_iter, COL_ICON)

    def activate_grid_at(self, path) -> bool:
        """Run the grid action for a group row; False for any other row."""
        model_iter = self.store.get_iter(path)
        if self.store.get_value(model_iter, COL_KIND) != KIND_GROUP:
            return False
        self._on_show_grid(self.store.get_value(model_iter, COL_ID))
        return True

    def node_at(self, x: float, y: float) -> tuple[str | None, str | None]:
        """Return ``(kind, id)`` for the row under the pointer."""
        info = self.view.get_path_at_pos(int(x), int(y))
        if info is None:
            return None, None
        model_iter = self.store.get_iter(info[0])
        return (
            self.store.get_value(model_iter, COL_KIND),
            self.store.get_value(model_iter, COL_ID),
        )

    def project_labels(self) -> list[str]:
        """The name shown for each project row, in tree order."""
        labels = []
        model_iter = self.store.iter_children(None)
        while model_iter is not None:
            child = self.store.iter_children(model_iter)
            while child is not None:
                if self.store.get_value(child, COL_KIND) == KIND_PROJECT:
                    labels.append(self.store.get_value(child, COL_NAME))
                child = self.store.iter_next(child)
            model_iter = self.store.iter_next(model_iter)
        return labels

    def selected_project_id(self) -> str | None:
        return self._selected_project_id

    def select_project(self, project_id: str) -> bool:
        """Select a project row, notifying only when the selection changes.

        A rebuild after a rename re-sends the same project. Notifying then
        would re-root the file tree and leave the grid, so the user's place
        would be lost by an edit that did not move anything (ARCH-02).
        """
        project_iter = self._find_project_iter(project_id)
        if project_iter is None:
            return False
        changed = project_id != self._selected_project_id
        path = self.store.get_path(project_iter)
        self.view.expand_to_path(path)

        self._suppress_selection = True
        try:
            self.view.get_selection().select_iter(project_iter)
        finally:
            self._suppress_selection = False

        self._selected_project_id = project_id
        if changed:
            self._on_project_selected(project_id, True)
        return True

    def _select_allowed(self, selection, model, path, current) -> bool:
        model_iter = model.get_iter(path)
        return model.get_value(model_iter, COL_KIND) == KIND_PROJECT

    def note_pointer_selection(self) -> None:
        """Mark the next selection change as coming from a pointer click."""
        self._pointer_selecting = True

    def _on_key_press(self, _view, _event) -> bool:
        self._pointer_selecting = False
        return False

    def _on_selection_changed(self, selection) -> None:
        if self._suppress_selection:
            return
        focus_terminal = self._pointer_selecting
        self._pointer_selecting = False
        model, model_iter = selection.get_selected()
        if model_iter is None:
            self._selected_project_id = None
            return
        if model.get_value(model_iter, COL_KIND) != KIND_PROJECT:
            return
        project_id = model.get_value(model_iter, COL_ID)
        if project_id == self._selected_project_id:
            return
        self._selected_project_id = project_id
        self._on_project_selected(project_id, focus_terminal)

    def _on_row_activated(self, view, path, column) -> None:
        model_iter = self.store.get_iter(path)
        kind = self.store.get_value(model_iter, COL_KIND)
        if kind == KIND_GROUP:
            if view.row_expanded(path):
                view.collapse_row(path)
            else:
                view.expand_row(path, False)
            return
        if kind != KIND_PROJECT:
            return
        project_id = self.store.get_value(model_iter, COL_ID)
        # Re-activating the selected project is an explicit refresh: re-rooting
        # the file tree re-reads the project directory, so files created by an
        # agent are discoverable without restarting ATerm.
        if project_id == self._selected_project_id:
            self._on_project_selected(project_id, True)

    def _expanded_group_ids(self) -> list[str]:
        """Group IDs whose rows are open, so a rebuild can restore them."""
        expanded = []
        model_iter = self.store.iter_children(None)
        while model_iter is not None:
            if self.store.get_value(model_iter, COL_KIND) == KIND_GROUP:
                path = self.store.get_path(model_iter)
                if self.view.row_expanded(path):
                    expanded.append(self.store.get_value(model_iter, COL_ID))
            model_iter = self.store.iter_next(model_iter)
        return expanded

    def _find_group_iter(self, group_id: str):
        model_iter = self.store.iter_children(None)
        while model_iter is not None:
            if (
                self.store.get_value(model_iter, COL_KIND) == KIND_GROUP
                and self.store.get_value(model_iter, COL_ID) == group_id
            ):
                return model_iter
            model_iter = self.store.iter_next(model_iter)
        return None

    def _find_project_iter(self, project_id: str):
        def walk(parent):
            model_iter = self.store.iter_children(parent)
            while model_iter is not None:
                kind = self.store.get_value(model_iter, COL_KIND)
                if (
                    kind == KIND_PROJECT
                    and self.store.get_value(model_iter, COL_ID) == project_id
                ):
                    return model_iter
                if kind == KIND_GROUP:
                    found = walk(model_iter)
                    if found is not None:
                        return found
                model_iter = self.store.iter_next(model_iter)
            return None

        return walk(None)
