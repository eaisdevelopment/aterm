"""Per-project tabbed workspaces.

A Gtk.Stack holds one Gtk.Notebook per project, keyed by stable project id.
Switching projects changes the visible stack child; it never removes or
reparents notebooks, so terminal attachments and tabs survive.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Callable, Literal, Protocol

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango  # noqa: E402

from aterm.grid import TerminalGrid  # noqa: E402
from aterm.model import Project, Terminal  # noqa: E402
from aterm.state import TerminalState  # noqa: E402
from aterm.terminal_status import apply_status, state_name  # noqa: E402
from aterm.viewer import DIRTY_MARK  # noqa: E402

TAB_LABEL_MAX_WIDTH_CHARS = 24
TAB_LABEL_MIN_WIDTH_CHARS = 6
TabOrderKey = tuple[Literal["terminal", "file"], str]


class _TerminalName(Gtk.Label):
    """Keep normal names readable in a notebook's minimum-width tab strip."""

    def do_get_preferred_width(self) -> tuple[int, int]:
        minimum, natural = Gtk.Label.do_get_preferred_width(self)
        text = self.get_text()
        if len(text) > TAB_LABEL_MAX_WIDTH_CHARS:
            return minimum, natural
        width, _height = self.create_pango_layout(text).get_pixel_size()
        natural = max(natural, width)
        return natural, natural


def _set_tab_label_text(label: Gtk.Label, text: str) -> None:
    """Keep the label's requested width in step with its text."""
    label.set_text(text)
    label.set_width_chars(max(1, min(len(text), TAB_LABEL_MIN_WIDTH_CHARS)))
    if isinstance(label, _TerminalName):
        label.set_tooltip_text(text)


class TabLike(Protocol):
    widget: Gtk.Widget

    def grab_focus(self) -> None: ...

    def destroy(self) -> None: ...

    def disconnect_handlers(self) -> None: ...


@dataclass
class _TabEntry:
    page: Gtk.Widget
    tab: TabLike
    label_box: Gtk.Box
    label: Gtk.Label
    close_button: Gtk.Button
    base_label: str
    popup: Callable[[object, Gtk.Widget], object] | None = None


@dataclass(kw_only=True)
class _TerminalEntry(_TabEntry):
    terminal: Terminal
    status_label: Gtk.Label
    mark_label: Gtk.Label
    state: TerminalState | None = None
    activity: str | None = None
    activity_colour: str = ""


class ProjectWorkspace:
    def __init__(self, project: Project) -> None:
        self.project = project
        self.notebook = Gtk.Notebook()
        self.notebook.set_scrollable(True)
        self.tabs: dict[str, _TerminalEntry] = {}
        self.viewers: dict[str, _TabEntry] = {}
        self.reorder_handler: int
        self.tab_drag_origin: tuple[Gtk.Widget, Gtk.Widget | None] | None = None


