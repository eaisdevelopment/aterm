"""Keep terminal identity durable before tmux creation and through uncertain outcomes."""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import Future

from aterm.config import ConfigError
from aterm.model import AppState, Project, Terminal, find_project
from aterm.sessions import (
    SessionService,
    TerminalDiscardedError,
    TerminalKeptError,
    register_terminal,
)
from aterm.state import StateStore
from aterm.tmux import (
    CommandResult,
    classify_session_probe,
    create_session_command,
    has_session_argv,
    run_metadata,
    server_presence,
    systemd_run_available,
)


_OPERATION = "creating a terminal"


def next_terminal_name(project: Project) -> str:
    """Return the first free ``Terminal N`` display name."""
    used = {terminal.name for terminal in project.terminals}
    index = 1
    while f"Terminal {index}" in used:
        index += 1
    return f"Terminal {index}"


class TerminalCreation:
    """Run creation on the session worker and apply its results on the main thread."""

    def __init__(
        self,
        store: StateStore,
        sessions: SessionService,
        *,
        persist: Callable[[AppState], None],
        tmux_path: Callable[[], str | None],
        submit: Callable[..., None],
        closing: Callable[[], bool],
        begin: Callable[[str], bool],
        error: Callable[[str, str], None],
        attach: Callable[..., None],
        show_unknown: Callable[..., None],
        refresh_layout: Callable[[], None],
        sync_control: Callable[[], None],
        focus_epoch: Callable[[], int | None] = lambda: None,
        history_limit: Callable[[], int | None] = lambda: None,
    ) -> None:
        self._store = store
        self._sessions = sessions
        self._persist = persist
        self._tmux_path = tmux_path
        self._submit = submit
        self._closing = closing
        self._begin = begin
        self._error = error
        self._attach = attach
        self._show_unknown = show_unknown
        self._refresh_layout = refresh_layout
        self._sync_control = sync_control
        self._focus_epoch = focus_epoch
        self._history_limit = history_limit
        self._pending_id: str | None = None

    @property
    def busy(self) -> bool:
        return self._store.operation == _OPERATION

    def is_pending(self, terminal_id: str) -> bool:
        """Tell reconciliation which terminal will receive its own completion."""
        return self._pending_id == terminal_id

    def start(self, directory: str | None = None) -> None:
        """Persist a record for the selected project before starting its session."""
        if self.busy or not self._begin(_OPERATION):
            return
        layout = self._store.layout
        project_id = layout.selected_project_id
        project = find_project(layout, project_id) if project_id else None
        if project is None:
            self._store.release_operation(_OPERATION)
            return
        if not os.path.isdir(project.path):
            self._error(
                "Project directory unavailable",
                f"{project.path} is not an accessible directory.",
            )
            self._store.release_operation(_OPERATION)
            return
        tmux_path = self._tmux_path()
        if not tmux_path:
            self._error(
                "tmux unavailable",
                "ATerm could not resolve a working tmux executable.",
            )
            self._store.release_operation(_OPERATION)
            return

        self._sync_control()
        try:
            terminal = register_terminal(
                project,
                next_terminal_name(project),
                save=lambda: self._persist(layout),
                still_valid=lambda: find_project(self._store.layout, project.id) is project,
            )
        except Exception as exc:  # noqa: BLE001 - persistence must succeed first
            self._store.release_operation(_OPERATION)
            self._sync_control()
            self._error("Could not create terminal", str(exc))
            return

        self._store.index_layout()
        session_name = terminal.session_name
        target_directory = directory or project.path

        def work() -> None:
            limit = self._history_limit()
            options = {"history_limit": limit} if limit is not None else {}
            self._sessions.create(
                tmux_path,
                session_name,
                target_directory,
                run=run_metadata,
                command=create_session_command,
                presence=server_presence,
                scope_available=systemd_run_available,
                **options,
            )

        self._pending_id = terminal.id
        self._submit(
            work, self._finish, terminal.id, self._store.generation, self._focus_epoch()
        )

    def _finish(
        self, future: Future[None], terminal_id: str, generation: int,
        focus_epoch: int | None = None,
    ) -> bool:
        if not self.is_pending(terminal_id):
            return False
        self._pending_id = None
        self._store.release_operation(_OPERATION)
        self._sync_control()

        if self._closing() or generation != self._store.generation:
            return False
        live = self._store.terminal(terminal_id)
        try:
            future.result()
        except Exception as exc:  # noqa: BLE001 - report every creation failure
            self._handle_failure(live, exc, generation, focus_epoch)
        else:
            if live is not None:
                self._attach(*live, focus_epoch=focus_epoch)
        return False

    def _handle_failure(
        self, live: tuple[Project, Terminal] | None, failure: Exception, generation: int,
        focus_epoch: int | None,
    ) -> None:
        if live is None:
            self._refresh_layout()
        elif isinstance(failure, TerminalDiscardedError):
            # ATerm ended it itself. Ending the last session stops the server,
            # so a follow-up probe could only report an unreachable server.
            self._forget(*live)
        elif isinstance(failure, TerminalKeptError):
            self._keep_unknown(*live, focus_epoch=focus_epoch)
        else:
            project, terminal = live
            tmux_path = self._tmux_path()
            if tmux_path:
                argv = has_session_argv(tmux_path, terminal.session_name)
                self._submit(
                    lambda: run_metadata(argv), self._finish_probe,
                    terminal.id, generation, failure, focus_epoch,
                )
                return
            self._keep_unknown(project, terminal, focus_epoch=focus_epoch)
            failure_message = (
                f"{failure}\n\ntmux is unavailable, so ATerm cannot check "
                "whether the session exists. The terminal is kept as "
                "unverified; use Retry on its tab."
            )
            self._error("Could not create terminal", failure_message)
            return
        self._error("Could not create terminal", str(failure))

    def _finish_probe(
        self, future: Future[CommandResult], terminal_id: str, generation: int,
        failure: Exception, focus_epoch: int | None = None,
    ) -> bool:
        if self._closing() or generation != self._store.generation:
            return False
        live = self._store.terminal(terminal_id)
        if live is None:
            return False
        try:
            result = future.result()
        except Exception:  # noqa: BLE001 - an unreachable server decides nothing
            result = None
        verdict = classify_session_probe(result)
        if verdict == "present":
            self._attach(*live, focus_epoch=focus_epoch)
            return False
        if verdict == "missing":
            self._forget(*live)
        else:
            self._keep_unknown(*live, focus_epoch=focus_epoch)
        self._error("Could not create terminal", str(failure))
        return False

    def _forget(self, project: Project, terminal: Terminal) -> None:
        """Remove a record only after the session is known to be absent."""
        if terminal in project.terminals:
            project.terminals.remove(terminal)
            self._store.index_layout()
            self._store.terminal_states.pop(terminal.id, None)
            try:
                self._persist(self._store.layout)
            except ConfigError as exc:
                self._error("Cannot save configuration", str(exc))
        self._refresh_layout()

    def _keep_unknown(
        self, project: Project, terminal: Terminal, *, focus_epoch: int | None,
    ) -> None:
        self._show_unknown(project, terminal, focus_epoch=focus_epoch)
        self._refresh_layout()
