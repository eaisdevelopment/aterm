"""Attach terminal tabs without mistaking a failed tmux query for a lost session."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from typing import TYPE_CHECKING

from aterm import dialogs
from aterm.model import Project, Terminal
from aterm.session_reconciliation import ended_session_message
from aterm.state import StateStore
from aterm.terminal import TerminalTab
from aterm.tmux import Discovery, discover_sessions

if TYPE_CHECKING:
    from gi.repository import Gtk

    from aterm.workspace import Workspace


_UNVERIFIED = "Session state could not be verified. The session may still be running."


@dataclass(frozen=True)
class _StateCheck:
    terminal_id: str
    tab: TerminalTab
    generation: int
    note: str | None
    retry: bool


class TerminalAttachment:
    """Apply tmux state to the current tab for a terminal."""

    def __init__(
        self,
        store: StateStore,
        workspace: Workspace,
        *,
        tmux_path: Callable[[], str | None],
        window: Callable[[], Gtk.Window | None],
        closing: Callable[[], bool],
        submit: Callable[..., None],
        add_tab: Callable[..., None],
        attachment_ended: Callable[[str], None],
        state_verified: Callable[[str], None],
    ) -> None:
        self._store = store
        self._workspace = workspace
        self._tmux_path = tmux_path
        self._window = window
        self._closing = closing
        self._submit = submit
        self._add_tab = add_tab
        self._attachment_ended = attachment_ended
        self._state_verified = state_verified
        self._checks: dict[str, _StateCheck] = {}

    def _create_tab(self, project: Project, terminal: Terminal) -> TerminalTab:
        terminal_id = terminal.id
        tab = TerminalTab(project, terminal, self._tmux_path() or "")
        tab.on_exit = lambda code: self.exited(terminal_id, code, tab)
        tab.on_spawn_failed = lambda error: self._spawn_failed(terminal_id, tab, error)
        return tab

    def attach(
        self, project: Project, terminal: Terminal, *, focus_epoch: int | None = None,
    ) -> None:
        if self._workspace.tab_for(project.id, terminal.id) is not None:
            return
        tab = self._create_tab(project, terminal)
        selected = project.id == self._store.layout.selected_project_id
        can_select = self._workspace.allows_automatic_focus(focus_epoch)
        self._add_tab(project, terminal, tab, reveal=selected and can_select, select=can_select)
        tab.attach()
        if not can_select:
            return
        if self._workspace.grid_active():
            self._workspace.focus_grid_available(tab)
        elif selected:
            tab.grab_focus()

    def show_unknown(
        self, project: Project, terminal: Terminal, *, focus_epoch: int | None = None,
    ) -> None:
        if self._workspace.tab_for(project.id, terminal.id) is not None:
            return
        tab = self._create_tab(project, terminal)
        self._mark_unknown(terminal.id, tab)
        self._add_tab(
            project, terminal, tab, reveal=False,
            select=self._workspace.allows_automatic_focus(focus_epoch),
        )

    def show_ended(
        self, project: Project, terminal: Terminal, reason: str, *,
        focus_epoch: int | None = None,
    ) -> None:
        if self._workspace.tab_for(project.id, terminal.id) is not None:
            return
        tab = self._create_tab(project, terminal)
        tab.show_ended(reason)
        self._add_tab(
            project, terminal, tab, reveal=False,
            select=self._workspace.allows_automatic_focus(focus_epoch),
        )

    def _current(self, terminal_id: str, tab: TerminalTab) -> tuple[Project, Terminal] | None:
        if self._closing():
            return None
        live = self._store.terminal(terminal_id)
        if live is not None:
            project, terminal = live
            if self._workspace.tab_for(project.id, terminal.id) is tab:
                return live
        return None

    def detach(self, terminal_id: str) -> bool:
        """Invalidate pending observations before detaching this app's current client."""
        if self._closing() or self._store.operation is not None:
            return False
        live = self._store.terminal(terminal_id)
        if live is None:
            return False
        tab = self._workspace.tab_for(live[0].id, terminal_id)
        if tab is None or tab.state() != 'terminal':
            return False
        self._checks.pop(terminal_id, None)
        self._attachment_ended(terminal_id)
        tab.detach(lambda: self.check(terminal_id, tab, retry=True))
        return True

    def _spawn_failed(self, terminal_id: str, tab: TerminalTab, error: object) -> None:
        live = self._current(terminal_id, tab)
        if live is None:
            return
        self._attachment_ended(terminal_id)
        self.check(terminal_id, tab, f"Could not attach to the session ({error})")
        dialogs.show_error(
            self._window(),
            "Could not attach terminal",
            f"tmux could not attach to {live[1].session_name}.\n\n{error}",
        )

    def exited(self, terminal_id: str, code: int, tab: TerminalTab) -> None:
        if self._current(terminal_id, tab) is None:
            return
        self._attachment_ended(terminal_id)
        note = None
        if code:
            detail = f"exit {code}" if code > 0 else f"signal {-code}"
            note = f"Attachment client exited ({detail})"
        self.check(terminal_id, tab, note)

    def check(
        self, terminal_id: str, tab: TerminalTab, note: str | None = None, *, retry: bool = False,
    ) -> None:
        """Ask the session worker to verify the current tab's session."""
        if self._current(terminal_id, tab) is None:
            return
        tmux_path = self._tmux_path()
        if not tmux_path:
            self._checks.pop(terminal_id, None)
            self._mark_unknown(terminal_id, tab, note)
            return
        request = _StateCheck(terminal_id, tab, self._store.generation, note, retry)
        self._checks[terminal_id] = request
        self._submit(lambda: discover_sessions(tmux_path), self._finish, request)

    def _mark_unknown(
        self, terminal_id: str, tab: TerminalTab, note: str | None = None,
        message: str = _UNVERIFIED,
    ) -> None:
        tab.show_unknown(lambda: self.check(terminal_id, tab, note, retry=True), message)

    def _finish(self, future: Future[Discovery], request: _StateCheck) -> bool:
        terminal_id, tab = request.terminal_id, request.tab
        if self._checks.get(terminal_id) is not request:
            return False
        del self._checks[terminal_id]
        current = self._current(terminal_id, tab)
        if current is None or self._store.generation != request.generation:
            return False
        _, terminal = current
        try:
            discovery = future.result()
        except Exception as exc:  # noqa: BLE001 - a failed inspection is unverified
            self._mark_unknown(
                terminal_id, tab, request.note, f"Session state could not be verified ({exc}).",
            )
            return False
        live = discovery.is_live(terminal.session_name)
        if discovery.error or (not live and not discovery.definitely_ended(terminal.session_name)):
            self._mark_unknown(terminal_id, tab, request.note)
            return False
        if live:
            if request.retry:
                self._reattach(terminal_id, tab)
            else:
                message = f"{request.note}. The session is still running." if request.note else None
                tab.show_detached(lambda: self._reattach(terminal_id, tab), message=message)
        else:
            tab.show_ended(ended_session_message(discovery, request.note))
        self._state_verified(terminal_id)
        return False

    def _reattach(self, terminal_id: str, tab: TerminalTab) -> None:
        if self._tmux_path() and self._current(terminal_id, tab) is not None:
            self._checks.pop(terminal_id, None)
            tab.reattach()
