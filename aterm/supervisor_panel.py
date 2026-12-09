"""A persistent, ordinary terminal in the right panel; no automatic terminal input."""

from __future__ import annotations

from concurrent.futures import Future
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from aterm.model import AppState, Project  # noqa: E402
from aterm.sessions import create_named_session  # noqa: E402
from aterm.state import StateStore  # noqa: E402
from aterm.supervisor_state import SUPERVISOR_PROJECT, current_supervisor, register_supervisor  # noqa: E402
from aterm.terminal import TerminalTab  # noqa: E402
from aterm.tmux import (  # noqa: E402
    create_session_command, creation_plan, discover_sessions, has_session_argv,
    run_metadata, server_presence, systemd_run_available,
)

if TYPE_CHECKING:
    from aterm.workspace import Workspace

OPERATION = "opening Supervisor"


def protect_panel_focus(window: Gtk.Window, panel: Gtk.Widget, workspace: Workspace) -> None:
    """Fence older workspace jobs while the user works in either sidebar section."""
    suspended = False

    def synchronize(_window, focus) -> None:
        nonlocal suspended
        external = focus is not None and (focus is panel or focus.is_ancestor(panel))
        if external and not suspended:
            suspended = True
            workspace.suspend_automatic_focus()
        elif suspended and not external:
            suspended = False
            workspace.resume_automatic_focus()

    window.connect("set-focus", synchronize)
    window.connect("destroy", lambda *_: synchronize(window, None))


