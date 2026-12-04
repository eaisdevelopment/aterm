"""Keep keyboard input in the terminal filter until an explicit choice."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace

from gi.repository import Gdk, Gtk, Pango

from aterm.accessibility import announce
from aterm.navigator import Navigator
from aterm.state import StateStore, TerminalState
from aterm.switcher_rows import SwitcherRow, build_rows, filter_rows
from aterm.terminal_status import state_name
from aterm.workspace import Workspace


class SwitcherController:
    """Own the chooser and validate the original tab before revealing it."""

    def __init__(
        self,
        store: StateStore,
        workspace: Workspace,
        navigator: Navigator,
        *,
        window: Callable[[], Gtk.Window | None],
        closing: Callable[[], bool],
    ) -> None:
        self._store = store
        self._workspace = workspace
        self._navigator = navigator
        self._window = window
        self._closing = closing
        self._dialog: TerminalSwitcher | None = None

    def show(self) -> None:
        window = self._window()
        if window is None or self._closing():
            return
        if self._dialog is not None:
            self._dialog.present()
            return

        previous_focus = window.get_focus()
        previous_project = self._store.layout.selected_project_id
        generation = self._store.generation
        targets = {}
        self._workspace.suspend_automatic_focus()

        def remember_tab(project_id: str, terminal_id: str) -> bool:
            tab = self._workspace.tab_for(project_id, terminal_id)
            if tab is None:
                return False
            targets[project_id, terminal_id] = tab
            return True

        def open_terminal(project_id: str, terminal_id: str) -> bool:
            if self._closing() or generation != self._store.generation:
                return False
            terminal = self._store.terminal(terminal_id)
            if terminal is None or terminal[0].id != project_id:
                return False
            expected = targets.get((project_id, terminal_id))
            if expected is None or self._workspace.tab_for(project_id, terminal_id) is not expected:
                return False
            return self._navigator.select_project(project_id) and self._workspace.show_terminal(
                project_id, terminal_id
            )

        def restore_focus(closed: TerminalSwitcher) -> None:
            self._dialog = None
            self._workspace.resume_automatic_focus()
            if closed.switched or self._closing() or self._window() is not window:
                return
            if (previous_focus is not None and previous_focus.get_mapped()
                    and previous_focus.get_toplevel() is window):
                previous_focus.grab_focus()
            elif self._workspace.grid_active():
                self._workspace.focus_grid_available()
            elif previous_project is not None and self._navigator.select_project(previous_project):
                self._workspace.show_project(previous_project)
            else:
                self._navigator.view.grab_focus()

        dialog = TerminalSwitcher(window, open_terminal)
        self._dialog = dialog
        dialog.connect("destroy", restore_focus)
        dialog.show_rows(build_rows(self._store.layout, self._store.terminal_states, remember_tab))
        dialog.show_all()
        dialog.focus_filter()
        dialog.present()

    def state_changed(self, terminal_id: str, state: TerminalState) -> None:
        if self._dialog is not None:
            self._dialog.update_state(terminal_id, state)


class TerminalSwitcher(Gtk.Dialog):
    """Browse existing tabs without moving focus in the workspace."""

    def __init__(self, parent: Gtk.Window, on_open: Callable[[str, str], bool]) -> None:
        super().__init__(
            title="Go to Terminal", transient_for=parent, modal=True,
            destroy_with_parent=True,
        )
        self.set_default_size(660, 360)
        self.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        self._open_button = self.add_button("_Open Terminal", Gtk.ResponseType.ACCEPT)
        self._open_button.set_sensitive(False)
        self.connect("response", self._respond)
        self.switched = False
        self._on_open = on_open
        self._rows: tuple[SwitcherRow, ...] = ()

        self._filter = Gtk.Entry(placeholder_text="Filter by group, project, or terminal")
        self._filter.get_accessible().set_name("Filter terminals")
        self._filter.connect("changed", self._on_filter_changed)
        self._filter.connect("activate", lambda _: self.response(Gtk.ResponseType.ACCEPT))
        self._filter.connect("key-press-event", self._on_filter_key)

        self._store = Gtk.ListStore(str, str, str, str, str, str)
        self._view = Gtk.TreeView(model=self._store)
        self._view.get_accessible().set_name("Matching terminals")
        self._view.set_enable_search(False)
        self._view.set_activate_on_single_click(True)
        self._view.connect("row-activated", self._on_row_activated)
        self._view.get_selection().connect("changed", self._on_selection_changed)
        for index, title in enumerate(("Group", "Project", "Terminal", "State"), start=2):
            expands = title != "State"
            renderer = Gtk.CellRendererText()
            if expands:
                renderer.props.ellipsize = Pango.EllipsizeMode.END
            column = Gtk.TreeViewColumn(title, renderer, text=index)
            column.set_resizable(True)
            column.set_expand(expands)
            self._view.append_column(column)

        scroll = Gtk.ScrolledWindow()
        scroll.add(self._view)
        self._notice = Gtk.Label(xalign=0, wrap=True)
        self._notice.set_no_show_all(True)
        content = self.get_content_area()
        content.set_border_width(10)
        content.set_spacing(8)
        content.pack_start(self._filter, False, False, 0)
        content.pack_start(scroll, True, True, 0)
        content.pack_start(self._notice, False, False, 0)
        self._render()

    def show_rows(self, rows: Sequence[SwitcherRow]) -> None:
        """Refresh names and states while keeping a surviving selection."""
        wanted = tuple(rows)
        if self._rows != wanted:
            self._rows = wanted
            self._render(self._selected_target())

    def update_state(self, terminal_id: str, state: TerminalState) -> None:
        """Update a status cell while keeping the dialog's target snapshot."""
        self._rows = tuple(
            replace(row, state=state) if row.terminal_id == terminal_id else row
            for row in self._rows
        )
        for item in self._store:
            if item[1] == terminal_id:
                item[5] = state_name(state)
                break

    def focus_filter(self) -> None:
        """Make the filter the keyboard target when the dialog opens."""
        self._filter.grab_focus()

    def _selected_target(self) -> tuple[str, str] | None:
        model, item = self._view.get_selection().get_selected()
        return model.get(item, 0, 1) if item is not None else None

    def _set_notice(self, text: str) -> None:
        self._notice.set_text(text)
        self._notice.set_visible(bool(text))

    def _render(self, selected: tuple[str, str] | None = None) -> None:
        matches = filter_rows(self._rows, self._filter.get_text())
        self._store.clear()
        index = 0
        for position, row in enumerate(matches):
            target = row.project_id, row.terminal_id
            self._store.append((
                *target, row.group_name, row.project_name, row.terminal_name,
                state_name(row.state),
            ))
            if target == selected:
                index = position
        if matches:
            self._select_index(index)
            self._set_notice("")
        else:
            message = "No matching terminals." if self._filter.get_text().strip() else (
                "No terminals in the current layout."
            )
            self._set_notice(message)
            if self.get_mapped():
                self.focus_filter()

    def _select_index(self, index: int) -> None:
        path = Gtk.TreePath.new_from_indices([index])
        self._view.set_cursor(path)
        self._view.scroll_to_cell(path)

    def _on_filter_changed(self, _entry: Gtk.Entry) -> None:
        self._render()

    def _on_filter_key(self, _entry: Gtk.Entry, event: Gdk.EventKey) -> bool:
        if event.keyval not in (Gdk.KEY_Up, Gdk.KEY_Down):
            return False
        if event.state & Gtk.accelerator_get_default_mod_mask():
            return False
        model, item = self._view.get_selection().get_selected()
        if item is not None:
            index, = model.get_path(item).get_indices()
            step = -1 if event.keyval == Gdk.KEY_Up else 1
            self._select_index(min(max(index + step, 0), len(self._store) - 1))
        return True

    def _on_row_activated(self, _view, path, _column) -> None:
        self._activate(*self._store.get(self._store.get_iter(path), 0, 1))

    def _on_selection_changed(self, selection: Gtk.TreeSelection) -> None:
        self._open_button.set_sensitive(selection.get_selected()[1] is not None)

    def _respond(self, _dialog: Gtk.Dialog, response: int) -> None:
        if response == Gtk.ResponseType.ACCEPT:
            if target := self._selected_target():
                self._activate(*target)
            return
        self.destroy()

    def _activate(self, project_id: str, terminal_id: str) -> None:
        if self._on_open(project_id, terminal_id):
            self.switched = True
            self.destroy()
        else:
            message = "That terminal is no longer available."
            self._set_notice(message)
            announce(self._notice, message)
            self.focus_filter()