class Workspace(Gtk.Stack):
    def __init__(
        self, *, on_add_project: Callable[[], None] | None = None,
        on_tab_order_changed: Callable[[str], None] | None = None,
        on_tab_reveal: Callable[[], None] | None = None,
        on_metadata_changed: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self._projects: dict[str, ProjectWorkspace] = {}
        self._visible_project_id: str | None = None
        self._on_tab_order_changed = on_tab_order_changed
        self._on_tab_reveal = on_tab_reveal
        self._on_metadata_changed = on_metadata_changed

        blank = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        blank.set_valign(Gtk.Align.CENTER)
        blank.set_halign(Gtk.Align.CENTER)
        blank.set_margin_start(16)
        blank.set_margin_end(16)
        message = Gtk.Label(label=(
            "Select a project or add a project folder to get started."
            if on_add_project is not None else
            "Select a project to open its terminal workspace"
        ))
        message.set_line_wrap(True)
        message.set_justify(Gtk.Justification.CENTER)
        blank.pack_start(message, False, False, 0)
        if on_add_project is not None:
            add_project = Gtk.Button(label="Add Project", halign=Gtk.Align.CENTER)
            add_project.connect("clicked", lambda *_: on_add_project())
            blank.pack_start(add_project, False, False, 0)
        self.add_named(blank, "none")
        self._grid = TerminalGrid(on_close=self.exit_grid)
        self._on_grid_exit = None
        self._on_reset = None
        self._grid_group = None
        self._focus_source_id = None
        self._focus_epoch = 0
        self._focus_suspensions = 0
        self.add_named(self._grid, "grid")
        self.show_all()
        self.set_visible_child_name("none")

    # ---- group grid ----------------------------------------------------

    def enter_grid(self, group) -> None:
        """Show every terminal of ``group`` tiled, moving the live widgets.

        Moving a VTE widget between containers does not touch the tmux
        session behind it, so processes and scrollback survive the visit.
        """
        self._grid_group = group
        cells = []
        states = []
        for project in group.projects:
            workspace = self._projects.get(project.id)
            if workspace is None:
                continue
            for entry in workspace.tabs.values():
                cells.append((f"{project.name} · {entry.base_label}", entry.tab.widget))
                if entry.state is not None:
                    states.append((entry.tab.widget, entry.state))
        count = len(cells)
        suffix = "terminal" if count == 1 else "terminals"
        self._grid.title_label.set_text(f"{group.name} — {count} {suffix}")
        if cells != [(title, widget) for title, widget, _frame in self._grid.cells]:
            self._grid.set_cells(cells)
            for widget, state in states:
                self._grid.set_cell_state(widget, state)
        self.set_visible_child_name("grid")

    def refresh_grid(self) -> None:
        """Re-read the group's terminals while the grid is on screen."""
        if self._grid_group is not None:
            self.enter_grid(self._grid_group)

    def exit_grid(self, reveal: bool = True) -> None:
        """Put every terminal back into its own tab.

        ``set_cells([])`` first: it detaches the live widgets from the cell
        boxes, so the boxes can go without destroying the tabs inside them
        (STB-02). Only then is each widget packed back into its page.
        """
        self._grid.set_cells([])
        for workspace in self._projects.values():
            for entry in workspace.tabs.values():
                widget = entry.tab.widget
                if widget.get_parent() is None:
                    entry.page.pack_start(widget, True, True, 0)
                    entry.page.show_all()
                    widget.queue_draw()
        self._grid_group = None
        if reveal:
            self.show_project(self._visible_project_id)
        # Whoever left the grid - its own button, a project switch or a file
        # opened over it - the app has to re-sync controls that depend on it.
        if self._on_grid_exit is not None:
            self._on_grid_exit()

    def set_on_reset(self, callback) -> None:
        """Register a callback run when the whole workspace is rebuilt."""
        self._on_reset = callback

    def set_on_grid_exit(self, callback) -> None:
        """Register a callback run after the grid is left, by any route."""
        self._on_grid_exit = callback

    def focus_grid_available(self, preferred=None) -> None:
        """Give the keyboard to something the grid is actually showing.

        A tab created while the grid is on screen is not the visible page, so
        focusing it leaves focus nowhere at all. Prefer the new terminal's own
        widget when the grid has mapped it, otherwise the first mapped cell,
        and the grid's own button as a last resort (STB-02, CRIT-08).
        """
        if preferred is not None and preferred.widget.get_mapped():
            preferred.grab_focus()
            return
        for _title, widget, _frame in self._grid.cells:
            if widget.get_mapped():
                widget.grab_focus()
                return
        self._grid.close_button.grab_focus()

    def grid_active(self) -> bool:
        return self._grid_group is not None

    def grid_group_id(self) -> str | None:
        return self._grid_group.id if self._grid_group is not None else None

    def grid_has_placeholder(self) -> bool:
        return self._grid.has_placeholder()

    def visible_child_name(self) -> str | None:
        return self.get_visible_child_name()

    def ensure_project(self, project: Project) -> ProjectWorkspace:
        workspace = self._projects.get(project.id)
        if workspace is None:
            workspace = ProjectWorkspace(project)
            notebook = workspace.notebook
            notebook.connect("popup-menu", self._on_viewer_popup, workspace)
            notebook.connect("button-press-event", self._remember_tab_drag_origin, workspace)
            notebook.connect("event-after", self._clear_tab_drag_origin, workspace)
            workspace.reorder_handler = notebook.connect(
                "page-reordered", self._on_page_reordered, workspace,
            )
            self._projects[project.id] = workspace
            self.add_named(notebook, project.id)
            notebook.show_all()
        return workspace

    def add_terminal(
        self,
        project: Project,
        terminal: Terminal,
        tab: TabLike,
        *,
        on_close: Callable[[Project, Terminal], object],
        on_rename: Callable[[Project, Terminal], object] | None = None,
        on_context_menu: Callable[[object], object] | None = None,
        reveal: bool = True,
        select: bool = True,
    ) -> None:
        workspace = self.ensure_project(project)
        terminal_id = terminal.id
        if terminal_id in workspace.tabs:
            return

        def terminal_action(callback: Callable[[Project, Terminal], object]) -> None:
            entry = workspace.tabs.get(terminal_id)
            if entry is not None:
                callback(workspace.project, entry.terminal)

        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        page.pack_start(tab.widget, True, True, 0)

        label_box, label, close = self._tab_label(
            terminal.name,
            lambda: terminal_action(on_close),
            on_rename=(
                (lambda: terminal_action(on_rename))
                if on_rename is not None
                else None
            ),
            close_tooltip="Close terminal",
            on_context_menu=on_context_menu,
            terminal_name=True,
        )
        status = Gtk.Label()
        status.set_no_show_all(True)
        label_box.pack_start(status, False, False, 0)
        label_box.reorder_child(status, 1)
        mark = Gtk.Label(label="Marked")
        mark.set_no_show_all(True)
        mark.set_visible(terminal.marked)
        label_box.pack_start(mark, False, False, 0)
        label_box.reorder_child(mark, 2)
        index = workspace.notebook.append_page(page, label_box)
        workspace.notebook.set_tab_reorderable(page, True)
        page.show_all()
        label_box.show_all()
        if select:
            workspace.notebook.set_current_page(index)

        entry = _TerminalEntry(
            page, tab, label_box, label, close, terminal.name,
            terminal=terminal, status_label=status, mark_label=mark,
        )
        workspace.tabs[terminal_id] = entry
        self._describe_close(project, entry, project.path)
        self._describe_terminal(workspace, entry)
        if self._grid_group is not None:
            # The grid is the page on screen, so its new cell is the reveal.
            self.refresh_grid()
        elif reveal:
            self.show_project(project.id)
        self._metadata_changed()

    def add_viewer(
        self,
        project: Project,
        key: str,
        tab: TabLike,
        label: str,
        *,
        on_close: Callable[[Project, str], object],
        reveal: bool = True,
        on_context_menu: Callable[[object, Gtk.Widget | None], object] | None = None,
        select: bool = True,
    ) -> None:
        workspace = self.ensure_project(project)
        if key in workspace.viewers:
            return

        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        page.pack_start(tab.widget, True, True, 0)
        label_box, label_widget, close = self._tab_label(
            label,
            lambda: on_close(workspace.project, key),
            close_tooltip="Close file",
            on_context_menu=(
                (lambda event: on_context_menu(event, None))
                if on_context_menu is not None else None
            ),
        )
        index = workspace.notebook.append_page(page, label_box)
        workspace.notebook.set_tab_reorderable(page, True)
        page.show_all()
        label_box.show_all()
        if select:
            workspace.notebook.set_current_page(index)

        entry = _TabEntry(page, tab, label_box, label_widget, close, label, on_context_menu)
        workspace.viewers[key] = entry
        self._describe_close(workspace.project, entry, key)
        if reveal:
            self.show_project(project.id)
        self._metadata_changed()

    def _metadata_changed(self) -> None:
        if self._on_metadata_changed is not None:
            self._on_metadata_changed()

    def _on_viewer_popup(self, notebook: Gtk.Notebook, workspace: ProjectWorkspace) -> bool:
        """Handle the notebook's standard popup binding on a file tab."""
        window = notebook.get_toplevel()
        if not isinstance(window, Gtk.Window):
            return False
        focus = window.get_focus()
        if focus is None:
            return False
        page = notebook.get_nth_page(notebook.get_current_page())
        for entry in workspace.viewers.values():
            on_tab = (
                entry.page is page if focus is notebook else focus.is_ancestor(entry.label_box)
            )
            if on_tab and entry.popup is not None:
                entry.popup(Gtk.get_current_event(), entry.label_box)
                return True
        return False

    @property
    def focus_epoch(self) -> int:
        """Identify the workspace focus context when an asynchronous job starts."""
        return self._focus_epoch

    def suspend_automatic_focus(self) -> None:
        """Keep jobs started before or during a modal chooser from taking focus."""
        self._focus_epoch += 1
        self._focus_suspensions += 1
        self.cancel_pending_focus()

    def resume_automatic_focus(self) -> None:
        """Allow new commands to reveal and focus their results."""
        self._focus_epoch += 1
        self._focus_suspensions -= 1

    def allows_automatic_focus(self, epoch: int | None = None) -> bool:
        """Check whether a completion may still reveal or focus its result."""
        return (
            self._focus_suspensions == 0
            and (epoch is None or self._focus_epoch == epoch)
        )

    def cancel_pending_focus(self) -> None:
        """Drop a focus request that has not run yet.

        Focus is deferred to the idle queue, so a request made by a click can
        still be waiting when the selection moves again - by another click or
        by an arrow key. Nothing cancels it, and it would then hand the
        keyboard to a terminal the user has already left (C-01/UI-01 race).
        """
        if self._focus_source_id is None:
            return
        try:
            GLib.source_remove(self._focus_source_id)
        except Exception:  # noqa: BLE001 - already run or already removed
            pass
        self._focus_source_id = None

    def show_project(
        self, project_id: str | None, focus: bool = True
    ) -> None:
        """Show a project's tabs, optionally handing it the keyboard.

        ``focus=False`` is for keyboard browsing of the navigator: the
        cursor moved, but the user has not chosen a terminal, so keystrokes
        must stay in the tree (UI-01).
        """
        # Every selection change, keyboard or pointer, supersedes a focus
        # request still waiting in the idle queue.
        self.cancel_pending_focus()
        # While the grid is on screen the terminals are its children, so a tab
        # shown without putting them back would be blank (UX-01).
        if self._grid_group is not None:
            self.exit_grid(reveal=False)

        workspace = self._projects.get(project_id) if project_id else None
        if workspace is None:
            self._visible_project_id = None
            self.set_visible_child_name("none")
            return

        self._visible_project_id = project_id
        self.set_visible_child_name(project_id)

        if not focus:
            return

        current_index = workspace.notebook.get_current_page()
        if current_index >= 0:
            current_page = workspace.notebook.get_nth_page(current_index)
            for entry in (
                tuple(workspace.tabs.values())
                + tuple(workspace.viewers.values())
            ):
                if entry.page is current_page:
                    # The click that changed the selection is still inside
                    # GtkTreeView's button-press handler, and that handler
                    # grabs focus for the tree *after* this signal. Focusing
                    # synchronously is therefore undone; the idle callback runs
                    # once the event has finished (C-01).
                    self._focus_source_id = GLib.idle_add(
                        _focus_once, self, project_id, entry
                    )
                    break

    def visible_project_id(self) -> str | None:
        return self._visible_project_id

    def notebook_for(self, project_id: str) -> Gtk.Notebook:
        return self._projects[project_id].notebook

    @staticmethod
    def _tab_pages(workspace: ProjectWorkspace) -> dict[TabOrderKey, Gtk.Widget]:
        return {
            **{("terminal", key): entry.page for key, entry in workspace.tabs.items()},
            **{("file", key): entry.page for key, entry in workspace.viewers.items()},
        }

    def tab_order(self, project_id: str) -> list[TabOrderKey]:
        """Return the existing terminal and file identities in notebook order."""
        workspace = self._projects.get(project_id)
        if workspace is None:
            return []
        notebook = workspace.notebook
        keys = {page: key for key, page in self._tab_pages(workspace).items()}
        return [
            keys[page] for index in range(notebook.get_n_pages())
            if (page := notebook.get_nth_page(index)) in keys
        ]

    def apply_tab_order(self, project_id: str, order: Iterable[TabOrderKey]) -> None:
        """Apply known identities first and leave omitted tabs in relative order."""
        workspace = self._projects.get(project_id)
        if workspace is None:
            return
        notebook = workspace.notebook
        pages = self._tab_pages(workspace)
        wanted = dict.fromkeys(key for key in order if key in pages)
        wanted.update(dict.fromkeys(self.tab_order(project_id)))
        with notebook.handler_block(workspace.reorder_handler):
            for index, key in enumerate(wanted):
                page = pages[key]
                if notebook.page_num(page) != index:
                    notebook.reorder_child(page, index)

    @staticmethod
    def _remember_tab_drag_origin(
        notebook: Gtk.Notebook, event: Gdk.EventButton, workspace: ProjectWorkspace,
    ) -> bool:
        if event.type == Gdk.EventType.BUTTON_PRESS and event.button == 1:
            index = notebook.get_current_page()
            window = notebook.get_toplevel()
            if index >= 0 and isinstance(window, Gtk.Window):
                workspace.tab_drag_origin = notebook.get_nth_page(index), window.get_focus()
        return False

    @staticmethod
    def _clear_tab_drag_origin(
        _notebook: Gtk.Notebook, event: Gdk.Event, workspace: ProjectWorkspace,
    ) -> None:
        if event.type == Gdk.EventType.BUTTON_RELEASE and event.button == 1:
            workspace.tab_drag_origin = None

    def _on_page_reordered(
        self, notebook: Gtk.Notebook, _page: Gtk.Widget, _index: int, workspace: ProjectWorkspace,
    ) -> None:
        # GTK selects the pressed tab before it knows whether the press is a drag.
        # Restore the page and keyboard target once GTK commits the new order.
        if workspace.tab_drag_origin is not None:
            page, focus = workspace.tab_drag_origin
            workspace.tab_drag_origin = None
            index = notebook.page_num(page)
            if index >= 0 and index != notebook.get_current_page():
                notebook.set_current_page(index)
            if focus is not None and focus.get_mapped() and focus.get_toplevel() == notebook.get_toplevel():
                focus.grab_focus()
        if self._on_tab_order_changed is not None:
            self._on_tab_order_changed(workspace.project.id)
        self._metadata_changed()

    def tabs(self):
        """Yield every open terminal and viewer tab across all projects."""
        for workspace in self._projects.values():
            for entry in workspace.tabs.values():
                yield entry.tab
            for entry in workspace.viewers.values():
                yield entry.tab

    def tab_for_viewer(self, project_id: str, key: str) -> TabLike | None:
        workspace = self._projects.get(project_id)
        if workspace is None:
            return None
        entry = workspace.viewers.get(key)
        return entry.tab if entry is not None else None

    def viewer_label_text(self, project_id: str, key: str) -> str | None:
        workspace = self._projects.get(project_id)
        if workspace is None:
            return None
        entry = workspace.viewers.get(key)
        return entry.label.get_text() if entry is not None else None

    def viewer_entries(self):
        """Yield (project_id, key, tab) for every open viewer."""
        for project_id, workspace in self._projects.items():
            for key, entry in workspace.viewers.items():
                yield project_id, key, entry.tab

    def retitle_viewer(self, project_id: str, key: str, base_label: str) -> None:
        """Rename a viewer tab, keeping its unsaved marker if it has one."""
        workspace = self._projects.get(project_id)
        if workspace is None:
            return
        entry = workspace.viewers.get(key)
        if entry is None:
            return
        dirty = entry.label.get_text().startswith(DIRTY_MARK)
        entry.base_label = base_label
        entry.label.set_text(
            f"{DIRTY_MARK} {base_label}" if dirty else base_label
        )
        self._describe_close(workspace.project, entry, key)

    def set_viewer_dirty(self, project_id: str, key: str, dirty: bool) -> None:
        """Mark a viewer tab as having unsaved edits."""
        workspace = self._projects.get(project_id)
        if workspace is None:
            return
        entry = workspace.viewers.get(key)
        if entry is None:
            return
        base = entry.base_label or entry.label.get_text()
        entry.label.set_text(f"{DIRTY_MARK} {base}" if dirty else base)

    def show_viewer(self, project_id: str, key: str) -> bool:
        workspace = self._projects.get(project_id)
        if workspace is None:
            return False
        entry = workspace.viewers.get(key)
        if entry is None:
            return False
        index = workspace.notebook.page_num(entry.page)
        if index < 0:
            return False
        if self._on_tab_reveal is not None:
            self._on_tab_reveal()
        workspace.notebook.set_current_page(index)
        self.show_project(project_id)
        return True

    def remove_project(self, project_id: str, *, notify: bool = True) -> None:
        """Destroy a removed project's viewers and its stack page."""
        workspace = self._projects.pop(project_id, None)
        if workspace is None:
            return
        for entry in list(workspace.tabs.values()):
            entry.tab.destroy()
        for entry in list(workspace.viewers.values()):
            entry.tab.destroy()
        if self._visible_project_id == project_id:
            self._visible_project_id = None
            if not self.grid_active():
                self.set_visible_child_name("none")
        self.remove(workspace.notebook)
        if notify:
            self._metadata_changed()

    def reset(self) -> None:
        """Destroy every tab and notebook without touching any tmux session.

        Used when explicitly replacing the hierarchy with a saved layout. VTE
        destruction only detaches the client; the session keeps running.
        """
        self.cancel_pending_focus()
        for project_id in list(self._projects):
            self.remove_project(project_id, notify=False)
        # A reset replaces the world every async completion belonged to. Bump
        # the generation here, at the one place the world changes, so a caller
        # cannot forget it (ARC-50).
        if self._on_reset is not None:
            self._on_reset()

    def remove_viewer(self, project_id: str, key: str):
        workspace = self._projects.get(project_id)
        if workspace is None:
            return None
        entry = workspace.viewers.pop(key, None)
        if entry is None:
            return None
        entry.tab.destroy()
        index = workspace.notebook.page_num(entry.page)
        if index >= 0:
            workspace.notebook.remove_page(index)
        self.show_project(project_id)
        self._metadata_changed()
        return entry.tab

    def tab_for(self, project_id: str, terminal_id: str) -> TabLike | None:
        workspace = self._projects.get(project_id)
        if workspace is None:
            return None
        entry = workspace.tabs.get(terminal_id)
        return entry.tab if entry is not None else None

    def show_terminal(self, project_id: str, terminal_id: str) -> bool:
        """Select a terminal by identity through the normal notebook path."""
        workspace = self._projects.get(project_id)
        entry = workspace.tabs.get(terminal_id) if workspace is not None else None
        if workspace is None or entry is None:
            return False
        page_index = workspace.notebook.page_num(entry.page)
        if page_index < 0:
            return False
        if self._on_tab_reveal is not None:
            self._on_tab_reveal()
        workspace.notebook.set_current_page(page_index)
        self.show_project(project_id)
        return True

    def remove_terminal(self, project_id: str, terminal_id: str, *, reveal: bool = True):
        """Remove a terminal, optionally opening its remaining project tabs."""
        workspace = self._projects.get(project_id)
        if workspace is None:
            return None
        entry = workspace.tabs.pop(terminal_id, None)
        if entry is None:
            return None

        entry.tab.destroy()
        index = workspace.notebook.page_num(entry.page)
        if index >= 0:
            workspace.notebook.remove_page(index)
        if reveal:
            self.show_project(project_id)
        return entry.tab

    def rename_terminal(self, project_id: str, terminal_id: str, name: str) -> None:
        workspace = self._projects.get(project_id)
        if workspace is None:
            return
        entry = workspace.tabs.get(terminal_id)
        if entry is not None:
            entry.base_label = name
            _set_tab_label_text(entry.label, name)
            self._describe_close(workspace.project, entry, workspace.project.path)
            self._describe_terminal(workspace, entry)

    def terminal_label_text(self, project_id: str, terminal_id: str) -> str | None:
        workspace = self._projects.get(project_id)
        if workspace is None:
            return None
        entry = workspace.tabs.get(terminal_id)
        return entry.label.get_text() if entry is not None else None

    def set_terminal_state(self, project_id: str, terminal_id: str, state: TerminalState) -> None:
        workspace = self._projects.get(project_id)
        entry = workspace.tabs.get(terminal_id) if workspace is not None else None
        if entry is None:
            return
        entry.state = state
        apply_status(entry.status_label, state, entry.activity_colour)
        self._grid.set_cell_state(entry.tab.widget, state)
        self._describe_terminal(workspace, entry)

    def set_terminal_mark(self, project_id: str, terminal_id: str, marked: bool) -> None:
        workspace = self._projects.get(project_id)
        entry = workspace.tabs.get(terminal_id) if workspace is not None else None
        if entry is not None:
            entry.mark_label.set_visible(marked)
            self._describe_terminal(workspace, entry)

    def set_terminal_activity(
        self, project_id: str, terminal_id: str, activity: str | None,
        colour: str = "",
    ) -> None:
        workspace = self._projects.get(project_id)
        entry = workspace.tabs.get(terminal_id) if workspace is not None else None
        if entry is not None and (entry.activity != activity or entry.activity_colour != colour):
            entry.activity = activity
            entry.activity_colour = colour
            apply_status(entry.status_label, entry.state or TerminalState.CONNECTING, colour)
            if activity:
                entry.status_label.set_tooltip_text(f"{state_name(entry.state or TerminalState.CONNECTING)} · {activity}")
                entry.status_label.get_accessible().set_description(activity)
            self._describe_terminal(workspace, entry)

    def refresh_project_accessibility(self, project_id: str) -> None:
        workspace = self._projects.get(project_id)
        if workspace is None:
            return
        for entry in workspace.tabs.values():
            self._describe_close(workspace.project, entry, workspace.project.path)
            self._describe_terminal(workspace, entry)
        for key, entry in workspace.viewers.items():
            self._describe_close(workspace.project, entry, key)

    @staticmethod
    def _describe_close(project: Project, entry: _TabEntry, path: str) -> None:
        accessible = entry.close_button.get_accessible()
        accessible.set_name(f"Close {entry.base_label} in {project.name}")
        accessible.set_description(path)

    @staticmethod
    def _describe_terminal(workspace: ProjectWorkspace, entry: _TerminalEntry) -> None:
        project = workspace.project
        name = f"{entry.base_label} in {project.name}"
        status = state_name(entry.state or TerminalState.CONNECTING)
        details = []
        if entry.mark_label.get_visible():
            details.append("Marked")
        if entry.activity is not None and entry.activity not in (status, *details):
            details.append(entry.activity)
        details.append(project.path)
        description = ". ".join((status, *details))
        widget = entry.tab.widget
        widgets = [entry.label_box, widget]
        if (
            isinstance(widget, Gtk.Stack)
            and (child := widget.get_child_by_name("terminal")) is not None
        ):
            widgets.append(child.get_child() if isinstance(child, Gtk.Overlay) else child)
        for target in widgets:
            accessible = target.get_accessible()
            if accessible.get_name() != name:
                accessible.set_name(name)
            if accessible.get_description() != description:
                accessible.set_description(description)

        # Orca reads the notebook's page-tab object when focus is on the tab
        # strip. GTK exposes that object separately from the tab-label widget.
        index = workspace.notebook.page_num(entry.page)
        if index >= 0:
            page_tab = workspace.notebook.get_accessible().ref_accessible_child(index)
            if page_tab is not None:
                page_name = f"{name}. {status}"
                page_description = ". ".join(details)
                if page_tab.get_name() != page_name:
                    page_tab.set_name(page_name)
                if page_tab.get_description() != page_description:
                    page_tab.set_description(page_description)

    def current_workspace_terminal(self, focus: Gtk.Widget | None) -> str | None:
        """Resolve the notebook tab or the grid terminal receiving focus."""
        if self._grid_group is None:
            return (
                self.current_terminal_id(self._visible_project_id)
                if self._visible_project_id is not None else None
            )
        if focus is None:
            return None
        for project in self._grid_group.projects:
            workspace = self._projects.get(project.id)
            if workspace is None:
                continue
            for terminal_id, entry in workspace.tabs.items():
                widget = entry.tab.widget
                if focus is widget or focus.is_ancestor(widget):
                    return terminal_id
        return None

    def current_terminal_id(self, project_id: str) -> str | None:
        workspace = self._projects.get(project_id)
        if workspace is None:
            return None
        current_index = workspace.notebook.get_current_page()
        if current_index < 0:
            return None
        current_page = workspace.notebook.get_nth_page(current_index)
        for terminal_id, entry in workspace.tabs.items():
            if entry.page is current_page:
                return terminal_id
        return None

    @staticmethod
    def _tab_label(
        name: str,
        on_close: Callable[[], object],
        on_rename: Callable[[], object] | None = None,
        close_tooltip: str = "Close",
        on_context_menu: Callable[[object], object] | None = None,
        *,
        terminal_name: bool = False,
    ) -> tuple[Gtk.Box, Gtk.Label, Gtk.Button]:
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        label = _TerminalName() if terminal_name else Gtk.Label()
        from aterm.ui_style import role
        role(label, "tab-name")
        label.set_ellipsize(Pango.EllipsizeMode.END)
        label.set_max_width_chars(TAB_LABEL_MAX_WIDTH_CHARS)
        # Reserve space for a short name while letting long names yield to
        # the status, mark and close controls in a narrow workspace.
        _set_tab_label_text(label, name)

        if on_rename is None and on_context_menu is None:
            box.pack_start(label, True, True, 0)
        else:
            event_box = Gtk.EventBox()
            event_box.add(label)
            if on_rename is not None:
                event_box.set_tooltip_text("Double-click to rename")

            def on_press(widget, event):
                if event.button == 3 and on_context_menu is not None:
                    on_context_menu(event)
                    return True
                double = getattr(Gdk.EventType, "_2BUTTON_PRESS", None)
                if on_rename is not None and double is not None and event.type == double:
                    on_rename()
                    return True
                return False

            event_box.connect("button-press-event", on_press)
            box.pack_start(event_box, True, True, 0)

        close = Gtk.Button()
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.set_focus_on_click(False)
        close.set_tooltip_text(close_tooltip)
        close.add(
            Gtk.Image.new_from_icon_name(
                "window-close-symbolic", Gtk.IconSize.MENU
            )
        )
        close.connect("clicked", lambda *_: on_close())

        box.pack_start(close, False, False, 0)
        box.show_all()
        return box, label, close


def _focus_once(workspace, project_id, entry) -> bool:
    """Focus a tab once, from the idle queue. False so it is not repeated.

    By the time the idle runs the tab may have been closed, or the user may
    have moved on again; focusing a widget that is no longer on screen would at
    best do nothing and at worst touch a destroyed object and emit a GTK
    warning, which the launch check treats as a failure (C-01 audit).
    """
    # What is on screen now, not what was on screen when the click happened:
    # another project or the grid may have taken over while this waited in the
    # idle queue, and the old notebook still reports a current page (C-01 audit).
    workspace._focus_source_id = None
    if workspace.visible_project_id() != project_id or workspace.grid_active():
        return False
    current = workspace._projects.get(project_id)
    if current is None or entry.page.get_parent() is not current.notebook:
        return False
    index = current.notebook.get_current_page()
    if index < 0 or current.notebook.get_nth_page(index) is not entry.page:
        return False
    # A widget that is not on screen - a page hidden while the grid holds its
    # terminals, say - cannot take the keyboard, and grabbing focus there moves
    # the input target to nowhere (CRIT-08). Skip only when the window itself is
    # mapped: before the window is shown nothing is mapped, and focusing is
    # still the right thing to do.
    widget = entry.tab.widget
    toplevel = widget.get_toplevel()
    if (
        not widget.get_mapped()
        and hasattr(toplevel, "get_mapped")
        and toplevel.get_mapped()
    ):
        return False
    try:
        entry.tab.grab_focus()
    except Exception:  # noqa: BLE001 - the tab is gone; nothing to focus
        return False
    return False
