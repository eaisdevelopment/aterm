"""Report live terminal text and Enter timestamps from an opted-in VTE."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import blake2b

import gi

gi.require_version("Atk", "1.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Atk, Gdk, GLib, Gtk, Vte  # noqa: E402


@dataclass(frozen=True)
class _Screen:
    dimensions: tuple[int, int]
    digest: bytes
    origin: int | None


class ActivityObserver:
    """Keep one bounded screen fingerprint for the current attachment."""

    def __init__(
        self, terminal: Vte.Terminal, report: Callable[[str, float], None]
    ) -> None:
        self._terminal = terminal
        self._report = report
        self._accessible = terminal.get_accessible()
        self._frame: _Screen | None = None
        self._ignore_resize_until = 0.0
        self._pending: int | None = GLib.timeout_add(120, self._sample)
        self._handlers = (
            terminal.connect("contents-changed", self._on_contents_changed),
            terminal.connect("commit", self._on_commit),
        )

    def close(self) -> None:
        """Release signal handlers and any pending screen read."""
        if self._pending is not None:
            GLib.source_remove(self._pending)
            self._pending = None
        for handler in self._handlers:
            self._terminal.disconnect(handler)
        self._handlers = ()
        self._frame = None

    def _on_contents_changed(self, _terminal: Vte.Terminal) -> None:
        if self._pending is None:
            self._pending = GLib.timeout_add(25, self._sample)

    def _live_text(self, columns: int, rows: int) -> tuple[str, int | None]:
        terminal = self._terminal
        adjustment = terminal.get_vadjustment()
        upper = adjustment.get_upper()
        page = adjustment.get_page_size()
        origin = round(upper) - rows if upper > page else None
        if origin is not None and adjustment.get_value() + page < upper - 0.5:
            text, _ = terminal.get_text_range_format(
                Vte.Format.TEXT, origin, 0, origin + rows - 1, columns - 1
            )
            return text or "", origin
        return terminal.get_text_format(Vte.Format.TEXT) or "", origin

    def _screen_origin(self, rows: int) -> int | None:
        # On tmux's alternate screen the adjustment gives only the page size.
        # Subtract the visible caret row from its absolute row to distinguish
        # a real scroll from cursor movement within an unchanged screen.
        accessible = self._accessible
        height = self._terminal.get_char_height()
        offset = accessible.get_caret_offset()
        if height <= 0 or not 0 <= offset < accessible.get_character_count():
            return None
        caret = accessible.get_character_extents(offset, Atk.CoordType.WINDOW)
        first = accessible.get_character_extents(0, Atk.CoordType.WINDOW)
        row = round((caret.y - first.y) / height)
        if not 0 <= row < rows:
            return None
        return self._terminal.get_cursor_position().row - row

    def _sample(self) -> bool:
        self._pending = None
        now = time.monotonic()
        columns = self._terminal.get_column_count()
        rows = self._terminal.get_row_count()
        text, origin = self._live_text(columns, rows)
        if origin is None:
            origin = self._screen_origin(rows)
        content = text.rstrip("\n")
        digest = blake2b(content.encode("utf-8"), digest_size=16).digest()
        previous, self._frame = self._frame, _Screen((columns, rows), digest, origin)
        if previous is None:
            self._report("baseline", now)
        elif previous.dimensions != self._frame.dimensions:
            # A resize can also make tmux repaint on its next PTY read.
            self._ignore_resize_until = now + 0.12
        elif now >= self._ignore_resize_until:
            prior_origin = previous.origin
            scrolled = origin is not None and prior_origin is not None and origin > prior_origin
            if digest != previous.digest or (scrolled and content.strip()):
                self._report("text", now)
        return GLib.SOURCE_REMOVE

    def _on_commit(self, _terminal: Vte.Terminal, data: str, _length: int) -> None:
        if data not in {"\r", "\n", "\r\n"}:
            return
        event = Gtk.get_current_event()
        if (
            event is not None
            and event.type == Gdk.EventType.KEY_PRESS
            and event.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter)
            and not event.state & Gtk.accelerator_get_default_mod_mask()
        ):
            self._report("enter", time.monotonic())