class SupervisorPanel(Gtk.Box):
    """Serialize creation with layout operations, and reconnect without stealing focus."""

    def __init__(
        self, store: StateStore, persist: Callable[[AppState], None],
        submit: Callable[..., None], tmux_path: Callable[[], str | None],
        closing: Callable[[], bool], history_submit: Callable[[list[str]], Future] | None = None,
        history_limit: Callable[[], int | None] = lambda: None,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self._store, self._persist, self._submit = store, persist, submit
        self._tmux_path, self._closing = tmux_path, closing
        self._history_submit = history_submit
        self._history_limit = history_limit
        self._busy = False
        self._closed = False
        self._tab: TerminalTab | None = None
        self.get_accessible().set_name("Supervisor terminal panel")
        # Large chrome text must wrap these controls onto separate rows rather
        # than force a minimum width beyond the compositor's allocation.
        header = Gtk.FlowBox()
        header.set_selection_mode(Gtk.SelectionMode.NONE)
        header.set_min_children_per_line(1)
        header.set_max_children_per_line(2)
        header.set_column_spacing(4)
        header.set_row_spacing(4)
        self.status = Gtk.Label(label="Supervisor", xalign=0)
        from aterm.ui_style import role
        role(self.status, "heading")
        self.status.set_line_wrap(True)
        self.status.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.status.set_width_chars(1)
        header.add(self.status)
        self.button = Gtk.Button()
        self._set_button_label("Start Supervisor")
        self.button.connect("clicked", lambda *_: self.start())
        self.button.set_tooltip_text("Open or reconnect the Supervisor shell. Nothing is typed automatically.")
        self.status.set_tooltip_text(
            "An ordinary shell independent of the selected project. Quit keeps it running. "
            "Close All Sessions applies to the current layout; type exit here to end Supervisor."
        )
        header.add(self.button)
        self.pack_start(header, False, False, 0)
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.placeholder = Gtk.Label(label=(
            "Start Supervisor to open a terminal here.\n"
            "Its session stays running when ATerm closes."
        ))
        self.placeholder.set_line_wrap(True)
        self.placeholder.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.placeholder.set_width_chars(1)
        self.placeholder.set_max_width_chars(42)
        role(self.placeholder, "secondary")
        self.content.pack_start(self.placeholder, True, True, 0)
        self.pack_start(self.content, True, True, 0)
        self.connect("destroy", lambda *_: self.close())

    def _set_button_label(self, text: str) -> None:
        """Restore wrapping whenever GTK replaces the button's label child."""
        self.button.set_label(text)
        label = self.button.get_child()
        label.set_line_wrap(True)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_width_chars(1)
        label.set_max_width_chars(14)

    def restore(self) -> bool:
        if current_supervisor(self._store.layout) is not None and self._tab is None:
            self.start(existing_only=True)
        return GLib.SOURCE_REMOVE

    def start(self, *, existing_only: bool = False) -> None:
        if self._busy or self._closed or self._closing():
            return
        if not self._store.claim_operation(OPERATION):
            self.status.set_text("Supervisor · another terminal operation is in progress")
            return
        self._busy = True
        self.button.set_sensitive(False)
        terminal = current_supervisor(self._store.layout)
        if terminal is None:
            if existing_only:
                self._release()
                return
            try:
                terminal = register_supervisor(self._store.layout, self._persist)
                self._store.index_layout()
            except Exception as error:
                self._error(error)
                return
            self._create(terminal)
            return
        path = self._tmux_path()
        if not path:
            self._error("tmux unavailable")
            return
        try:
            self._submit(lambda: discover_sessions(path), self._checked, terminal, existing_only)
        except Exception as error:
            self._error(error)

    def _checked(self, future: Future, terminal, existing_only: bool) -> bool:
        if not self._valid():
            self._release()
            return GLib.SOURCE_REMOVE
        try:
            result = future.result()
            if result.error or not result.complete:
                raise RuntimeError("Session state unavailable; no new session was created")
            if result.is_live(terminal.session_name):
                self._attach(terminal)
                self._release()
            elif existing_only:
                self.status.set_text("Supervisor · ended")
                self._set_button_label("Start Supervisor")
                self._release()
            else:
                terminal = register_supervisor(self._store.layout, self._persist)
                self._store.index_layout()
                self._create(terminal)
        except Exception as error:
            self._error(error)
        return GLib.SOURCE_REMOVE

    def _create(self, terminal) -> None:
        path = self._tmux_path()
        if not path:
            self._error("tmux unavailable")
            return

        def create() -> None:
            limit = self._history_limit()
            options = {"history_limit": limit} if limit is not None else {}
            plan = creation_plan(server_presence(path), systemd_run_available())
            create_named_session(
                terminal.session_name, str(Path.home()),
                create_session=lambda name, directory: run_metadata(
                    create_session_command(path, name, directory, plan=plan, **options)),
                has_session=lambda name: run_metadata(has_session_argv(path, name)).returncode == 0,
            )

        try:
            self._submit(create, self._created, terminal)
        except Exception as error:
            self._error(error)

    def _created(self, future: Future, terminal) -> bool:
        if not self._valid():
            self._release()
            return GLib.SOURCE_REMOVE
        try:
            future.result()
            self._attach(terminal)
            self._release()
        except Exception as error:
            self._error(error)
        return GLib.SOURCE_REMOVE

    def _attach(self, terminal) -> None:
        if self._tab is not None:
            if self._tab.terminal.id == terminal.id:
                if self._tab.state() != "terminal":
                    self._tab.reattach()
                return
            self._tab.disconnect_handlers()
            self.content.remove(self._tab.widget)
            self._tab.widget.destroy()
        if self.placeholder is not None:
            self.content.remove(self.placeholder)
            self.placeholder.destroy()
            self.placeholder = None
        project = Project(SUPERVISOR_PROJECT, "Supervisor", str(Path.home()))
        self._tab = TerminalTab(project, terminal, self._tmux_path(),
                                on_exit=lambda *_: self._detached(),
                                on_spawn_failed=lambda error: self._detached(str(error)))
        self._tab.history_submit = self._history_submit
        self._tab.widget.get_accessible().set_name("Supervisor terminal")
        self.content.pack_start(self._tab.widget, True, True, 0)
        self._tab.widget.show_all()
        self._tab.attach()
        self.status.set_text("Supervisor · connected")
        self._set_button_label("Reconnect")

    def _detached(self, message: str | None = None) -> None:
        if self._closed:
            return
        self.status.set_text("Supervisor · detached or ended")
        if self._tab:
            self._tab.show_detached(lambda: self.start(), message)

    def _valid(self) -> bool:
        return not self._closed and not self._closing() and self._store.operation == OPERATION

    def _release(self) -> None:
        self._store.release_operation(OPERATION)
        self._busy = False
        if not self._closed:
            self.button.set_sensitive(True)

    def _error(self, error) -> None:
        self.status.set_text("Supervisor unavailable · Retry")
        self.status.set_tooltip_text(str(error))
        self._release()

    def close(self) -> None:
        self._closed = True
        if self._tab:
            self._tab.disconnect_handlers()
        self._release()
