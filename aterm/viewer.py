"""Text viewer that can be edited and saved in place.

Reads are monitored so an open file follows changes made outside ATerm; writes
happen only when the user saves. Saves are atomic (temporary file in the same
directory, then replace) and preserve the target's permission bits.
"""

from __future__ import annotations

import errno
import os
import stat as stat_module
import time

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from aterm.atomicfile import write_atomic  # noqa: E402
from aterm.gutter import LineNumberGutter  # noqa: E402

DEBOUNCE_MS = 120
DIRTY_MARK = "●"


class ViewerError(Exception):
    """A file cannot be shown as text."""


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


def read_text_file(path: str) -> str:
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
    try:
        info = os.fstat(fd)
        if not stat_module.S_ISREG(info.st_mode):
            raise ViewerError(
                f"{path}: not a regular file, so ATerm will not read it"
            )
        with os.fdopen(fd, "rb") as handle:
            fd = -1
            data = handle.read()
    except OSError as exc:
        raise ViewerError(f"{path}: {exc.strerror or exc}") from exc
    finally:
        if fd >= 0:
            os.close(fd)
    return decode_text(data)


def disk_signature(path: str) -> tuple[int, int] | None:
    """Cheap identity for "did this file change since we looked" checks."""
    try:
        info = os.stat(path)
    except OSError:
        return None
    return (info.st_mtime_ns, info.st_size)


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
        raise SaveError(f"{path}: {exc.strerror or exc}") from exc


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
    def __init__(self, delay_ms: int, callback) -> None:
        self._delay = delay_ms
        self._callback = callback
        self._source: int | None = None

    def trigger(self) -> None:
        self.cancel()
        self._source = GLib.timeout_add(self._delay, self._fire)

    def _fire(self) -> bool:
        self._source = None
        self._callback()
        return False

    def cancel(self) -> None:
        if self._source is not None:
            try:
                GLib.source_remove(self._source)
            except Exception:
                pass
            self._source = None


