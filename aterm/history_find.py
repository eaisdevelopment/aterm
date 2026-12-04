"""Find inside one attached tmux pane while keeping input in GTK."""

from __future__ import annotations

from concurrent.futures import Future
from typing import Callable

import gi

from aterm.tmux import (
    CommandResult,
    HistoryFindTarget,
    history_find_argv,
    history_find_target_argv,
    parse_history_find_target,
)

gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402


class TerminalHistoryFind:
    """A per-tab overlay that cannot retarget an in-progress search."""

    def __init__(
        self,
        vte,
        tmux_path: str,
        session_name: str,
        submit: Callable[[list[str]], Future[CommandResult]],
        navigation_changed: Callable[[bool], None],
    ) -> None:
        self._vte = vte
        self._tmux_path = tmux_path
        self._session_name = session_name
        self._submit = submit
        self._navigation_changed = navigation_changed
        self._target: HistoryFindTarget | None = None
        self._request: Future[CommandResult] | None = None
        self._client_pid = 0
        self._owns_copy_mode = False
        self._close_when_ready = False
        self._last_match: tuple[str, str] | None = None
        self._input_enabled = True
        self.navigating = False

        self.widget = Gtk.Frame(halign=Gtk.Align.END, valign=Gtk.Align.START)
        self.widget.set_no_show_all(True)
        self.widget.get_style_context().add_class("background")
        controls = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, margin=5)
        row = Gtk.Box(spacing=4)
        self.entry = Gtk.Entry(placeholder_text="Find in terminal history", width_chars=18)
        self.entry.get_accessible().set_name("Find in terminal history")
        self.entry.set_max_length(256)
        self.entry.connect("activate", lambda *_: self._find("backward"))
        self.entry.connect("changed", self._on_query_changed)
        row.pack_start(self.entry, True, True, 0)
        self._previous = Gtk.Button(label="Previous", tooltip_text="Find a newer match")
        self._previous.set_focus_on_click(False)
        self._previous.connect("clicked", lambda *_: self._find("forward"))
        row.pack_start(self._previous, False, False, 0)
        self._next = Gtk.Button(label="Next", tooltip_text="Find an older match")
        self._next.set_focus_on_click(False)
        self._next.connect("clicked", lambda *_: self._find("backward"))
        row.pack_start(self._next, False, False, 0)
        self._live = Gtk.Button(label="Return to Live")
        self._live.set_focus_on_click(False)
        self._live.connect("clicked", lambda *_: self._return_to_live())
        row.pack_start(self._live, False, False, 0)
        close = Gtk.Button.new_from_icon_name("window-close-symbolic", Gtk.IconSize.BUTTON)
        close.set_tooltip_text("Close Find (Escape)")
        close.get_accessible().set_name("Close Find")
        close.connect("clicked", lambda *_: self._cancel())
        row.pack_start(close, False, False, 0)
        for widget in (self.entry, self._previous, self._next, self._live, close):
            widget.connect("key-press-event", self._on_key_press)
        self._status = Gtk.Label(xalign=0)
        self._status.set_line_wrap(True)
        controls.pack_start(row, False, False, 0)
        controls.pack_start(self._status, False, False, 0)
        self.widget.add(controls)
        controls.show_all()

    @property
    def visible(self) -> bool:
        return self.widget.get_visible()

    def open(self, client_pid: int) -> None:
        if self.visible:
            self.entry.grab_focus()
            return
        self._client_pid = client_pid
        self._input_enabled = self._vte.get_input_enabled()
        self._vte.set_input_enabled(False)
        self.widget.show()
        self.entry.grab_focus()
        self._start(
            history_find_target_argv(self._tmux_path, self._session_name, client_pid),
            "target",
        )

    def suspend(self) -> None:
        """Invalidate pending replies when the attachment is torn down."""
        if self._request is not None:
            self._request.cancel()
            self._request = None
        self._finish_navigation()
        self._hide(restore_focus=False)

    def _hide(self, *, restore_focus: bool = True) -> None:
        if not self.visible:
            return
        window = self.widget.get_toplevel()
        focus = window.get_focus() if isinstance(window, Gtk.Window) else None
        restore_focus = (
            restore_focus and self.widget.get_mapped() and focus is not None
            and focus.is_ancestor(self.widget)
        )
        self.widget.hide()
        self._vte.set_input_enabled(self._input_enabled)
        self._target = None
        self._owns_copy_mode = False
        self._close_when_ready = False
        self._last_match = None
        self.entry.set_text("")
        self._status.set_text("")
        if restore_focus:
            self._vte.grab_focus()

    def _set_controls(self) -> None:
        can_find = self._target is not None and bool(self.entry.get_text())
        self._next.set_sensitive(can_find)
        self._previous.set_sensitive(can_find)

    def _on_query_changed(self, _entry) -> None:
        self._status.set_text("")
        self._set_controls()

    def _on_key_press(self, _widget, event) -> bool:
        if event.keyval != Gdk.KEY_Escape:
            return False
        self._cancel()
        return True

    def _selected(self) -> bool:
        if not self._vte.get_has_selection():
            return False
        self._status.set_text("Clear the terminal selection to continue.")
        return True

    def _find(self, direction: str) -> None:
        query = self.entry.get_text()
        target = self._target
        if not query or self._request is not None or target is None or self._selected():
            return
        reverse = self._last_match is not None and self._last_match == (
            query, "forward" if direction == "backward" else "backward",
        )
        self._start(
            history_find_argv(
                self._tmux_path, self._session_name, self._client_pid, target,
                direction, query, reverse,
            ),
            direction, query,
        )

    def _cancel(self) -> None:
        if self._request is not None:
            self._close_when_ready = True
        elif self._owns_copy_mode and not self._selected():
            self._return_to_live(close_even_if_protected=True)
        else:
            self._hide()

    def _return_to_live(self, *, close_even_if_protected: bool = False) -> None:
        if self._request is not None:
            return
        if self._target is None:
            self._hide()
        elif not self._selected():
            self._start(
                history_find_argv(
                    self._tmux_path, self._session_name, self._client_pid, self._target,
                ),
                "cancel" if close_even_if_protected else "live",
            )

    def _start(self, argv: list[str], action: str, query: str = "") -> None:
        self._status.set_text("")
        if action != "target":
            self.navigating = True
            self._navigation_changed(True)
        try:
            request = self._submit(argv)
        except RuntimeError:
            self._finish_navigation()
            self._unavailable()
            return
        self._request = request
        self._set_controls()
        request.add_done_callback(
            lambda done: GLib.idle_add(self._finish, done, action, query),
        )

    def _finish_navigation(self) -> None:
        if self.navigating:
            self.navigating = False
            self._navigation_changed(False)

    def _unavailable(self) -> None:
        self._target = None
        self._status.set_text("This terminal is no longer available for Find.")
        self._set_controls()

    def _finish(self, request: Future[CommandResult], action: str, query: str) -> bool:
        if request is not self._request:
            return GLib.SOURCE_REMOVE
        self._request = None
        self._finish_navigation()
        try:
            result = request.result()
            output = result.stdout.strip() if result.returncode == 0 else ""
        except Exception:  # A failed worker cannot safely identify a pane.
            output = ""
        if action == "target":
            self._target = parse_history_find_target(output)
            if self._target is None:
                self._unavailable()
        elif output == "live" or action == "cancel":
            self._hide()
        elif output == "protected":
            self._status.set_text("Clear the tmux selection or close its active mode to continue.")
        elif output in {"entered\nmatch", "existing\nmatch", "entered\nno-match", "existing\nno-match"}:
            mode, _, match = output.partition("\n")
            self._owns_copy_mode |= mode == "entered"
            self._last_match = (query, action) if match == "match" else None
            if self.entry.get_text() == query:
                self._status.set_text("Match marked" if match == "match" else "No matches")
        else:
            self._unavailable()
        self._set_controls()
        if self._close_when_ready:
            self._close_when_ready = False
            self._cancel()
        return GLib.SOURCE_REMOVE
