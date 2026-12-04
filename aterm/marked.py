"""Show the current layout's manually marked terminals."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from gi.repository import Gtk, Pango


class MarkedTerminals(Gtk.Dialog):
    def __init__(self, parent: Gtk.Window, on_open: Callable[[str, str], bool]) -> None:
        super().__init__(
            title="Marked Terminals", transient_for=parent, modal=True,
            destroy_with_parent=True,
        )
        self.set_default_size(540, 310)
        self.add_button("Close", Gtk.ResponseType.CLOSE)
        self._open_button = self.add_button("Open Terminal", Gtk.ResponseType.ACCEPT)
        self._open_button.set_sensitive(False)
        self.connect("response", self._respond)
        self._on_open = on_open
        self._rows = ()
        self._store = Gtk.ListStore(str, str, str, str, str)
        self._view = Gtk.TreeView(model=self._store)
        self._view.get_accessible().set_name("Marked terminals")
        self._view.connect("row-activated", lambda *_: self.response(Gtk.ResponseType.ACCEPT))
        self._view.get_selection().connect("changed", self._selection_changed)
        for index, title in enumerate(("Project", "Terminal", "Mark"), start=2):
            renderer = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END)
            column = Gtk.TreeViewColumn(title, renderer, text=index)
            column.set_resizable(True)
            column.set_expand(index < 4)
            self._view.append_column(column)

        scroll = Gtk.ScrolledWindow()
        scroll.add(self._view)
        content = self.get_content_area()
        content.pack_start(scroll, True, True, 0)
        self._empty = Gtk.Label(label="No terminals are marked in this layout.")
        self._empty.set_no_show_all(True)
        self._empty.set_margin_top(8)
        self._empty.set_margin_bottom(8)
        content.pack_start(self._empty, False, False, 0)

    def show_rows(self, rows: Sequence[tuple[str, str, str, str]]) -> None:
        self._empty.set_visible(not rows)
        wanted = tuple(rows)
        if self._rows == wanted:
            return
        selection = self._view.get_selection()
        model, current = selection.get_selected()
        active = model.get_value(current, 1) if current is not None else None
        self._store.clear()
        for row in wanted:
            item = self._store.append((*row, "Marked"))
            if row[1] == active:
                selection.select_iter(item)
        if selection.get_selected()[1] is None and wanted:
            self._view.set_cursor(Gtk.TreePath.new_from_indices([0]))
        self._rows = wanted

    def focus_list(self) -> None:
        if self._rows:
            self._view.grab_focus()

    def _selection_changed(self, selection: Gtk.TreeSelection) -> None:
        self._open_button.set_sensitive(selection.get_selected()[1] is not None)

    def _respond(self, _dialog, response: int) -> None:
        if response == Gtk.ResponseType.ACCEPT:
            model, selected = self._view.get_selection().get_selected()
            if selected is None or not self._on_open(*model.get(selected, 0, 1)):
                return
        self.destroy()