class ViewerTab:
    """A read-only text tab that reloads by path when the file changes."""

    def __init__(
        self,
        path: str,
        content: str | None = None,
        *,
        status: str | None = None,
        debounce_ms: int = DEBOUNCE_MS,
        on_dirty_changed=None,
        on_save_requested=None,
        on_save_as_requested=None,
    ) -> None:
        self.path = os.path.abspath(path)
        self._watch_path = os.path.realpath(self.path)
        self._content = content.encode("utf-8") if content is not None else b""
        self._saved_text = content if content is not None else ""
        self._editable = content is not None
        self._dirty = False
        self._applying = False
        # Spec 003 FR-1 promises undo/redo, and this GTK build offers no
        # TextView undo at all (no enable-undo property), so the viewer keeps
        # its own bounded stack of text snapshots (EDIT-01).
        self._undo_stack: list[str] = []
        self._redo_stack: list[str] = []
        self._last_snapshot_at = 0.0
        self._discard_pending = False
        self.conflict_pending = False
        self._disk = disk_signature(self.path) if self._editable else None
        self._on_dirty_changed = on_dirty_changed
        self._on_save_requested = on_save_requested
        self._on_save_as_requested = on_save_as_requested
        self.reload_count = 0
        self._read_cancellable: Gio.Cancellable | None = None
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
        self._read_only_on_disk = self._editable and not os.access(
            self.path, os.W_OK
        )
        if self._read_only_on_disk:
            self.warning_label.set_text(
                "This file is read-only on disk; Save is disabled. Use Save As."
            )
            self.warning_label.set_visible(True)
        self.status_label = Gtk.Label()
        self.status_label.set_xalign(0.0)
        self.status_label.set_line_wrap(True)
        self.status_label.set_margin_top(6)
        self.status_label.set_margin_start(8)
        self.status_label.set_margin_end(8)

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
                self.text_view.get_buffer().set_text(content)
            finally:
                self._applying = False

        self.scrolled = Gtk.ScrolledWindow()
        self.scrolled.set_policy(
            Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC
        )
        self.scrolled.add(self.text_view)

        self.gutter: LineNumberGutter | None = None
        self.gutter_scroller: Gtk.ScrolledWindow | None = None
        self.view_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.view_box.pack_start(self.scrolled, True, True, 0)

        if self._editable:
            self.widget.pack_start(self.toolbar, False, False, 0)
        self.widget.pack_start(self.warning_label, False, False, 0)
        self.widget.pack_start(self.status_label, False, False, 0)
        self.widget.pack_start(self.view_box, True, True, 0)
        self.widget.show_all()
        if not self._editable:
            self.toolbar.hide()
        if status:
            self._set_status(status)
        else:
            self.status_label.hide()

        self._debouncer = Debouncer(debounce_ms, self._reload)
        self._start_monitor()

    def text(self) -> str:
        buffer = self.text_view.get_buffer()
        return buffer.get_text(
            buffer.get_start_iter(), buffer.get_end_iter(), True
        )

    # ---- editing -------------------------------------------------------

    def is_editable(self) -> bool:
        return self._editable

    def show_line_numbers(self) -> bool:
        return (
            self.gutter_scroller is not None
            and self.gutter_scroller.get_visible()
        )

    def set_show_line_numbers(self, show: bool) -> None:
        """Show or hide the number gutter, creating it on first use."""
        if show and self.gutter is None:
            self.gutter = LineNumberGutter(self.text_view)
            # A bare TextView demands the height of its whole buffer, which
            # would stretch the window to the file. A scroller clips it to the
            # space the layout gives it; the gutter follows the viewer's scroll.
            self.gutter_scroller = Gtk.ScrolledWindow()
            self.gutter_scroller.set_policy(
                Gtk.PolicyType.NEVER, Gtk.PolicyType.EXTERNAL
            )
            self.gutter_scroller.add(self.gutter)
            self.view_box.pack_start(self.gutter_scroller, False, False, 0)
            self.view_box.reorder_child(self.gutter_scroller, 0)
            self.gutter_scroller.show_all()
            return
        if self.gutter_scroller is not None:
            self.gutter_scroller.set_visible(bool(show))

    def warning_text(self) -> str:
        return self.warning_label.get_text()

    def warning_visible(self) -> bool:
        return bool(self.warning_label.get_visible())

    def is_dirty(self) -> bool:
        return self._dirty

    def _refresh_dirty(self) -> None:
        dirty = self._editable and self.text() != self._saved_text
        if dirty == self._dirty:
            return
        self._dirty = dirty
        self.save_button.set_sensitive(dirty and not self._read_only_on_disk)
        if self._on_dirty_changed is not None:
            self._on_dirty_changed(dirty)

    UNDO_LIMIT = 100
    # One snapshot per pause, not per keystroke: typing a word is one undo.
    UNDO_COALESCE_SECONDS = 0.6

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
        self._undo_stack.append(self.text())
        del self._undo_stack[: -self.UNDO_LIMIT]
        self._redo_stack.clear()
        self._last_snapshot_at = now

    def undo(self) -> bool:
        """Restore the previous snapshot. False when there is nothing to undo."""
        if not self._undo_stack:
            return False
        self._redo_stack.append(self.text())
        self._apply_edit_text(self._undo_stack.pop())
        return True

    def redo(self) -> bool:
        if not self._redo_stack:
            return False
        self._undo_stack.append(self.text())
        self._apply_edit_text(self._redo_stack.pop())
        return True

    def _apply_edit_text(self, text: str) -> None:
        """Replace the buffer without touching the saved text or the monitor."""
        self._applying = True
        try:
            self.text_view.get_buffer().set_text(text)
        finally:
            self._applying = False
        self._last_snapshot_at = 0.0
        self._refresh_dirty()
        self._set_status(None)

    def _on_buffer_changed(self, _buffer) -> None:
        if self._applying:
            return
        self._refresh_dirty()

    def _on_save_clicked(self, _button) -> None:
        if self._on_save_requested is not None:
            self._on_save_requested()
        else:
            self._save_reporting_errors()

    def _on_key_press(self, _widget, event):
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
        if text == self._saved_text and not force:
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
            if current is not None and current != self._disk:
                self.conflict_pending = True
                raise SaveConflictError(
                    "The file changed on disk while you were editing it."
                )
        mode = self._current_mode()
        # Write through a symlink instead of replacing it: os.replace onto the
        # link path would turn the link into a regular file.
        target = os.path.realpath(self.path) if os.path.islink(self.path) else self.path
        try:
            write_text_atomic(target, text, mode)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
                raise SaveError(
                    f"{self.path}: the directory "
                    f"{os.path.dirname(target)} is not writable "
                    f"({exc.strerror or exc})"
                ) from exc
            if exc.errno == errno.ENOSPC:
                # A full device is not an unwritable directory: saying so
                # sends the user to permissions when the disk is the problem.
                raise SaveError(
                    f"{self.path}: no space left on the device holding "
                    f"{os.path.dirname(target)}"
                ) from exc
            raise
        self._saved_text = text
        self._content = text.encode("utf-8")
        self._disk = disk_signature(self.path)
        self.conflict_pending = False
        self._refresh_dirty()
        self._set_status("Saved")

    def save_as(self, path: str | None) -> None:
        """Write the buffer to another path, then follow that file."""
        if path is None:
            return
        if not self._editable:
            raise SaveRefusedError(
                "This viewer is read-only, so it will not write the file."
            )
        target = os.path.abspath(path)
        text = self.text()
        mode = None
        if os.path.exists(target):
            mode = stat_module.S_IMODE(os.stat(target).st_mode)
        else:
            mode = 0o644
        write_text_atomic(target, text, mode)
        self._retarget(target)
        self._saved_text = text
        self._content = text.encode("utf-8")
        self._disk = disk_signature(target)
        self.conflict_pending = False
        self._refresh_dirty()
        self._set_status("Saved")

    def _current_mode(self) -> int | None:
        try:
            return stat_module.S_IMODE(os.stat(self.path).st_mode)
        except OSError:
            return None

    def _retarget(self, path: str) -> None:
        self.path = path
        self._watch_path = os.path.realpath(path)
        self._restart_monitor()

    def _start_monitor(self) -> None:
        parent = Gio.File.new_for_path(os.path.dirname(self._watch_path))
        self._monitor = parent.monitor_directory(
            Gio.FileMonitorFlags.WATCH_MOVES, None
        )
        self._monitor_handler = self._monitor.connect(
            "changed", self._on_monitor_changed
        )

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
        action = classify_monitor_event(
            self.path,
            file.get_path() if file is not None else None,
            other.get_path() if other is not None else None,
            event.value_nick,
        )
        if action == "reload":
            self._debouncer.trigger()
        elif action == "lost":
            self._set_status("File was deleted or renamed.")
        if self._monitor is not None and self._monitor.is_cancelled():
            self._restart_monitor()

    def _reload(self) -> None:
        if self._read_cancellable is not None:
            self._read_cancellable.cancel()
        self._read_cancellable = Gio.Cancellable()
        gfile = Gio.File.new_for_path(self.path)
        gfile.load_contents_async(
            self._read_cancellable, self._on_loaded
        )

    def _on_loaded(self, gfile, result) -> None:
        try:
            success, contents, _etag = gfile.load_contents_finish(result)
        except GLib.Error as exc:
            if exc.matches(
                Gio.io_error_quark(), int(Gio.IOErrorEnum.CANCELLED)
            ):
                return
            self._set_status(f"Could not read file: {exc.message}")
            self._discard_pending = False
            return
        if not success:
            self._set_status("Could not read file.")
            self._discard_pending = False
            return

        if hasattr(contents, "get_data"):
            contents = contents.get_data()
        raw = bytes(contents)
        if raw == self._content:
            # Nothing to apply: a pending discard request must not stay armed
            # for a later external change.
            self._discard_pending = False
            return
        try:
            text = decode_text(raw)
        except ViewerError as exc:
            self._set_status(str(exc))
            self._discard_pending = False
            return
        if self.apply_external_text(text):
            # Only content the viewer actually accepted counts as the disk
            # state; recording a kept buffer's disk copy would make the next
            # identical event look like a no-op and hide the conflict.
            self._content = raw

    def apply_external_text(self, text: str) -> bool:
        """Apply content read from disk; False when pending edits were kept."""
        if self.is_dirty() and not self._discard_pending:
            self.conflict_pending = True
            self._set_status(
                "File changed on disk. Your edits are unsaved — saving will ask."
            )
            return False
        self._discard_pending = False
        self._saved_text = text
        self._disk = disk_signature(self.path)
        self.conflict_pending = False
        self._apply_text(text)
        return True

    def reload(self, discard_edits: bool = False) -> None:
        """Re-read the file from disk.

        ``discard_edits`` is what the conflict dialog's Reload action uses: it
        means the user chose the disk copy over the buffer.
        """
        if discard_edits:
            self._discard_pending = True
        self._reload()

    def _apply_text(self, text: str) -> None:
        adjustment = self.scrolled.get_vadjustment()
        value = adjustment.get_value()
        self._applying = True
        try:
            self.text_view.get_buffer().set_text(text)
        finally:
            self._applying = False
        self._saved_text = text
        self._refresh_dirty()
        self.reload_count += 1
        upper = adjustment.get_upper()
        page = adjustment.get_page_size()
        if upper > page:
            adjustment.set_value(min(value, upper - page))
        self._set_status(None)

    def _set_status(self, message: str | None) -> None:
        if message:
            self.status_label.set_text(message)
            self.status_label.show()
        else:
            self.status_label.hide()

    def grab_focus(self) -> None:
        self.text_view.grab_focus()

    def disconnect_handlers(self) -> None:
        self._debouncer.cancel()
        if self._read_cancellable is not None:
            self._read_cancellable.cancel()
            self._read_cancellable = None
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
