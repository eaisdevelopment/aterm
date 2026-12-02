"""Keep layout identity stable across failed metadata writes."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Callable

from aterm.model import AppState, Group, Project, Terminal, find_terminal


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
