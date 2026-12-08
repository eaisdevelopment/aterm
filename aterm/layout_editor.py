"""Commit edits to the current layout before publishing them to the workspace."""

from __future__ import annotations

import os
from collections.abc import Callable
from concurrent.futures import Future
from typing import TYPE_CHECKING

from aterm import dialogs
from aterm.config import ConfigError
from aterm.model import (
    AppState,
    Project,
    PROJECT_ORDER_MODES,
    add_group as add_group_metadata,
    find_group,
    find_project,
    iter_projects,
    move_project as move_project_metadata,
    place_project as place_project_metadata,
    new_id,
    remove_project as remove_project_metadata,
    reorder_group as reorder_group_metadata,
    reorder_project as reorder_project_metadata,
)
from aterm.state import StateStore

if TYPE_CHECKING:
    from gi.repository import Gtk

    from aterm.viewer_controller import ViewerController
    from aterm.workspace import Workspace


def _check_project_directory(
    path: str, candidates: tuple[tuple[str, str], ...]
) -> str | None:
    """Check directory access and return the ID of a matching project."""
    if not os.path.isdir(path):
        raise NotADirectoryError(path)
    wanted = os.path.realpath(path)
    return next(
        (
            project_id
            for project_id, current in candidates
            if os.path.realpath(current) == wanted
        ),
        None,
    )


