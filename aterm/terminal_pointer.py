"""Keep selection and the clipboard menu native under child mouse reporting.

VTE's Shift bypass is an implementation detail, not a chord the user must hold.
Only pointer events are adapted; keyboard, wheel, PTY bytes and child modes are
unchanged. VTE still owns selection, rendering and the real system clipboard.
"""

from __future__ import annotations

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, Vte  # noqa: E402


def _selection_event(event: Gdk.Event) -> Gdk.Event:
    """Copy rather than mutate the event shared with other GTK handlers."""
    adapted = event.copy()
    adapted.state = event.state | Gdk.ModifierType.SHIFT_MASK
    return adapted


class ClipboardTerminal(Vte.Terminal):
    """Reserve left-drag and right-click for VTE selection and Copy/Paste."""

    # ChromeStyle excludes the Vte widget family by its GType prefix. Keep
    # this native subclass outside interface zoom and chrome traversal too.
    __gtype_name__ = "VteATermClipboardTerminal"

    def do_button_press_event(self, event: Gdk.EventButton) -> bool:
        if event.button == 3 and (menu := self.get_context_menu()) is not None:
            # GTK may consume the release while its popup owns the pointer.
            # Passing this press through VTE leaves its right-button state
            # latched, so later hover can report a drag into tmux. Open the
            # same native menu without starting a VTE mouse gesture.
            menu.popup_at_pointer(event)
            return True
        if event.button not in (1, 3):
            return Vte.Terminal.do_button_press_event(self, event)
        if (
            event.button == 1
            and event.type == Gdk.EventType.BUTTON_PRESS
            and not event.state & Gdk.ModifierType.SHIFT_MASK
        ):
            # Without child reporting, VTE interprets Shift as extending
            # an existing selection. A plain click must start a new one.
            # Do not clear on double/triple clicks or intentional Shift.
            self.unselect_all()
        adapted = _selection_event(event)
        return Vte.Terminal.do_button_press_event(self, adapted.button)

    def do_button_release_event(self, event: Gdk.EventButton) -> bool:
        if event.button == 3 and self.get_context_menu() is not None:
            return True
        # Selection releases need the same bypass as their presses. The
        # configured clipboard menu's release is consumed above.
        if event.button in (1, 3):
            adapted = _selection_event(event)
            return Vte.Terminal.do_button_release_event(self, adapted.button)
        return Vte.Terminal.do_button_release_event(self, event)

    def do_motion_notify_event(self, event: Gdk.EventMotion) -> bool:
        if event.state & Gdk.ModifierType.BUTTON3_MASK and self.get_context_menu() is not None:
            return True
        if event.state & (Gdk.ModifierType.BUTTON1_MASK | Gdk.ModifierType.BUTTON3_MASK):
            adapted = _selection_event(event)
            return Vte.Terminal.do_motion_notify_event(self, adapted.motion)
        return Vte.Terminal.do_motion_notify_event(self, event)
