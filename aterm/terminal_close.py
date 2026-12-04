"""Only close the terminal that was verified and confirmed for the current layout."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aterm import dialogs
from aterm.config import ConfigError
from aterm.model import AppState, Project, Terminal
from aterm.state import StateStore
from aterm.terminal_process_close import CloseTarget, close_verified, inspect_target
from aterm.tmux import (
    CommandResult,
    TmuxError,
    descendant_commands,
    has_session_argv,
    parse_process_table,
    process_table_argv,
    run_metadata,
    session_gone,
)

if TYPE_CHECKING:
    from gi.repository import Gtk

    from aterm.terminal import TerminalTab
    from aterm.workspace import Workspace


_OPERATION = "closing a terminal"


def query_terminal_processes(pids: list[int]) -> list[str]:
    """Return the pane shell and descendant commands for the confirmation."""
    if not pids:
        return []
    try:
        result = run_metadata(process_table_argv())
    except TmuxError:
        return []
    if result.returncode != 0:
        return []
    table = parse_process_table(result.stdout)
    return sorted({command for pid in pids for command in descendant_commands(pid, table)})


def _inspect_close(tmux_path: str, name: str) -> tuple[CloseTarget | None, list[str]]:
    target = inspect_target(tmux_path, name, run=run_metadata)
    if target is None:
        return None, []
    return target, query_terminal_processes([pane.pid for pane in target.panes if not pane.dead])


@dataclass(frozen=True)
class _CloseRequest:
    terminal_id: str
    session_name: str
    generation: int
    tab: TerminalTab | None
    tmux_path: str | None
    focus_epoch: int | None


class TerminalClose:
    """Keep the record until there is a confirmed close or proof of absence."""

    def __init__(
        self,
        store: StateStore,
        workspace: Workspace,
        *,
        persist: Callable[[AppState], None],
        window: Callable[[], Gtk.Window | None],
        tmux_path: Callable[[], str | None],
        closing: Callable[[], bool],
        begin: Callable[[str], bool],
        attach: Callable[..., None],
        refresh_overview: Callable[[], None],
        submit: Callable[..., None],
    ) -> None:
        self._store = store
        self._workspace = workspace
        self._persist = persist
        self._window = window
        self._tmux_path = tmux_path
        self._closing = closing
        self._begin = begin
        self._attach = attach
        self._refresh_overview = refresh_overview
        self._submit = submit
        self._request: _CloseRequest | None = None

    def start(self, terminal_id: str) -> None:
        """Inspect the terminal before offering to close its session or record."""
        if self._closing() or not self._begin(_OPERATION):
            return
        live = self._store.terminal(terminal_id)
        if live is None:
            self._store.release_operation(_OPERATION)
            return
        project, terminal = live
        tab = self._workspace.tab_for(project.id, terminal.id)
        tmux_path = self._tmux_path()
        session_name = terminal.session_name
        ended = tab is not None and tab.state() == "ended"
        focus_epoch = self._workspace.focus_epoch if ended and tmux_path else None
        request = _CloseRequest(
            terminal_id, session_name, self._store.generation, tab, tmux_path, focus_epoch,
        )
        self._request = request
        if ended and tmux_path:
            # The tab can outlive its last observation. Check the exact session.
            argv = has_session_argv(tmux_path, session_name)
            self._submit(lambda: run_metadata(argv), self._finish_ended_check, request)
        elif tmux_path:
            self._submit(
                lambda: _inspect_close(tmux_path, session_name),
                self._finish_process_query,
                request,
            )
        else:
            self._confirm(request, [], live=not ended)

    def _resolve(
        self, request: _CloseRequest, *, match_tab: bool = True,
    ) -> tuple[Project, Terminal] | None:
        if not self._request_current(request):
            return None
        live = self._store.terminal(request.terminal_id)
        if live is None or live[1].session_name != request.session_name:
            return None
        if match_tab and request.tab is not None:
            project, terminal = live
            if self._workspace.tab_for(project.id, terminal.id) is not request.tab:
                return None
        return live

    def _request_current(self, request: _CloseRequest) -> bool:
        # The worker checks only the lifecycle slot and generation. The Gtk
        # tab and terminal record are resolved on the main thread.
        return (
            self._request is request and not self._closing()
            and self._store.operation == _OPERATION
            and request.generation == self._store.generation
        )

    def _release(self, request: _CloseRequest) -> None:
        if self._request is request:
            self._request = None
            self._store.release_operation(_OPERATION)

    def _finish_ended_check(
        self, future: Future[CommandResult], request: _CloseRequest,
    ) -> bool:
        live = self._resolve(request)
        if live is None:
            self._release(request)
            return False
        try:
            result = future.result()
        except Exception:  # noqa: BLE001 - an unsuccessful observation proves nothing
            result = None
        if result is not None and result.returncode == 0:
            project, terminal = live
            self._workspace.remove_terminal(
                project.id, terminal.id,
                reveal=self._workspace.allows_automatic_focus(request.focus_epoch),
            )
            self._attach(project, terminal, focus_epoch=request.focus_epoch)
            self._release(request)
        elif result is not None and session_gone(result.returncode, result.stderr):
            self._confirm(request, [], live=False)
        else:
            self._release(request)
            dialogs.show_error(
                self._window(),
                "Could not check the session",
                "ATerm could not tell whether this session still exists, so the "
                "terminal was kept. Try again.",
            )
        return False

    def _finish_process_query(
        self, future: Future[tuple[CloseTarget | None, list[str]]], request: _CloseRequest,
    ) -> bool:
        if self._resolve(request) is None:
            self._release(request)
            return False
        try:
            target, processes = future.result()
        except Exception as exc:  # noqa: BLE001 - an unsuccessful observation proves nothing
            self._release(request)
            dialogs.show_error(self._window(), "Could not check the session", str(exc))
            return False
        self._confirm(request, processes, live=target is not None, target=target)
        return False

    def _confirm(
        self, request: _CloseRequest, processes: list[str], *, live: bool,
        target: CloseTarget | None = None,
    ) -> None:
        resolved = self._resolve(request)
        if resolved is None:
            self._release(request)
            return
        _, terminal = resolved
        if not dialogs.confirm_close(
            self._window(), terminal.name, request.session_name, processes, live=live,
        ):
            self._release(request)
            return
        # A GTK dialog runs a nested loop. Resolve again before any destructive work.
        resolved = self._resolve(request)
        if resolved is None:
            self._release(request)
            return
        tmux_path, session_name = request.tmux_path, request.session_name
        if not tmux_path:
            self._release(request)
            if live:
                dialogs.show_error(
                    self._window(), "tmux unavailable",
                    "ATerm cannot terminate this session without tmux.",
                )
            else:
                self._remove(*resolved)
            return
        self._submit(
            lambda: close_verified(
                tmux_path, session_name, target, run=run_metadata,
                still_current=lambda: self._request_current(request),
            ),
            self._finish_close, request,
        )

    def _finish_close(
        self, future: Future[bool], request: _CloseRequest,
    ) -> bool:
        live = self._resolve(request, match_tab=False)
        self._release(request)
        if live is None:
            return False
        try:
            uncertain = future.result()
        except Exception as exc:  # noqa: BLE001 - keep the record after a failed close
            dialogs.show_error(self._window(), "Could not close terminal", str(exc))
            return False
        self._remove(*live)
        if uncertain:
            dialogs.show_error(
                self._window(), "Processes may still be running",
                "The tmux session was closed. Some processes may still be running because "
                "ATerm could not verify them or confirm that they exited.",
            )
        return False

    def _remove(self, project: Project, terminal: Terminal) -> None:
        self._workspace.remove_terminal(project.id, terminal.id)
        self._workspace.refresh_grid()
        live = self._store.terminal(terminal.id)
        if live is not None:
            project, terminal = live
            if terminal in project.terminals:
                project.terminals.remove(terminal)
                self._store.index_layout()
                self._store.terminal_states.pop(terminal.id, None)
        self._refresh_overview()
        try:
            self._persist(self._store.layout)
        except ConfigError as exc:
            dialogs.show_error(
                self._window(), "Terminal removed, but configuration was not saved", str(exc),
            )
