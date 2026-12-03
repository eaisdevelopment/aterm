"""Persist manual marks and navigate the current layout's marked terminals."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from gi.repository import Gtk, Pango

from aterm import dialogs
from aterm.config import ConfigError
from aterm.model import AppState, iter_projects, project_path_context
from aterm.navigator import Navigator
from aterm.state import StateStore
from aterm.workspace import Workspace


class MarksController:
    """Publish the mark to the workspace only after the configuration is saved."""

    def __init__(
        self,
        store: StateStore,
        workspace: Workspace,
        navigator: Navigator,
        *,
        persist: Callable[[AppState], None],
        window: Callable[[], Gtk.Window | None],
        closing: Callable[[], bool],
        refresh_overview: Callable[[], None],
    ) -> None:
        self._store = store
        self._workspace = workspace
        self._navigator = navigator
        self._persist = persist
        self._window = window
        self._closing = closing
        self._refresh_overview = refresh_overview
        self._dialog: MarkedTerminals | None = None
        self._jump_item: Gtk.MenuItem | None = None

    def set_mark(self, terminal_id: str, marked: bool) -> bool:
        live = self._store.terminal(terminal_id)
        if live is None or self._closing():
            return False
        project, terminal = live
        previous = terminal.marked
        if previous == marked:
            return True
        terminal.marked = marked
        try:
            self._persist(self._store.layout)
        except ConfigError as exc:
            terminal.marked = previous
            dialogs.show_error(self._window(), "Cannot save configuration", str(exc))
            return False
        self._workspace.set_terminal_mark(project.id, terminal_id, marked)
        self._refresh_overview()
        return True

    def show(self) -> None:
        window = self._window()
        if window is None or self._closing():
            return
        if self._dialog is None:
            dialog = MarkedTerminals(window, self._open_terminal)
            self._dialog = dialog
            dialog.connect("destroy", self._dismissed)
            dialog.show_all()
            self._sync_list()
            dialog.focus_list()
        self._dialog.present()

    def dismiss(self) -> None:
        if self._dialog is not None:
            self._dialog.destroy()

    def _dismissed(self, dialog: MarkedTerminals) -> None:
        if self._dialog is dialog:
            self._dialog = None

    def _sync_list(self) -> None:
        if self._dialog is None:
            return
        layout = self._store.layout
        context = project_path_context(layout)
        rows = []
        for project in iter_projects(layout):
            project_id = project.id
            label = project.name
            if project_id in context:
                label += f" · {context[project_id]}"
            rows.extend(
                (project_id, terminal.id, label, terminal.name)
                for terminal in project.terminals if terminal.marked
            )
        self._dialog.show_rows(rows)

    def refresh(self, any_marked: bool) -> None:
        if self._jump_item is not None:
            self._jump_item.set_sensitive(any_marked)
        self._sync_list()

    def create_mark_item(self, terminal_id: str, marked: bool) -> Gtk.MenuItem:
        item = Gtk.MenuItem(label="Clear mark" if marked else "Mark terminal")
        item.connect("activate", lambda _: self.set_mark(terminal_id, not marked))
        return item

    def create_jump_item(self) -> Gtk.MenuItem:
        item = Gtk.MenuItem(label="Jump to Next Marked Terminal")
        item.connect("activate", lambda _: self.jump_to_next())
        item.set_sensitive(self._store.next_marked_terminal(None) is not None)
        self._jump_item = item
        return item

    def _open_terminal(self, project_id: str, terminal_id: str) -> bool:
        live = self._store.terminal(terminal_id)
        if live is None or live[0].id != project_id or not live[1].marked:
            return False
        if self._workspace.tab_for(project_id, terminal_id) is None:
            return False
        return self._navigator.select_project(project_id) and self._workspace.show_terminal(
            project_id, terminal_id
        )

    def jump_to_next(self) -> bool:
        window = self._window()
        focus = window.get_focus() if isinstance(window, Gtk.Window) else None
        current = self._workspace.current_workspace_terminal(focus)
        target = self._store.next_marked_terminal(current)
        return self._open_terminal(*target) if target is not None else False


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
