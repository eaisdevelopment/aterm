"""A line-number gutter for a Gtk.TextView.

GtkSourceView is not available here (its GIR typelib is not installed), so the
gutter is a second, non-editable TextView that shares the font and follows the
viewer's scroll offset. The viewer does not wrap lines, so one buffer line is
one screen line and simple numbering stays aligned.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

MIN_DIGITS = 1


def number_text(count: int) -> str:
    """Right-aligned line numbers, one per line."""
    if count <= 0:
        return ""
    width = max(MIN_DIGITS, len(str(count)))
    return "\n".join(f"{line:>{width}}" for line in range(1, count + 1))


class LineNumberGutter(Gtk.TextView):
    def __init__(self, view: Gtk.TextView) -> None:
        super().__init__()
        self._view = view
        self._line_count: int | None = None
        self.set_editable(False)
        self.set_cursor_visible(False)
        self.set_monospace(True)
        self.set_wrap_mode(Gtk.WrapMode.NONE)
        self.set_can_focus(False)
        self.set_left_margin(4)
        self.set_right_margin(6)
        try:
            font = view.get_style_context().get_font(Gtk.StateFlags.NORMAL)
            self.override_font(font)
        except Exception:  # noqa: BLE001 - font copying is cosmetic
            pass
        view.get_buffer().connect("changed", lambda *_: self.update())
        view.get_vadjustment().connect("value-changed", self._on_scrolled)
        self.connect_after("map", lambda *_: self.update())

    def update(self) -> None:
        """Refresh mapped line numbers when the line count changes."""
        if not self.get_mapped():
            return
        count = self._view.get_buffer().get_line_count()
        if count == self._line_count:
            return
        self._line_count = count
        self.get_buffer().set_text(number_text(count))
        # The widest number sets the natural width; nothing to pin by hand.
        self.queue_resize()

    def _on_scrolled(self, adjustment) -> None:
        mine = self.get_vadjustment()
        if mine.get_value() != adjustment.get_value():
            mine.set_value(adjustment.get_value())
