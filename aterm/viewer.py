"""Text viewer that can be edited and saved in place.

Reads are monitored so an open file follows changes made outside ATerm; writes
happen only when the user saves. Saves are atomic (temporary file in the same
directory, then replace) and preserve the target's permission bits.
"""

from __future__ import annotations

import errno
import math
import os
import stat as stat_module
import time
from concurrent.futures import Future
from dataclasses import dataclass

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from aterm import watchcap  # noqa: E402
from aterm.atomicfile import new_file_mode, write_atomic  # noqa: E402
from aterm.files import submit_file_task  # noqa: E402
from aterm.gutter import LineNumberGutter  # noqa: E402
from aterm.viewer_find import ViewerNavigation  # noqa: E402

DEBOUNCE_MS = 120
MAX_RELOAD_DELAY_MS = 500
DIRTY_MARK = "●"
DiskSignature = tuple[int, int, int, int]


class ViewerError(Exception):
    """A file cannot be shown as text."""

    def __init__(self, message: str, *, signature: DiskSignature | None = None) -> None:
        super().__init__(message)
        self.signature = signature


# One number for the cap: D-14(a1) was decided by the owner 2026-12-01, so this
# line is the answer, not a placeholder (STB-06).
MAX_FILE_BYTES = 16 * 1024 * 1024
# The undo budget is the file cap itself, with no exception. Any single
# snapshot is at most one file, so "the newest snapshot is always kept" can
# never break the bound: the total stays <= MAX_FILE_BYTES whether one
# snapshot or many are held (STB-06 audit, D-14(a2)).
UNDO_BYTES_LIMIT = MAX_FILE_BYTES


class SaveError(Exception):
    """A save failed."""


class SaveConflictError(SaveError):
    """The file changed on disk since it was loaded or last saved."""


class SaveRefusedError(SaveError):
    """This viewer is not editable, so it refuses to write."""


def decode_text(data: bytes) -> str:
    """Decode strict UTF-8; reject binary content (NUL bytes)."""
    if not isinstance(data, (bytes, bytearray)):
        raise ViewerError("file content is not bytes")
    raw = bytes(data)
    if b"\x00" in raw:
        raise ViewerError("unsupported binary file")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ViewerError(f"unsupported text encoding: {exc}") from exc


@dataclass(frozen=True)
class TextSnapshot:
    """Text and the identity of the open file that supplied it."""

    text: str
    signature: DiskSignature
    byte_size: int


def _signature(info: os.stat_result) -> DiskSignature:
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size


def read_text_snapshot(path: str, *, for_reload: bool = False) -> TextSnapshot:
    """Read a text file, refusing anything that is not a regular file.

    ``O_NONBLOCK`` is not decoration: ``open()`` on a FIFO with no writer
    waits for one for ever, and the read worker would never return, starving
    every tmux call that shares the pool. A device — directly or through a
    symlink, as in ``x -> /dev/zero`` — is refused before a byte is read, so
    it cannot consume memory without end (EDIT-02, SESS-03).
    """
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    except FileNotFoundError as exc:
        raise ViewerError(f"{path}: file was deleted or does not exist") from exc
    except IsADirectoryError as exc:
        raise ViewerError(f"{path}: is a directory, not a text file") from exc
    except PermissionError as exc:
        raise ViewerError(f"{path}: permission denied") from exc
    except OSError as exc:
        raise ViewerError(f"{path}: {exc.strerror or exc}") from exc
    signature = None
    try:
        info = os.fstat(fd)
        signature = _signature(info)
        if not stat_module.S_ISREG(info.st_mode):
            raise ViewerError(
                f"{path}: not a regular file, so ATerm will not read it", signature=signature
            )
        # Initial open can refuse a known oversize file immediately. The
        # cap + 1 limit below also bounds a growing file and every reload.
        if not for_reload and info.st_size > MAX_FILE_BYTES:
            raise ViewerError(
                f"{path}: {info.st_size:,} bytes is above the "
                f"{MAX_FILE_BYTES // (1024 * 1024)} MiB limit ATerm will open",
                signature=signature,
            )
        # Exact count, no buffering: a buffered file object asks the kernel
        # for more than the caller requested (strace saw 4,095 extra bytes on a
        # file that grew between fstat and read), which would break the promise
        # that the read never exceeds cap + 1 bytes. Each os.read asks for what
        # is left of that budget and nothing more.
        chunks: list[bytes] = []
        remaining = MAX_FILE_BYTES + 1
        while remaining > 0:
            chunk = os.read(fd, remaining)
            if not chunk:
                # Only an empty read is EOF. A short read is ordinary on FUSE
                # files and pipes, and treating it as EOF silently truncated a
                # 4 MiB file to its first chunk (STB-06, release-blocking).
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        # The promise is about bytes read, not bytes requested: `remaining`
        # only ever shrinks by what arrived, so the loop cannot take more than
        # cap + 1 however many short reads it needs.
        os.close(fd)
        fd = -1
        data = b"".join(chunks)
    except OSError as exc:
        raise ViewerError(f"{path}: {exc.strerror or exc}", signature=signature) from exc
    finally:
        if fd >= 0:
            os.close(fd)
    if len(data) > MAX_FILE_BYTES:
        if for_reload:
            raise ViewerError(
                f"{path}: the file is too large for ATerm "
                f"({len(data)} bytes; the limit is {MAX_FILE_BYTES}). "
                "The buffer keeps what was open.", signature=signature
            )
        # It grew between the fstat and the read; cap + 1 is what catches it.
        raise ViewerError(
            f"{path}: the file is too large for ATerm (over {MAX_FILE_BYTES} bytes)",
            signature=signature,
        )
    try:
        text = decode_text(data)
    except ViewerError as exc:
        raise ViewerError(str(exc), signature=signature) from exc
    return TextSnapshot(text, signature, len(data))


