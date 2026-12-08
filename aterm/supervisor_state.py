"""Keep the panel terminal owned through the existing schema-4 terminal inventory.

Panel sessions live independently of the selected project and saved layouts.
Their ordinary outside-layout ownership records remain visible to recovery and
survive downgrade. Persist ownership before starting any shell.
"""

from collections.abc import Callable

from aterm.model import AppState, MAX_OUTSIDE_LAYOUT, OutsideTerminal, Terminal, new_id

SUPERVISOR_PROJECT = "p_aterm_supervisor"


def current_supervisor(state: AppState) -> Terminal | None:
    entries = [entry.terminal for entry in state.outside_layout
               if entry.project_id == SUPERVISOR_PROJECT]
    return entries[-1] if entries else None


def register_supervisor(state: AppState, persist: Callable[[AppState], None]) -> Terminal:
    """Retain older ownership; refuse overflow or failed save before session creation."""
    if len(state.outside_layout) >= MAX_OUTSIDE_LAYOUT:
        raise ValueError("Terminal ownership inventory is full. Review Recover Terminals first.")
    terminal = Terminal(id=new_id("t"), name="Supervisor")
    entry = OutsideTerminal(terminal, SUPERVISOR_PROJECT, "Supervisor panel")
    state.outside_layout.append(entry)
    try:
        persist(state)
    except Exception:
        state.outside_layout.remove(entry)
        raise
    return terminal
