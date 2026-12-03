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
from gi.repository import Atk, Gdk, Gio, GLib, Gtk, Vte  # noqa: E402


_HISTORY_REDRAW_LIMIT = 0.45
_INITIAL_PAINT_LIMIT = 0.45

@dataclass(frozen=True)
class _Screen:
    dimensions: tuple[int, int]
    digest: bytes
    origin: int | None
    viewport: bool
    has_text: bool
    cursor_row: int


def _screen_text(text: str) -> str:
    """Remove padding cells which can change when the same line is styled."""
    return "\n".join(line.rstrip(" ") for line in text.split("\n")).rstrip("\n")


class ActivityObserver:
    """Keep one bounded screen fingerprint for the current attachment."""

    def __init__(
        self, terminal: Vte.Terminal, report: Callable[[str, float], None],
        mode_command: list[str],
    ) -> None:
        self._terminal = terminal
        self._report = report
        self._accessible = terminal.get_accessible()
        self._frame: _Screen | None = None
        self._initial_blank_until: float | None = None
        self._viewport_ready = terminal.get_mapped()
        self._hidden_anchor: int | None = None
        self._ignore_resize_until = 0.0
        self._geometry: tuple[int, int, bool] | None = None
        self._mode_command = mode_command
        self._pending_frame: tuple[_Screen, float, bool] | None = None
        self._next_mode_read = 0
        self._mode_read_source: int | None = None
        self._mode_deadline: int | None = None
        self._mode_proc: Gio.Subprocess | None = None
        self._saw_tmux_mode = False
        self._history_candidate: tuple[_Screen, float] | None = None
        self._navigating_history = False
        self._started_sampling = False
        self._sample_deadline = 0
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
        self._discard_mode_sample()
        for handler in self._handlers:
            self._terminal.disconnect(handler)
        self._handlers = ()
        self._frame = None
        self._history_candidate = None

    def _discard_mode_sample(self) -> None:
        for source in (self._mode_read_source, self._mode_deadline):
            if source is not None:
                GLib.source_remove(source)
        self._mode_read_source = self._mode_deadline = None
        proc, self._mode_proc = self._mode_proc, None
        if proc is not None:
            proc.force_exit()
        self._pending_frame = None

    def begin_history_navigation(self) -> None:
        """Separate a pending ATerm history command from live output samples."""
        self._navigating_history = True
        self._saw_tmux_mode = True
        self._history_candidate = None
        self._discard_mode_sample()

    def finish_history_navigation(self) -> None:
        """Sample again after the history command's terminal redraw."""
        if self._navigating_history:
            self._navigating_history = False
            self._on_contents_changed(self._terminal)

    def has_pending_sample(self) -> bool:
        """Report whether new terminal output still needs to be examined."""
        return (
            self._navigating_history
            or self._pending is not None
            or self._pending_frame is not None
            or self._mode_proc is not None
        )

    def _on_contents_changed(self, _terminal: Vte.Terminal) -> None:
        if not self._started_sampling:
            return
        now = GLib.get_monotonic_time()
        if self._pending is None:
            self._sample_deadline = now + 160_000
        else:
            GLib.source_remove(self._pending)
        # tmux can clear and repaint a line in separate PTY reads. Sample
        # after the redraw settles, while still sampling a streaming pane.
        delay_ms = max(0, min(55, (self._sample_deadline - now) // 1000))
        self._pending = GLib.timeout_add(delay_ms, self._sample)

    def _live_text(self, columns: int, rows: int) -> tuple[str, int | None]:
        terminal = self._terminal
        adjustment = terminal.get_vadjustment()
        upper = adjustment.get_upper()
        page = adjustment.get_page_size()
        origin = round(upper) - rows if upper > page else None
        if origin is not None and adjustment.get_value() + page < upper - 0.5:
            return self._text_at(origin, columns, rows), origin
        return terminal.get_text_format(Vte.Format.TEXT) or "", origin

    def _text_at(self, origin: int, columns: int, rows: int) -> str:
        text, _ = self._terminal.get_text_range_format(
            Vte.Format.TEXT, origin, 0, origin + rows - 1, columns - 1
        )
        return text or ""

    def _never_mapped_text(self, columns: int, rows: int) -> str:
        # VTE already consumes the PTY for hidden tabs. Its viewport can
        # still point at the initial empty screen until GTK maps the widget.
        # Keep an absolute range around the live cursor so moving within a
        # screen does not change which rows are compared.
        cursor = self._terminal.get_cursor_position().row
        anchor = self._hidden_anchor
        if anchor is None or abs(cursor - anchor) > rows:
            anchor = self._hidden_anchor = cursor
        first = max(0, anchor - 2 * rows)
        return self._text_at(first, columns, anchor + 2 * rows - first + 1)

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
        self._started_sampling = True
        if self._navigating_history:
            return GLib.SOURCE_REMOVE
        now = time.monotonic()
        columns = self._terminal.get_column_count()
        rows = self._terminal.get_row_count()
        self._viewport_ready = self._viewport_ready or self._terminal.get_mapped()
        if self._viewport_ready:
            text, origin = self._live_text(columns, rows)
        else:
            text, origin = self._never_mapped_text(columns, rows), None
        content = _screen_text(text)
        cursor_row = self._terminal.get_cursor_position().row
        if self._viewport_ready and origin is None:
            previous_origin = self._frame.origin if self._frame else None
            if (
                previous_origin is not None
                and _screen_text(self._text_at(previous_origin, columns, rows)) == content
            ):
                # On an unchanged screen the caret offset can lag a cursor
                # move onto a blank line. The known range still identifies it.
                origin = previous_origin
            else:
                origin = self._screen_origin(rows)
        if self._viewport_ready:
            content = content.lstrip("\n")
        digest = blake2b(content.encode("utf-8"), digest_size=16).digest()
        frame = _Screen(
            (columns, rows), digest, origin, self._viewport_ready,
            bool(content.strip()), cursor_row,
        )
        geometry = (columns, rows, self._viewport_ready)
        if self._geometry is not None and self._geometry != geometry:
            # A resize or first map can make tmux repaint on its next PTY read.
            self._ignore_resize_until = now + 0.12
        self._geometry = geometry
        if frame != self._frame or self._mode_proc is not None or self._saw_tmux_mode:
            # Copy mode can return to a frame identical to the last live
            # sample. Confirm the live mode even then so its next real
            # text change is not mistaken for the post-copy baseline.
            self._pending_frame = frame, now, now < self._ignore_resize_until
            self._queue_mode_read()
        return GLib.SOURCE_REMOVE

    def _queue_mode_read(self) -> None:
        if self._mode_proc is None and self._mode_read_source is None:
            delay_ms = max(0, (self._next_mode_read - GLib.get_monotonic_time()) // 1000)
            self._mode_read_source = GLib.timeout_add(delay_ms, self._read_mode)

    def _read_mode(self) -> bool:
        self._mode_read_source = None
        sample, self._pending_frame = self._pending_frame, None
        if sample is None:
            return GLib.SOURCE_REMOVE
        self._next_mode_read = GLib.get_monotonic_time() + 150_000
        try:
            proc = Gio.Subprocess.new(
                self._mode_command,
                Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_SILENCE,
            )
        except GLib.Error:
            return GLib.SOURCE_REMOVE
        self._mode_proc = proc
        self._mode_deadline = GLib.timeout_add(750, self._expire_mode_read)
        proc.communicate_utf8_async(None, None, self._finish_mode_read, sample)
        return GLib.SOURCE_REMOVE

    def _expire_mode_read(self) -> bool:
        self._mode_deadline = None
        if self._mode_proc is not None:
            self._mode_proc.force_exit()
        return GLib.SOURCE_REMOVE

    def _finish_mode_read(self, proc, result, sample) -> None:
        try:
            _, stdout, _ = proc.communicate_utf8_finish(result)
            mode = stdout.strip() if proc.get_successful() and stdout else ""
        except GLib.Error:
            mode = ""
        if proc is not self._mode_proc:
            return
        self._mode_proc = None
        if self._mode_deadline is not None:
            GLib.source_remove(self._mode_deadline)
            self._mode_deadline = None
        if mode.isdigit() and mode != "0":
            self._saw_tmux_mode = True
            self._history_candidate = None
        if mode == "0":
            frame, now, resized = sample
            ready = self._initial_frame_ready(frame, now)
            if ready and self._saw_tmux_mode:
                ready = self._history_redraw_complete(frame, now)
            if ready:
                self._record_live_frame(frame, now, resized)
            elif self._pending is None and self._pending_frame is None:
                self._on_contents_changed(self._terminal)
        if self._pending_frame is not None:
            self._queue_mode_read()

    def _initial_frame_ready(self, frame: _Screen, now: float) -> bool:
        if self._frame is not None or frame.has_text:
            return True
        # An attachment can initially show blank cells while tmux's first
        # redraw is on its way. Use the painted screen as the baseline when
        # it arrives. A genuinely empty shell still needs a bounded start.
        if self._initial_blank_until is None:
            self._initial_blank_until = now + _INITIAL_PAINT_LIMIT
        return now >= self._initial_blank_until

    def _record_live_frame(self, frame: _Screen, now: float, resized: bool) -> None:
        previous, self._frame = self._frame, frame
        if previous is None:
            self._report("baseline", now)
        elif (
            not resized
            and previous.dimensions == frame.dimensions
            and previous.viewport == frame.viewport
        ):
            scrolled = (
                # A history redraw can relocate identical text in VTE.
                # Count an origin shift only after the live view settles.
                not self._saw_tmux_mode
                and frame.has_text
                and frame.origin is not None
                and previous.origin is not None
                and frame.origin > previous.origin
                and frame.cursor_row > previous.cursor_row
                # The extra check is for an identical line appended at
                # the bottom of a full screen. A repaint around a cursor
                # higher in the screen can also shift VTE's coordinates.
                and frame.cursor_row == frame.origin + frame.dimensions[1] - 1
            )
            if frame.digest != previous.digest or scrolled:
                self._report("text", now)
        self._saw_tmux_mode = False

    def _history_redraw_complete(self, frame: _Screen, now: float) -> bool:
        # tmux can report live mode before VTE consumes the return redraw.
        # Confirm a second live sample before replacing the old baseline.
        # Bound the wait because a streaming pane may never show the same
        # frame twice. Normal activity detection then resumes.
        started = now
        if self._history_candidate is not None:
            candidate, started = self._history_candidate
            if now - started >= _HISTORY_REDRAW_LIMIT or (
                frame == candidate and self._pending is None and self._pending_frame is None
            ):
                self._history_candidate = None
                return True
        self._history_candidate = frame, started
        return False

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
