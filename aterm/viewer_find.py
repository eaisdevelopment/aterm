"""Find, go-to-line and the caret readout inside one viewer buffer (BL-D3).

Everything here moves marks and the selection; nothing inserts or deletes text,
so the buffer's contents, its dirty state and its undo history are untouched.
The bars use only entry and button signals (``activate``, ``stop-search``,
``next-match``), so the viewer's TextView handler stays the only key route.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

SEARCH_FLAGS = Gtk.TextSearchFlags.CASE_INSENSITIVE
# Prefill the search from the selection only when it is a short, single-line
# phrase; a whole selected paragraph is not a search term.
PREFILL_LIMIT = 200


def parse_line_target(text: str, line_count: int) -> tuple[int, int | None]:
    """Parse ``"12"`` or ``"12:5"`` (1-based) into a zero-based line and column.

    Raises ValueError with a message for the bar when the text is not a line
    number or the line is outside the buffer. A column past the end of its line
    is clamped by the caller, as editors do.
    """
    value = text.strip()
    if not value:
        raise ValueError("Enter a line number.")
    line_part, separator, column_part = value.partition(":")
    digits = line_part.isascii() and line_part.isdigit()
    if not digits or (separator and not (column_part.isascii() and column_part.isdigit())):
        raise ValueError(f"“{value}” is not a line number.")
    line = int(line_part)
    if not 1 <= line <= line_count:
        raise ValueError(f"Line {line} is outside 1–{line_count}.")
    if not separator:
        return line - 1, None
    column = int(column_part)
    if column < 1:
        raise ValueError(f"Column {column} is not valid; columns start at 1.")
    return line - 1, column - 1


def find_match(buffer: Gtk.TextBuffer, needle: str, *, backward: bool = False,
               from_start: bool = False):
    """Return ``(start, end, wrapped)`` for the next match, or None.

    Forward searches start after the selection, backward ones before it, and
    both wrap around the buffer once. ``from_start`` searches forward from the
    start of the selection, so typing more of a word keeps the current match.
    """
    if not needle:
        return None
    first, last = buffer.get_selection_bounds() or (
        buffer.get_iter_at_mark(buffer.get_insert()),
    ) * 2
    if backward:
        found = first.backward_search(needle, SEARCH_FLAGS, None)
        if found is None:
            found = buffer.get_end_iter().backward_search(needle, SEARCH_FLAGS, None)
            return None if found is None else (*found, True)
        return (*found, False)
    anchor = first if from_start else last
    found = anchor.forward_search(needle, SEARCH_FLAGS, None)
    if found is None:
        found = buffer.get_start_iter().forward_search(needle, SEARCH_FLAGS, None)
        return None if found is None else (*found, True)
    return (*found, False)


def _shown(widget: Gtk.Widget) -> Gtk.Widget:
    """Show a bar's child once; the bar itself is no-show-all (see below)."""
    widget.show()
    return widget


