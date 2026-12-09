"""Offer workspace recovery before attachment; queue accepted metadata off-thread."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from concurrent.futures import CancelledError, Future
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from aterm import dialogs
from aterm.config import ConfigError, save_config, serialize_config
from aterm.model import AppState, iter_projects
from aterm.startup_recovery import wait_for_startup_work
from aterm.state import StateStore
from aterm.tmux import Discovery, TmuxError, discover_sessions
from aterm.ui_style import run_dialog
from aterm.workspace_backups import MAX_RECOVERY_POINTS, WorkspaceHistory
from aterm.workspace_document import (
    WorkspaceDocument, WorkspaceDocumentError, decode_workspace, snapshot_workspace,
)
from aterm.workspace_state import WorkspaceTabs, load_workspace_tabs, workspace_tabs_path


def tabs_in_layout(layout: AppState, tabs: WorkspaceTabs) -> WorkspaceTabs:
    """Remove only references whose project/terminal was omitted by ownership checks."""
    filtered = {}
    for project in iter_projects(layout):
        terminal_ids = {terminal.id for terminal in project.terminals}
        order = [(kind, value) for kind, value in tabs.get(project.id, ())
                 if kind == "file" or (kind == "terminal" and value in terminal_ids)]
        if order:
            filtered[project.id] = order
    return filtered


def prepare_document_load(
    store: StateStore, document: WorkspaceDocument, discovery: Discovery | None,
) -> tuple[WorkspaceDocument, int]:
    """Apply the saved-layout ownership rules, never ownership supplied by a file."""
    target = document.layout
    omitted = store.exclude_unverified_load_records(target, discovery)
    store.preserve_marks_for_load(target)
    target.outside_layout = store.outside_after_load(target, discovery)
    return WorkspaceDocument(target, tabs_in_layout(target, document.tabs)), omitted


class WorkspaceRecovery:
    """One history writer; construction is inert and activation starts storage work."""

    def __init__(self, store: StateStore, *, config_path: Callable[[], Path],
                 state_tabs: Callable[[], WorkspaceTabs], window: Callable,
                 submit_file: Callable, submit_session: Callable,
                 tmux_path: Callable[[], str | None], notice: Callable[[str | None], None]) -> None:
        self._store, self._config_path = store, config_path
        self._state_tabs, self._window = state_tabs, window
        self._submit_file, self._submit_session = submit_file, submit_session
        self._tmux_path, self._notice = tmux_path, notice
        self._history: WorkspaceHistory | None = None
        self._ready = False
        self._closed = False
        self._sequence = 0
        self._pending: deque[tuple[int, bytes]] = deque(maxlen=MAX_RECOVERY_POINTS)
        self._inflight = False
        self._last_payload: bytes | None = None
        self._last_error: str | None = None
        self._flush_callbacks: list[Callable] = []

    def prepare_startup(self) -> WorkspaceDocument | None:
        """Await history and an explicit choice before reconciliation can attach."""
        self._history = WorkspaceHistory(self._config_path())
        try:
            scan, legacy_tabs = wait_for_startup_work(self._submit_file, lambda: (
                self._history.inspect(), load_workspace_tabs(workspace_tabs_path(self._config_path()))))
        except (OSError, WorkspaceDocumentError) as exc:
            if self._closed or self._window() is None:
                return None
            dialogs.show_error(self._window(), "Cannot read workspace backups", str(exc))
            if self._closed or self._window() is None:
                return None
            # A backup failure must not discard a readable active configuration.
            legacy_tabs = wait_for_startup_work(self._submit_file, lambda: load_workspace_tabs(
                workspace_tabs_path(self._config_path())))
            return WorkspaceDocument(self._store.layout, legacy_tabs)
        except CancelledError:
            return None
        if self._closed or self._window() is None:
            return None
        if scan.problems:
            dialogs.show_info(self._window(), "Some workspace backups could not be read",
                              f"{len(scan.problems)} copies were preserved in {self._history.path}. "
                              "The latest readable copy is offered when available.")
        if scan.latest is None:
            return WorkspaceDocument(self._store.layout, legacy_tabs)
        while True:
            if self._closed or self._window() is None:
                return None
            choice = self._choose_startup(scan.latest, scan.points[0].clock)
            if choice is None or self._closed or self._window() is None:
                return None
            if choice == "current":
                saved = decode_workspace(scan.latest)
                current = self._store.layout
                return WorkspaceDocument(current, tabs_in_layout(current, saved.tabs))
            try:
                discovery = self.inspect_sessions()
                if self._closed or self._window() is None:
                    return None
                document = decode_workspace(scan.latest) if choice == "restore" else WorkspaceDocument(AppState(), {})
                prepared, omitted = prepare_document_load(self._store, document, discovery)
                save_config(self._config_path(), prepared.layout)
            except (ConfigError, OSError, WorkspaceDocumentError) as exc:
                dialogs.show_error(self._window(), "Cannot restore workspace", str(exc))
                continue
            if omitted:
                dialogs.show_info(self._window(), "Some sessions need verification",
                                  f"{omitted} saved terminal entries lack current ownership. "
                                  "Use View → Recover Terminals to inspect and adopt live sessions.")
            return prepared

    def inspect_sessions(self) -> Discovery | None:
        """Discover on the session pool; a failed observation establishes no absence."""
        tmux_path = self._tmux_path()
        if not tmux_path:
            return None
        try:
            return wait_for_startup_work(self._submit_session, lambda: discover_sessions(tmux_path))
        except (OSError, TmuxError, TimeoutError, CancelledError):
            return None

    def _choose_startup(self, payload: bytes, clock: int) -> str | None:
        document = decode_workspace(payload)
        differs = serialize_config(document.layout) != serialize_config(self._store.layout)
        projects = list(iter_projects(document.layout))
        terminals = sum(len(project.terminals) for project in projects)
        saved = datetime.fromtimestamp(clock / 1_000_000_000).astimezone()
        dialog = Gtk.MessageDialog(
            transient_for=self._window(), modal=True, title="Recover last workspace?",
            message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.NONE,
            text="Recover last workspace?",
            secondary_text=(f"Last backup: {saved:%Y-%m-%d %H:%M:%S %Z}\n"
                            f"{len(document.layout.groups)} groups · {len(projects)} projects · {terminals} terminals\n\n"
                            "Restore the layout and open-file list. Existing terminal sessions reconnect; "
                            "ended sessions are never recreated. Start fresh opens an empty workspace, "
                            "keeping running sessions reachable in Recover Terminals and continuing backups."))
        dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Start _Fresh", Gtk.ResponseType.NO)
        dialog.add_button("_Restore Latest", Gtk.ResponseType.YES)
        if differs:
            dialog.props.secondary_text += (
                "\n\nThe saved configuration differs from this backup. Keep Saved Workspace "
                "retains its groups and projects, using saved tab references where they still apply.")
            dialog.add_button("_Keep Saved Workspace", Gtk.ResponseType.APPLY)
        dialog.set_default_response(Gtk.ResponseType.APPLY if differs else Gtk.ResponseType.YES)
        try:
            response = run_dialog(dialog)
            return {Gtk.ResponseType.YES: "restore", Gtk.ResponseType.NO: "fresh",
                    Gtk.ResponseType.APPLY: "current"}.get(response)
        finally:
            dialog.destroy()

    def start(self) -> None:
        """Enable capture after the startup state/tab references have been installed."""
        if self._closed or self._ready:
            return
        if self._history is None:
            self._history = WorkspaceHistory(self._config_path())
        self._ready = True
        self.capture()

    def capture(self, layout: AppState | None = None, *, force: bool = False) -> None:
        """Freeze accepted UI metadata immediately, retaining at most thirty pending states."""
        if not self._ready or self._closed:
            return
        state = layout if layout is not None else self._store.layout
        projects = {project.id for project in iter_projects(state)}
        if state.selected_project_id not in projects:
            state = replace(state, selected_project_id=None)
        tabs = self._state_tabs() if layout is None or layout.groups is self._store.layout.groups else {}
        try:
            payload = snapshot_workspace(state, tabs_in_layout(state, tabs))
        except WorkspaceDocumentError as exc:
            self._report(str(exc))
            return
        if payload == self._last_payload and not force:
            return
        self._last_payload = payload
        self._sequence += 1
        self._pending.append((self._sequence, payload))
        self._drain()

    def _drain(self) -> None:
        if self._inflight or self._closed:
            return
        if not self._pending:
            callbacks, self._flush_callbacks = self._flush_callbacks, []
            for callback in callbacks:
                callback(self._last_error)
            return
        sequence, payload = self._pending.popleft()
        self._inflight = True
        try:
            self._submit_file(lambda: self._history.record(sequence, payload), self._recorded)
        except RuntimeError as exc:
            self._inflight = False
            self._pending.clear()
            self._report(str(exc))
            self._drain()

    def _recorded(self, future: Future) -> bool:
        self._inflight = False
        if self._closed:
            return False
        try:
            future.result()
        except (OSError, WorkspaceDocumentError) as exc:
            self._report(str(exc))
        else:
            if self._last_error is not None:
                self._last_error = None
                self._notice(None)
        self._drain()
        return False

    def _report(self, detail: str) -> None:
        if self._last_error != detail:
            self._notice(detail)
        self._last_error = detail

    def flush(self, done: Callable[[str | None], None]) -> None:
        """Finish already accepted snapshots before normal window destruction."""
        if self._closed:
            done(self._last_error)
            return
        self._flush_callbacks.append(done)
        self._drain()

    def close(self) -> None:
        """Ignore late callbacks after destruction; in-flight atomic work may finish."""
        self._closed = True
        self._pending.clear()
        self._flush_callbacks.clear()
