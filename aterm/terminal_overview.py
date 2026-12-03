"""Present terminal state consistently across the workspace and navigator."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from aterm.model import find_project
from aterm.navigator import KIND_GROUP, KIND_PROJECT, Navigator
from aterm.state import StateStore, TerminalState
from aterm.terminal import TerminalTab
from aterm.terminal_status import summary
from aterm.workspace import Workspace


class TerminalOverview:
    """Use the same observation for tab labels, grid cells, counts and titles."""

    def __init__(
        self,
        store: StateStore,
        workspace: Workspace,
        navigator: Navigator,
        *,
        window: Callable[[], Gtk.Window | None],
        window_title: str,
        on_refreshed: Callable[[bool], None],
    ) -> None:
        self._store = store
        self._workspace = workspace
        self._navigator = navigator
        self._window = window
        self._window_title = window_title
        self._on_refreshed = on_refreshed

    def watch_tab(self, project_id: str, terminal_id: str, tab: TerminalTab) -> None:
        """Connect tab observations and publish the initial state."""
        tab.on_state_changed = lambda state: self._store.set_terminal_state(terminal_id, state)
        tab_state = tab.state()
        state = TerminalState.CONNECTING if tab_state == "terminal" else TerminalState(tab_state)
        if self._store.terminal_states.get(terminal_id) == state:
            self._workspace.set_terminal_state(project_id, terminal_id, state)
        self._store.set_terminal_state(terminal_id, state)

    def state_changed(self, terminal_id: str, state: TerminalState) -> None:
        live = self._store.terminal(terminal_id)
        if live is not None:
            self._workspace.set_terminal_state(live[0].id, terminal_id, state)
            self.refresh()

    def refresh(self) -> None:
        layout = self._store.layout
        visible_states = self._store.terminal_states
        summaries: dict[tuple[str, str], str] = {}
        any_marked = False
        for group in layout.groups:
            group_counts: Counter[TerminalState] = Counter()
            marked_count = 0
            for project in group.projects:
                counts = Counter(
                    state for terminal in project.terminals
                    if (state := visible_states.get(terminal.id)) is not None
                )
                group_counts.update(counts)
                marked_count += sum(terminal.marked for terminal in project.terminals)
                if status := summary(counts):
                    summaries[KIND_PROJECT, project.id] = status
            status = summary(group_counts)
            if marked_count:
                any_marked = True
                marks = f"{marked_count} Marked"
                status = f"{marks}\n{status}" if status else marks
            if status:
                summaries[KIND_GROUP, group.id] = status
        self._navigator.set_terminal_summaries(summaries)
        self._on_refreshed(any_marked)

        window = self._window()
        if not isinstance(window, Gtk.Window):
            return
        selected = layout.selected_project_id
        project = find_project(layout, selected) if selected is not None else None
        title = self._window_title
        if project is not None:
            title = f"{project.name} - {title}"
            if status := summaries.get((KIND_PROJECT, project.id)):
                title += f" · {status}"
        if title != window.get_title():
            window.set_title(title)
