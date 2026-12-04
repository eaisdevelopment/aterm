"""Keep layout identity stable across failed metadata writes."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Callable

from aterm.model import (
    AppState, Group, OutsideTerminal, Project, Terminal, find_terminal, iter_projects,
)

if TYPE_CHECKING:
    from aterm.tmux import Discovery


class TerminalState(StrEnum):
    CONNECTING = "connecting"
    ATTACHED = "terminal"
    DETACHED = "detached"
    ENDED = "ended"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class _RecordSnapshot:
    record: AppState | Group | Project | Terminal
    fields: dict
    children: tuple[tuple[list, list], ...]

    @classmethod
    def capture(
        cls,
        record: AppState | Group | Project | Terminal,
        *children: list,
    ) -> _RecordSnapshot:
        return cls(
            record,
            vars(record).copy(),
            tuple((items, items.copy()) for items in children),
        )

    def restore(self) -> None:
        for original, contents in self.children:
            original[:] = contents
        vars(self.record).clear()
        vars(self.record).update(self.fields)


class StateStore:
    """Own the current layout and the lifecycle slot used by its callers."""

    def __init__(
        self,
        layout: AppState,
        on_terminal_state: Callable[[str, TerminalState], None] | None = None,
        on_layout_change: Callable[[str | None], None] | None = None,
    ) -> None:
        self.generation = 0
        self.operation: str | None = None
        self._on_terminal_state = on_terminal_state
        self._on_layout_change = on_layout_change
        self.replace_layout(layout)

    def replace_layout(self, layout: AppState) -> None:
        self.layout = layout
        self.terminal_states: dict[str, TerminalState] = {}
        self.index_layout()

    def index_layout(self) -> None:
        """Refresh ID lookups after a structural edit to the layout."""
        self._terminals = {
            terminal.id: (project, terminal)
            for group in self.layout.groups
            for project in group.projects
            for terminal in project.terminals
        }

    def terminal(self, terminal_id: str) -> tuple[Project, Terminal] | None:
        # Layout builders can populate a project before publishing the edit.
        return self._terminals.get(terminal_id) or find_terminal(self.layout, terminal_id)

    def retained_ownership(self, discovery: Discovery | None) -> list[OutsideTerminal]:
        """Keep ownership until a complete read verifies a session has ended."""
        return [
            entry for entry in self.layout.outside_layout
            if discovery is None or not discovery.definitely_ended(entry.terminal.session_name)
        ]

    def owned_session_names(self) -> set[str]:
        """Identify every session with a durable record in this configuration."""
        return {
            terminal.session_name
            for project in iter_projects(self.layout)
            for terminal in project.terminals
        } | {entry.terminal.session_name for entry in self.layout.outside_layout}

    def exclude_unverified_load_records(
        self, target: AppState, discovery: Discovery | None,
    ) -> int:
        """A saved record can restore a tab only with ownership or verified absence."""
        owned = self.owned_session_names()
        omitted = 0
        for project in iter_projects(target):
            allowed = [
                terminal for terminal in project.terminals
                if terminal.session_name in owned
                or (discovery is not None and discovery.definitely_ended(terminal.session_name))
            ]
            omitted += len(project.terminals) - len(allowed)
            project.terminals = allowed
        return omitted

    def preserve_marks_for_load(self, target: AppState) -> None:
        """Carry current marks with their owned terminals into a saved layout."""
        marked = {
            terminal.id
            for project in iter_projects(self.layout)
            for terminal in project.terminals
            if terminal.marked
        } | {
            entry.terminal.id for entry in self.layout.outside_layout if entry.terminal.marked
        }
        for project in iter_projects(target):
            for terminal in project.terminals:
                terminal.marked = terminal.id in marked

    def next_marked_terminal(self, current_id: str | None) -> tuple[str, str] | None:
        """Find the next mark in visible layout order, wrapping at the end."""
        first = None
        after_current = current_id is None
        for project in iter_projects(self.layout):
            for terminal in project.terminals:
                if terminal.marked:
                    if after_current:
                        return project.id, terminal.id
                    if first is None:
                        first = project.id, terminal.id
                if terminal.id == current_id:
                    after_current = True
        return first

    def outside_after_load(
        self, target: AppState, discovery: Discovery | None,
    ) -> list[OutsideTerminal]:
        """Build the retained records for a proposed visible layout."""
        visible = {
            terminal.session_name
            for project in iter_projects(target)
            for terminal in project.terminals
        }
        retained = [
            entry for entry in self.retained_ownership(discovery)
            if entry.terminal.session_name not in visible
        ]
        retained.extend(
            OutsideTerminal(terminal, project.id, project.name)
            for project in iter_projects(self.layout)
            for terminal in project.terminals
            if terminal.session_name not in visible
            and (discovery is None or not discovery.definitely_ended(terminal.session_name))
        )
        return retained

    def publish_layout(self, selected_project_id: str | None) -> None:
        """Publish an edit after the caller has successfully persisted it."""
        self.index_layout()
        if self._on_layout_change is not None:
            self._on_layout_change(selected_project_id)

    def set_terminal_state(self, terminal_id: str, state: TerminalState) -> None:
        """Record an observation even when the terminal has no visible tab."""
        if self.terminal_states.get(terminal_id) == state:
            return
        self.terminal_states[terminal_id] = state
        if self._on_terminal_state is not None:
            self._on_terminal_state(terminal_id, state)

    def checkpoint(self) -> Callable[[], None]:
        """Capture field values and membership while retaining live objects."""
        layout = self.layout
        records = [_RecordSnapshot.capture(layout, layout.groups, layout.outside_layout)]
        for group in layout.groups:
            records.append(_RecordSnapshot.capture(group, group.projects))
            for project in group.projects:
                records.append(_RecordSnapshot.capture(project, project.terminals))
                records.extend(
                    _RecordSnapshot.capture(terminal) for terminal in project.terminals
                )
        records.extend(
            _RecordSnapshot.capture(entry.terminal) for entry in layout.outside_layout
        )

        def restore() -> None:
            for record in records:
                record.restore()
            self.index_layout()

        return restore

    def bump_generation(self) -> None:
        self.generation += 1

    def claim_operation(self, operation: str) -> bool:
        if self.operation is not None:
            return False
        self.operation = operation
        return True

    def release_operation(self, operation: str | None = None) -> None:
        if operation is None or self.operation == operation:
            self.operation = None