class LayoutEditor:
    """Keep the current layout and its visible tabs consistent with the saved configuration."""

    def __init__(
        self,
        store: StateStore,
        workspace: Workspace,
        viewers: ViewerController,
        *,
        persist: Callable[[AppState], None],
        window: Callable[[], Gtk.Window | None],
        closing: Callable[[], bool],
        submit: Callable[..., None],
    ) -> None:
        self._store = store
        self._workspace = workspace
        self._viewers = viewers
        self._persist = persist
        self._window = window
        self._closing = closing
        self._submit = submit

    def add_group(self, name: str) -> bool:
        return self.mutate_and_save(
            lambda: add_group_metadata(self._store.layout, name),
            self._store.layout.selected_project_id,
        )

    def delete_group(self, group_id: str) -> bool:
        """Delete an empty group. A group holding projects is refused."""
        group = find_group(self._store.layout, group_id)
        if group is None:
            return False
        if group.projects:
            dialogs.show_error(
                self._window(),
                "Group is not empty",
                f"{group.name} still contains projects. Move or remove them "
                "before deleting the group.",
            )
            return False
        if not dialogs.confirm(
            self._window(),
            f"Delete {group.name}?",
            "The group is removed from ATerm. Projects, files and sessions "
            "are not affected.",
            "_Delete Group",
        ):
            return False
        restore = self._store.checkpoint()
        self._store.layout.groups = [
            group for group in self._store.layout.groups if group.id != group_id
        ]
        return self._commit(restore, None)

    def rename_group(self, group_id: str, name: str) -> bool:
        def mutate():
            group = find_group(self._store.layout, group_id)
            if group is None:
                raise KeyError(f"unknown group: {group_id}")
            group.rename(name)

        return self.mutate_and_save(mutate, self._store.layout.selected_project_id)

    def rename_project(self, project_id: str, name: str) -> bool:
        def mutate():
            project = find_project(self._store.layout, project_id)
            if project is None:
                raise KeyError(f"unknown project: {project_id}")
            project.rename(name)

        return self.mutate_and_save(mutate, project_id)

    def move_group(self, group_id: str, offset: int) -> bool:
        restore = self._store.checkpoint()
        if not reorder_group_metadata(self._store.layout, group_id, offset):
            return False
        return self._commit(restore, self._store.layout.selected_project_id)

    def move_project(self, project_id: str, offset: int) -> bool:
        if self._store.layout.project_order != "manual":
            return False
        restore = self._store.checkpoint()
        if not reorder_project_metadata(self._store.layout, project_id, offset):
            return False
        return self._commit(restore, self._store.layout.selected_project_id)

    def set_project_order(self, mode: str) -> bool:
        if mode not in PROJECT_ORDER_MODES:
            return False
        if mode == self._store.layout.project_order:
            return True
        return self.mutate_and_save(setattr, self._store.layout.selected_project_id,
                                    self._store.layout, "project_order", mode)

    def place_project(self, project_id: str, target_id: str, *, before: bool) -> bool:
        restore = self._store.checkpoint()
        if not place_project_metadata(self._store.layout, project_id, target_id, before=before):
            return False
        return self._commit(restore, self._store.layout.selected_project_id)

    def move_project_to_group(self, project_id: str, group_id: str) -> bool:
        restore = self._store.checkpoint()
        try:
            move_project_metadata(self._store.layout, project_id, group_id)
        except KeyError:
            restore()
            return False
        return self._commit(restore, project_id)

    def remove_project_entry(self, project_id: str) -> bool:
        project = find_project(self._store.layout, project_id)
        if project is None:
            return False
        if project.terminals:
            dialogs.show_error(
                self._window(),
                "Close terminals first",
                f"{project.name} still has terminal tabs. Close them before "
                "removing the project.",
            )
            return False
        if not self._viewers.confirm_dirty(project_id):
            return False
        restore = self._store.checkpoint()
        remove_project_metadata(self._store.layout, project_id)
        if not self._commit(restore, None):
            return False
        self._workspace.remove_project(project_id)
        return True

    def reorder_terminals(self, project_id: str, terminal_ids: list[str]) -> bool:
        project = find_project(self._store.layout, project_id)
        if project is None:
            return False
        by_id = {terminal.id: terminal for terminal in project.terminals}
        shown = [by_id[terminal_id] for terminal_id in terminal_ids if terminal_id in by_id]
        shown_ids = {terminal.id for terminal in shown}
        visible = iter(shown)
        ordered = [
            next(visible) if terminal.id in shown_ids else terminal
            for terminal in project.terminals
        ]
        if ordered == project.terminals:
            return True
        return self.mutate_and_save(
            project.terminals.__setitem__, self._store.layout.selected_project_id,
            slice(None), ordered,
        )

    def rename_terminal(self, terminal_id: str, name: str) -> bool:
        live = self._store.terminal(terminal_id)
        if live is None:
            return False
        project, terminal = live

        if not self.mutate_and_save(terminal.rename, project.id, name):
            return False
        self._workspace.rename_terminal(project.id, terminal.id, name)
        self._workspace.refresh_grid()
        return True

    def mutate_and_save(
        self, mutate: Callable, reselect_project_id: str | None, *args
    ) -> bool:
        """Roll back the edit if validation or saving fails."""
        restore = self._store.checkpoint()
        try:
            mutate(*args)
        except (ValueError, KeyError, TypeError) as exc:
            restore()
            dialogs.show_error(
                self._window(), "Could not update project list", str(exc)
            )
            return False
        return self._commit(restore, reselect_project_id)

    def _commit(
        self, restore: Callable[[], None], reselect_project_id: str | None
    ) -> bool:
        try:
            self._persist(self._store.layout)
        except ConfigError as exc:
            restore()
            dialogs.show_error(
                self._window(), "Could not save configuration", str(exc)
            )
            return False
        self._store.publish_layout(reselect_project_id)
        return True

    def add_project_path(
        self, path: str, group_id: str | None = None
    ) -> bool:
        """Queue the checks for adding a directory to the current layout."""
        name = os.path.basename(os.path.normpath(path)) or path
        try:
            project = Project(
                id=new_id("p"), name=name, path=os.path.abspath(path)
            )
        except ValueError as exc:
            dialogs.show_error(self._window(), "Cannot add project", str(exc))
            return False

        self._check_add_project(project, group_id)
        return True

    def _project_paths(self) -> tuple[tuple[str, str], ...]:
        return tuple(
            (project.id, project.path) for project in iter_projects(self._store.layout)
        )

    def _check_add_project(self, project: Project, group_id: str | None) -> None:
        paths = self._project_paths()
        path = project.path
        self._submit(
            lambda: _check_project_directory(path, paths),
            self._finish_add_project,
            project,
            group_id,
            paths,
            self._store.generation,
        )

    def _finish_add_project(
        self,
        future: Future[str | None],
        project: Project,
        group_id: str | None,
        paths: tuple[tuple[str, str], ...],
        generation: int,
    ) -> bool:
        if self._closing() or generation != self._store.generation:
            return False
        try:
            duplicate = future.result()
        except NotADirectoryError:
            dialogs.show_error(
                self._window(), "Directory unavailable",
                f"{project.path} is not an accessible directory.",
            )
            return False
        except Exception as exc:  # noqa: BLE001 - report a failed check
            dialogs.show_error(self._window(), "Cannot add project", str(exc))
            return False
        if paths != self._project_paths():
            self._check_add_project(project, group_id)
            return False
        if duplicate is not None:
            for group in self._store.layout.groups:
                for existing in group.projects:
                    if existing.id == duplicate:
                        dialogs.show_error(
                            self._window(), "Project already added",
                            f"{existing.path} is already the project "
                            f"{existing.name!r} in the group {group.name!r}.",
                        )
                        return False
        self.mutate_and_save(self._insert_project, project.id, project, group_id)
        return False

    def _insert_project(self, project: Project, group_id: str | None) -> None:
        group = find_group(self._store.layout, group_id) if group_id else None
        if group is None:
            group = (
                self._store.layout.groups[0]
                if self._store.layout.groups
                else add_group_metadata(self._store.layout, "Projects")
            )
        group.projects.append(project)
