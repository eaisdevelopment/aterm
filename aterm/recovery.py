"""Offer recovery actions for retained and unverified tmux sessions."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from gi.repository import Gtk, Pango

from aterm.tmux import SessionIdentity


@dataclass(frozen=True)
class RecoveryRow:
    session_name: str
    name: str
    context: str
    identity: SessionIdentity | None
    original_project_id: str | None = None
    unavailable: str = ""


class RecoveryDialog(Gtk.Dialog):
    """Keep destination selection and actions local to the current listing."""

    def __init__(
        self,
        parent: Gtk.Window,
        on_refresh: Callable[[], None],
        on_recover: Callable[[RecoveryRow, str], None],
        on_add_project: Callable[[], None],
    ) -> None:
        super().__init__(
            title="Recover Terminals", transient_for=parent,
            modal=True, destroy_with_parent=True,
        )
        self.set_default_size(640, 370)
        self.add_button("_Close", Gtk.ResponseType.CLOSE)
        self.connect("response", lambda dialog, _: dialog.destroy())
        self._on_recover = on_recover
        self._items: dict[str, RecoveryRow] = {}
        self._projects: set[str] = set()
        self._busy = False
        self._pages = Gtk.Notebook()
        self._views: list[Gtk.TreeView] = []
        for title in ("Outside this layout", "Sessions without a tab"):
            view = Gtk.TreeView(model=Gtk.ListStore(str, str, str))
            view.get_accessible().set_name(title)
            for index, heading in ((1, "Terminal or session"), (2, "Status")):
                renderer = Gtk.CellRendererText(ellipsize=Pango.EllipsizeMode.END)
                column = Gtk.TreeViewColumn(heading, renderer, text=index)
                column.set_resizable(True)
                column.set_expand(index == 1)
                view.append_column(column)
            view.get_selection().connect("changed", self._choose_row)
            scroll = Gtk.ScrolledWindow()
            scroll.add(view)
            self._pages.append_page(scroll, Gtk.Label(label=title))
            self._views.append(view)
        self._pages.connect("switch-page", lambda _book, _page, index: self._choose_row(page=index))

        content = self.get_content_area()
        content.set_border_width(10)
        content.set_spacing(8)
        content.pack_start(self._pages, True, True, 0)
        self._status = Gtk.Label(xalign=0)
        self._status.set_line_wrap(True)
        content.pack_start(self._status, False, False, 0)
        controls = Gtk.Box(spacing=8)
        content.pack_start(controls, False, False, 0)
        self._destination = Gtk.ComboBoxText()
        self._destination.get_accessible().set_name("Destination project")
        self._destination.connect("changed", self._update_action)
        controls.pack_start(self._destination, True, True, 0)
        self._action = Gtk.Button.new_with_mnemonic("_Show here")
        self._action.connect("clicked", self._activate)
        controls.pack_start(self._action, False, False, 0)
        self._add_project = Gtk.Button.new_with_mnemonic("Add _Project")
        self._add_project.connect("clicked", lambda _button: on_add_project())
        controls.pack_start(self._add_project, False, False, 0)
        self._refresh = Gtk.Button.new_with_mnemonic("_Refresh")
        self._refresh.connect("clicked", lambda _button: on_refresh())
        controls.pack_start(self._refresh, False, False, 0)
        self._message = ""

    def show_listing(
        self, rows: Sequence[RecoveryRow], projects: Sequence[tuple[str, str]], message: str,
    ) -> None:
        self._items = {row.session_name: row for row in rows}
        self._projects = {project_id for project_id, _ in projects}
        self._message = message
        for view in self._views:
            view.get_model().clear()
        for row in rows:
            index = 0 if row.original_project_id is not None else 1
            self._views[index].get_model().append((row.session_name, row.name, row.context))
        self._destination.remove_all()
        for project_id, name in projects:
            self._destination.append(project_id, name)
        self._choose_row()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._update_action()

    def _selected(self, page: int | None = None) -> RecoveryRow | None:
        index = self._pages.get_current_page() if page is None else page
        model, tree_iter = self._views[max(0, index)].get_selection().get_selected()
        if tree_iter is None:
            return None
        return self._items.get(model.get_value(tree_iter, 0))

    def _choose_row(self, _selection=None, *, page: int | None = None) -> None:
        row = self._selected(page)
        original = row.original_project_id if row is not None else None
        if original in self._projects:
            self._destination.set_active_id(original)
        else:
            self._destination.set_active(-1)
        self._update_action(page=page)

    def _update_action(self, _widget=None, *, page: int | None = None) -> None:
        row = self._selected(page)
        original = row.original_project_id if row is not None else None
        index = self._pages.get_current_page() if page is None else page
        self._action.set_label("_Show here" if index == 0 else "_Adopt")
        enabled = not self._busy and row is not None and row.identity is not None and not row.unavailable
        self._destination.set_sensitive(bool(enabled and original not in self._projects))
        self._action.set_sensitive(bool(enabled and self._destination.get_active_id()))
        self._add_project.set_visible(not self._projects)
        self._add_project.set_sensitive(not self._busy)
        self._refresh.set_sensitive(not self._busy)
        message = self._message
        if row is not None and row.unavailable:
            message = row.unavailable
        elif not self._projects and self._items:
            message = "Add a project to choose a destination for a recovered terminal."
        elif enabled and original not in self._projects and not self._destination.get_active_id():
            message = "Choose the destination project."
        self._status.set_text(message)

    def _activate(self, _button) -> None:
        row = self._selected()
        project_id = self._destination.get_active_id()
        if row is not None and project_id and self._action.get_sensitive():
            self._on_recover(row, project_id)
