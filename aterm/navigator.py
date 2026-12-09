"""Project navigator: groups and their projects in a native tree.

Only project rows can be selected; selecting a group must not desynchronise
the file tree and workspace. All lookups use stable ids, never names or paths.
"""

from __future__ import annotations

from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from aterm.activity import ActivityBadge  # noqa: E402
from aterm.model import AppState, project_path_context, projects_in_display_order  # noqa: E402
from aterm.ui_style import palette, role, semantic_markup  # noqa: E402

COL_KIND = 0
COL_ID = 1
COL_NAME = 2
COL_ICON = 3
COL_ACTIVITY = 4
COL_ACTIVITY_LABEL = 5
COL_ACTIVITY_TOOLTIP = 6
COL_STATUS_SUMMARY = 7
COL_PATH = 8
COL_SEARCH_NAME = 9

GRID_ICON = "view-grid-symbolic"

KIND_GROUP = "group"
KIND_PROJECT = "project"


def _activity_cell_values(badge: ActivityBadge | None) -> tuple[str, str | None, str | None]:
    if badge is None:
        return "", None, None
    colour = badge.status.colour
    dot = f'<span foreground="{colour}">●</span>' if colour else "○"
    return dot, badge.status.label, GLib.markup_escape_text(badge.description)


def _show_cell(_column, renderer, model, row, field) -> None:
    renderer.set_visible(bool(model.get_value(row, field)))
    if field == COL_ACTIVITY:
        renderer.set_property("markup", semantic_markup(
            _column.get_tree_view(), model.get_value(row, field) or ""))


def _render_name(_column, renderer, model, row, _data) -> None:
    name = GLib.markup_escape_text(model.get_value(row, COL_NAME))
    view = _column.get_tree_view()
    selected = view.get_selection().iter_is_selected(row)
    colors = palette(view)
    if model.get_value(row, COL_KIND) == KIND_GROUP:
        name = f'<span weight="semibold">{name}</span>'
        if colors is not None and not selected:
            name = f'<span foreground="{colors.heading}">{name}</span>'
    status = model.get_value(row, COL_STATUS_SUMMARY)
    if status:
        name += f"\n<small>{GLib.markup_escape_text(status)}</small>"
    renderer.set_property("markup", name)


