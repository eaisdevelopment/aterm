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
    from aterm.ui_style import semantic_markup

    if not hasattr(label, "_aterm_status"):
        label.connect("style-updated", _refresh_status_style)
    label._aterm_status = (state, activity_colour, activity)
    glyph, name, detail = _STATUS[state]
    style = label.get_style_context()
    for previous in TerminalState:
        if previous != state:
            style.remove_class(f"terminal-{previous.name.lower()}")
    current_class = f"terminal-{state.name.lower()}"
    if not style.has_class(current_class):
        style.add_class(current_class)
    if activity_colour and state == TerminalState.ATTACHED:
        markup = semantic_markup(label, f'<span foreground="{escape(activity_colour, quote=True)}">'
                                 f'{glyph}</span> {name}')
    else:
        markup = f"{glyph} {name}"
    if label.get_label() != markup:
        label.set_markup(markup)
    label.set_tooltip_text(f"{name} · {activity}" if activity else detail)
    label.get_accessible().set_name(name)
    label.get_accessible().set_description(activity or detail)
    label.show()


def _refresh_status_style(label) -> None:
    """A theme change must repaint an unchanged activity observation too."""
    apply_status(label, *label._aterm_status)
