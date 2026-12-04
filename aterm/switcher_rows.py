"""Keep terminal search in memory and present tabs in navigator order."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace

from aterm.model import AppState, project_path_context, projects_in_display_order
from aterm.state import TerminalState


@dataclass(frozen=True)
class SwitcherRow:
    """Keep a tab's stable identity alongside its visible search fields."""

    project_id: str
    terminal_id: str
    group_name: str
    project_name: str
    terminal_name: str
    state: TerminalState


def build_rows(
    layout: AppState,
    states: Mapping[str, TerminalState],
    available: Callable[[str, str], bool],
) -> tuple[SwitcherRow, ...]:
    """Make ordered results for the tabs present in the current layout."""
    contexts = project_path_context(layout)
    rows = []
    for group in layout.groups:
        for project in projects_in_display_order(group):
            project_name = project.name
            if context := contexts.get(project.id):
                project_name += f" · {context}"
            for terminal in project.terminals:
                if available(project.id, terminal.id):
                    rows.append(SwitcherRow(
                        project.id, terminal.id, group.name, project_name,
                        terminal.name, states.get(terminal.id, TerminalState.UNKNOWN),
                    ))

    labels = Counter(_labels(row) for row in rows)
    return tuple(
        replace(row, terminal_name=f"{row.terminal_name} · {row.terminal_id}")
        if labels[_labels(row)] > 1 else row
        for row in rows
    )


def filter_rows(rows: Sequence[SwitcherRow], query: str) -> tuple[SwitcherRow, ...]:
    """Keep results whose display text contains the query in character order."""
    query = query.strip().casefold()
    return tuple(
        row for row in rows
        if _matches(" ".join(_labels(row)).casefold(), query)
    )


def _labels(row: SwitcherRow) -> tuple[str, str, str]:
    return row.group_name, row.project_name, row.terminal_name


def _matches(text: str, query: str) -> bool:
    start = 0
    for character in query:
        position = text.find(character, start)
        if position == -1:
            return False
        start = position + 1
    return True
