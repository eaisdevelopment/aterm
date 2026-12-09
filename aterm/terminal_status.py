"""Shared text, tooltips and glyphs for observed terminal state."""

from __future__ import annotations

from collections.abc import Mapping
from html import escape

from aterm.state import TerminalState


_STATUS = {
    TerminalState.CONNECTING: ("◌", "Connecting", "Opening an attachment to the session."),
    TerminalState.ATTACHED: ("●", "Attached", "This tab is connected to the session."),
    TerminalState.DETACHED: ("○", "Detached", "The session is still running. Use Reattach to return to it."),
    TerminalState.ENDED: ("×", "Ended", "The session has ended."),
    TerminalState.UNKNOWN: ("?", "Unknown", "ATerm could not verify the session state."),
}
_COUNTED_STATES = (TerminalState.DETACHED, TerminalState.ENDED, TerminalState.UNKNOWN)


def summary(counts: Mapping[TerminalState, int]) -> str:
    """Name the states that need attention, in a consistent order."""
    return " · ".join(
        f"{counts[state]} {_STATUS[state][1]}"
        for state in _COUNTED_STATES
        if counts.get(state)
    )


def state_name(state: TerminalState) -> str:
    """Return the same plain state name shown on the tab."""
    return _STATUS[state][1]


def apply_status(
    label, state: TerminalState, activity_colour: str = "",
    activity: str | None = None,
) -> None:
    glyph, name, detail = _STATUS[state]
    style = label.get_style_context()
    for previous in TerminalState:
        style.remove_class(f"terminal-{previous.name.lower()}")
    style.add_class(f"terminal-{state.name.lower()}")
    if activity_colour and state == TerminalState.ATTACHED:
        label.set_markup(f'<span foreground="{escape(activity_colour, quote=True)}">'
                         f'{glyph}</span> {name}')
    else:
        label.set_text(f"{glyph} {name}")
    label.set_tooltip_text(f"{name} · {activity}" if activity else detail)
    label.get_accessible().set_name(name)
    label.get_accessible().set_description(activity or detail)
    label.show()
