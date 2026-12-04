"""Coordinate file tabs, including prompts before edits can be discarded."""

from __future__ import annotations

import os
from collections.abc import Callable

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from aterm import clipboard, dialogs, filepaths, tabmenu  # noqa: E402
from aterm.accessibility import announce  # noqa: E402
from aterm.model import AppState, Project, find_project  # noqa: E402
from aterm.viewer import (  # noqa: E402
    SaveConflictError,
    SaveError,
    SaveRefusedError,
    ViewerError,
    ViewerTab,
    read_text_snapshot,
)
from aterm.workspace import Workspace  # noqa: E402


class ViewerController:
    """Own pending file opens and route actions for the workspace's viewers."""

    def __init__(
        self,
        workspace: Workspace,
        *,
        state: Callable[[], AppState],
        window: Callable[[], Gtk.Window | None],
        submit: Callable[..., None],
        open_terminal_at: Callable[[str], None],
        is_closing: Callable[[], bool],
    ) -> None:
        self.workspace = workspace
        self._state = state
        self._window = window
        self._submit = submit
        self._open_terminal_at = open_terminal_at
        self._is_closing = is_closing
        self._pending: dict[tuple[str, str], object] = {}
        self._restore_callbacks: dict[tuple[str, str], Callable[[], None]] = {}

    def clear_pending(self) -> None:
        """Invalidate every file read queued for the previous workspace."""
        self._pending.clear()
        self._restore_callbacks.clear()

    def open_file(self, path: str) -> None:
        project_id = self._state().selected_project_id
        project = find_project(self._state(), project_id) if project_id else None
        if project is None:
            return
        self.open_in_project(project, path)

    def open_in_project(
        self, project: Project, path: str, *, restored: Callable[[], None] | None = None,
    ) -> None:
        """Open a file, keeping the current focus when restoring a workspace."""
        key = os.path.abspath(path)
        if self.workspace.tab_for_viewer(project.id, key) is not None:
            if restored is None:
                self.workspace.show_viewer(project.id, key)
            else:
                restored()
            return
        pending = (project.id, key)
        if restored is not None:
            self._restore_callbacks[pending] = restored
        if pending in self._pending:
            return
        request = object()
        self._pending[pending] = request
        self._submit(
            lambda: read_text_snapshot(key),
            self._finish_open_file,
            project.id,
            key,
            request,
            self.workspace.focus_epoch,
            restored is None,
        )

    def _finish_open_file(
        self, future, project_id: str, key: str, request: object,
        focus_epoch: int | None = None,
        allow_focus: bool = True,
    ) -> bool:
        pending = (project_id, key)
        if self._pending.get(pending) is not request:
            return False
        del self._pending[pending]
        restored = self._restore_callbacks.pop(pending, None)
        if self._is_closing():
            return False
        project = find_project(self._state(), project_id)
        if project is None:
            return False
        can_select = allow_focus and self.workspace.allows_automatic_focus(focus_epoch)
        callbacks = self._viewer_callbacks(project.id, key)
        try:
            snapshot = future.result()
            tab = ViewerTab(key, snapshot.text, signature=snapshot.signature, **callbacks)
        except ViewerError as exc:
            tab = ViewerTab(key, None, status=str(exc), signature=exc.signature, **callbacks)
        except Exception as exc:  # noqa: BLE001
            tab = ViewerTab(key, None, status=f"Could not read file: {exc}", **callbacks)

        if self.workspace.tab_for_viewer(project.id, key) is not None:
            tab.destroy()
            if can_select:
                self.workspace.show_viewer(project.id, key)
            if restored is not None:
                restored()
            return False

        label = os.path.basename(key) or key
        project_id = project.id
        self.workspace.add_viewer(
            project,
            key,
            tab,
            label,
            on_close=self.close,
            reveal=can_select and project.id == self._state().selected_project_id,
            select=can_select,
            on_context_menu=lambda event, anchor: self.show_menu(
                project_id, key, event, anchor=anchor
            ),
        )
        if restored is not None:
            restored()
        return False

    def _viewer_callbacks(self, project_id: str, key: str) -> dict:
        return {
            "on_dirty_changed": lambda dirty: self.workspace.set_viewer_dirty(
                project_id, key, dirty
            ),
            "on_save_requested": lambda: self.save(project_id, key),
            "on_save_as_requested": lambda: self.save_as(project_id, key),
        }

    def _tab_of(self, project_id: str, key: str) -> ViewerTab | None:
        tab = self.workspace.tab_for_viewer(project_id, key)
        return tab if isinstance(tab, ViewerTab) else None

    def save(self, project_id: str, key: str) -> bool:
        """Save one viewer. Returns False when the user cancelled or it failed."""
        tab = self._tab_of(project_id, key)
        if tab is None:
            return True
        try:
            tab.save()
        except SaveConflictError:
            choice = dialogs.ask_conflict(self._window(), tab.path)
            if choice == "reload":
                tab.reload(discard_edits=True)
                return True
            if choice != "overwrite":
                return False
            try:
                tab.save(force=True)
            except SaveError as exc:
                self._show_save_error("Could not save file", exc)
                return False
        except SaveRefusedError as exc:
            self._show_save_error("This file cannot be saved", exc)
            return False
        except SaveError as exc:
            self._show_save_error("Could not save file", exc)
            return False
        return True

    def save_as(self, project_id: str, key: str) -> bool:
        tab = self._tab_of(project_id, key)
        if tab is None:
            return True
        path = dialogs.ask_save_path(self._window(), tab.path)
        if path is None:
            return False
        try:
            tab.save_as(path)
        except SaveError as exc:
            self._show_save_error("Could not save file", exc)
            return False
        # The tab is keyed by its path, so a tab saved elsewhere must be replaced
        # by one registered under the new path; otherwise the old path keeps
        # handing back a tab that now edits a different file.
        project = find_project(self._state(), project_id)
        if project is not None:
            self.workspace.remove_viewer(project_id, key)
            self.open_in_project(project, path)
        return True

    def _show_save_error(self, title: str, error: Exception) -> None:
        detail = str(error)
        announce(self._window(), f"{title}. {detail}", urgent=True)
        dialogs.show_error(self._window(), title, detail)

    def show_menu(
        self, project_id: str, key: str, event, *, anchor: Gtk.Widget | None = None
    ) -> None:
        """Open one file tab's menu from its tab or the pointer."""
        tab = self._tab_of(project_id, key)
        project = find_project(self._state(), project_id)
        if tab is None or project is None:
            return
        others = any(
            other_project == project_id and other_key != key
            for other_project, other_key, _tab in self.workspace.viewer_entries()
        )
        actions = tabmenu.actions_for(
            editable=tab.is_editable(),
            dirty=tab.is_dirty(),
            exists=os.path.exists(tab.path),
            line_numbers=tab.show_line_numbers(),
            has_other_tabs=others,
        )
        menu = Gtk.Menu()
        menu.attach_to_widget(self._window(), None)
        for action in actions:
            if action.separator_before:
                menu.append(Gtk.SeparatorMenuItem())
            if action.checkable:
                item = Gtk.CheckMenuItem(label=action.label)
                item.set_active(action.checked)
            else:
                item = Gtk.MenuItem(label=action.label)
            item.set_sensitive(action.enabled)
            item.connect(
                "activate",
                lambda _item, action_id=action.id: self.run_action(
                    project_id, key, action_id
                ),
            )
            menu.append(item)
        menu.show_all()
        if anchor is None:
            menu.popup_at_pointer(event)
        else:
            menu.popup_at_widget(anchor, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, event)

    def run_action(
        self, project_id: str, key: str, action_id: str
    ) -> bool:
        """Run one file-tab menu action. False when it was refused or failed."""
        tab = self._tab_of(project_id, key)
        project = find_project(self._state(), project_id)
        if tab is None or project is None:
            return False
        path = tab.path
        if action_id == tabmenu.COPY_FILE_NAME:
            clipboard.copy_text(filepaths.file_name(path))
        elif action_id == tabmenu.COPY_RELATIVE:
            clipboard.copy_text(filepaths.relative_path(path, project.path))
        elif action_id == tabmenu.COPY_ABSOLUTE:
            clipboard.copy_text(path)
        elif action_id == tabmenu.COPY_DIRECTORY:
            clipboard.copy_text(filepaths.directory(path))
        elif action_id == tabmenu.COPY_URI:
            clipboard.copy_text(filepaths.file_uri(path))
        elif action_id == tabmenu.COPY_TEXT:
            clipboard.copy_text(tab.text())
        elif action_id == tabmenu.SAVE:
            return self.save(project_id, key)
        elif action_id == tabmenu.SAVE_AS:
            return self.save_as(project_id, key)
        elif action_id == tabmenu.RELOAD:
            tab.reload()
        elif action_id == tabmenu.DISCARD_RELOAD:
            if dialogs.confirm(
                self._window(),
                "Discard changes?",
                f"Your edits to {filepaths.file_name(path)} will be replaced by "
                "the copy on disk.",
                "_Discard and Reload",
            ):
                tab.reload(discard_edits=True)
        elif action_id == tabmenu.REVEAL:
            self._launch_uri(filepaths.file_uri(filepaths.directory(path)), "the file manager")
        elif action_id == tabmenu.OPEN_EXTERNAL:
            self._launch_uri(filepaths.file_uri(path), "an external editor")
        elif action_id == tabmenu.OPEN_TERMINAL:
            self._open_terminal_at(filepaths.directory(path))
        elif action_id == tabmenu.FILE_INFO:
            self._show_file_info(project, tab)
        elif action_id == tabmenu.LINE_NUMBERS:
            tab.set_show_line_numbers(not tab.show_line_numbers())
        elif action_id == tabmenu.CLOSE_TAB:
            return self.close(project, key)
        elif action_id == tabmenu.CLOSE_OTHERS:
            self.close_others(project_id, key)
        return True

    def _launch_uri(self, uri: str, what: str) -> None:
        try:
            Gio.AppInfo.launch_default_for_uri(uri, None)
        except GLib.Error as exc:
            dialogs.show_error(self._window(), f"Could not open {what}", exc.message)

    def _show_file_info(self, project: Project, tab) -> None:
        path = tab.path
        try:
            info = os.stat(path)
        except OSError as exc:
            dialogs.show_error(
                self._window(),
                "File unavailable",
                f"{path}: {exc.strerror or exc}",
            )
            return
        is_link = os.path.islink(path)
        dialogs.show_info(
            self._window(),
            filepaths.file_name(path),
            filepaths.format_info(
                absolute=path,
                relative=filepaths.relative_path(path, project.path),
                size=info.st_size,
                modified=info.st_mtime,
                mode=info.st_mode,
                editable=tab.is_editable(),
                is_link=is_link,
                link_target=os.readlink(path) if is_link else None,
                writable=os.access(path, os.W_OK),
                hard_links=info.st_nlink,
            ),
        )

    def close_others(self, project_id: str, key: str) -> None:
        """Close the project's other file tabs, keeping this one."""
        others = [
            (other_project, other_key)
            for other_project, other_key, _tab in list(self.workspace.viewer_entries())
            if other_project == project_id and other_key != key
        ]
        for other_project, other_key in others:
            project = find_project(self._state(), other_project)
            if project is None:
                continue
            if not self.close(project, other_key):
                break

    def confirm_dirty(self, project_id: str | None = None) -> bool:
        """Ask about every unsaved viewer. True means it is fine to proceed."""
        for viewer_project, key, tab in list(self.workspace.viewer_entries()):
            if project_id is not None and viewer_project != project_id:
                continue
            if not isinstance(tab, ViewerTab) or not tab.is_dirty():
                continue
            choice = dialogs.ask_save_changes(
                self._window(), os.path.basename(tab.path) or tab.path
            )
            if choice == "cancel":
                return False
            if choice == "save" and not self.save(viewer_project, key):
                return False
        return True

    def close(self, project: Project, key: str) -> bool:
        """Close a viewer tab. False means the user cancelled or a save failed."""
        tab = self._tab_of(project.id, key)
        if tab is not None and tab.is_dirty():
            choice = dialogs.ask_save_changes(
                self._window(), os.path.basename(tab.path) or tab.path
            )
            if choice == "cancel":
                return False
            if choice == "save" and not self.save(project.id, key):
                return False
        self.workspace.remove_viewer(project.id, key)
        return True