class ViewerNavigation:
    """The footer of one viewer: find bar, go-to-line bar and Ln/Col readout.

    Each bar is no-show-all: a window-level ``show_all()`` must neither open a
    closed bar nor hide an open one (the trap #51 documented for the toolbar).
    Their children are shown once here, so showing the bar is enough.
    """

    def __init__(self, view: Gtk.TextView) -> None:
        self._view = view
        self._buffer = view.get_buffer()

        self.find_entry = _shown(Gtk.SearchEntry())
        self.find_entry.set_placeholder_text("Find in file")
        self.find_entry.set_width_chars(24)
        self.find_entry.connect("search-changed", lambda _e: self._search(from_start=True))
        self.find_entry.connect("activate", lambda _e: self.find_next())
        self.find_entry.connect("next-match", lambda _e: self.find_next())
        self.find_entry.connect("previous-match", lambda _e: self.find_previous())
        self.find_entry.connect("stop-search", lambda _e: self.close())
        previous = _shown(Gtk.Button.new_from_icon_name("go-up-symbolic", Gtk.IconSize.BUTTON))
        previous.set_tooltip_text("Previous match (Shift+Ctrl+G)")
        previous.connect("clicked", lambda _b: self.find_previous())
        following = _shown(Gtk.Button.new_from_icon_name("go-down-symbolic", Gtk.IconSize.BUTTON))
        following.set_tooltip_text("Next match (Enter or Ctrl+G)")
        following.connect("clicked", lambda _b: self.find_next())
        self.find_status = _shown(Gtk.Label())
        self.find_bar = self._bar(self.find_entry, previous, following, self.find_status)

        self.line_entry = _shown(Gtk.SearchEntry())
        self.line_entry.set_icon_from_icon_name(Gtk.EntryIconPosition.PRIMARY, None)
        self.line_entry.set_placeholder_text("Line or line:column")
        self.line_entry.set_width_chars(18)
        self.line_entry.set_input_purpose(Gtk.InputPurpose.DIGITS)
        self.line_entry.connect("activate", lambda _e: self.go_to_line(self.line_entry.get_text()))
        self.line_entry.connect("stop-search", lambda _e: self.close())
        self.line_status = _shown(Gtk.Label())
        self.line_bar = self._bar(_shown(Gtk.Label(label="Go to line")), self.line_entry,
                                  self.line_status)

        self.position_label = Gtk.Label()
        self.position_label.set_margin_start(8)
        self.position_label.set_margin_end(8)
        self.widget = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.widget.set_margin_top(2)
        self.widget.set_margin_bottom(2)
        self.widget.pack_start(self.find_bar, False, False, 0)
        self.widget.pack_start(self.line_bar, False, False, 0)
        self.widget.pack_end(self.position_label, False, False, 0)

        self._buffer.connect("mark-set", self._on_mark_set)
        self._buffer.connect("changed", lambda _b: self.refresh_position())
        self.refresh_position()

    def _bar(self, *children: Gtk.Widget) -> Gtk.Box:
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        bar.set_margin_start(8)
        for child in children:
            bar.pack_start(child, False, False, 0)
        close = _shown(Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.BUTTON))
        close.set_relief(Gtk.ReliefStyle.NONE)
        close.set_tooltip_text("Close (Escape)")
        close.connect("clicked", lambda _b: self.close())
        bar.pack_start(close, False, False, 0)
        bar.set_no_show_all(True)
        bar.hide()
        return bar

    # ---- readout --------------------------------------------------------

    def _on_mark_set(self, _buffer, _location, mark) -> None:
        if mark == self._buffer.get_insert():
            self.refresh_position()

    def position(self) -> tuple[int, int]:
        """The caret as a 1-based (line, column) in characters."""
        cursor = self._buffer.get_iter_at_mark(self._buffer.get_insert())
        return cursor.get_line() + 1, cursor.get_line_offset() + 1

    def refresh_position(self) -> None:
        line, column = self.position()
        text = f"Ln {line}, Col {column}"
        if self.position_label.get_text() != text:
            self.position_label.set_text(text)

    # ---- bars -----------------------------------------------------------

    def find_open(self) -> bool:
        return bool(self.find_bar.get_visible())

    def line_open(self) -> bool:
        return bool(self.line_bar.get_visible())

    def open_find(self) -> None:
        self.line_bar.hide()
        bounds = self._buffer.get_selection_bounds()
        if bounds:
            selected = self._buffer.get_text(bounds[0], bounds[1], False)
            if selected and "\n" not in selected and len(selected) <= PREFILL_LIMIT:
                self.find_entry.set_text(selected)
        self.find_status.set_text("")
        self.find_bar.show()
        self.find_entry.grab_focus()

    def open_go_to_line(self) -> None:
        self.find_bar.hide()
        self.line_entry.set_text("")
        self.line_status.set_text("")
        self.line_bar.show()
        self.line_entry.grab_focus()

    def close(self) -> None:
        """Close whichever bar is open and give the keyboard back to the text."""
        self.find_bar.hide()
        self.line_bar.hide()
        self._view.grab_focus()

    # ---- find -----------------------------------------------------------

    def find_next(self) -> bool:
        return self._search()

    def find_previous(self) -> bool:
        return self._search(backward=True)

    def _show_caret(self) -> None:
        # Stop the previous animated scroll even if the new caret is already
        # visible. GTK would otherwise leave that animation running.
        for adjustment in (self._view.props.hadjustment, self._view.props.vadjustment):
            adjustment.set_value(adjustment.get_value())
        self._view.scroll_mark_onscreen(self._buffer.get_insert())

    def _search(self, *, backward: bool = False, from_start: bool = False) -> bool:
        needle = self.find_entry.get_text()
        if not needle:
            self.find_status.set_text("")
            return False
        match = find_match(self._buffer, needle, backward=backward, from_start=from_start)
        if match is None:
            self.find_status.set_text("No matches")
            return False
        start, end, wrapped = match
        self._buffer.select_range(start, end)
        self._show_caret()
        self.find_status.set_text("Wrapped" if wrapped else "")
        return True

    # ---- go to line -----------------------------------------------------

    def go_to_line(self, text: str) -> bool:
        """Move the caret to a line (and column); False with a message if invalid."""
        try:
            line, column = parse_line_target(text, self._buffer.get_line_count())
        except ValueError as exc:
            self.line_status.set_text(str(exc))
            return False
        target = self._buffer.get_iter_at_line(line)
        if column:
            end = target.copy()
            if not end.ends_line():
                end.forward_to_line_end()
            target.set_line_offset(min(column, end.get_line_offset()))
        self._buffer.place_cursor(target)
        self._show_caret()
        self.line_status.set_text("")
        if self.line_open():
            self.close()
        return True
