"""A live terminal list whose row identity survives refresh and sorting."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from gi.repository import Gtk, Pango

from aterm.activity import ActivityRow, ActivityStatus, elapsed_text
from aterm.ui_style import role, semantic_markup, style_dialog


def activity_markup(status: ActivityStatus) -> str:
    """Give the status label an adjacent colour indicator."""
    if not status.colour:
        return status.label
    return f'<span foreground="{status.colour}">●</span> {status.label}'


def activity_age_label(row: ActivityRow) -> str:
    age = elapsed_text(row.activity_age)
    if row.activity_age is not None and not row.has_update:
        return f"{age} · No update observed"
    return age


class ActivityDashboard(Gtk.Dialog):
    def __init__(
        self,
        parent: Gtk.Window,
        on_open: Callable[[str, str], bool],
    ) -> None:
        super().__init__(
            title="Activity Dashboard",
            transient_for=parent,
            modal=True,
            destroy_with_parent=True,
        )
        self.set_default_size(780, 340)
        self.add_button("_Close", Gtk.ResponseType.CLOSE)
        self.connect("response", lambda dialog, _: dialog.destroy())
        self._on_open = on_open
        self._store = Gtk.ListStore(str, str, str, str, str, str, str)
        self._rows: dict[str, Gtk.TreeIter] = {}
        self._view = Gtk.TreeView(model=self._store)
        role(self._view, "list")
        self._view.set_activate_on_single_click(True)
        self._view.get_accessible().set_name("Monitored terminals")
        self._view.connect("row-activated", self._activate_row)

        columns = (
            ("Project", "text"),
            ("Terminal", "text"),
            ("Activity", "markup"),
            ("Last update", "text"),
            ("Since last Enter", "text"),
        )
        for index, (title, attribute) in enumerate(columns, start=2):
            renderer = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END)
            column = Gtk.TreeViewColumn(title, renderer, **{attribute: index})
            if title == "Activity":
                column.set_cell_data_func(renderer, self._render_activity)
            column.set_resizable(True)
            column.set_expand(title in {"Project", "Terminal"})
            self._view.append_column(column)

        scroll = Gtk.ScrolledWindow()
        scroll.add(self._view)
        self.get_content_area().pack_start(scroll, True, True, 0)
        self._empty = Gtk.Label(label="Enable Monitor activity from a terminal tab’s menu.")
        self._empty.set_margin_top(10)
        self._empty.set_margin_bottom(10)
        self.get_content_area().pack_start(self._empty, False, False, 0)
        style_dialog(self)

    def _render_activity(self, _column, renderer, model, row, _data) -> None:
        renderer.set_property("markup", semantic_markup(self._view, model.get_value(row, 4)))

    def show_rows(self, rows: Sequence[ActivityRow]) -> None:
        """Update cells in place and reorder the existing rows by identity."""
        wanted = {row.terminal_id for row in rows}
        for terminal_id in self._rows.keys() - wanted:
            self._store.remove(self._rows.pop(terminal_id))
        for row in rows:
            values = (
                row.project_id,
                row.terminal_id,
                row.project_name,
                row.terminal_name,
                activity_markup(row.status),
                activity_age_label(row),
                elapsed_text(row.enter_age),
            )
            tree_iter = self._rows.get(row.terminal_id)
            if tree_iter is None:
                self._rows[row.terminal_id] = self._store.append(values)
                continue
            for index, value in enumerate(values):
                if self._store.get_value(tree_iter, index) != value:
                    self._store.set_value(tree_iter, index, value)
        order = [
            self._store.get_path(self._rows[row.terminal_id]).get_indices()[0]
            for row in rows
        ]
        if order != list(range(len(order))):
            self._store.reorder(order)
        self._empty.set_visible(not rows)

    def focus_list(self) -> None:
        self._view.grab_focus()

    def _activate_row(self, _view, path, _column) -> None:
        tree_iter = self._store.get_iter(path)
        project_id, terminal_id = self._store.get(tree_iter, 0, 1)
        if self._on_open(project_id, terminal_id):
            self.destroy()
