"""Load explicit session metadata only after dirty guards and durable ownership."""

from __future__ import annotations

from concurrent.futures import CancelledError
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from aterm import dialogs
from aterm.config import ConfigError
from aterm.model import iter_projects
from aterm.state import StateStore
from aterm.session_files import inspect_destination, save_session_file
from aterm.startup_recovery import wait_for_startup_work
from aterm.workspace_document import (
    WorkspaceDocument, WorkspaceDocumentError, decode_workspace, read_workspace_file, snapshot_workspace,
)
from aterm.workspace_recovery import prepare_document_load, tabs_in_layout
from aterm.workspace_state import WorkspaceTabs

if TYPE_CHECKING:
    from aterm.viewer_controller import ViewerController
    from aterm.workspace import Workspace


def preserve_input_preferences(store: StateStore, document: WorkspaceDocument) -> None:
    """Imported records cannot enable monitoring or automatic terminal input."""
    current = {terminal.session_name: terminal for project in iter_projects(store.layout)
               for terminal in project.terminals}
    current.update((entry.terminal.session_name, entry.terminal) for entry in store.layout.outside_layout)
    for project in iter_projects(document.layout):
        for terminal in project.terminals:
            owned = current.get(terminal.session_name)
            terminal.monitor_activity = bool(owned and owned.monitor_activity)
            terminal.slave_driver = bool(owned and owned.slave_driver)


class SessionFilesController:
    """One lifecycle slot, an immutable export and generation-checked load installation."""

    def __init__(self, store: StateStore, workspace: Workspace, viewers: ViewerController, *,
                 config_path: Callable[[], Path], window: Callable, closing: Callable[[], bool],
                 begin: Callable[[str], bool], submit_file: Callable, inspect_sessions: Callable,
                 state_tabs: Callable[[], WorkspaceTabs], persist: Callable,
                 install: Callable[[WorkspaceDocument], None], notice: Callable[[str], None]) -> None:
        self._store, self.workspace, self.viewers = store, workspace, viewers
        self._config_path, self._window, self._closing = config_path, window, closing
        self._begin, self._submit_file, self._inspect_sessions = begin, submit_file, inspect_sessions
        self._state_tabs, self._persist, self._install, self._notice = state_tabs, persist, install, notice
        self._folder: str | None = None

    def _active(self, generation) -> bool:
        return (not self._closing() and self._window() is not None
                and generation == self._store.generation)

    def _check_path(self, chosen) -> Path:
        """Resolve filesystem paths on the file worker, never the GTK thread."""
        target = Path(chosen).absolute()
        canonical = target.resolve(strict=False)
        config = self._config_path().resolve(strict=False)
        reserved = {config, *(config.with_name(name) for name in
                              ("workspace.json", "interface.json", "window.json", "tmux.json"))}
        if (canonical in reserved or any(root == canonical or root in canonical.parents
                                        for root in (config.parent / "recovery", config.parent / "sets"))):
            raise WorkspaceDocumentError("Choose a session file outside ATerm's managed settings and backup files")
        return target

    def request_save(self) -> bool:
        return self._request(save=True)

    def request_load(self) -> bool:
        return self._request(save=False)

    def _request(self, *, save: bool) -> bool:
        operation = "saving a session file" if save else "loading a session file"
        if self._closing() or self._window() is None or not self._begin(operation):
            return False
        window, generation = self._window(), self._store.generation
        sensitive = window.get_sensitive()
        window.set_sensitive(False)
        chosen = None
        try:
            chosen = dialogs.ask_session_path(window, save=save, folder=self._folder or str(Path.home()))
            if chosen is None or not self._active(generation):
                return False
            state = self._store.layout
            payload = snapshot_workspace(state, tabs_in_layout(state, self._state_tabs())) if save else None
            path = wait_for_startup_work(self._submit_file, lambda: self._check_path(chosen))
            if not self._active(generation):
                return False
            self._folder = str(path.parent)
            return self._save(path, generation, payload) if save else self._load(path, generation)
        except (ConfigError, WorkspaceDocumentError, OSError, RuntimeError) as exc:
            if self._active(generation):
                dialogs.show_error(window, "Cannot save session" if save else "Cannot load session",
                                   f"{chosen or ''}\n{exc}")
            return False
        except CancelledError:
            return False
        finally:
            self._store.release_operation(operation)
            if not self._closing() and self._window() is window:
                window.set_sensitive(sensitive)

    def _save(self, path, generation, payload: bytes) -> bool:
        destination = wait_for_startup_work(self._submit_file, lambda: inspect_destination(path))
        if not self._active(generation):
            return False
        if destination.original is not None and not dialogs.confirm(
                self._window(), "Replace saved session?",
                f"{destination.path}\n\nThis replaces its saved workspace metadata. "
                "Running sessions and project file contents are not saved in this file.", "_Replace"):
            return False
        if not self._active(generation):
            return False
        result = wait_for_startup_work(self._submit_file, lambda: save_session_file(
            destination, payload, replace=destination.original is not None))
        if self._active(generation):
            self._notice(f"Session saved to {result}")
        return True

    def _load(self, path, generation) -> bool:
        payload = wait_for_startup_work(self._submit_file, lambda: read_workspace_file(path))
        if not self._active(generation):
            return False
        document = decode_workspace(payload)
        projects = list(iter_projects(document.layout))
        if not dialogs.confirm(self._window(), "Load saved session?",
                               f"{path}\n\n{len(document.layout.groups)} groups · {len(projects)} projects\n"
                               "Replace the visible workspace. Omitted live sessions keep running and remain "
                               "in Recover Terminals. Missing sessions are shown as ended, never recreated.", "_Load"):
            return False
        if not self._active(generation) or not self.viewers.confirm_dirty():
            return False
        discovery = self._inspect_sessions()
        if not self._active(generation):
            return False
        preserve_input_preferences(self._store, document)
        prepared, omitted = prepare_document_load(self._store, document, discovery)
        self._persist(prepared.layout)
        # Persist must succeed before any old client or viewer is destroyed.
        self.workspace.reset()
        self.viewers.clear_pending()
        self._install(prepared)
        self._notice(f"Session loaded from {path}" + (
            f". {omitted} saved terminal entries need verification in Recover Terminals." if omitted else ""))
        return True