class _GridCellRenderer(Gtk.CellRendererPixbuf):
    """A clickable icon cell; GTK renders the icon, we handle the click."""

    __gtype_name__ = "AtermGridCellRenderer"

    def __init__(self, on_activate) -> None:
        super().__init__(xalign=0.5)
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
        on_set_order: Callable[[str], bool] | None = None,
        on_place_project: Callable[..., bool] | None = None,
    ) -> None:
        super().__init__()
        self._on_project_selected = on_project_selected or (
            lambda project_id, focus_terminal: None
        )
        self._on_show_grid = on_show_grid or (lambda group_id: None)
        self._selected_project_id: str | None = None
        self._suppress_selection = False
        self._activity_badges: dict[str, ActivityBadge] = {}
        self._resource_badges: dict[str, tuple[str, str, str]] = {}
        self._status_summaries: dict[tuple[str, str], str] = {}

        self.store = Gtk.TreeStore(str, str, str, str, str, str, str, str, str, str)
        self.view = Gtk.TreeView(model=self.store)
        role(self.view, "list")
        self.view.set_headers_visible(False)
        # Search project names without matching group names or path suffixes.
        self.view.set_search_column(COL_SEARCH_NAME)
        self.view.set_has_tooltip(True)
        self.view.connect("query-tooltip", self._on_project_tooltip)

        renderer = Gtk.CellRendererText()
        renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
        name_column = Gtk.TreeViewColumn("Projects", renderer)
        name_column.set_cell_data_func(renderer, _render_name)
        # The name column owns the leftover width; otherwise the fixed icon
        # column below absorbs it and every name ellipsizes to "…".
        name_column.set_expand(True)
        self.view.append_column(name_column)

        # The grid button and activity badge occupy the same slot. Only one
        # renderer is visible on any row, leaving the full width for names.
        self.grid_renderer = _GridCellRenderer(self.activate_grid_at)
        badge = Gtk.CellRendererText(xalign=0.5)
        trailing_column = Gtk.TreeViewColumn("Grid and activity")
        trailing_column.pack_start(self.grid_renderer, True)
        trailing_column.add_attribute(self.grid_renderer, "icon-name", COL_ICON)
        trailing_column.set_cell_data_func(self.grid_renderer, _show_cell, COL_ICON)
        trailing_column.pack_start(badge, True)
        trailing_column.add_attribute(badge, "markup", COL_ACTIVITY)
        trailing_column.set_cell_data_func(badge, _show_cell, COL_ACTIVITY)
        trailing_column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        trailing_column.set_fixed_width(28)
        trailing_column.set_min_width(28)
        trailing_column.set_max_width(28)
        self.view.append_column(trailing_column)
        self._grid_column = trailing_column

        resource_renderer = Gtk.CellRendererText()
        resource_column = Gtk.TreeViewColumn("Resources", resource_renderer)
        resource_column.set_cell_data_func(resource_renderer, self._render_resources)
        resource_column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        resource_column.set_fixed_width(26)
        self.view.append_column(resource_column)

        # A pointer press can hand focus only to the project it hit.
        # Keyboard browsing leaves the keyboard in the tree (UI-01).
        self._pointer_project_id: str | None = None
        selection = self.view.get_selection()
        selection.set_mode(Gtk.SelectionMode.SINGLE)
        selection.set_select_function(self._select_allowed)
        selection.connect("changed", self._on_selection_changed)
        self.view.connect("row-activated", self._on_row_activated)
        self.view.connect("key-press-event", self._on_key_press)
        self.view.connect_after("row-expanded", self._describe_activity_badges)

        from aterm.navigator_order import NavigatorOrdering
        self.ordering = NavigatorOrdering(
            self, on_set_order or (lambda _mode: False),
            on_place_project or (lambda *_args, **_kwargs: False),
        )
        self.add(self.view)
        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.show_all()

    def load(self, state: AppState, preserve_selection: bool = True) -> None:
        """Rebuild groups using the explicit alphabetical/manual display mode.

        ``state.selected_project_id`` wins. When it is absent, the current
        selection is preserved only if ``preserve_selection`` is true.
        """
        self.ordering.load(state.project_order)
        expanded = self._expanded_group_ids()
        contexts = project_path_context(state)
        self._suppress_selection = True
        try:
            self.store.clear()
            for group in state.groups:
                group_status = self._status_summaries.get((KIND_GROUP, group.id))
                group_iter = self.store.append(
                    None,
                    [KIND_GROUP, group.id, group.name, GRID_ICON, "", None, None,
                     group_status, None, None],
                )
                for project in projects_in_display_order(group, state.project_order):
                    badge = self._activity_badges.get(project.id)
                    status = self._status_summaries.get((KIND_PROJECT, project.id))
                    label = project.name
                    if context := contexts.get(project.id):
                        label = f"{label} — {context}"
                    self.store.append(
                        group_iter,
                        [
                            KIND_PROJECT, project.id, label, "",
                            *_activity_cell_values(badge),
                            status, project.path, project.name,
                        ],
                    )
        finally:
            self._suppress_selection = False
        for group_id in expanded:
            model_iter = self._find_group_iter(group_id)
            if model_iter is not None:
                self.view.expand_row(self.store.get_path(model_iter), False)
        self._describe_activity_badges()

        target = state.selected_project_id
        if target is None and preserve_selection:
            target = self._selected_project_id
        if target is None:
            self._selected_project_id = None
            return
        if not self.select_project(target):
            self._selected_project_id = None

    def _on_project_tooltip(self, view, x, y, keyboard_tip, tooltip) -> bool:
        found, bin_x, bin_y, model, path, row = view.get_tooltip_context(x, y, keyboard_tip)
        if not found:
            return False
        if model.get_value(row, COL_ICON):
            hit = view.get_path_at_pos(bin_x, bin_y) if not keyboard_tip else None
            if keyboard_tip or (hit and hit[1] == self._grid_column):
                tooltip.set_text("Show this group's terminal grid")
                view.set_tooltip_cell(tooltip, path, self._grid_column, None)
                return True
        parts = [
            GLib.markup_escape_text(text)
            for column in (COL_PATH, COL_STATUS_SUMMARY)
            if (text := model.get_value(row, column))
        ]
        activity = model.get_value(row, COL_ACTIVITY_TOOLTIP)
        if activity:
            parts.append(activity)
        resource = self._resource_badges.get(model.get_value(row, COL_ID))
        if resource:
            parts.append(GLib.markup_escape_text(resource[2]))
        if not parts:
            return False
        tooltip.set_markup("\n".join(parts))
        view.set_tooltip_row(tooltip, path)
        return True

    def set_activity_badges(self, badges: dict[str, ActivityBadge]) -> None:
        """Change project activity cells without rebuilding or reordering."""
        if badges == self._activity_badges:
            return
        for project_id in self._activity_badges.keys() | badges.keys():
            badge = badges.get(project_id)
            if self._activity_badges.get(project_id) == badge:
                continue
            project_iter = self._find_project_iter(project_id)
            if project_iter is not None:
                dot, label, tooltip = _activity_cell_values(badge)
                self.store.set(
                    project_iter,
                    COL_ACTIVITY, dot,
                    COL_ACTIVITY_LABEL, label,
                    COL_ACTIVITY_TOOLTIP, tooltip,
                )
        self._activity_badges = badges
        self._describe_activity_badges()

    def set_resource_badges(self, badges: dict[str, tuple[str, str, str]]) -> None:
        """Keep resource usage distinct from opt-in terminal activity observations."""
        self._resource_badges = dict(badges)
        self.view.queue_draw()
        self._describe_activity_badges()

    def _render_resources(self, _column, renderer, model, row, _data) -> None:
        badge = self._resource_badges.get(model.get_value(row, COL_ID))
        symbols = {"Low": "●", "Elevated": "▲", "High": "◆", "Unknown": "?"}
        renderer.set_property("markup", semantic_markup(self.view, (
            f'<span foreground="{badge[1]}">{symbols.get(badge[0], "?")}</span>' if badge else ""
        )))

    def set_terminal_summaries(self, summaries: dict[tuple[str, str], str]) -> None:
        """Refresh terminal counts without disturbing selection or focus."""
        if summaries == self._status_summaries:
            return
        for kind, node_id in self._status_summaries.keys() | summaries.keys():
            status = summaries.get((kind, node_id))
            if status == self._status_summaries.get((kind, node_id)):
                continue
            find_row = self._find_group_iter if kind == KIND_GROUP else self._find_project_iter
            row = find_row(node_id)
            if row is not None:
                self.store.set_value(row, COL_STATUS_SUMMARY, status)
        self._status_summaries = summaries
        self._describe_activity_badges()

    def _describe_activity_badges(self, *_args) -> None:
        accessible = self.view.get_accessible()
        row_index = 0
        for group in self.store:
            group_cell = accessible.ref_at(row_index, 0)
            if group_cell is not None:
                group_cell.set_description(group[COL_STATUS_SUMMARY] or "")
            grid_cell = accessible.ref_at(row_index, 1)
            if grid_cell is not None:
                grid_cell.set_name(f"Show terminal grid for {group[COL_NAME]}")
            row_index += 1
            if not self.view.row_expanded(group.path):
                continue
            for project in group.iterchildren() or ():
                cell = accessible.ref_at(row_index, 0)
                if cell is not None:
                    badge = self._activity_badges.get(project[COL_ID])
                    resource = self._resource_badges.get(project[COL_ID])
                    details = (project[COL_STATUS_SUMMARY], badge.description if badge else None,
                               resource[2] if resource else None)
                    cell.set_description("\n".join(text for text in details if text))
                row_index += 1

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
        return self.node_at_path(info[0])

    def node_at_path(self, path: Gtk.TreePath) -> tuple[str, str]:
        """Return the identity of the indicated navigator row."""
        model_iter = self.store.get_iter(path)
        return (
            self.store.get_value(model_iter, COL_KIND),
            self.store.get_value(model_iter, COL_ID),
        )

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

    def note_pointer_selection(self, project_id: str | None) -> None:
        """Remember which project the pointer pressed for the next selection change."""
        self._pointer_project_id = project_id

    def _on_key_press(self, _view, _event) -> bool:
        self._pointer_project_id = None
        return False

    def _on_selection_changed(self, selection) -> None:
        if self._suppress_selection:
            return
        pointer_project_id = self._pointer_project_id
        self._pointer_project_id = None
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
        self._on_project_selected(project_id, project_id == pointer_project_id)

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
