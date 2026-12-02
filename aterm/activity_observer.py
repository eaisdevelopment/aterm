"""When a terminal's text last changed, and when Enter was pressed (AD-04).

Owner-directed spec 015. The observer answers two questions about a live
terminal without reading its output for meaning: how recently did the screen
text change, and when was Enter pressed. Nothing here inspects text content,
processes or prompts; it records times, and only while a monitor is attached.

Two decisions come from acodex's live XTEST probes, not from guesswork:

* **What to sample depends on where the user is looking.** Following the live
  viewport means comparing the visible screen; a range anchored at the cursor
  cannot see a change *below* the cursor, and in the alternate screen
  (``CSI ?1049h``) the cursor is restored to the top after every repaint, so
  "below the cursor" is exactly where a full-screen program writes. Once the
  user has scrolled back, the anchored range is the right one, because it stops
  viewport churn from being reported as activity.
* **Enter is identified by the key event, not by the committed bytes.** A plain
  Return and Shift+Return both commit ``\\r``, and ``paste_text`` commits text
  with no key event at all, so bytes alone cannot tell them apart. Gating the
  ``commit`` signal on a key-press whose keyval is Return and whose modifier
  mask holds no Shift, Control or Alt keeps VTE's normal routing untouched.
  XTEST presses can carry stray lock/mode bits, so the mask is tested, never
  equality with zero.
"""

from __future__ import annotations

import time
from dataclasses import dataclass

# Gtk/Gdk modifier bits, by value, so this module stays importable without gi.
SHIFT = 1 << 0
CONTROL = 1 << 2
ALT = 1 << 3  # GDK_MOD1_MASK
RELEVANT_MODIFIERS = SHIFT | CONTROL | ALT

RETURN_KEYVAL = 0xFF0D


def is_plain_return(keyval: int, state: int) -> bool:
    """True for Return with no Shift, Control or Alt held.

    Lock and other mode bits are ignored by design: XTEST presses arrive with
    state 33554432 on this machine, and a real keyboard may hold Caps Lock.
    """
    return keyval == RETURN_KEYVAL and not (state & RELEVANT_MODIFIERS)


def following_viewport(value: float, page_size: float, upper: float) -> bool:
    """True when the view is at the bottom, i.e. the live end of the output."""
    return upper <= page_size or value >= upper - page_size - 1


def activity_text(
    *, following: bool, anchor_text: str, viewport_text: str
) -> str:
    """The string whose change means "text arrived".

    Following the live end compares the viewport, so a write that lands below
    a cursor parked at the top is still seen. Scrolled back, it compares the
    anchored range, so reflow and viewport churn are not mistaken for output.
    """
    return viewport_text if following else anchor_text


@dataclass
class ActivityObserver:
    """Bookkeeping for one terminal. Times are ``time.monotonic`` seconds."""

    last_change_at: float | None = None
    last_enter_at: float | None = None
    _last_text: str | None = None

    def observe(self, text: str, now: float | None = None) -> bool:
        """Record a sample; True when it differs from the previous one."""
        moment = time.monotonic() if now is None else now
        changed = self._last_text is not None and text != self._last_text
        self._last_text = text
        if changed:
            self.last_change_at = moment
        return changed

    def note_change(self, now: float | None = None) -> None:
        """Timestamp a change reported by the terminal's own signal."""
        self.last_change_at = time.monotonic() if now is None else now

    def note_enter(self, now: float | None = None) -> None:
        self.last_enter_at = time.monotonic() if now is None else now

    def reset(self) -> None:
        self._last_text = None