@dataclass(frozen=True)
class _ReloadResult:
    """A disk snapshot compared with the saved buffer in the read worker."""

    snapshot: TextSnapshot
    previous: str | None
    unchanged: bool
    tail: str | None


def _read_reload(path: str, previous: str | None) -> _ReloadResult:
    snapshot = read_text_snapshot(path, for_reload=True)
    text = snapshot.text
    tail = None
    # Both strings came from strict UTF-8 or a UTF-8 save. A text prefix
    # therefore proves a byte prefix. Size or inode alone cannot prove it.
    if previous is not None and len(text) > len(previous) and text.startswith(previous):
        tail = text[len(previous):]
    return _ReloadResult(snapshot, previous, text == previous, tail)


def read_text_file(path: str) -> str:
    """Read and validate the text at a path."""
    return read_text_snapshot(path).text


def disk_signature(path: str) -> DiskSignature | None:
    """Cheap identity for "did this file change since we looked" checks."""
    try:
        info = os.stat(path)
    except OSError:
        return None
    return _signature(info)


def write_text_atomic(path: str, text: str, mode: int | None = None) -> None:
    """Write ``text`` to ``path`` without ever exposing a partial file."""
    try:
        write_atomic(
            path,
            text.encode("utf-8"),
            mode=0o600 if mode is None else mode,
            prefix=".aterm-edit.",
        )
    except OSError as exc:
        detail = exc.strerror or str(exc)
        directory = os.path.dirname(path) or "."
        if exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
            detail = f"the directory {directory} is not writable ({detail})"
        elif exc.errno == errno.ENOSPC:
            detail = f"no space left on the device holding {directory} ({detail})"
        raise SaveError(f"{path}: {detail}") from exc


def classify_monitor_event(
    open_path: str,
    file_path: str | None,
    other_path: str | None,
    event: str,
) -> str | None:
    """Classify a monitor event for the open path.

    Returns ``"reload"``, ``"lost"``, or ``None``. ``file`` is the event
    source and ``other`` is the destination for rename/move events.
    """
    target = os.path.realpath(open_path)

    def same(candidate: str | None) -> bool:
        return candidate is not None and os.path.realpath(candidate) == target

    if event in ("deleted", "moved-out"):
        return "lost" if same(file_path) else None
    if event in ("renamed", "moved"):
        if same(other_path):
            return "reload"
        if same(file_path):
            return "lost"
        return None
    if event in (
        "created",
        "changed",
        "changes-done-hint",
        "moved-in",
        "attribute-changed",
        "pre-unmount",
    ):
        return "reload" if (same(file_path) or same(other_path)) else None
    return None


class Debouncer:
    """Read on the leading edge and coalesce changes during the interval."""

    def __init__(self, delay_ms: int, callback) -> None:
        self._interval = min(delay_ms, MAX_RELOAD_DELAY_MS) / 1000
        self._callback = callback
        self._source: int | None = None
        self._next_start = 0.0

    def trigger(self) -> None:
        if self._source is not None:
            return
        remaining = max(0, math.ceil((self._next_start - time.monotonic()) * 1000))
        self._source = GLib.timeout_add(min(remaining, MAX_RELOAD_DELAY_MS), self._fire)

    def _fire(self) -> bool:
        self._source = None
        self._next_start = time.monotonic() + self._interval
        self._callback()
        return False

    def cancel(self) -> None:
        self._next_start = 0.0
        if self._source is not None:
            try:
                GLib.source_remove(self._source)
            except Exception:
                pass
            self._source = None


