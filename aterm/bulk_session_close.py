"""Close only the current layout's confirmed tmux sessions before quitting."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aterm import dialogs
from aterm.config import ConfigError
from aterm.model import AppState, iter_projects
from aterm.sessions import SessionService, owned_terminals, session_names
from aterm.state import StateStore
from aterm.tmux import run_metadata

if TYPE_CHECKING:
    from gi.repository import Gtk


_OPERATION = "closing every terminal session"


@dataclass(frozen=True)
class _CloseRequest:
    tmux_path: str
    names: tuple[str, ...]
    generation: int


class BulkSessionClose:
    """Hold the lifecycle slot from inspection through the confirmed close."""

    def __init__(
        self,
        store: StateStore,
        sessions: SessionService,
        *,
        persist: Callable[[AppState], None],
        window: Callable[[], Gtk.Window | None],
        tmux_path: Callable[[], str | None],
        creation_busy: Callable[[], bool],
        closing: Callable[[], bool],
        begin: Callable[[str], bool],
        confirm_dirty: Callable[[], bool],
        quit: Callable[[], None],
        destroy: Callable[[], None],
        submit: Callable[..., None],
    ) -> None:
        self._store = store
        self._sessions = sessions
        self._persist = persist
        self._window = window
        self._tmux_path = tmux_path
        self._creation_busy = creation_busy
        self._closing = closing
        self._begin = begin
        self._confirm_dirty = confirm_dirty
        self._quit = quit
        self._destroy = destroy
        self._submit = submit
        self._request: _CloseRequest | None = None

    def start(self) -> None:
        """Inspect the current layout's sessions before asking to close them."""
        if self._creation_busy() or self._closing():
            dialogs.show_error(
                self._window(),
                "Cannot quit yet",
                "Wait for the current terminal operation to finish.",
            )
            return
        if not self._begin(_OPERATION):
            return
        names = session_names(owned_terminals(self._store.layout))
        if not names:
            self._store.release_operation(_OPERATION)
            self._quit()
            return
        tmux_path = self._tmux_path()
        if not tmux_path:
            self._store.release_operation(_OPERATION)
            dialogs.show_error(
                self._window(),
                "tmux unavailable",
                "ATerm cannot end its sessions without a working tmux.",
            )
            return
        request = _CloseRequest(tmux_path, names, self._store.generation)
        self._request = request
        self._submit(
            lambda: self._sessions.collect_session_processes(tmux_path, names, run=run_metadata),
            self._finish_inspection,
            request,
        )

    def _current(self, request: _CloseRequest) -> bool:
        return (
            self._request is request
            and self._store.operation == _OPERATION
            and request.generation == self._store.generation
            and not self._closing()
        )

    def _release(self, request: _CloseRequest) -> None:
        if self._request is request:
            self._request = None
            self._store.release_operation(_OPERATION)

    def _finish_inspection(
        self, future: Future[dict[str, list[str] | None]], request: _CloseRequest,
    ) -> bool:
        if not self._current(request):
            self._release(request)
            return False
        try:
            processes = future.result()
        except Exception:  # noqa: BLE001 - process names are best effort
            processes = {}
        targets = set(request.names)
        rows = [
            (group.name, project.name, terminal.name, processes.get(terminal.session_name))
            for group in self._store.layout.groups
            for project in group.projects
            for terminal in project.terminals
            if terminal.session_name in targets
        ]
        title, detail = dialogs.close_all_sessions_text(rows)
        if not dialogs.confirm(self._window(), title, detail, "Close _Sessions and Quit"):
            self._release(request)
            return False
        if not self._current(request) or not self._confirm_dirty():
            self._release(request)
            return False
        if not self._current(request):
            self._release(request)
            return False

        current = session_names(owned_terminals(self._store.layout))
        if sorted(current) != sorted(request.names):
            self._release(request)
            dialogs.show_error(
                self._window(),
                "Nothing was closed",
                "The terminal list changed while the dialog was open, so ATerm "
                "did not close anything. Try again.",
            )
            return False

        self._submit(
            lambda: self._sessions.kill_sessions(request.tmux_path, request.names, run=run_metadata),
            self._finish_close,
            request,
        )
        return False

    def _finish_close(
        self, future: Future[tuple[set[str], list[str]]], request: _CloseRequest,
    ) -> bool:
        current = self._current(request)
        self._release(request)
        if not current:
            return False
        try:
            closed, failures = future.result()
        except Exception as exc:  # noqa: BLE001 - leave the app up on worker failure
            dialogs.show_error(self._window(), "Could not close the sessions", str(exc))
            return False

        layout = self._store.layout
        for project in iter_projects(layout):
            project.terminals = [
                terminal for terminal in project.terminals
                if terminal.session_name not in closed
            ]
        self._store.index_layout()
        try:
            self._persist(layout)
        except ConfigError as exc:
            dialogs.show_error(self._window(), "Cannot save configuration", str(exc))
        if failures:
            dialogs.show_error(self._window(), "Some sessions could not be closed", "\n".join(failures))
        self._destroy()
        return False
