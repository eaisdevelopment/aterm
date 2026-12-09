"""Verify recovery against the current layout and persist ownership before attachment."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import CancelledError, Future
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from aterm import dialogs
from aterm.config import ConfigError, save_config
from aterm.model import (
    AppState,
    ID_PATTERN,
    SESSION_PATTERN,
    SESSION_PREFIX,
    OutsideTerminal,
    Project,
    Terminal,
    find_project,
    iter_projects,
    project_path_context,
)
from aterm.recovery import RecoveryDialog, RecoveryRow
from aterm.sets import SetError, saved_terminal_hints
from aterm.state import StateStore
from aterm.supervisor_state import current_supervisor
from aterm.tmux import Discovery, TmuxError, discover_recovery_sessions, verify_recovery_session

if TYPE_CHECKING:
    from gi.repository import Gtk

    from aterm.workspace import Workspace

_RECOVERING = "recovering a terminal"


class RecoveryController:
    """Keep each recovery request tied to its dialog and layout generation."""

    def __init__(
        self,
        store: StateStore,
        workspace: Workspace,
        *,
        window: Callable[[], Gtk.Window | None],
        config_path: Callable[[], Path],
        tmux_path: Callable[[], str | None],
        submit_session: Callable[..., None],
        submit_file: Callable[..., None],
        mutate_and_save: Callable[..., bool],
        begin: Callable[[str], bool],
        attach: Callable[[Project, Terminal], None],
        add_project: Callable[[], None],
        persist: Callable[[AppState], None] | None = None,
    ) -> None:
        self._store = store
        self._workspace = workspace
        self._window = window
        self._config_path = config_path
        self._tmux_path = tmux_path
        self._submit_session = submit_session
        self._submit_file = submit_file
        self._mutate_and_save = mutate_and_save
        self._begin = begin
        self._attach = attach
        self._add_project = add_project
        self._persist = persist or (lambda state: save_config(self._config_path(), state))
        self._dialog: RecoveryDialog | None = None

    def show(self) -> None:
        """Open the recovery dialog or bring the current one to the front."""
        window = self._window()
        if window is None:
            return
        if self._dialog is None:
            dialog = RecoveryDialog(
                window, self._refresh_terminal_recovery,
                self._begin_recovery, self._add_recovery_project,
            )
            self._dialog = dialog
            dialog.connect("destroy", self._on_recovery_destroyed)
            dialog.show_all()
            self._refresh_terminal_recovery()
        if self._dialog is not None:
            self._dialog.present()

    def _on_recovery_destroyed(self, dialog: RecoveryDialog) -> None:
        if self._dialog is dialog:
            self._dialog = None

    def dismiss(self) -> None:
        """Close the dialog and invalidate its pending requests."""
        if self._dialog is not None:
            self._dialog.destroy()

    def _add_recovery_project(self) -> None:
        self.dismiss()
        self._add_project()

    def _refresh_terminal_recovery(self) -> None:
        dialog = self._dialog
        if dialog is None:
            return
        tmux_path = self._tmux_path()
        if not tmux_path:
            self._show_recovery_listing(dialog, Discovery(False, {}, "tmux is unavailable"))
            return
        dialog.set_busy(True)
        self._submit_session(
            lambda: discover_recovery_sessions(tmux_path),
            self._finish_recovery_listing, dialog, self._store.generation,
        )

    def _finish_recovery_listing(
        self, future: Future[Discovery], dialog: RecoveryDialog, generation: int,
    ) -> bool:
        if not self._recovery_is_current(dialog, generation):
            return False
        try:
            discovery = future.result()
        except (OSError, TmuxError, TimeoutError, CancelledError) as exc:
            discovery = Discovery(False, {}, str(exc) or "tmux did not return a session listing")
        self.prune(discovery)
        candidates = {
            name for name in discovery.identities.keys() - self._store.owned_session_names()
            if SESSION_PATTERN.fullmatch(name) and discovery.is_live(name)
        }
        if candidates:
            config_path = self._config_path()
            self._submit_file(
                lambda: saved_terminal_hints(config_path, candidates),
                self._finish_recovery_hints, dialog, discovery, generation,
            )
        else:
            self._show_recovery_listing(dialog, discovery)
        return False

    def _finish_recovery_hints(
        self, future: Future[dict[str, str]], dialog: RecoveryDialog,
        discovery: Discovery, generation: int,
    ) -> bool:
        if not self._recovery_is_current(dialog, generation):
            return False
        try:
            hints = future.result()
        except (OSError, SetError, CancelledError):
            hints = {}
        self._show_recovery_listing(dialog, discovery, hints)
        return False

    def _recovery_is_current(self, dialog: RecoveryDialog, generation: int) -> bool:
        return (
            self._window() is not None
            and dialog is self._dialog
            and generation == self._store.generation
        )

    def _show_recovery_listing(
        self, dialog: RecoveryDialog, discovery: Discovery, hints: dict[str, str] | None = None,
    ) -> None:
        hints = hints or {}
        state = self._store.layout
        rows = []
        panel_terminal = current_supervisor(state)
        for entry in state.outside_layout:
            terminal = entry.terminal
            identity = discovery.identities.get(terminal.session_name)
            live = identity is not None and discovery.is_live(terminal.session_name)
            rows.append(RecoveryRow(
                terminal.session_name, terminal.name,
                f"{entry.project_name} · {'Live' if live else 'Unverified'}",
                identity if live else None, entry.project_id,
                ("This terminal is already in the Supervisor panel. Use its Reconnect action."
                 if terminal is panel_terminal else
                 "" if live else "Refresh to verify that this session is still running."),
            ))
        owned = self._store.owned_session_names()
        for name, identity in sorted(discovery.identities.items()):
            if name in owned or not SESSION_PATTERN.fullmatch(name) or not discovery.is_live(name):
                continue
            compatible = ID_PATTERN.fullmatch(name.removeprefix(SESSION_PREFIX))
            label = hints.get(name, name)
            context_label = "Unverified ownership"
            if label != name:
                context_label += f" · {name}"
            rows.append(RecoveryRow(
                name, label, context_label, identity,
                unavailable="" if compatible else "This session name cannot be used as a terminal ID.",
            ))
        context = project_path_context(state)
        projects = [
            (project.id, f"{project.name} · {context[project.id]}" if project.id in context else project.name)
            for project in iter_projects(state)
        ]
        message = discovery.error or (
            "Some sessions could not be verified. Refresh to try again."
            if not discovery.complete else ""
        )
        if not rows and not message:
            message = "There are no recoverable terminals."
        dialog.show_listing(rows, projects, message)
        dialog.set_busy(False)

    def _begin_recovery(self, row: RecoveryRow, project_id: str) -> None:
        dialog = self._dialog
        tmux_path, identity = self._tmux_path(), row.identity
        if (
            dialog is None or not tmux_path or identity is None
            or identity.name != row.session_name or row.unavailable
        ):
            return
        if not self._begin(_RECOVERING):
            return
        dialog.set_busy(True)
        self._submit_session(
            lambda: verify_recovery_session(tmux_path, identity),
            self._finish_recovery, dialog, row, project_id, self._store.generation,
        )

    def _finish_recovery(
        self, future: Future[bool], dialog: RecoveryDialog, row: RecoveryRow,
        project_id: str, generation: int,
    ) -> bool:
        try:
            if not self._recovery_is_current(dialog, generation):
                return False
            try:
                verified = future.result()
            except (OSError, TmuxError, TimeoutError, CancelledError):
                verified = False
            if not verified:
                dialogs.show_info(dialog, "Could not verify session", "Refresh to check the current session.")
                return False
            self._save_recovered_terminal(dialog, row, project_id)
        finally:
            self._store.release_operation(_RECOVERING)
            if self._dialog is dialog:
                dialog.set_busy(False)
        return False

    def _save_recovered_terminal(
        self, dialog: RecoveryDialog, row: RecoveryRow, project_id: str,
    ) -> None:
        state = self._store.layout
        project = find_project(state, project_id)
        if project is None:
            dialogs.show_info(dialog, "Destination is unavailable", "Refresh and choose an existing project.")
            return
        entry = next(
            (item for item in state.outside_layout if item.terminal.session_name == row.session_name),
            None,
        )
        if row.original_project_id is not None:
            if entry is None:
                return
            original = find_project(state, entry.project_id)
            if original is not None and original.id != project_id:
                return
            terminal = entry.terminal
        else:
            if row.session_name in self._store.owned_session_names():
                return
            terminal = Terminal(
                row.session_name.removeprefix(SESSION_PREFIX), row.name, row.session_name,
            )

        def recover(project: Project, terminal: Terminal, entry: OutsideTerminal | None) -> None:
            project.terminals.append(terminal)
            if entry is not None:
                self._store.layout.outside_layout.remove(entry)

        if not self._mutate_and_save(recover, project_id, project, terminal, entry):
            return
        dialog.destroy()
        self._attach(project, terminal)
        self._workspace.show_terminal(project_id, terminal.id)

    def prune(self, discovery: Discovery) -> None:
        """Remove ended ownership records after the replacement is durable."""
        if self._store.operation is not None:
            return
        retained = self._store.retained_ownership(discovery)
        if len(retained) == len(self._store.layout.outside_layout):
            return
        try:
            self._persist(replace(self._store.layout, outside_layout=retained))
        except ConfigError:
            # The next verified discovery can retry this cleanup.
            return
        self._store.layout.outside_layout = retained