# D-14, revised by the owner 2026-12-01: a large file is still shown, but only
# text up to 1 MiB is editable. Editing has its own named limit rather than
# inheriting the open cap, so raising what ATerm will open can never silently
# raise what it will edit. Above this limit the viewer is read-only in every
# respect: the banner says so, Save is disabled, and no undo snapshots are
# taken. PRF-01 (0.3.0) addresses the first-keystroke-after-pause relayout.
EDIT_CAP_BYTES = 1 * 1024 * 1024


class ViewerTab:
    """An editable or read-only text tab that follows its file on disk."""

    def __init__(
        self,
        path: str,
        content: str | None = None,
        *,
        status: str | None = None,
        signature: DiskSignature | None = None,
        debounce_ms: int = DEBOUNCE_MS,
        on_dirty_changed=None,
        on_save_requested=None,
        on_save_as_requested=None,
    ) -> None:
        self.path = os.path.abspath(path)
        self._watch_path = os.path.realpath(self.path)
        self._saved_text = content
        size = None
        try:
            size = os.path.getsize(self.path)
        except OSError:
            size = None
        too_big_to_edit = size is not None and size > EDIT_CAP_BYTES
        # Provisional, so the widget tree can be built; _apply_editability
        # below is the authority and recomputes from the content itself.
        self._editable = content is not None and not too_big_to_edit
        self._dirty = False
        self._applying = False
        # Spec 003 FR-1 promises undo/redo, and this GTK build offers no
        # TextView undo at all (no enable-undo property), so the viewer keeps
        # its own bounded stack of text snapshots (EDIT-01).
        self._undo_stack: list[str] = []
        # Encoded size of each snapshot, kept in step with the stack so the
        # budget can be checked without re-encoding every snapshot.
        self._undo_sizes: list[int] = []
        self._redo_sizes: list[int] = []
        self._redo_stack: list[str] = []
        self._last_snapshot_at = 0.0
        self._discard_pending = False
        self.conflict_pending = False
        self._disk = signature
        if self._disk is None and content is not None:
            self._disk = disk_signature(self.path)
        self._on_dirty_changed = on_dirty_changed
        self._on_save_requested = on_save_requested
        self._on_save_as_requested = on_save_as_requested
        self.reload_count = 0
        self._read_future: Future[_ReloadResult] | None = None
        self._reload_queued = False
        self._monitor: Gio.FileMonitor | None = None
        self._monitor_handler: int | None = None

        self.widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        # A file that is not writable on disk must not look editable: the tab
        # says so for as long as it is open, and Save stays insensitive
        # (STB-12). This is separate from the transient status line, which a
        # later "Saved" or read error would otherwise wipe.
        self.warning_label = Gtk.Label()
        self.warning_label.set_xalign(0.0)
        self.warning_label.set_line_wrap(True)
        self.warning_label.set_margin_top(6)
        self.warning_label.set_margin_start(8)
        self.warning_label.set_margin_end(8)
        # The widget is show_all()ed at the end of __init__; without this the
        # hidden banner came back on every viewer, writable or not - the same
        # trap the ended tab's Reattach button hit (CRIT-04).
        self.warning_label.set_no_show_all(True)
        self.warning_label.set_visible(False)
        self.warning_label.set_text(
            "This file is read-only on disk; Save is disabled. Use Save As."
        )
        self._read_only_on_disk = False
        self.status_label = Gtk.Label()
        self.status_label.set_xalign(0.0)
        self.status_label.set_line_wrap(True)
        self.status_label.set_margin_top(6)
        self.status_label.set_margin_start(8)
        self.status_label.set_margin_end(8)
        # A window-level show_all() re-shows any child that was hidden with
        # hide(), which resurrected a stale banner ("above the 1 MiB edit
        # limit") after a reload had shrunk the file. Visibility belongs to
        # _set_status alone, and the text is cleared when it hides so a future
        # show_all() has nothing stale to resurrect (#51).
        self.status_label.set_no_show_all(True)

        self.save_button = Gtk.Button(label="Save")
        self.save_button.set_tooltip_text("Save this file (Ctrl+S)")
        self.save_button.set_sensitive(False)
        self.save_button.set_margin_start(8)
        self.save_button.set_margin_top(6)
        self.save_button.set_margin_end(8)
        self.save_button.connect("clicked", self._on_save_clicked)
        self.toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.toolbar.pack_start(self.save_button, False, False, 0)
        self.toolbar.set_halign(Gtk.Align.START)
        # show_all() re-shows children that were hidden, so a read-only viewer
        # would get its Save button back the moment anything walked the widget
        # tree. no-show-all leaves visibility to _set_editable, which is the
        # only thing that knows whether this buffer may be written.
        #
        # The catch, found in audit: no-show-all also stops show_all()
        # descending into the toolbar, so Save is never shown by it. The button
        # is therefore shown explicitly when the viewer is editable, and the
        # window-level show_all() can neither hide nor resurrect it.
        self.toolbar.set_no_show_all(True)
        if self._editable:
            # Only an editable viewer may show Save, and no-show-all means
            # show_all() will never do it for us (PR 51 audit).
            self.save_button.show()

        self.text_view = Gtk.TextView()
        self.text_view.set_editable(self._editable)
        self.text_view.set_cursor_visible(self._editable)
        self.text_view.set_monospace(True)
        self.text_view.set_wrap_mode(Gtk.WrapMode.NONE)
        # The buffer reports the change before applying it, so the text is
        # still the state to return to. `changed` then refreshes the dirty mark.
        text_buffer = self.text_view.get_buffer()
        text_buffer.connect("changed", self._on_buffer_changed)
        text_buffer.connect("insert-text", self._record_snapshot)
        text_buffer.connect("delete-range", self._record_snapshot)
        self.text_view.connect("key-press-event", self._on_key_press)
        if content is not None:
            self._applying = True
            try:
                text_buffer.set_text(content)
            finally:
                self._applying = False
        text_buffer.set_modified(False)

        self.scrolled = Gtk.ScrolledWindow()
        self.scrolled.set_policy(
            Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC
        )
        self.scrolled.add(self.text_view)

        self.gutter: LineNumberGutter | None = None
        # A persistent line, separate from the transient status label: if the
        # monitor cannot attach, the viewer must say so and keep saying so,
        # because nothing will ever update it (QLT-53).
        self.watch_warning = Gtk.Label()
        self.watch_warning.set_xalign(0.0)
        self.watch_warning.set_line_wrap(True)
        self.watch_warning.set_margin_start(8)
        self.watch_warning.set_margin_end(8)
        self.watch_warning.set_margin_bottom(6)
        self.watch_warning.set_no_show_all(True)

        # Pack the toolbar even when the initial content is over the edit cap.
        self.widget.pack_start(self.toolbar, False, False, 0)
        self.widget.pack_start(self.warning_label, False, False, 0)
        self.widget.pack_start(self.status_label, False, False, 0)
        self.widget.pack_start(self.watch_warning, False, False, 0)
        self.widget.pack_start(self.scrolled, True, True, 0)
        # Find, go-to-line and the Ln/Col readout (BL-D3); its bars are
        # no-show-all, so show_all() below shows only the readout.
        self.navigation = ViewerNavigation(self.text_view)
        self.widget.pack_start(self.navigation.widget, False, False, 0)
        self.widget.show_all()
        if not self._editable:
            self.toolbar.hide()
        if status:
            self._set_status(status)
        else:
            self.status_label.hide()

        self._apply_editability(content)

        self._debouncer = Debouncer(debounce_ms, self._reload)
        self._start_monitor()
        current = disk_signature(self.path)
        if current != self._disk and (signature is not None or current is not None):
            self._debouncer.trigger()

    def text(self) -> str:
        buffer = self.text_view.get_buffer()
        return buffer.get_text(
            buffer.get_start_iter(), buffer.get_end_iter(), True
        )

    # ---- editing -------------------------------------------------------

    def is_editable(self) -> bool:
        return self._editable

    def show_line_numbers(self) -> bool:
        return self.gutter is not None and self.gutter.get_visible()

    def set_show_line_numbers(self, show: bool) -> None:
        """Show or hide the number gutter, creating it on first use."""
        if show and self.gutter is None:
            self.gutter = LineNumberGutter(self.text_view, self.scrolled.get_vadjustment())
        if self.gutter is not None:
            self.gutter.set_visible(show)

    def wraps_lines(self) -> bool:
        return self.text_view.get_wrap_mode() != Gtk.WrapMode.NONE

    def set_wrap_lines(self, wrap: bool) -> None:
        """Soft-wrap long lines on screen only (BL-D12).

        Wrapping is a display property of this tab: the buffer, the saved bytes
        and the newlines are exactly what they were, and the setting lasts as
        long as the tab, off by default.
        """
        self.text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR if wrap else Gtk.WrapMode.NONE)
        # Keep the caret in view while the lines reflow around it.
        self.text_view.scroll_to_mark(self.text_view.get_buffer().get_insert(), 0.0, False, 0, 0)

    def warning_text(self) -> str:
        return self.warning_label.get_text()

    def warning_visible(self) -> bool:
        return bool(self.warning_label.get_visible())

    def _refresh_disk_access(self) -> None:
        self._read_only_on_disk = (
            self._editable and not os.access(self.path, os.W_OK) and os.path.exists(self.path)
        )
        self.warning_label.set_visible(self._read_only_on_disk)
        self.save_button.set_sensitive(
            self._editable and self._dirty and not self._read_only_on_disk
        )

    def is_dirty(self) -> bool:
        return self._dirty

    def _set_editable(self, editable: bool) -> None:
        """Apply an editability decision to every control that reflects it."""
        self._editable = editable
        self.text_view.set_editable(editable)
        self.text_view.set_cursor_visible(editable)
        self.toolbar.set_visible(editable)
        # See the note at construction: no-show-all means the button inside is
        # never shown by show_all(), so its visibility is set here, both ways.
        self.save_button.set_visible(editable)
        if not editable:
            self._clear_history()
        self._refresh_disk_access()

    def _apply_editability(self, text: str | None, byte_size: int | None = None) -> None:
        """Decide from the content whether this buffer may be edited (D-14).

        The decision follows the encoded size of the text the viewer now holds,
        not the size on disk when the viewer was opened, so a reload that grows
        a file past the cap turns it read-only and one that shrinks it turns
        editing back on. A file that did not decode stays read-only.
        """
        if text is None:
            self._set_editable(False)
            return
        size = len(text.encode("utf-8")) if byte_size is None else byte_size
        over = size > EDIT_CAP_BYTES
        self._set_editable(not over)
        if over:
            self._set_status(
                f"Read-only: {size:,} bytes is above the "
                f"{EDIT_CAP_BYTES // (1024 * 1024)} MiB edit limit. "
                "The file is shown, not edited."
            )

    def _refresh_dirty(self) -> None:
        dirty = self._editable and self.text_view.get_buffer().get_modified()
        if dirty == self._dirty:
            return
        self._dirty = dirty
        self.save_button.set_sensitive(dirty and not self._read_only_on_disk)
        if self._on_dirty_changed is not None:
            self._on_dirty_changed(dirty)

    def _mark_saved(self, text: str) -> None:
        """Set a saved boundary for dirtiness and the next undo group."""
        self._saved_text = text
        self.text_view.get_buffer().set_modified(False)
        self._last_snapshot_at = 0.0
        self._refresh_dirty()

    def _snapshot_text(self) -> str:
        """Use the saved string itself as the clean snapshot marker."""
        if self._saved_text is not None and not self.text_view.get_buffer().get_modified():
            return self._saved_text
        return self.text()

    UNDO_LIMIT = 100
    # One snapshot per pause, not per keystroke: typing a word is one undo.
    UNDO_COALESCE_SECONDS = 0.6

    def _clear_history(self) -> None:
        """Drop undo and redo together with the byte counts that describe them.

        Clearing only the entries leaves their sizes behind, and those stale
        counts then evict the first snapshot recorded after the reset - the
        reload case acodex found on #56 (STB-06).
        """
        self._undo_stack.clear()
        self._undo_sizes.clear()
        self._redo_stack.clear()
        self._redo_sizes.clear()

    def _enforce_budget(self) -> None:
        """Keep undo and redo together inside UNDO_BYTES_LIMIT.

        Oldest undo goes first. If only redo is over the budget, the farthest
        future state goes: redo is appended on undo and popped from the end, so
        its last entry is the next redo and its first is the most distant state.
        Dropping the last one skipped straight to a later state (acodex, #56).
        """
        while sum(self._undo_sizes) + sum(self._redo_sizes) > UNDO_BYTES_LIMIT:
            if self._undo_sizes:
                self._undo_stack.pop(0)
                self._undo_sizes.pop(0)
            elif self._redo_sizes:
                self._redo_stack.pop(0)
                self._redo_sizes.pop(0)
            else:
                break

    def _record_snapshot(self, *_args) -> None:
        if self._applying or not self._editable:
            return
        now = time.monotonic()
        if (
            self._undo_stack
            and now - self._last_snapshot_at < self.UNDO_COALESCE_SECONDS
        ):
            self._last_snapshot_at = now
            return
        snapshot = self._snapshot_text()
        size = len(snapshot.encode("utf-8"))
        if size > UNDO_BYTES_LIMIT:
            # One snapshot larger than the whole budget cannot be kept without
            # breaking the bound; undo is simply unavailable for such a buffer
            # (STB-06 a2).
            self._clear_history()
            self._last_snapshot_at = now
            return
        self._undo_stack.append(snapshot)
        self._undo_sizes.append(size)
        del self._undo_stack[: -self.UNDO_LIMIT]
        del self._undo_sizes[: -self.UNDO_LIMIT]
        self._redo_stack.clear()
        self._redo_sizes.clear()
        self._enforce_budget()
        self._last_snapshot_at = now

    def undo(self) -> bool:
        """Restore the previous snapshot. False when there is nothing to undo."""
        if not self._undo_stack:
            return False
        current = self._snapshot_text()
        self._redo_stack.append(current)
        self._redo_sizes.append(len(current.encode("utf-8")))
        self._undo_sizes.pop()
        self._apply_edit_text(self._undo_stack.pop())
        self._enforce_budget()
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        text = self._snapshot_text()
        self._undo_stack.append(text)
        self._undo_sizes.append(len(text.encode("utf-8")))
        self._redo_sizes.pop()
        self._apply_edit_text(self._redo_stack.pop())
        self._enforce_budget()
        return True

    def _apply_edit_text(self, text: str) -> None:
        """Replace the buffer without touching the saved text or the monitor."""
        buffer = self.text_view.get_buffer()
        self._applying = True
        try:
            buffer.set_text(text)
        finally:
            self._applying = False
        self._last_snapshot_at = 0.0
        buffer.set_modified(text is not self._saved_text)
        self._refresh_dirty()
        self._set_status(None)

    def _on_buffer_changed(self, buffer) -> None:
        if self._applying:
            return
        buffer.set_modified(True)
        self._refresh_dirty()

    def _on_save_clicked(self, _button) -> None:
        if self._on_save_requested is not None:
            self._on_save_requested()
        else:
            self._save_reporting_errors()

    def _on_key_press(self, _widget, event):
        modifiers = event.state & Gtk.accelerator_get_default_mod_mask()
        # Find and go-to-line work in read-only viewers too, and only on plain
        # Ctrl: Shift+Ctrl letters belong to application accelerators (D-05).
        # This handler is on the TextView, so a focused terminal still gets
        # ^F and ^G as input.
        if modifiers == Gdk.ModifierType.CONTROL_MASK:
            if event.keyval in (Gdk.KEY_f, Gdk.KEY_F):
                self.navigation.open_find()
                return True
            if event.keyval in (Gdk.KEY_g, Gdk.KEY_G):
                self.navigation.open_go_to_line()
                return True
        if not self._editable:
            return False
        control = bool(event.state & Gdk.ModifierType.CONTROL_MASK)
        if not control:
            return False
        if event.keyval in (Gdk.KEY_z, Gdk.KEY_Z):
            shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
            return self.redo() if shift else self.undo()
        if event.keyval == Gdk.KEY_y:
            return self.redo()
        if event.keyval in (Gdk.KEY_s, Gdk.KEY_S):
            shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
            if shift:
                if self._on_save_as_requested is not None:
                    self._on_save_as_requested()
                return True
            if self._on_save_requested is not None:
                self._on_save_requested()
            else:
                self._save_reporting_errors()
            return True
        return False

    def _save_reporting_errors(self) -> None:
        try:
            self.save()
        except SaveError as exc:
            self._set_status(str(exc))

    def save(self, force: bool = False) -> None:
        """Write the buffer back to its file.

        Raises SaveRefusedError for a viewer that is not editable,
        SaveConflictError when the file changed underneath pending edits, and
        SaveError when the write itself fails.
        """
        if not self._editable:
            raise SaveRefusedError(
                "This viewer is read-only, so it will not write the file."
            )
        text = self.text()
        saved = self._saved_text
        if saved is not None and text == saved and not force:
            self._mark_saved(saved)
            return
        if not os.path.exists(self.path):
            # Recreating it would silently undo the deletion; Save As is the
            # explicit way to write the buffer somewhere again.
            raise SaveError(
                f"{self.path}: the file was deleted; use Save As to write it again"
            )
        # Refuse before writing rather than silently changing the file's
        # standing: an atomic replace would overwrite a read-only file and
        # would break a hard link, leaving the other name pointing at the old
        # inode (EDIT-04). Save As is the explicit escape hatch.
        try:
            info = os.stat(self.path)
        except OSError:
            info = None
        if info is not None:
            if not os.access(self.path, os.W_OK):
                raise SaveRefusedError(
                    f"{self.path}: the file is read-only, so ATerm will not "
                    "write it. Change its permissions or use Save As."
                )
            if info.st_uid != os.geteuid():
                raise SaveRefusedError(
                    f"{self.path}: the file is owned by uid {info.st_uid}, not "
                    "by you. Replacing it would change the owner, so ATerm "
                    "will not write it; use Save As."
                )
            if info.st_nlink > 1:
                raise SaveRefusedError(
                    f"{self.path}: the file has {info.st_nlink} hard links, so "
                    "saving would detach this name from the others. Use Save As."
                )
        if not force and self.conflict_pending:
            raise SaveConflictError(
                "The file changed on disk while you were editing it."
            )
        if not force and self._disk is not None:
            current = disk_signature(self.path)
            if current != self._disk:
                self.conflict_pending = True
                raise SaveConflictError(
                    "The file changed on disk while you were editing it."
                )
        mode = self._current_mode()
        # Write through a symlink instead of replacing it: os.replace onto the
        # link path would turn the link into a regular file.
        target = os.path.realpath(self.path) if os.path.islink(self.path) else self.path
        write_text_atomic(target, text, mode)
        self._cancel_reload()
        self._disk = disk_signature(self.path)
        self.conflict_pending = False
        self._mark_saved(text)
        self._set_status("Saved")

    def save_as(self, path: str | None) -> None:
        """Write the buffer to another path, then follow that file."""
        if path is None:
            return
        if not self._editable:
            raise SaveRefusedError(
                "This viewer is read-only, so it will not write the file."
            )
        selected_path = os.path.abspath(path)
        target = os.path.realpath(selected_path)
        text = self.text()
        mode = None
        if os.path.exists(target):
            mode = stat_module.S_IMODE(os.stat(target).st_mode)
        else:
            mode = new_file_mode()
        write_text_atomic(target, text, mode)
        self._cancel_reload()
        self._retarget(selected_path, target)
        self._disk = disk_signature(target)
        self.conflict_pending = False
        self._mark_saved(text)
        self._set_status("Saved")

    def _current_mode(self) -> int | None:
        try:
            return stat_module.S_IMODE(os.stat(self.path).st_mode)
        except OSError:
            return None

    def _retarget(self, path: str, watch_path: str) -> None:
        self.path = path
        self._watch_path = watch_path
        self._refresh_disk_access()
        self._restart_monitor()

    def _start_monitor(self) -> None:
        self._report_watch_capability()
        parent = Gio.File.new_for_path(os.path.dirname(self._watch_path))
        self._monitor = parent.monitor_directory(
            Gio.FileMonitorFlags.WATCH_MOVES, None
        )
        self._monitor_handler = self._monitor.connect(
            "changed", self._on_monitor_changed
        )

    def _report_watch_capability(self) -> None:
        """Ask the kernel whether a watch can be placed, and tell the user.

        Re-run on every restart, so reopening a file after space was freed
        clears the line without a timer or a second watch (QLT-53).
        """
        directory = os.path.dirname(self._watch_path) or "."
        ok, message = watchcap.can_watch(directory)
        if ok:
            self.watch_warning.set_text("")
            self.watch_warning.hide()
            return
        self.watch_warning.set_text(message or "")
        self.watch_warning.show()

    def _restart_monitor(self) -> None:
        if self._monitor is not None:
            if self._monitor_handler is not None:
                try:
                    self._monitor.disconnect(self._monitor_handler)
                except Exception:
                    pass
                self._monitor_handler = None
            self._monitor.cancel()
            self._monitor = None
        self._start_monitor()

    def _on_monitor_changed(self, monitor, file, other, event) -> None:
        source = file.get_path() if file is not None else None
        destination = other.get_path() if other is not None else None
        watched_names = (self.path, self._watch_path)
        action = None
        if source in watched_names or destination in watched_names:
            action = classify_monitor_event(self.path, source, destination, event.value_nick)
        if action == "reload":
            self._debouncer.trigger()
        elif action == "lost":
            self._cancel_reload()
            self._set_status("File was deleted or renamed.")
            self._refresh_disk_access()
        if self._monitor is not None and self._monitor.is_cancelled():
            self._restart_monitor()

    def _reload(self) -> None:
        if self._read_future is not None:
            self._reload_queued = True
            return
        path, previous = self.path, self._saved_text
        future = submit_file_task(lambda: _read_reload(path, previous))
        self._read_future = future
        future.add_done_callback(
            # A completed read should reach the view after redraw even while
            # GtkTextView is incrementally validating a large buffer.
            lambda completed: GLib.idle_add(
                self._finish_reload, completed, priority=Gdk.PRIORITY_REDRAW + 1
            )
        )

    def _finish_reload(self, completed: Future[_ReloadResult]) -> bool:
        if completed is not self._read_future:
            return GLib.SOURCE_REMOVE
        self._read_future = None
        queued = self._reload_queued
        self._reload_queued = False
        self._refresh_disk_access()
        try:
            result = completed.result()
        except ViewerError as exc:
            self._set_status(f"Could not read file: {exc}")
            self._discard_pending = False
        else:
            snapshot = result.snapshot
            if result.previous is not self._saved_text:
                queued = True
            else:
                if result.unchanged and not (self._discard_pending and self.is_dirty()):
                    self._disk = snapshot.signature
                    self._discard_pending = False
                else:
                    self.apply_external_text(
                        snapshot.text, signature=snapshot.signature,
                        byte_size=snapshot.byte_size, tail=result.tail,
                    )
                if self._monitor is not None:
                    # A reload may have followed a link to a different path.
                    # Update the cached name used to filter later events.
                    target = os.path.realpath(self.path)
                    if target != self._watch_path:
                        self._retarget(self.path, target)
        if queued:
            self._reload()
        return GLib.SOURCE_REMOVE

    def apply_external_text(
        self, text: str, *, signature: DiskSignature | None = None,
        byte_size: int | None = None, tail: str | None = None,
    ) -> bool:
        """Apply content read from disk; False when pending edits were kept."""
        if self.is_dirty() and not self._discard_pending:
            self.conflict_pending = True
            self._set_status(
                "File changed on disk. Your edits are unsaved — saving will ask."
            )
            return False
        self._discard_pending = False
        self._disk = signature if signature is not None else disk_signature(self.path)
        self.conflict_pending = False
        if self.text_view.get_buffer().get_modified():
            tail = None
        self._apply_text(text, byte_size=byte_size, tail=tail)
        return True

    def reload(self, discard_edits: bool = False) -> None:
        """Re-read the file from disk.

        ``discard_edits`` is what the conflict dialog's Reload action uses: it
        means the user chose the disk copy over the buffer.
        """
        if discard_edits:
            self._discard_pending = True
        self._reload()

    def _apply_text(
        self, text: str, *, byte_size: int | None = None, tail: str | None = None,
    ) -> None:
        adjustment = self.scrolled.get_vadjustment()
        value = adjustment.get_value()
        buffer = self.text_view.get_buffer()
        cursor = buffer.get_iter_at_mark(buffer.get_insert())
        line, column = cursor.get_line(), cursor.get_line_offset()
        self._applying = True
        try:
            if tail is None:
                buffer.set_text(text)
                cursor = buffer.get_iter_at_line(min(line, buffer.get_line_count() - 1))
                line_end = cursor.copy()
                if not line_end.ends_line():
                    line_end.forward_to_line_end()
                cursor.set_line_offset(min(column, line_end.get_line_offset()))
                buffer.place_cursor(cursor)
            else:
                # GTK moves marks at EOF when text is inserted there. Keep
                # the old caret and selection on the text the user was reading.
                offset = cursor.get_offset()
                bound = buffer.get_iter_at_mark(buffer.get_selection_bound()).get_offset()
                end = buffer.get_end_iter()
                restore_selection = end.get_offset() in (offset, bound)
                buffer.insert(end, tail)
                if restore_selection:
                    buffer.select_range(
                        buffer.get_iter_at_offset(offset), buffer.get_iter_at_offset(bound)
                    )
        finally:
            self._applying = False
        # A reload replaces the buffer with the disk's truth, so the history of
        # the text it replaced no longer describes this document: keeping it
        # would let Ctrl+Z restore pre-reload content that an external writer
        # has already superseded (STB-11).
        self._clear_history()
        self._mark_saved(text)
        self.reload_count += 1
        upper = adjustment.get_upper()
        page = adjustment.get_page_size()
        if upper > page:
            adjustment.set_value(min(value, upper - page))
        self._set_status(None)
        # The size of the document changed with the reload, so the cap has to be
        # re-evaluated; doing it after the reset lets a read-only banner stand
        # instead of being hidden by it (D-14).
        self._apply_editability(text, byte_size)

    def _set_status(self, message: str | None) -> None:
        if message:
            self.status_label.set_text(message)
            self.status_label.show()
        else:
            self.status_label.set_text("")
            self.status_label.hide()

    def grab_focus(self) -> None:
        # A deferred tab focus can arrive while the operator is using Find or
        # Go to Line. Preserve that keyboard target inside this viewer.
        window = self.widget.get_toplevel()
        if isinstance(window, Gtk.Window):
            focused = window.get_focus()
            if focused is not None and focused.is_ancestor(self.navigation.widget):
                return
        self.text_view.grab_focus()

    def _cancel_reload(self) -> None:
        self._debouncer.cancel()
        self._reload_queued = False
        self._discard_pending = False
        future, self._read_future = self._read_future, None
        if future is not None:
            future.cancel()

    def disconnect_handlers(self) -> None:
        self._cancel_reload()
        if self._monitor is not None:
            if self._monitor_handler is not None:
                try:
                    self._monitor.disconnect(self._monitor_handler)
                except Exception:
                    pass
                self._monitor_handler = None
            self._monitor.cancel()
            self._monitor = None

    def destroy(self) -> None:
        self.disconnect_handlers()
        self.widget.destroy()
