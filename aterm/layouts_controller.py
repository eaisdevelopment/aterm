"""Coordinate saved layouts and preserve the running sessions they refer to."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import CancelledError
from pathlib import Path
from typing import TYPE_CHECKING

from aterm import dialogs
from aterm.config import ConfigError, save_config
from aterm.model import AppState, Terminal, iter_projects
from aterm.sets import SavedSet, SetError, delete_set, list_sets, load_set, save_set
from aterm.state import StateStore
from aterm.tmux import (
    Discovery,
    TmuxError,
    discover_sessions,
    descendant_commands,
    list_panes_argv,
    parse_pane_pids,
    parse_process_table,
    process_table_argv,
    run_metadata,
)

if TYPE_CHECKING:
    from gi.repository import Gtk

    from aterm.viewer_controller import ViewerController
    from aterm.workspace import Workspace


class LayoutsController:
    """Persist the new layout before replacing any part of the workspace."""

    def __init__(
        self,
        store: StateStore,
        workspace: Workspace,
        viewers: ViewerController,
        *,
        config_path: Callable[[], Path],
        window: Callable[[], Gtk.Window | None],
        busy: Callable[[], bool],
        closing: Callable[[], bool],
        begin_lifecycle: Callable[[str], bool],
        end_lifecycle: Callable[[str], None],
        submit: Callable[..., None],
        tmux_path: Callable[[], str | None],
        install_layout: Callable[[AppState], None],
        persist: Callable[[AppState], None] | None = None,
    ) -> None:
        self._store = store
        self.workspace = workspace
        self.viewers = viewers
        self._config_path = config_path
        self._window = window
        self._busy = busy
        self._closing = closing
        self._begin_lifecycle = begin_lifecycle
        self._end_lifecycle = end_lifecycle
        self._submit = submit
        self._tmux_path = tmux_path
        self._install_layout = install_layout
        self._persist = persist or (lambda state: save_config(self._config_path(), state))

    def list_saved(self) -> list[SavedSet]:
        """Return the saved layout entries used to build the File menu."""
        return list_sets(self._config_path())

    def save(self, name: str) -> bool:
        try:
            save_set(self._config_path(), name, self._store.layout)
        except SetError as exc:
            dialogs.show_error(self._window(), "Cannot save layout", str(exc))
            return False
        return True

    def load(self, set_id: str, *, discovery: Discovery | None = None) -> bool:
        """Replace the visible hierarchy and persist retained ownership with it."""
        if self._busy():
            dialogs.show_error(
                self._window(),
                "Cannot load layout",
                "Wait for the current terminal operation to finish.",
            )
            return False
        if not self._begin_lifecycle("loading a layout"):
            return False
        try:
            _saved, state = load_set(self._config_path(), set_id)
        except SetError as exc:
            dialogs.show_error(self._window(), "Cannot load layout", str(exc))
            self._end_lifecycle("loading a layout")
            return False

        # Loading replaces the hierarchy and destroys every tab, so unsaved
        # edits need the same guard as quitting and closing (PERS-01). The
        # guard runs before the config write: cancelling or a failed save must
        # leave both the buffers and the persisted layout alone.
        if not self.viewers.confirm_dirty():
            self._end_lifecycle("loading a layout")
            return False

        unverified_count = self._store.exclude_unverified_load_records(state, discovery)
        # Persist first: if this fails, the current layout remains untouched.
        self._store.preserve_marks_for_load(state)
        state.outside_layout = self._store.outside_after_load(state, discovery)
        try:
            self._persist(state)
        except ConfigError as exc:
            dialogs.show_error(self._window(), "Cannot load layout", str(exc))
            self._end_lifecycle("loading a layout")
            return False

        self.workspace.reset()
        self.viewers.clear_pending()
        self._install_layout(state)
        self._end_lifecycle("loading a layout")
        if unverified_count:
            dialogs.show_info(
                self._window(), "Saved sessions need verification",
                f"{unverified_count} saved terminal entries lack current ownership. "
                "Use View → Recover Terminals to inspect and adopt live sessions.",
            )
        return True

    def delete(self, set_id: str) -> bool:
        try:
            removed = delete_set(self._config_path(), set_id)
        except SetError as exc:
            dialogs.show_error(self._window(), "Cannot delete layout", str(exc))
            return False
        return removed

    def request_save(self) -> None:
        name = dialogs.ask_display_name(self._window(), "Save Current Layout")
        if name is None:
            return
        # Only a readable layout can be overwritten; an unreadable file is
        # listed and skipped by save_set, so asking here would promise a
        # replacement that does not happen (STB-09 audit).
        existing = next(
            (
                item
                for item in list_sets(self._config_path())
                if item.name == name and not item.unreadable
            ),
            None,
        )
        if existing is not None and not dialogs.confirm(
            self._window(),
            f'Overwrite layout "{name}"?',
            "A saved layout with this name already exists. Overwriting replaces "
            "its saved layout; live sessions are not affected.",
            "_Overwrite",
        ):
            return
        self.save(name)

    def _terminals_the_set_omits(self, set_id: str) -> list[tuple[str, str, Terminal, bool]]:
        """List live or unverified terminals omitted by the target layout.

        Use the current tab observations for the confirmation prompt.
        """
        try:
            _saved, target = load_set(self._config_path(), set_id)
        except SetError:
            return []
        kept = {
            terminal.id
            for project in iter_projects(target)
            for terminal in project.terminals
        }
        omitted = []
        for group in self._store.layout.groups:
            for project in group.projects:
                for terminal in project.terminals:
                    if terminal.id in kept:
                        continue
                    tab = self.workspace.tab_for(project.id, terminal.id)
                    status = tab.state() if tab is not None else "unknown"
                    if status != "ended":
                        omitted.append((
                            group.name, project.name, terminal, status in ("terminal", "detached"),
                        ))
        return omitted

    def _hidden_terminal_is_in_no_layout(self, terminal: Terminal) -> bool:
        """True when no saved layout would bring this terminal back."""
        terminal_id = terminal.id
        for saved in list_sets(self._config_path()):
            try:
                _saved, state = load_set(self._config_path(), saved.id)
            except SetError:
                continue
            if any(
                other.id == terminal_id
                for project in iter_projects(state)
                for other in project.terminals
            ):
                return False
        return True

    def _save_layout_before_load(self) -> bool:
        """Save the current layout under a name, then let the load proceed."""
        name = dialogs.ask_display_name(self._window(), "Save Current Layout")
        if name is None:
            return False
        return self.save(name)

    def request_load(self, set_id: str, name: str) -> None:
        omitted = self._terminals_the_set_omits(set_id)
        save_first = any(
            self._hidden_terminal_is_in_no_layout(terminal)
            for _group, _project, terminal, _live in omitted
        )
        names = [terminal.session_name for _g, _p, terminal, live in omitted if live]
        if not names:
            self._prompt_load(set_id, name, omitted, save_first, {})
            return
        # One off-thread query for every hidden terminal; the dialog waits for
        # its own data rather than blocking the GTK thread (STB-10).
        self._submit(
            lambda: self._query_many_processes(names),
            self._finish_load_prompt,
            set_id,
            name,
            omitted,
            save_first,
            self._store.generation,
        )

    def _finish_load_prompt(self, future, set_id, name, omitted, save_first, generation) -> bool:
        if self._closing() or generation != self._store.generation:
            return False
        try:
            processes = future.result()
        except Exception:  # noqa: BLE001 - a failed lookup is shown as such
            processes = {}
        self._prompt_load(set_id, name, omitted, save_first, processes)
        return False

    def _prompt_load(self, set_id, name, omitted, save_first, processes) -> None:
        detail = (
            "This replaces the current project list with the saved layout. "
            "Live tmux sessions and project files are not touched. Terminals "
            "whose session has ended are shown as ended, never recreated."
        )
        if omitted:
            rows = []
            live_count = sum(live for _g, _p, _t, live in omitted)
            counts = []
            if live_count:
                counts.append(f"{live_count} live terminal{'' if live_count == 1 else 's'}")
            unknown_count = len(omitted) - live_count
            if unknown_count:
                counts.append(f"{unknown_count} unverified terminal{'' if unknown_count == 1 else 's'}")
            for group, project, terminal, live in omitted:
                commands = processes.get(terminal.session_name)
                if not live:
                    what = "session unverified"
                elif commands is None:
                    what = "process list unavailable"
                elif commands:
                    what = ", ".join(commands)
                else:
                    what = "no running processes"
                rows.append(f"  \u2022 {group} > {project} > {terminal.name}: {what}")
            detail += (
                f"\n\nThis layout omits {' and '.join(counts)}.\n"
                + "\n".join(rows)
                + "\n\nLive sessions keep running. Use View → Recover Terminals to show them again."
            )
            if save_first:
                detail += (
                    "\n\nAt least one of them is in no saved layout, so saving "
                    "the current one first is offered."
                )
        choice = dialogs.ask_load_layout(
            self._window(), f'Load layout "{name}"?', detail, save_first
        )
        # Three outcomes, not two: the dialog offers a save-first button and a
        # plain one, and choosing the plain one must not save (acodex finding).
        if choice == "save":
            if not self._save_layout_before_load():
                return
        elif choice != "load":
            return
        if not self._tmux_path():
            self.load(set_id)
            return
        if not self._begin_lifecycle("checking sessions before layout load"):
            return
        tmux_path = self._tmux_path()
        self._submit(
            lambda: discover_sessions(tmux_path),
            self._finish_load_discovery,
            set_id,
            self._store.generation,
        )

    def _finish_load_discovery(self, future, set_id: str, generation: int) -> bool:
        self._end_lifecycle("checking sessions before layout load")
        if self._closing() or generation != self._store.generation:
            return False
        try:
            discovery = future.result()
        except (OSError, TmuxError, TimeoutError, CancelledError):
            discovery = None
        self.load(set_id, discovery=discovery)
        return False

    def request_delete(self, set_id: str, name: str) -> None:
        if not dialogs.confirm(
            self._window(),
            f'Delete layout "{name}"?',
            "This removes the saved layout only. Projects, files, and tmux "
            "sessions are not affected.",
            "_Delete Layout",
        ):
            return
        self.delete(set_id)

    def _query_many_processes(self, session_names) -> dict[str, list[str]]:
        """Processes per session, from one ps snapshot. Runs in a worker.

        The load dialog needs a line per hidden terminal; asking the process
        table once and the pane list per session keeps that to one snapshot
        however many terminals are hidden.
        """
        tmux_path = self._tmux_path()
        if not tmux_path or not session_names:
            return {}
        table_result = run_metadata(process_table_argv())
        if table_result.returncode != 0:
            return {name: [] for name in session_names}
        table = parse_process_table(table_result.stdout)
        found: dict[str, list[str]] = {}
        for name in session_names:
            panes = run_metadata(list_panes_argv(tmux_path, name))
            if panes.returncode != 0:
                found[name] = []
                continue
            commands: list[str] = []
            for pid in parse_pane_pids(panes.stdout):
                commands.extend(descendant_commands(pid, table))
            found[name] = sorted(set(commands))
        return found
