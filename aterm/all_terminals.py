"""Display the active layout's terminals without moving their widgets."""

from __future__ import annotations

from collections.abc import Callable

from gi.repository import Gdk, Gtk, Pango

from aterm.navigator import Navigator
from aterm.state import StateStore
from aterm.switcher_rows import build_rows
from aterm.terminal_status import state_name
from aterm.workspace import TabLike, Workspace


class AllTerminals(Gtk.Stack):
    """Show terminal state and jump to a tab by its stable project and terminal IDs."""

    def __init__(
        self, store: StateStore, workspace: Workspace, navigator: Navigator, *,
        open_recovery: Callable[[], None], on_visibility: Callable[[], None],
    ) -> None:
        super().__init__()
        self.set_hhomogeneous(False)
        self.set_vhomogeneous(False)
        self._state = store
        self._workspace = workspace
        self._navigator = navigator
        self._on_visibility = on_visibility
        self._previous_focus: Gtk.Widget | None = None
        self._targets: dict[tuple[str, str], TabLike] = {}
        self._generation = 0

        self.page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.page.set_border_width(8)
        self.page.connect("key-press-event", self._on_key_press)
        toolbar = Gtk.Box(spacing=8)
        self.back = Gtk.Button.new_with_mnemonic("_Back to Workspace")
        self.back.connect("clicked", lambda *_: self.close())
        toolbar.pack_start(self.back, False, False, 0)
        title = Gtk.Label(label="All Terminals", xalign=0)
        toolbar.pack_start(title, True, True, 0)
        self.recover = Gtk.Button(label="Recover Terminals…")
        self.recover.set_no_show_all(True)
        self.recover.connect("clicked", lambda *_: open_recovery())
        toolbar.pack_end(self.recover, False, False, 0)
        self.page.pack_start(toolbar, False, False, 0)

        self.rows = Gtk.ListStore(str, str, str, str, str, str)
        self.view = Gtk.TreeView(model=self.rows)
        self.view.set_enable_search(False)
        self.view.set_tooltip_column(4)
        self.view.get_accessible().set_name("All Terminals in the current layout")
        self.view.connect("row-activated", self._on_row_activated)
        self.view.get_selection().connect("changed", self._on_selection_changed)
        for index, heading in enumerate(("Group", "Project", "Terminal", "State"), start=2):
            renderer = Gtk.CellRendererText()
            column = Gtk.TreeViewColumn(heading, renderer, text=index)
            column.set_resizable(True)
            if heading != "State":
                renderer.props.ellipsize = Pango.EllipsizeMode.END
                column.set_expand(True)
            self.view.append_column(column)
        scroll = Gtk.ScrolledWindow()
        scroll.add(self.view)
        self.page.pack_start(scroll, True, True, 0)

        footer = Gtk.Box(spacing=8)
        self._notice = Gtk.Label(xalign=0, wrap=True)
        footer.pack_start(self._notice, True, True, 0)
        self.open = Gtk.Button.new_with_mnemonic("_Open Terminal")
        self.open.set_sensitive(False)
        self.open.connect("clicked", self._open_selected)
        footer.pack_end(self.open, False, False, 0)
        self.page.pack_end(footer, False, False, 0)

        self.add_named(self._workspace, "workspace")
        self.add_named(self.page, "all-terminals")
        self.set_visible_child(self._workspace)

    @property
    def active(self) -> bool:
        return self.get_visible_child() is self.page

    def show_overview(self) -> None:
        window = self.get_toplevel()
        if not isinstance(window, Gtk.Window):
            return
        if not self.active:
            self._previous_focus = window.get_focus()
            self._workspace.suspend_automatic_focus()
            self.set_visible_child(self.page)
            self._on_visibility()
        self.refresh()
        self.view.grab_focus()

    def close(self, *, restore_focus: bool = True) -> None:
        if not self.active:
            return
        self.set_visible_child(self._workspace)
        self._workspace.resume_automatic_focus()
        self._targets.clear()
        previous, self._previous_focus = self._previous_focus, None
        self._on_visibility()
        if restore_focus:
            if previous is not None and previous.get_mapped():
                previous.grab_focus()
            elif self._workspace.grid_active():
                self._workspace.focus_grid_available()
            else:
                self._navigator.view.grab_focus()

    def refresh(self) -> None:
        if not self.active:
            return
        selected = self._selection()
        entries = build_rows(self._state.layout, self._state.terminal_states, lambda *_: True)
        values = [(row.project_id, row.terminal_id, row.group_name, row.project_name,
                   row.terminal_name, state_name(row.state)) for row in entries]
        self._generation = self._state.generation
        self._targets = {
            (project_id, terminal_id): tab
            for project_id, terminal_id, *_ in values
            if (tab := self._workspace.tab_for(project_id, terminal_id)) is not None
        }
        if [(row[0], row[1]) for row in self.rows] == [row[:2] for row in values]:
            for model_row, value in zip(self.rows, values):
                for index in range(2, len(value)):
                    if model_row[index] != value[index]:
                        model_row[index] = value[index]
        else:
            self.rows.clear()
            for value in values:
                row = self.rows.append(value)
                if value[:2] == selected:
                    self.view.set_cursor(self.rows.get_path(row))
        self.recover.set_visible(bool(self._state.layout.outside_layout))
        if selected is None:
            first = self.rows.get_iter_first()
            if first is not None:
                self.view.set_cursor(self.rows.get_path(first))
        self._on_selection_changed(self.view.get_selection())

    def _selection(self) -> tuple[str, str] | None:
        model, selected = self.view.get_selection().get_selected()
        return tuple(model.get(selected, 0, 1)) if selected is not None else None

    def _on_selection_changed(self, selection: Gtk.TreeSelection) -> None:
        model, selected = selection.get_selected()
        target = self._selection()
        available = target in self._targets
        self.open.set_sensitive(available)
        if selected is None:
            message = "Select a terminal." if len(self.rows) else "No terminals in the current layout."
        elif available:
            group, project, terminal = model.get(selected, 2, 3, 4)
            message = f"Open {terminal} in {group} / {project}"
        else:
            message = "That terminal tab is unavailable."
        self._notice.set_text(message)

    def _on_key_press(self, _widget: Gtk.Widget, event: Gdk.EventKey) -> bool:
        if event.keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _open_selected(self, _button: Gtk.Button) -> None:
        if selected := self._selection():
            self._jump(*selected)

    def _on_row_activated(
        self, _view: Gtk.TreeView, path: Gtk.TreePath, _column: Gtk.TreeViewColumn,
    ) -> None:
        self._jump(*self.rows.get(self.rows.get_iter(path), 0, 1))

    def _jump(self, project_id: str, terminal_id: str) -> None:
        if not self.active:
            return
        entry = self._state.terminal(terminal_id)
        expected = self._targets.get((project_id, terminal_id))
        if (self._generation == self._state.generation and entry is not None
                and entry[0].id == project_id and expected is not None
                and self._workspace.tab_for(project_id, terminal_id) is expected
                and self._navigator.select_project(project_id)
                and self._workspace.show_terminal(project_id, terminal_id)):
            return
        self._notice.set_text("That terminal tab is unavailable.")
