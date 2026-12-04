"""Discover the dedicated server without treating uncertainty as terminal loss."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from typing import TYPE_CHECKING

from aterm.model import iter_projects
from aterm.sessions import ReconcileAction, reconcile_action
from aterm.state import StateStore
from aterm.tmux import (
    CommandResult,
    Discovery,
    discover_sessions,
    ensure_server_options,
    is_no_server,
)

if TYPE_CHECKING:
    from aterm.workspace import Workspace


def ended_session_message(discovery: Discovery, note: str | None = None) -> str:
    detail = "Session ended. It was not recovered."
    if note:
        detail = f"{note}. The session has ended."
    if not discovery.server_present:
        detail = f"ATerm could not find its tmux server. {detail}"
    return f"{detail} Use + in the project view to start a new terminal."


class SessionReconciliation:
    """Only results for the current layout may attach or change its terminals."""

    def __init__(
        self,
        store: StateStore,
        workspace: Workspace,
        *,
        tmux_path: Callable[[], str | None],
        submit: Callable[..., None],
        closing: Callable[[], bool],
        creation_pending: Callable[[str], bool],
        warning: Callable[[str, Callable[[], None]], None],
        error: Callable[[str, str], None],
        attach: Callable[..., None],
        show_unknown: Callable[..., None],
        show_ended: Callable[..., None],
        completed: Callable[..., None],
        verified: Callable[[Discovery], None],
    ) -> None:
        self._store = store
        self._workspace = workspace
        self._tmux_path = tmux_path
        self._submit = submit
        self._closing = closing
        self._creation_pending = creation_pending
        self._warning = warning
        self._error = error
        self._attach = attach
        self._show_unknown = show_unknown
        self._show_ended = show_ended
        self._completed = completed
        self._verified = verified

    def start(self) -> None:
        """Inspect the current server on the session worker."""
        tmux_path = self._tmux_path()
        if not tmux_path or self._closing():
            return
        self._submit(
            lambda: discover_sessions(tmux_path),
            self._finish_discovery,
            tmux_path,
            self._store.generation,
            self._workspace.focus_epoch,
        )

    def _finish_discovery(
        self, future: Future[Discovery], tmux_path: str, generation: int,
        focus_epoch: int | None = None,
    ) -> bool:
        if self._closing() or generation != self._store.generation:
            return False
        try:
            discovery = future.result()
        except Exception as exc:  # noqa: BLE001 - a failed inspection is unverified
            self._discovery_warning(str(exc))
            self.reconcile(None, focus_epoch=focus_epoch)
            return False
        if discovery.error:
            self._discovery_warning(discovery.error)
            self.reconcile(discovery, focus_epoch=focus_epoch)
            return False
        self._verified(discovery)
        if discovery.server_present:
            self._submit(
                lambda: ensure_server_options(tmux_path),
                self._finish_safety,
                discovery,
                generation,
                focus_epoch,
            )
        else:
            self.reconcile(discovery, focus_epoch=focus_epoch)
        return False

    def _discovery_warning(self, error: str) -> None:
        self._warning(
            f"Could not inspect tmux sessions: {error}. "
            "Terminals are shown unverified; Retry when tmux responds.",
            self.start,
        )

    def _finish_safety(
        self, future: Future[CommandResult], discovery: Discovery, generation: int,
        focus_epoch: int | None = None,
    ) -> bool:
        if self._closing() or generation != self._store.generation:
            return False
        try:
            result = future.result()
        except Exception as exc:  # noqa: BLE001 - report every failed tmux check
            self._error("Could not enforce tmux survival options", str(exc))
        else:
            if result.returncode != 0 and not is_no_server(result.returncode, result.stderr):
                self._error(
                    "Could not enforce tmux survival options",
                    (result.stderr or "").strip() or "tmux rejected the survival options.",
                )
        self.reconcile(discovery, focus_epoch=focus_epoch)
        return False

    def reconcile(self, discovery: Discovery | None, *, focus_epoch: int | None = None) -> None:
        """Build or update tabs for a discovery, with a Retry for unknown sessions."""
        restored = set()
        for project in iter_projects(self._store.layout):
            for terminal in project.terminals:
                tab = self._workspace.tab_for(project.id, terminal.id)
                tab_state = tab.state() if tab is not None else None
                try:
                    action = reconcile_action(
                        discovery,
                        terminal.session_name,
                        tab_state,
                        self._creation_pending(terminal.id),
                    )
                    if action is not None:
                        restored.add(terminal.id)
                    if action is ReconcileAction.UNKNOWN:
                        self._show_unknown(project, terminal, focus_epoch=focus_epoch)
                    elif action is ReconcileAction.ATTACH:
                        self._attach(project, terminal, focus_epoch=focus_epoch)
                    elif action is ReconcileAction.REATTACH:
                        tab.reattach()
                    elif action is ReconcileAction.ENDED:
                        reason = ended_session_message(discovery)
                        if tab is None:
                            self._show_ended(project, terminal, reason, focus_epoch=focus_epoch)
                        else:
                            tab.show_ended(reason)
                except Exception as exc:  # noqa: BLE001 - one tab must not block the rest
                    self._error(
                        "Could not restore terminal",
                        f"{terminal.name} ({terminal.session_name}): {exc}",
                    )
        self._completed(discovery, restored, focus_epoch=focus_epoch)
