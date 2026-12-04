"""GTK application for ATerm.

The GUI owns presentation and attachment clients. It contains no session
shutdown logic: closing or killing it must leave the dedicated tmux server and
all sessions running.
"""

from __future__ import annotations

import os
import sys
import time
from collections import Counter
from concurrent.futures import CancelledError, Future
from dataclasses import replace
from typing import Callable

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, Vte  # noqa: E402

from aterm import clipboard, filepaths, tabmenu  # noqa: E402
from aterm import windowstate  # noqa: E402
from aterm import dialogs  # noqa: E402
from aterm import icons  # noqa: E402
from aterm.accessibility import announce  # noqa: E402
from aterm.activity import (  # noqa: E402
    IDLE_PROMPT, ActivityBadge, ActivityRow, ActivityStatus, Observation,
)
from aterm.activity_dashboard import ActivityDashboard  # noqa: E402
from aterm.config import (  # noqa: E402
    ConfigError,
    load_config,
    resolve_config_path,
    save_config,
    secure_config_directory,
    valid_config_backups,
)
from aterm.deps import report_failures, run_checks  # noqa: E402
from aterm.files import FileTree  # noqa: E402
from aterm.marked import MarkedTerminals  # noqa: E402
from aterm.model import (  # noqa: E402
    AppState,
    Project,
    Terminal,
    add_group as add_group_metadata,
    find_group,
    find_project,
    find_terminal,
    iter_projects,
    move_project as move_project_metadata,
    new_id,
    project_path_context,
    remove_project as remove_project_metadata,
    reorder_group as reorder_group_metadata,
    reorder_project as reorder_project_metadata,
    ID_PATTERN,
    SESSION_PATTERN,
    SESSION_PREFIX,
)
from aterm.navigator import (  # noqa: E402
    KIND_GROUP,
    KIND_PROJECT,
    Navigator,
)
from aterm.recovery import RecoveryDialog, RecoveryRow  # noqa: E402
from aterm.sessions import (  # noqa: E402
    ReconcileAction,
    SessionService,
    TerminalDiscardedError,
    TerminalKeptError,
    kill_exact,
    owned_terminals,
    reconcile_action,
    register_terminal,
    session_names,
)
from aterm.sets import (  # noqa: E402
    SetError,
    delete_set,
    list_sets,
    load_set,
    save_set,
    saved_terminal_hints,
)
from aterm.state import StateStore, TerminalState  # noqa: E402
from aterm.switcher_rows import build_rows  # noqa: E402
from aterm.terminal import TerminalTab  # noqa: E402
from aterm.terminal_switcher import TerminalSwitcher  # noqa: E402
from aterm.terminal_status import state_name, summary as terminal_status_summary  # noqa: E402
from aterm.tmux import (  # noqa: E402
    AsyncRunner,
    CommandResult,
    Discovery,
    TmuxError,
    create_session_command,
    server_presence,
    systemd_run_available,
    descendant_commands,
    discover_recovery_sessions,
    discover_sessions,
    ensure_server_options,
    classify_session_probe,
    has_session_argv,
    pane_mode_argv,
    is_no_server,
    list_panes_argv,
    parse_pane_pids,
    parse_process_table,
    process_table_argv,
    run_metadata,
    session_gone,
    verify_recovery_session,
)
from aterm.viewer import (  # noqa: E402
    SaveConflictError,
    SaveError,
    SaveRefusedError,
    ViewerError,
    ViewerTab,
    read_text_snapshot,
)
from aterm.workspace import Workspace  # noqa: E402

APP_ID = "io.github.aterm.Aterm"
WINDOW_TITLE = "ATerm"
DEFAULT_WIDTH = 1000
DEFAULT_HEIGHT = 700
CONFIG_RECOVERY_URL = "https://github.com/eaisdevelopment/aterm#recovering-a-damaged-configjson-by-hand"


def _ended_session_message(discovery: Discovery, note: str | None = None) -> str:
    detail = "Session ended. It was not recovered."
    if note:
        detail = f"{note}. The session has ended."
    if not discovery.server_present:
        detail = f"ATerm could not find its tmux server. {detail}"
    return f"{detail} Use + in the project view to start a new terminal."


def next_terminal_name(project: Project) -> str:
    """Return the first free ``Terminal N`` display name."""
    used = {terminal.name for terminal in project.terminals}
    index = 1
    while f"Terminal {index}" in used:
        index += 1
    return f"Terminal {index}"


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


class AtermApplication(Gtk.Application):
    """Single-instance application; later launches present the existing window."""

    def __init__(self, tmux_path: str | None = None) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        self.window: Gtk.ApplicationWindow | None = None
        self._store = StateStore(
            AppState(), self._on_terminal_state, self._on_layout_change
        )
        self.config_path = resolve_config_path()
        self.tmux_path = tmux_path
        # Two pools with different jobs: tmux metadata must never wait behind
        # a slow file read (STB-06, the rest of SESS-03).
        self.sessions = SessionService()
        self.file_runner = AsyncRunner(max_workers=2)
        self.navigator = Navigator(
            self.on_project_selected, on_show_grid=self.show_group_grid
        )
        self.workspace = Workspace(on_add_project=lambda: self.on_add_project())
        self.workspace.set_on_grid_exit(self._sync_add_terminal_button)
        self.workspace.set_on_reset(self._bump_generation)
        self.file_tree = FileTree(
            self.on_open_file, submit=self.file_runner.submit_callable
        )
        self._pending_viewers: set[tuple[str, str]] = set()
        self.add_project_button: Gtk.Button | None = None
        self.add_group_button: Gtk.Button | None = None
        self.add_terminal_button: Gtk.Button | None = None
        self.workspace_pane: Gtk.Box | None = None
        self.info_bar: Gtk.InfoBar | None = None
        self.refresh_files_button: Gtk.Button | None = None
        self._creating = False
        self._creating_terminals: set[str] = set()
        self._reconnect_summary: set[str] = set()
        self._reconnect_summary_source: int | None = None
        self._closing = False
        self._observations: dict[str, Observation] = {}
        self._activity_dashboard: ActivityDashboard | None = None
        self._activity_source: int | None = None
        self._activity_refresh_source: int | None = None
        self._recovery_dialog: RecoveryDialog | None = None
        self._marked_dialog: MarkedTerminals | None = None
        self._jump_marked_item: Gtk.MenuItem | None = None
        self._terminal_switcher: TerminalSwitcher | None = None
        self._switcher_focus_epoch = 0
        switcher_action = Gio.SimpleAction.new("go-to-terminal", None)
        switcher_action.connect("activate", lambda *_: self.show_terminal_switcher())
        self.add_action(switcher_action)
        self.set_accels_for_action("app.go-to-terminal", ["<Primary><Shift>P"])

    @property
    def runner(self) -> AsyncRunner:
        return self.sessions.runner

    @property
    def state(self) -> AppState:
        return self._store.layout

    @state.setter
    def state(self, layout: AppState) -> None:
        self._store.replace_layout(layout)

    @property
    def _lifecycle_generation(self) -> int:
        return self._store.generation

    @_lifecycle_generation.setter
    def _lifecycle_generation(self, generation: int) -> None:
        self._store.generation = generation

    @property
    def _lifecycle_op(self) -> str | None:
        return self._store.operation

    @_lifecycle_op.setter
    def _lifecycle_op(self, operation: str | None) -> None:
        self._store.operation = operation

    # ---- lifecycle -----------------------------------------------------

    def do_activate(self) -> None:  # noqa: N802 - GTK vfunc name
        if self.window is None:
            self._closing = False
            try:
                self.state = load_config(self.config_path)
            except ConfigError as exc:
                message = f"ATerm did not modify the file.\n\n{exc}"
                backups = valid_config_backups(self.config_path)
                if backups:
                    copies = [
                        f"{backup.path}\n"
                        f"Version {backup.version} · Groups {backup.groups} · "
                        f"Projects {backup.projects} · Terminals {backup.terminals} · "
                        f"Outside layout {backup.outside_layout}"
                        for backup in backups
                    ]
                    message += "\n\nReadable configuration copies\n" + "\n\n".join(copies)
                else:
                    message += "\n\nATerm found no readable configuration copies."
                dialogs.show_error(
                    None,
                    "Cannot read configuration",
                    message,
                    help_link=(CONFIG_RECOVERY_URL, "Configuration recovery guide"),
                )
                self.quit()
                return
            secure_config_directory(self.config_path.parent)
            icons.apply_default_icon()
            self.window = build_window(self)
            self.window.connect("destroy", self._on_window_destroyed)
            self.window.connect("delete-event", self._on_window_delete)
            self.window.connect("configure-event", self._on_window_configure)
            self._restore_window_geometry()
            self.navigator.load(self.state)
            self._sync_activity()
            self._start_reconciliation()
            self.window.show_all()
        self.window.present()

    # ---- window geometry ----------------------------------------------

    def _geometry_path(self):
        return windowstate.geometry_path(self.config_path)

    @staticmethod
    def _display_can_position() -> bool:
        """Wayland compositors place windows; X11 lets the client do it."""
        display = Gdk.Display.get_default()
        if display is None:
            return False
        try:
            gi.require_version("GdkX11", "3.0")
            from gi.repository import GdkX11
        except (ValueError, ImportError):
            return False
        return isinstance(display, GdkX11.X11Display)

    def _current_geometry(self) -> windowstate.WindowGeometry:
        width, height = self.window.get_size()
        position = self.window.get_position() if self._display_can_position() else None
        return windowstate.current_geometry(
            width,
            height,
            normal_size=getattr(self, "_normal_size", None),
            maximized=self.window.is_maximized(),
            position=position,
        )

    def _restore_window_geometry(self) -> None:
        saved = windowstate.load_geometry(self._geometry_path())
        if saved is None or self.window is None:
            return
        display = Gdk.Display.get_default()
        screen = display.get_default_screen() if display is not None else None
        if screen is not None:
            saved = windowstate.clamp_to_screen(
                saved, screen.get_width(), screen.get_height()
            )
        self.window.resize(saved.width, saved.height)
        if (
            saved.x is not None
            and saved.y is not None
            and self._display_can_position()
        ):
            self.window.move(saved.x, saved.y)
        if saved.maximized:
            self.window.maximize()

    def _on_window_configure(self, *_args) -> bool:
        """Remember the geometry shortly after the user stops dragging."""
        if self.window is not None and not self.window.is_maximized():
            self._normal_size = self.window.get_size()
        source = getattr(self, "_geometry_source", None)
        if source is not None:
            try:
                GLib.source_remove(source)
            except Exception:  # noqa: BLE001 - a stale source is harmless
                pass
        self._geometry_source = GLib.timeout_add(400, self._save_window_geometry)
        return False

    def _save_window_geometry(self) -> bool:
        self._geometry_source = None
        window = self.window
        if window is None or not window.get_visible():
            return False
        try:
            windowstate.save_geometry(self._geometry_path(), self._current_geometry())
        except Exception:  # noqa: BLE001 - geometry is cosmetic; never crash for it
            pass
        return False

    def _on_window_destroyed(self, *_args) -> None:
        if self.window is not None:
            self._save_window_geometry()
        self._closing = True
        for source in (self._activity_source, self._activity_refresh_source):
            if source is not None:
                GLib.source_remove(source)
        self._activity_source = self._activity_refresh_source = None
        self._observations.clear()
        # No tmux kill and no state persistence here: sessions belong to tmux.
        # GTK will destroy the VTE widgets and SIGKILL their attach clients;
        # disconnect first so that teardown is not reported as a session exit.
        for tab in self.workspace.tabs():
            tab.disconnect_handlers()
        self.window = None
        self.runner.close()

    def do_command_line(self, command_line) -> int:  # noqa: N802 - GTK vfunc name
        self.activate()
        return 0

    # ---- project selection --------------------------------------------

    def show_group_grid(self, group_id: str) -> None:
        """Show every terminal of a group tiled side by side."""
        group = find_group(self.state, group_id)
        if group is None:
            return
        self.workspace.enter_grid(group)
        self._sync_add_terminal_button()

    def _set_add_terminal_tooltip(self, text: str) -> None:
        button = self.add_terminal_button
        if button is None:
            return
        button.set_tooltip_text(text)
        wrapper = getattr(self, "add_terminal_wrapper", None)
        if wrapper is not None:
            wrapper.set_tooltip_text(text)

    def _sync_add_terminal_button(self) -> None:
        """Keep the '+' control honest about what it would create (STB-05).

        In a group grid there is no single target, so the control is disabled
        and says why; in a project view it names the project it would launch
        into, which is what stops a terminal appearing in the project that
        merely happened to be selected before the grid was opened.
        """
        button = self.add_terminal_button
        if button is None:
            return
        if self._creating:
            button.set_sensitive(False)
            self._set_add_terminal_tooltip("Creating a terminal…")
            return
        if self.workspace.grid_active():
            button.set_sensitive(False)
            button.set_label("+")
            self._set_add_terminal_tooltip(
                "Choose a project to open a terminal in it"
            )
            return
        project_id = self.state.selected_project_id
        project = find_project(self.state, project_id) if project_id else None
        if project is None:
            button.set_sensitive(False)
            button.set_label("+")
            self._set_add_terminal_tooltip("New terminal in the selected project")
            return
        button.set_sensitive(True)
        button.set_label(f"+ in {project.name}")
        if isinstance(label := button.get_child(), Gtk.Label):
            label.set_ellipsize(Pango.EllipsizeMode.END)
        self._set_add_terminal_tooltip(f"New terminal in {project.name}")

    def on_project_selected(
        self, project_id: str | None, focus_terminal: bool = True
    ) -> None:
        """Show a project. ``focus_terminal`` is false for keyboard browsing."""
        # Showing a project leaves the grid on its own: the workspace restores
        # the terminals it was holding (UX-01).
        self.state.selected_project_id = project_id
        self._sync_terminal_overview()
        self._sync_add_terminal_button()
        if self.refresh_files_button is not None:
            self.refresh_files_button.set_sensitive(project_id is not None)
        if project_id is None:
            self.file_tree.set_root(None)
            self.workspace.show_project(None)
            return
        project = find_project(self.state, project_id)
        if project is not None:
            self.file_tree.set_root(project.path)
            self.workspace.ensure_project(project)
        else:
            self.file_tree.set_root(None)
        self.workspace.show_project(project_id, focus=focus_terminal)

    def refresh_file_tree(self) -> None:
        """Re-read the selected project's root without switching projects."""
        project_id = self.state.selected_project_id
        project = find_project(self.state, project_id) if project_id else None
        if project is not None:
            self.file_tree.set_root(project.path)

    # ---- activity dashboard -------------------------------------------

    def show_activity_dashboard(self) -> None:
        if self.window is None:
            return
        if self._activity_dashboard is None:
            dashboard = ActivityDashboard(self.window, self._open_activity_terminal)
            self._activity_dashboard = dashboard
            dashboard.connect("destroy", self._on_activity_dashboard_destroyed)
            dashboard.show_all()
            self._sync_activity()
            dashboard.focus_list()
        self._activity_dashboard.present()

    def _on_activity_dashboard_destroyed(self, dashboard: ActivityDashboard) -> None:
        if self._activity_dashboard is dashboard:
            self._activity_dashboard = None

    def _open_activity_terminal(self, project_id: str, terminal_id: str) -> bool:
        live = find_terminal(self.state, terminal_id)
        if live is None or live[0].id != project_id or not live[1].monitor_activity:
            return False
        if self.workspace.tab_for(project_id, terminal_id) is None:
            return False
        return self.navigator.select_project(project_id) and self.workspace.show_terminal(
            project_id, terminal_id
        )

    def _activity_rows(self, now: float) -> list[ActivityRow]:
        rows = []
        names = Counter(project.name for project in iter_projects(self.state))
        for group in self.state.groups:
            for project in group.projects:
                project_name = project.name
                if names[project.name] > 1:
                    project_name = f"{group.name} › {project.name}"
                for terminal in project.terminals:
                    if not terminal.monitor_activity:
                        continue
                    attachment = self._store.terminal_states.get(terminal.id)
                    if attachment is None:
                        tab = self.workspace.tab_for(project.id, terminal.id)
                        attachment = tab.state() if tab is not None else "unknown"
                    observation = self._observations.get(terminal.id) or Observation()
                    enter = observation.last_enter
                    rows.append(
                        ActivityRow(
                            project.id, terminal.id, project_name, terminal.name,
                            observation.status(attachment, now),
                            observation.age(now) if attachment == "terminal" else None,
                            max(0.0, now - enter) if enter is not None else None,
                            observation.last_text is not None,
                        )
                    )
        return sorted(rows, key=ActivityRow.sort_key)

    def _update_activity(self) -> bool:
        rows = self._activity_rows(time.monotonic())
        visible_ids = {row.terminal_id for row in rows}
        for terminal_id in self._observations.keys() - visible_ids:
            del self._observations[terminal_id]
        badges: dict[str, ActivityBadge] = {}
        for row in rows:
            self.workspace.set_terminal_activity(
                row.project_id, row.terminal_id, row.status.label
            )
            if row.project_id not in badges:
                badges[row.project_id] = ActivityBadge(row.status, row.terminal_name)
        self.navigator.set_activity_badges(badges)
        if self._activity_dashboard is not None:
            self._activity_dashboard.show_rows(rows)
        return bool(rows)

    def _sync_activity(self) -> None:
        if self.window is None or self._closing:
            return
        has_rows = self._update_activity()
        if has_rows and self._activity_source is None:
            self._activity_source = GLib.timeout_add(1000, self._activity_tick)
        elif not has_rows and self._activity_source is not None:
            GLib.source_remove(self._activity_source)
            self._activity_source = None

    def _activity_tick(self) -> bool:
        if self._update_activity():
            self._nudge_idle_terminals()
            return GLib.SOURCE_CONTINUE
        self._activity_source = None
        return GLib.SOURCE_REMOVE

    def _nudge_idle_terminals(self) -> None:
        if self._closing or not self.tmux_path:
            return
        now = time.monotonic()
        for project in iter_projects(self.state):
            for terminal in project.terminals:
                if not (terminal.monitor_activity and terminal.slave_driver):
                    continue
                observation = self._observations.get(terminal.id)
                if (
                    observation is None
                    or observation.nudge_pending
                    or observation.nudge_sent
                    or observation.status("terminal", now) is not ActivityStatus.QUIET_10M
                ):
                    continue
                tab = self.workspace.tab_for(project.id, terminal.id)
                if tab is None or not tab.idle_prompt_ready():
                    continue
                argv = pane_mode_argv(
                    self.tmux_path, terminal.session_name, include_dead=True
                )
                observation.nudge_pending = True
                self._run_background(
                    lambda argv=argv: run_metadata(argv, timeout=0.75),
                    self._on_nudge_pane_state, project.id, terminal.id, tab, observation,
                )

    def _on_nudge_pane_state(
        self, future: Future[CommandResult], project_id: str, terminal_id: str,
        tab: TerminalTab, observation: Observation,
    ) -> None:
        observation.nudge_pending = False
        if (
            self._closing
            or self._observations.get(terminal_id) is not observation
            or self.workspace.tab_for(project_id, terminal_id) is not tab
            or observation.nudge_sent
            or observation.status("terminal", time.monotonic()) is not ActivityStatus.QUIET_10M
        ):
            return
        live = find_terminal(self.state, terminal_id)
        if live is None or not (live[1].monitor_activity and live[1].slave_driver):
            return
        try:
            pane = future.result()
        except (CancelledError, TmuxError):
            return
        if pane.returncode == 0 and pane.stdout.split() == ["0", "0"]:
            observation.nudge_sent = tab.send_idle_prompt(IDLE_PROMPT)

    def _queue_activity_refresh(self) -> None:
        if (
            self.window is not None
            and not self._closing
            and self._activity_refresh_source is None
        ):
            self._activity_refresh_source = GLib.idle_add(self._refresh_activity_once)

    def _refresh_activity_once(self) -> bool:
        self._activity_refresh_source = None
        self._sync_activity()
        return GLib.SOURCE_REMOVE

    def _receive_activity(
        self, project_id: str, terminal_id: str, tab: TerminalTab,
        event: str, timestamp: float,
    ) -> None:
        if self._closing or self.workspace.tab_for(project_id, terminal_id) is not tab:
            return
        observation = self._observations.get(terminal_id)
        if observation is None:
            return
        previous = observation.status("terminal", timestamp)
        observation.record(event, timestamp)
        if event != "text" or previous is not ActivityStatus.RECENT:
            self._queue_activity_refresh()

    def _set_activity_observer(
        self, project_id: str, terminal_id: str, tab: TerminalTab, enabled: bool
    ) -> None:
        if enabled:
            self._observations.setdefault(terminal_id, Observation())
            tab.set_activity_monitor(
                lambda event, timestamp: self._receive_activity(
                    project_id, terminal_id, tab, event, timestamp
                )
            )
        else:
            self._observations.pop(terminal_id, None)
            tab.set_activity_monitor(None)
            self.workspace.set_terminal_activity(project_id, terminal_id, None)

    def set_terminal_monitor(self, terminal_id: str, enabled: bool) -> bool:
        live = find_terminal(self.state, terminal_id)
        if live is None:
            return False
        project, terminal = live
        if terminal.monitor_activity == enabled:
            return True

        def mutate(terminal: Terminal) -> None:
            terminal.monitor_activity = enabled
            if not enabled:
                terminal.slave_driver = False

        if not self._mutate_and_save(mutate, self.state.selected_project_id, terminal):
            return False
        tab = self.workspace.tab_for(project.id, terminal_id)
        if tab is not None:
            self._set_activity_observer(project.id, terminal_id, tab, enabled)
        self._sync_activity()
        return True

    def set_terminal_slave_driver(self, terminal_id: str, enabled: bool) -> bool:
        """Persist permission to nudge this monitored terminal."""
        live = find_terminal(self.state, terminal_id)
        if live is None or (enabled and not live[1].monitor_activity):
            return False
        terminal = live[1]
        if terminal.slave_driver == enabled:
            return True

        def mutate(terminal: Terminal) -> None:
            terminal.slave_driver = enabled

        return self._mutate_and_save(mutate, self.state.selected_project_id, terminal)

    def set_terminal_mark(self, terminal_id: str, marked: bool) -> bool:
        live = self._store.terminal(terminal_id)
        if live is None or self._closing:
            return False
        project, terminal = live
        previous = terminal.marked
        if previous == marked:
            return True
        terminal.marked = marked
        try:
            save_config(self.config_path, self.state)
        except ConfigError as exc:
            terminal.marked = previous
            dialogs.show_error(self.window, "Cannot save configuration", str(exc))
            return False
        self.workspace.set_terminal_mark(project.id, terminal_id, marked)
        self._sync_terminal_overview()
        return True

    def _switcher_allows_focus(self, epoch: int | None) -> bool:
        return self._terminal_switcher is None and (
            epoch is None or epoch == self._switcher_focus_epoch
        )

    def show_terminal_switcher(self) -> None:
        window = self.window
        if window is None or self._closing:
            return
        if self._terminal_switcher is not None:
            self._terminal_switcher.present()
            return

        self._switcher_focus_epoch += 1
        self.workspace.cancel_pending_focus()
        previous_focus = window.get_focus()
        previous_project = self.state.selected_project_id
        generation = self._store.generation
        targets = {}

        def remember_tab(project_id: str, terminal_id: str) -> bool:
            tab = self.workspace.tab_for(project_id, terminal_id)
            if tab is None:
                return False
            targets[project_id, terminal_id] = tab
            return True

        def open_terminal(project_id: str, terminal_id: str) -> bool:
            if self._closing or generation != self._store.generation:
                return False
            terminal = self._store.terminal(terminal_id)
            if terminal is None or terminal[0].id != project_id:
                return False
            expected = targets.get((project_id, terminal_id))
            if expected is None or self.workspace.tab_for(project_id, terminal_id) is not expected:
                return False
            return self.navigator.select_project(project_id) and self.workspace.show_terminal(
                project_id, terminal_id
            )

        dialog = TerminalSwitcher(window, open_terminal)
        self._terminal_switcher = dialog

        def restore_focus(closed: TerminalSwitcher) -> None:
            self._terminal_switcher = None
            if closed.switched or self._closing or self.window is not window:
                return
            if (previous_focus is not None and previous_focus.get_mapped()
                    and previous_focus.get_toplevel() is window):
                previous_focus.grab_focus()
            elif self.workspace.grid_active():
                self.workspace.focus_grid_available()
            elif previous_project is not None and self.navigator.select_project(previous_project):
                self.workspace.show_project(previous_project)
            else:
                self.navigator.view.grab_focus()

        dialog.connect("destroy", restore_focus)
        dialog.show_rows(build_rows(self.state, self._store.terminal_states, remember_tab))
        dialog.show_all()
        dialog.focus_filter()
        dialog.present()

    def show_marked_terminals(self) -> None:
        if self.window is None or self._closing:
            return
        if self._marked_dialog is None:
            dialog = MarkedTerminals(self.window, self._open_marked_terminal)
            self._marked_dialog = dialog
            dialog.connect("destroy", self._on_marked_dialog_destroyed)
            dialog.show_all()
            self._sync_marked_list()
            dialog.focus_list()
        self._marked_dialog.present()

    def _on_marked_dialog_destroyed(self, dialog: MarkedTerminals) -> None:
        if self._marked_dialog is dialog:
            self._marked_dialog = None

    def _sync_marked_list(self) -> None:
        if self._marked_dialog is None:
            return
        context = project_path_context(self.state)
        rows = []
        for project in iter_projects(self.state):
            project_id = project.id
            label = project.name
            if project_id in context:
                label += f" · {context[project_id]}"
            rows.extend(
                (project_id, terminal.id, label, terminal.name)
                for terminal in project.terminals if terminal.marked
            )
        self._marked_dialog.show_rows(rows)

    def _open_marked_terminal(self, project_id: str, terminal_id: str) -> bool:
        live = self._store.terminal(terminal_id)
        if live is None or live[0].id != project_id or not live[1].marked:
            return False
        if self.workspace.tab_for(project_id, terminal_id) is None:
            return False
        return self.navigator.select_project(project_id) and self.workspace.show_terminal(
            project_id, terminal_id
        )

    def jump_to_next_marked_terminal(self) -> bool:
        focus = self.window.get_focus() if isinstance(self.window, Gtk.Window) else None
        current = self.workspace.current_workspace_terminal(focus)
        target = self._store.next_marked_terminal(current)
        return self._open_marked_terminal(*target) if target is not None else False

    def _show_terminal_menu(self, terminal_id: str, event) -> None:
        live = find_terminal(self.state, terminal_id)
        if live is None:
            return
        menu = Gtk.Menu()
        monitor = Gtk.CheckMenuItem(label="Monitor activity")
        monitor.set_active(live[1].monitor_activity)
        monitor.connect(
            "toggled", lambda item: self.set_terminal_monitor(terminal_id, item.get_active())
        )
        menu.append(monitor)
        slave_driver = Gtk.CheckMenuItem(label="Slave driver")
        slave_driver.set_active(live[1].slave_driver)
        slave_driver.set_sensitive(live[1].monitor_activity)
        slave_driver.set_tooltip_text(
            "Send the idle prompt after 10 minutes of quiet."
            if live[1].monitor_activity else "Enable Monitor activity first."
        )
        slave_driver.connect(
            "toggled",
            lambda item: self.set_terminal_slave_driver(terminal_id, item.get_active()),
        )
        menu.append(slave_driver)
        marked = live[1].marked
        mark_item = Gtk.MenuItem(label="Clear mark" if marked else "Mark terminal")
        mark_item.connect("activate", lambda _: self.set_terminal_mark(terminal_id, not marked))
        menu.append(mark_item)
        menu.show_all()
        menu.popup_at_pointer(event)

    # ---- saved layouts ------------------------------------------------

    def save_current_set(self, name: str) -> bool:
        try:
            save_set(self.config_path, name, self.state)
        except SetError as exc:
            dialogs.show_error(self.window, "Cannot save layout", str(exc))
            return False
        return True

    def load_named_set(self, set_id: str, *, discovery: Discovery | None = None) -> bool:
        """Replace the visible hierarchy and persist retained ownership with it."""
        if self._creating or self._closing:
            dialogs.show_error(
                self.window,
                "Cannot load layout",
                "Wait for the current terminal operation to finish.",
            )
            return False
        if not self._begin_lifecycle("loading a layout"):
            return False
        try:
            _saved, state = load_set(self.config_path, set_id)
        except SetError as exc:
            dialogs.show_error(self.window, "Cannot load layout", str(exc))
            self._end_lifecycle("loading a layout")
            return False

        # Loading replaces the hierarchy and destroys every tab, so unsaved
        # edits need the same guard as quitting and closing (PERS-01). The
        # guard runs before the config write: cancelling or a failed save must
        # leave both the buffers and the persisted layout alone.
        if not self._confirm_dirty_viewers():
            self._end_lifecycle("loading a layout")
            return False

        unverified_count = self._store.exclude_unverified_load_records(state, discovery)
        # Persist first: if this fails, the current layout remains untouched.
        self._store.preserve_marks_for_load(state)
        state.outside_layout = self._store.outside_after_load(state, discovery)
        try:
            save_config(self.config_path, state)
        except ConfigError as exc:
            dialogs.show_error(self.window, "Cannot load layout", str(exc))
            self._end_lifecycle("loading a layout")
            return False

        self.workspace.reset()
        self._pending_viewers.clear()
        self._observations.clear()
        self.state = state
        self.state.selected_project_id = None
        self.navigator.load(self.state, preserve_selection=False)
        self._sync_activity()
        self.on_project_selected(None)
        # Reconciliation attaches live sessions and marks missing ones ended.
        # It never creates a replacement session.
        self._start_reconciliation()
        self._end_lifecycle("loading a layout")
        if unverified_count:
            dialogs.show_info(
                self.window, "Saved sessions need verification",
                f"{unverified_count} saved terminal entries lack current ownership. "
                "Use View → Recover Terminals to inspect and adopt live sessions.",
            )
        return True

    def delete_named_set(self, set_id: str) -> bool:
        try:
            removed = delete_set(self.config_path, set_id)
        except SetError as exc:
            dialogs.show_error(self.window, "Cannot delete layout", str(exc))
            return False
        return removed

    def on_save_set(self) -> None:
        name = dialogs.ask_display_name(self.window, "Save Current Layout")
        if name is None:
            return
        # Only a readable layout can be overwritten; an unreadable file is
        # listed and skipped by save_set, so asking here would promise a
        # replacement that does not happen (STB-09 audit).
        existing = next(
            (
                item
                for item in list_sets(self.config_path)
                if item.name == name and not item.unreadable
            ),
            None,
        )
        if existing is not None and not dialogs.confirm(
            self.window,
            f'Overwrite layout "{name}"?',
            "A saved layout with this name already exists. Overwriting replaces "
            "its saved layout; live sessions are not affected.",
            "_Overwrite",
        ):
            return
        self.save_current_set(name)

    def _terminals_the_set_omits(self, set_id: str) -> list[tuple[str, str, Terminal, bool]]:
        """List live or unverified terminals omitted by the target layout.

        Use the current tab observations for the confirmation prompt.
        """
        try:
            _saved, target = load_set(self.config_path, set_id)
        except SetError:
            return []
        kept = {
            terminal.id
            for project in iter_projects(target)
            for terminal in project.terminals
        }
        omitted = []
        for group in self.state.groups:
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
        for saved in list_sets(self.config_path):
            try:
                _saved, state = load_set(self.config_path, saved.id)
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
        name = dialogs.ask_display_name(self.window, "Save Current Layout")
        if name is None:
            return False
        return self.save_current_set(name)

    def on_load_set(self, set_id: str, name: str) -> None:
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
        self._run_background(
            lambda: self._query_many_processes(names),
            self._finish_load_prompt,
            set_id,
            name,
            omitted,
            save_first,
            self._lifecycle_generation,
        )

    def _finish_load_prompt(self, future, set_id, name, omitted, save_first, generation) -> bool:
        if self._closing or generation != self._lifecycle_generation:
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
            self.window, f'Load layout "{name}"?', detail, save_first
        )
        # Three outcomes, not two: the dialog offers a save-first button and a
        # plain one, and choosing the plain one must not save (acodex finding).
        if choice == "save":
            if not self._save_layout_before_load():
                return
        elif choice != "load":
            return
        if not self.tmux_path:
            self.load_named_set(set_id)
            return
        if not self._begin_lifecycle("checking sessions before layout load"):
            return
        tmux_path = self.tmux_path
        self._run_background(
            lambda: discover_sessions(tmux_path),
            self._finish_load_discovery,
            set_id,
            self._lifecycle_generation,
        )

    def _finish_load_discovery(self, future, set_id: str, generation: int) -> bool:
        self._end_lifecycle("checking sessions before layout load")
        if self._closing or generation != self._lifecycle_generation:
            return False
        try:
            discovery = future.result()
        except (OSError, TmuxError, TimeoutError, CancelledError):
            discovery = None
        self.load_named_set(set_id, discovery=discovery)
        return False

    def on_delete_set(self, set_id: str, name: str) -> None:
        if not dialogs.confirm(
            self.window,
            f'Delete layout "{name}"?',
            "This removes the saved layout only. Projects, files, and tmux "
            "sessions are not affected.",
            "_Delete Layout",
        ):
            return
        self.delete_named_set(set_id)

    def _bump_generation(self) -> None:
        """Invalidate every completion that belongs to the previous world."""
        self._store.bump_generation()
        self._reconnect_summary.clear()
        if self._recovery_dialog is not None:
            self._recovery_dialog.destroy()
        if self._marked_dialog is not None:
            self._marked_dialog.destroy()

    def show_terminal_recovery(self) -> None:
        if self.window is None or self._closing:
            return
        if self._recovery_dialog is None:
            dialog = RecoveryDialog(
                self.window, self._refresh_terminal_recovery,
                self._begin_recovery, self._add_recovery_project,
            )
            self._recovery_dialog = dialog
            dialog.connect("destroy", self._on_recovery_destroyed)
            dialog.show_all()
            self._refresh_terminal_recovery()
        if self._recovery_dialog is not None:
            self._recovery_dialog.present()

    def _on_recovery_destroyed(self, dialog: RecoveryDialog) -> None:
        if self._recovery_dialog is dialog:
            self._recovery_dialog = None

    def _add_recovery_project(self) -> None:
        if self._recovery_dialog is not None:
            self._recovery_dialog.destroy()
        self.on_add_project()

    def _refresh_terminal_recovery(self) -> None:
        dialog = self._recovery_dialog
        if dialog is None:
            return
        tmux_path = self.tmux_path
        if not tmux_path:
            self._show_recovery_listing(dialog, Discovery(False, {}, "tmux is unavailable"))
            return
        dialog.set_busy(True)
        self._run_background(
            lambda: discover_recovery_sessions(tmux_path),
            self._finish_recovery_listing, dialog, self._lifecycle_generation,
        )

    def _finish_recovery_listing(self, future, dialog: RecoveryDialog, generation: int) -> bool:
        if not self._recovery_is_current(dialog, generation):
            return False
        try:
            discovery = future.result()
        except (OSError, TmuxError, TimeoutError, CancelledError) as exc:
            discovery = Discovery(False, {}, str(exc) or "tmux did not return a session listing")
        self._prune_outside_layout(discovery)
        candidates = {
            name for name in discovery.identities.keys() - self._store.owned_session_names()
            if SESSION_PATTERN.fullmatch(name) and discovery.is_live(name)
        }
        if candidates:
            self._run_file_background(
                lambda: saved_terminal_hints(self.config_path, candidates),
                self._finish_recovery_hints, dialog, discovery, generation,
            )
        else:
            self._show_recovery_listing(dialog, discovery)
        return False

    def _finish_recovery_hints(
        self, future, dialog: RecoveryDialog, discovery: Discovery, generation: int,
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
            not self._closing
            and dialog is self._recovery_dialog
            and generation == self._lifecycle_generation
        )

    def _show_recovery_listing(
        self, dialog: RecoveryDialog, discovery: Discovery, hints: dict[str, str] | None = None,
    ) -> None:
        hints = hints or {}
        rows = []
        for entry in self.state.outside_layout:
            terminal = entry.terminal
            identity = discovery.identities.get(terminal.session_name)
            live = identity is not None and discovery.is_live(terminal.session_name)
            rows.append(RecoveryRow(
                terminal.session_name, terminal.name,
                f"{entry.project_name} · {'Live' if live else 'Unverified'}",
                identity if live else None, entry.project_id,
                "" if live else "Refresh to verify that this session is still running.",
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
        context = project_path_context(self.state)
        projects = [
            (project.id, f"{project.name} · {context[project.id]}" if project.id in context else project.name)
            for project in iter_projects(self.state)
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
        dialog = self._recovery_dialog
        tmux_path, identity = self.tmux_path, row.identity
        if (
            dialog is None or not tmux_path or identity is None
            or identity.name != row.session_name or row.unavailable
        ):
            return
        if not self._begin_lifecycle("recovering a terminal"):
            return
        dialog.set_busy(True)
        self._run_background(
            lambda: verify_recovery_session(tmux_path, identity),
            self._finish_recovery, dialog, row, project_id, self._lifecycle_generation,
        )

    def _finish_recovery(
        self, future, dialog: RecoveryDialog, row: RecoveryRow, project_id: str, generation: int,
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
            self._end_lifecycle("recovering a terminal")
            if self._recovery_dialog is dialog:
                dialog.set_busy(False)
        return False

    def _save_recovered_terminal(self, dialog: RecoveryDialog, row: RecoveryRow, project_id: str) -> None:
        project = find_project(self.state, project_id)
        if project is None:
            dialogs.show_info(dialog, "Destination is unavailable", "Refresh and choose an existing project.")
            return
        entry = next(
            (item for item in self.state.outside_layout if item.terminal.session_name == row.session_name),
            None,
        )
        if row.original_project_id is not None:
            if entry is None:
                return
            original = find_project(self.state, entry.project_id)
            if original is not None and original.id != project_id:
                return
            terminal = entry.terminal
        else:
            if row.session_name in self._store.owned_session_names():
                return
            terminal = Terminal(
                row.session_name.removeprefix(SESSION_PREFIX), row.name, row.session_name,
            )
        restore = self._store.checkpoint()
        project.terminals.append(terminal)
        if entry is not None:
            self.state.outside_layout.remove(entry)
        if not self._commit(restore, project_id):
            return
        dialog.destroy()
        self._attach_terminal(project, terminal)
        self.workspace.show_terminal(project_id, terminal.id)

    def _begin_lifecycle(self, what: str) -> bool:
        """Claim the single lifecycle slot, or refuse with a visible reason."""
        if self._store.claim_operation(what):
            return True
        dialogs.show_error(
            self.window,
            "Wait for the current operation",
            f"ATerm is already {self._store.operation.replace('_', ' ')}. "
            f"It cannot {what.replace('_', ' ')} until that finishes.",
        )
        return False

    def _end_lifecycle(self, what: str | None = None) -> None:
        """Release the lifecycle slot.

        With ``what``, release only if that operation still holds it: a
        completion that runs after its world was replaced must not release a
        slot another operation has since taken (ARC-50).
        """
        self._store.release_operation(what)

    def _start_reconciliation(self) -> None:
        if not self.tmux_path:
            return
        # The generation this discovery describes. Completions are matched to
        # their start, oldest first, so a result that outlived its layout can
        # be recognised even when several discoveries overlap (ARC-50).
        generation = self._lifecycle_generation
        self._run_background(
            lambda: discover_sessions(self.tmux_path),
            self._finish_discovery,
            generation,
            self._switcher_focus_epoch,
        )

    def clear_info_bar(self) -> None:
        """Remove the degraded-state bar once the state is no longer degraded.

        The bar describes one failure; leaving it up after a later discovery
        succeeds would report a problem that no longer exists (STB-04 audit).
        """
        if self.info_bar is None:
            return
        if self.workspace_pane is not None:
            self.workspace_pane.remove(self.info_bar)
        else:
            self.info_bar.hide()
        self.info_bar = None

    def show_info_bar(self, message: str, on_retry=None) -> None:
        """Report a degraded state without blocking the window (STB-04).

        A modal dialog on a discovery timeout stops the operator working while
        the app is perfectly usable: the terminals are Unknown with Retry, and
        the same Retry is offered here, non-modally.
        """
        if self.workspace_pane is None:
            dialogs.show_error(self.window, "Could not inspect tmux sessions", message)
            return
        if self.info_bar is not None:
            self.workspace_pane.remove(self.info_bar)
            self.info_bar = None
        bar = Gtk.InfoBar()
        bar.set_message_type(Gtk.MessageType.WARNING)
        bar.set_show_close_button(True)
        label = Gtk.Label(label=message, xalign=0.0)
        label.set_line_wrap(True)
        bar.get_content_area().add(label)
        if on_retry is not None:
            bar.add_button("Retry", Gtk.ResponseType.OK)

        def respond(_bar, response):
            if response == Gtk.ResponseType.OK and on_retry is not None:
                # Do not hide on the click: the retry may fail, and a bar that
                # vanished would report a recovery that did not happen. A
                # successful discovery clears it; a failed one replaces it
                # (STB-04 audit).
                on_retry()
                return
            _bar.hide()

        bar.connect("response", respond)
        self.workspace_pane.pack_start(bar, False, False, 0)
        self.workspace_pane.reorder_child(bar, 0)
        bar.show_all()
        self.info_bar = bar

    def _finish_discovery(
        self, future, generation: int | None = None, focus_epoch: int | None = None,
    ) -> bool:
        if self._closing:
            return False
        if generation is None:
            generation = self._lifecycle_generation
        if generation != self._lifecycle_generation:
            # The layout this discovery described has been replaced; acting on
            # it would attach or mark ended terminals of a world that is gone.
            return False
        try:
            discovery = future.result()
        except Exception as exc:  # noqa: BLE001
            self.show_info_bar(
                f"Could not inspect tmux sessions: {exc}. "
                "Terminals are shown unverified; Retry when tmux responds.",
                on_retry=self._start_reconciliation,
            )
            # A timeout leaves the state unknown, not the terminals missing:
            # each configured terminal still gets a tab with a Retry, so the
            # project is not silently empty and a retry does not need a restart
            # (CRIT-03).
            self._reconcile(None, focus_epoch=focus_epoch)
            return False
        if discovery.error:
            self.show_info_bar(
                f"Could not inspect tmux sessions: {discovery.error}. "
                "Terminals are shown unverified; Retry when tmux responds.",
                on_retry=self._start_reconciliation,
            )
            self._reconcile(discovery, focus_epoch=focus_epoch)
            return False
        self._prune_outside_layout(discovery)
        if discovery.server_present:
            self._run_background(
                lambda: ensure_server_options(self.tmux_path),
                self._finish_safety,
                discovery,
                generation,
                focus_epoch,
            )
        else:
            self._reconcile(discovery, focus_epoch=focus_epoch)
        return False

    def _prune_outside_layout(self, discovery: Discovery) -> None:
        if self._lifecycle_op is not None:
            return
        retained = self._store.retained_ownership(discovery)
        if len(retained) == len(self.state.outside_layout):
            return
        try:
            save_config(self.config_path, replace(self.state, outside_layout=retained))
        except ConfigError:
            # The next verified discovery can retry this cleanup.
            return
        self.state.outside_layout = retained

    def _finish_safety(
        self, future, discovery, generation: int, focus_epoch: int | None = None,
    ) -> bool:
        if self._closing or generation != self._lifecycle_generation:
            return False
        try:
            result = future.result()
        except Exception as exc:  # noqa: BLE001
            dialogs.show_error(
                self.window,
                "Could not enforce tmux survival options",
                str(exc),
            )
            self._reconcile(discovery, focus_epoch=focus_epoch)
            return False
        if result.returncode != 0 and not is_no_server(
            result.returncode, result.stderr
        ):
            dialogs.show_error(
                self.window,
                "Could not enforce tmux survival options",
                (result.stderr or "").strip()
                or "tmux rejected the survival options.",
            )
        self._reconcile(discovery, focus_epoch=focus_epoch)
        return False

    def _reconcile(self, discovery, *, focus_epoch: int | None = None) -> None:
        """Build a tab per configured terminal; ``None`` means unverified."""
        can_select = self._switcher_allows_focus(focus_epoch)
        restored = set()
        for project in iter_projects(self.state):
            for terminal in project.terminals:
                existing = self.workspace.tab_for(project.id, terminal.id)
                tab_state = existing.state() if existing is not None else None
                try:
                    action = reconcile_action(
                        discovery,
                        terminal.session_name,
                        tab_state,
                        terminal.id in self._creating_terminals,
                    )
                    if action is not None:
                        restored.add(terminal.id)
                    if action is ReconcileAction.UNKNOWN:
                        self._show_unknown_terminal(project, terminal, select=can_select)
                    elif action is ReconcileAction.ATTACH:
                        self._attach_terminal(project, terminal, focus_epoch=focus_epoch)
                    elif action is ReconcileAction.REATTACH:
                        existing.reattach()
                    elif action is ReconcileAction.ENDED:
                        reason = _ended_session_message(discovery)
                        if existing is None:
                            self._show_ended_terminal(project, terminal, reason, select=can_select)
                        else:
                            existing.show_ended(reason)
                except Exception as exc:  # noqa: BLE001 - one tab must not block the rest
                    dialogs.show_error(
                        self.window,
                        "Could not restore terminal",
                        f"{terminal.name} ({terminal.session_name}): {exc}",
                    )
        # A normal reconciliation restores the selected workspace after
        # building tabs. A switcher opened after this job began owns that choice.
        if can_select:
            self.workspace.show_project(self.state.selected_project_id)
        # The warning goes only after a discovery that verified every session
        # and left nothing Unknown. Clearing it at the start of a successful
        # discovery told the user they had recovered while their tabs still
        # said Unknown (STB-04 audit, acodex's bar.log); a failed discovery has
        # nothing to clear and keeps its own bar.
        if discovery is not None and not discovery.error:
            self._clear_bar_if_recovered()
        self._reconnect_summary.update(restored)
        self._queue_reconnect_summary()

    def _queue_reconnect_summary(self) -> None:
        if (
            self.window is not None
            and self._reconnect_summary
            and self._reconnect_summary_source is None
        ):
            self._reconnect_summary_source = GLib.idle_add(self._announce_reconnect_summary)

    def _announce_reconnect_summary(self) -> bool:
        self._reconnect_summary_source = None
        if self._closing:
            self._reconnect_summary.clear()
            return GLib.SOURCE_REMOVE
        states = self._store.terminal_states
        counts = Counter(
            states.get(terminal_id, TerminalState.UNKNOWN)
            for terminal_id in self._reconnect_summary
            if self._store.terminal(terminal_id) is not None
        )
        if TerminalState.CONNECTING in counts:
            return GLib.SOURCE_REMOVE
        self._reconnect_summary.clear()
        if counts:
            detail = ", ".join(
                f"{counts[state]} {state_name(state).lower()}"
                for state in TerminalState if counts[state]
            )
            announce(self.window, f"Terminal reconnect. {detail}.")
        return GLib.SOURCE_REMOVE

    def _clear_bar_if_recovered(self) -> None:
        """Retire the warning only when every tab has left the Unknown state."""
        if self.info_bar is None:
            return
        for project in iter_projects(self.state):
            for terminal in project.terminals:
                tab = self.workspace.tab_for(project.id, terminal.id)
                if tab is not None and tab.state() == "unknown":
                    return
        self.clear_info_bar()

    def _show_unknown_terminal(
        self, project: Project, terminal: Terminal, *, select: bool = True,
    ) -> None:
        if self.workspace.tab_for(project.id, terminal.id) is not None:
            return
        terminal_id = terminal.id
        tab = TerminalTab(project, terminal, self.tmux_path or "")
        tab.show_unknown(
            lambda: self._with_terminal(
                terminal_id, self._check_session_state, tab, None, True
            ),
        )
        self._add_terminal_tab(project, terminal, tab, reveal=False, select=select)

    def _show_ended_terminal(
        self, project: Project, terminal: Terminal, reason: str, *, select: bool = True,
    ) -> None:
        if self.workspace.tab_for(project.id, terminal.id) is not None:
            return
        tab = TerminalTab(project, terminal, self.tmux_path or "")
        tab.show_ended(reason)
        self._add_terminal_tab(project, terminal, tab, reveal=False, select=select)

    # ---- group and project metadata ----------------------------------

    def add_group(self, name: str) -> bool:
        return self._mutate_and_save(
            lambda: add_group_metadata(self.state, name),
            self.state.selected_project_id,
        )

    def on_add_group(self) -> None:
        if self.window is None:
            return
        name = dialogs.ask_display_name(self.window, "Add Group", "Group")
        if name:
            self.add_group(name)

    def delete_group(self, group_id: str) -> bool:
        """Delete an empty group. A group holding projects is refused."""
        group = find_group(self.state, group_id)
        if group is None:
            return False
        if group.projects:
            dialogs.show_error(
                self.window,
                "Group is not empty",
                f"{group.name} still contains projects. Move or remove them "
                "before deleting the group.",
            )
            return False
        if not dialogs.confirm(
            self.window,
            f"Delete {group.name}?",
            "The group is removed from ATerm. Projects, files and sessions "
            "are not affected.",
            "_Delete Group",
        ):
            return False
        restore = self._store.checkpoint()
        self.state.groups = [g for g in self.state.groups if g.id != group_id]
        if not self._commit(restore, None):
            return False
        return True

    def rename_group(self, group_id: str, name: str) -> bool:
        def mutate():
            group = find_group(self.state, group_id)
            if group is None:
                raise KeyError(f"unknown group: {group_id}")
            group.rename(name)

        return self._mutate_and_save(mutate, self.state.selected_project_id)

    def rename_project(self, project_id: str, name: str) -> bool:
        def mutate():
            project = find_project(self.state, project_id)
            if project is None:
                raise KeyError(f"unknown project: {project_id}")
            project.rename(name)

        if not self._mutate_and_save(mutate, project_id):
            return False
        self.workspace.refresh_project_accessibility(project_id)
        return True

    def move_group(self, group_id: str, offset: int) -> bool:
        restore = self._store.checkpoint()
        if not reorder_group_metadata(self.state, group_id, offset):
            return False
        return self._commit(restore, self.state.selected_project_id)

    def move_project(self, project_id: str, offset: int) -> bool:
        restore = self._store.checkpoint()
        if not reorder_project_metadata(self.state, project_id, offset):
            return False
        return self._commit(restore, project_id)

    def move_project_to_group(self, project_id: str, group_id: str) -> bool:
        restore = self._store.checkpoint()
        try:
            move_project_metadata(self.state, project_id, group_id)
        except KeyError:
            restore()
            return False
        return self._commit(restore, project_id)

    def remove_project_entry(self, project_id: str) -> bool:
        project = find_project(self.state, project_id)
        if project is None:
            return False
        if project.terminals:
            dialogs.show_error(
                self.window,
                "Close terminals first",
                f"{project.name} still has terminal tabs. Close them before "
                "removing the project.",
            )
            return False
        if not self._confirm_dirty_viewers(project_id):
            return False
        restore = self._store.checkpoint()
        remove_project_metadata(self.state, project_id)
        if not self._commit(restore, None):
            return False
        self.workspace.remove_project(project_id)
        return True

    def _live_terminal(self, terminal: Terminal) -> tuple[Project, Terminal] | None:
        """Resolve the terminal against the current layout by ID."""
        return self._store.terminal(terminal.id)

    def _with_terminal(self, terminal_id: str, action: Callable, *args) -> None:
        live = self._store.terminal(terminal_id)
        if live is not None:
            action(*live, *args)

    def rename_terminal(
        self, project: Project, terminal: Terminal, name: str
    ) -> bool:
        live = self._live_terminal(terminal)
        if live is None:
            return False
        project, terminal = live

        if not self._mutate_and_save(terminal.rename, project.id, name):
            return False
        self.workspace.rename_terminal(project.id, terminal.id, name)
        self.workspace.refresh_grid()
        return True

    def _prompt_rename_terminal(
        self, project: Project, terminal: Terminal
    ) -> None:
        live = self._live_terminal(terminal)
        if live is None or self.window is None:
            return
        project, terminal = live
        name = dialogs.ask_display_name(
            self.window, "Rename Terminal", terminal.name
        )
        if name:
            self.rename_terminal(project, terminal, name)

    def _mutate_and_save(
        self, mutate: Callable, reselect_project_id: str | None, *args
    ) -> bool:
        restore = self._store.checkpoint()
        try:
            mutate(*args)
        except (ValueError, KeyError, TypeError) as exc:
            restore()
            dialogs.show_error(
                self.window, "Could not update project list", str(exc)
            )
            return False
        return self._commit(restore, reselect_project_id)

    def _commit(
        self, restore: Callable[[], None], reselect_project_id: str | None
    ) -> bool:
        try:
            save_config(self.config_path, self.state)
        except ConfigError as exc:
            restore()
            dialogs.show_error(
                self.window, "Could not save configuration", str(exc)
            )
            return False
        self._store.publish_layout(reselect_project_id)
        return True

    def _on_layout_change(self, reselect_project_id: str | None) -> None:
        grid_group_id = self.workspace.grid_group_id()
        if grid_group_id is not None:
            grid_group = find_group(self.state, grid_group_id)
            if grid_group is not None:
                if (
                    self.state.selected_project_id is not None
                    and find_project(self.state, self.state.selected_project_id) is None
                ):
                    self.state.selected_project_id = None
                self.navigator.load(self.state, preserve_selection=False)
                self.workspace.enter_grid(grid_group)
                self._sync_terminal_overview()
                self._sync_activity()
                return
            self.workspace.exit_grid()
        target = (
            reselect_project_id
            if reselect_project_id
            and find_project(self.state, reselect_project_id) is not None
            else None
        )
        self.state.selected_project_id = target
        self.navigator.load(self.state, preserve_selection=target is not None)
        if target is None:
            self.on_project_selected(None)
        else:
            self._sync_terminal_overview()
        self._sync_add_terminal_button()
        self._sync_activity()

    def _prompt_rename_group(self, group_id: str) -> None:
        group = find_group(self.state, group_id)
        if group is None or self.window is None:
            return
        name = dialogs.ask_display_name(self.window, "Rename Group", group.name)
        if name:
            self.rename_group(group_id, name)

    def _prompt_rename_project(self, project_id: str) -> None:
        project = find_project(self.state, project_id)
        if project is None or self.window is None:
            return
        name = dialogs.ask_display_name(
            self.window, "Rename Project", project.name
        )
        if name:
            self.rename_project(project_id, name)

    def _on_navigator_button(self, view, event) -> bool:
        if event.button not in (1, 3):
            return False
        kind, node_id = self.navigator.node_at(event.x, event.y)
        if event.button == 1:
            project_id = node_id if kind == KIND_PROJECT else None
            if project_id is not None and project_id == self.navigator.selected_project_id():
                # GTK does not emit a selection change when this row is already selected.
                self.navigator.note_pointer_selection(None)
                self.workspace.show_project(project_id)
            else:
                self.navigator.note_pointer_selection(project_id)
            return False
        if kind is None:
            return False
        self._show_navigator_menu(kind, node_id, event)
        return True

    def _on_navigator_popup(self, view: Gtk.TreeView) -> bool:
        path, _column = view.get_cursor()
        if path is None:
            return False
        kind, node_id = self.navigator.node_at_path(path)
        self._show_navigator_menu(kind, node_id, Gtk.get_current_event(), row=path)
        return True

    def _show_navigator_menu(
        self, kind: str, node_id: str, event, *, row: Gtk.TreePath | None = None
    ) -> None:
        menu = Gtk.Menu()

        def add(label, callback, unavailable=None):
            if unavailable is not None:
                # Menu grabs can suppress a tooltip on an insensitive item.
                label = f"{label} · {unavailable}"
            item = Gtk.MenuItem(label=label)
            item.set_sensitive(unavailable is None)
            item.set_tooltip_text(unavailable)
            item.connect("activate", lambda *_: callback())
            menu.append(item)
            return item

        if kind == KIND_GROUP:
            group = find_group(self.state, node_id)
            if group is None:
                return
            add(
                "Rename Group",
                lambda: self._prompt_rename_group(node_id),
            )
            add(
                "Delete Group", lambda: self.delete_group(node_id),
                "Move or remove its projects first." if group.projects else None,
            )
            add("Move Group Up", lambda: self.move_group(node_id, -1))
            add("Move Group Down", lambda: self.move_group(node_id, 1))
            add(
                "Add Project Here",
                lambda: self.on_add_project(group_id=node_id),
            )
            add("Add Group", self.on_add_group)
        elif kind == KIND_PROJECT:
            project = find_project(self.state, node_id)
            if project is None:
                return
            add(
                "Rename Project",
                lambda: self._prompt_rename_project(node_id),
            )
            add("Move Up", lambda: self.move_project(node_id, -1))
            add("Move Down", lambda: self.move_project(node_id, 1))

            current_group = None
            for group in self.state.groups:
                if any(project.id == node_id for project in group.projects):
                    current_group = group
                    break
            other_groups = [
                group
                for group in self.state.groups
                if current_group is None or group.id != current_group.id
            ]
            if other_groups:
                submenu = Gtk.Menu()
                for group in other_groups:
                    item = Gtk.MenuItem(label=group.name)
                    item.connect(
                        "activate",
                        lambda _item, gid=group.id: self.move_project_to_group(
                            node_id, gid
                        ),
                    )
                    submenu.append(item)
                move_item = Gtk.MenuItem(label="Move to Group")
                move_item.set_submenu(submenu)
                menu.append(move_item)

            add(
                "Remove Project",
                lambda: self.remove_project_entry(node_id),
                "Close its terminal tabs first." if project.terminals else None,
            )

        menu.attach_to_widget(self.navigator.view, None)
        menu.connect("selection-done", lambda widget: widget.destroy())
        menu.show_all()
        if row is None:
            menu.popup_at_pointer(event)
        else:
            view = self.navigator.view
            menu.popup_at_rect(
                view.get_bin_window(), view.get_background_area(row, None),
                Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, event,
            )

    # ---- add project --------------------------------------------------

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
            dialogs.show_error(self.window, "Cannot add project", str(exc))
            return False

        self._check_add_project(project, group_id)
        return True

    def _project_paths(self) -> tuple[tuple[str, str], ...]:
        return tuple((project.id, project.path) for project in iter_projects(self.state))

    def _check_add_project(self, project: Project, group_id: str | None) -> None:
        paths = self._project_paths()
        path = project.path
        self._run_file_background(
            lambda: _check_project_directory(path, paths),
            self._finish_add_project,
            project,
            group_id,
            paths,
            self._lifecycle_generation,
        )

    def _finish_add_project(
        self,
        future: Future[str | None],
        project: Project,
        group_id: str | None,
        paths: tuple[tuple[str, str], ...],
        generation: int,
    ) -> bool:
        if self._closing or generation != self._lifecycle_generation:
            return False
        try:
            duplicate = future.result()
        except NotADirectoryError:
            dialogs.show_error(
                self.window, "Directory unavailable",
                f"{project.path} is not an accessible directory.",
            )
            return False
        except Exception as exc:  # noqa: BLE001 - report a failed check
            dialogs.show_error(self.window, "Cannot add project", str(exc))
            return False
        if paths != self._project_paths():
            self._check_add_project(project, group_id)
            return False
        if duplicate is not None:
            for group in self.state.groups:
                for existing in group.projects:
                    if existing.id == duplicate:
                        dialogs.show_error(
                            self.window, "Project already added",
                            f"{existing.path} is already the project "
                            f"{existing.name!r} in the group {group.name!r}.",
                        )
                        return False
        self._mutate_and_save(self._insert_project, project.id, project, group_id)
        return False

    def _insert_project(self, project: Project, group_id: str | None) -> None:
        group = find_group(self.state, group_id) if group_id else None
        if group is None:
            group = (
                self.state.groups[0]
                if self.state.groups
                else add_group_metadata(self.state, "Projects")
            )
        group.projects.append(project)

    def on_add_project(self, group_id: str | None = None) -> None:
        if self.window is None:
            return
        chooser = Gtk.FileChooserNative(
            title="Add Project",
            transient_for=self.window,
            action=Gtk.FileChooserAction.SELECT_FOLDER,
            accept_label="_Add",
            cancel_label="_Cancel",
        )
        response = chooser.run()
        path = chooser.get_filename() if response == Gtk.ResponseType.ACCEPT else None
        chooser.destroy()
        if path:
            self.add_project_path(path, group_id)

    # ---- files and viewers -------------------------------------------

    def on_open_file(self, path: str) -> None:
        project_id = self.state.selected_project_id
        project = find_project(self.state, project_id) if project_id else None
        if project is None:
            return
        self._open_file_in(project, path)

    def _open_file_in(self, project: Project, path: str) -> None:
        """Open a file in a named project, regardless of the selection."""
        key = os.path.abspath(path)
        if self.workspace.tab_for_viewer(project.id, key) is not None:
            self.workspace.show_viewer(project.id, key)
            return
        pending = (project.id, key)
        if pending in self._pending_viewers:
            return
        self._pending_viewers.add(pending)
        self._run_file_background(
            lambda: read_text_snapshot(key),
            self._finish_open_file,
            project,
            key,
            self._switcher_focus_epoch,
        )

    def _finish_open_file(
        self, future, project: Project, key: str, focus_epoch: int | None = None
    ) -> bool:
        self._pending_viewers.discard((project.id, key))
        if self._closing:
            return False
        if find_project(self.state, project.id) is None:
            return False
        can_select = self._switcher_allows_focus(focus_epoch)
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
            return False

        label = os.path.basename(key) or key
        project_id = project.id
        self.workspace.add_viewer(
            project,
            key,
            tab,
            label,
            on_close=self.close_viewer,
            reveal=can_select and project.id == self.state.selected_project_id,
            select=can_select,
            on_context_menu=lambda event, anchor: self.show_viewer_menu(
                project_id, key, event, anchor=anchor
            ),
        )
        return False

    def _viewer_callbacks(self, project_id: str, key: str) -> dict:
        return {
            "on_dirty_changed": lambda dirty: self.workspace.set_viewer_dirty(
                project_id, key, dirty
            ),
            "on_save_requested": lambda: self.save_viewer(project_id, key),
            "on_save_as_requested": lambda: self.save_viewer_as(project_id, key),
        }

    def _tab_of(self, project_id: str, key: str) -> ViewerTab | None:
        tab = self.workspace.tab_for_viewer(project_id, key)
        return tab if isinstance(tab, ViewerTab) else None

    def save_viewer(self, project_id: str, key: str) -> bool:
        """Save one viewer. Returns False when the user cancelled or it failed."""
        tab = self._tab_of(project_id, key)
        if tab is None:
            return True
        try:
            tab.save()
        except SaveConflictError:
            choice = dialogs.ask_conflict(self.window, tab.path)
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

    def save_viewer_as(self, project_id: str, key: str) -> bool:
        tab = self._tab_of(project_id, key)
        if tab is None:
            return True
        path = dialogs.ask_save_path(self.window, tab.path)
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
        project = find_project(self.state, project_id)
        if project is not None:
            self.workspace.remove_viewer(project_id, key)
            self._open_file_in(project, path)
        return True

    def _show_save_error(self, title: str, error: Exception) -> None:
        detail = str(error)
        announce(self.window, f"{title}. {detail}", urgent=True)
        dialogs.show_error(self.window, title, detail)

    # ---- file-tab context menu ---------------------------------------

    # ---- exit, about --------------------------------------------------

    def on_quit(self) -> None:
        """Quit, leaving every tmux session running for the next launch."""
        if self.window is not None:
            self.window.close()

    def on_about(self) -> None:
        details = dialogs.about_details()
        dialog = Gtk.AboutDialog(transient_for=self.window, modal=True)
        dialog.set_program_name(details["program_name"])
        dialog.set_version(details["version"])
        dialog.set_comments(details["comments"])
        dialog.set_website(details["website"])
        dialog.set_license(details["license"])
        dialog.set_authors(["Essential AI Solutions LTD"])
        dialog.run()
        dialog.destroy()

    def _owned_terminals(self):
        return owned_terminals(self.state)

    def on_quit_and_close_sessions(self) -> None:
        """End every ATerm session, then quit. Nothing else is touched."""
        if self._creating or self._closing:
            # A creation worker would otherwise create a session after the
            # entries were wiped, leaving an unrecorded session behind.
            dialogs.show_error(
                self.window,
                "Cannot quit yet",
                "Wait for the current terminal operation to finish.",
            )
            return
        if not self._begin_lifecycle("closing every terminal session"):
            return
        names = session_names(self._owned_terminals())
        if not names:
            self._end_lifecycle("closing every terminal session")
            self.on_quit()
            return
        if not self.tmux_path:
            dialogs.show_error(
                self.window,
                "tmux unavailable",
                "ATerm cannot end its sessions without a working tmux.",
            )
            return
        # Hold admission from before the process query until the dialog has
        # closed: a load, a creation or a single close in that window would
        # change the very set being confirmed (STB-14).
        self._run_background(
            lambda: self._collect_session_processes(names),
            self._finish_close_all_sessions,
            names,
        )

    def _collect_session_processes(self, terminals) -> dict:
        return self.sessions.collect_session_processes(
            self.tmux_path, session_names(terminals), run=run_metadata,
        )

    def _finish_close_all_sessions(self, future, terminals, generation: int | None = None) -> bool:
        if self._closing:
            self._end_lifecycle("closing every terminal session")
            return False
        try:
            processes = future.result()
        except Exception:  # noqa: BLE001
            processes = {}
        names = session_names(terminals)
        targets = set(names)
        rows = [
            (
                group.name,
                project.name,
                terminal.name,
                processes.get(terminal.session_name),
            )
            for group in self.state.groups
            for project in group.projects
            for terminal in project.terminals
            if terminal.session_name in targets
        ]
        title, detail = dialogs.close_all_sessions_text(rows)
        if not dialogs.confirm(
            self.window, title, detail, "Close _Sessions and Quit"
        ):
            self._end_lifecycle("closing every terminal session")
            return False
        # Unsaved edits must be answered for before anything is destroyed.
        if not self._confirm_dirty_viewers():
            self._end_lifecycle("closing every terminal session")
            return False
        # The set the user confirmed must still be the set that dies: a load, a
        # creation or a close during the dialog changes it, and killing the
        # difference silently is exactly what this item exists to stop.
        confirmed = sorted(names)
        current = sorted(t.session_name for t in self._owned_terminals())
        if current != confirmed:
            dialogs.show_error(
                self.window,
                "Nothing was closed",
                "The terminal list changed while the dialog was open, so ATerm "
                "did not close anything. Try again.",
            )
            self._end_lifecycle("closing every terminal session")
            return False
        if not self.tmux_path:
            self._end_lifecycle("closing every terminal session")
            return False
        # The kills are subprocesses: run them off the GTK main thread.
        self._run_background(
            lambda: self._kill_sessions(names), self._after_kill_sessions, generation
        )
        return False

    def _kill_sessions(self, terminals) -> tuple[set, list]:
        return self.sessions.kill_sessions(
            self.tmux_path, session_names(terminals), run=run_metadata,
        )

    def _after_kill_sessions(self, future, generation: int | None = None) -> bool:
        self._end_lifecycle("closing every terminal session")
        if self._closing:
            return False
        if generation is not None and generation != self._lifecycle_generation:
            return False
        try:
            closed, failures = future.result()
        except Exception as exc:  # noqa: BLE001 - report, then leave the app up
            dialogs.show_error(
                self.window, "Could not close the sessions", str(exc)
            )
            return False
        # Only sessions that actually ended lose their entry; a session that
        # refused to die keeps one, so it is still reachable next launch.
        for group in self.state.groups:
            for project in group.projects:
                project.terminals = [
                    terminal
                    for terminal in project.terminals
                    if terminal.session_name not in closed
                ]
        self._store.index_layout()
        try:
            save_config(self.config_path, self.state)
        except ConfigError as exc:
            dialogs.show_error(self.window, "Cannot save configuration", str(exc))
        if failures:
            dialogs.show_error(
                self.window,
                "Some sessions could not be closed",
                "\n".join(failures),
            )
        self._closing = True
        self.window.destroy()
        return False

    def show_viewer_menu(
        self, project_id: str, key: str, event, *, anchor: Gtk.Widget | None = None
    ) -> None:
        """Open one file tab's menu from its tab or the pointer."""
        tab = self._tab_of(project_id, key)
        project = find_project(self.state, project_id)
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
        menu.attach_to_widget(self.window, None)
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
                lambda _item, action_id=action.id: self.run_viewer_action(
                    project_id, key, action_id
                ),
            )
            menu.append(item)
        menu.show_all()
        if anchor is None:
            menu.popup_at_pointer(event)
        else:
            menu.popup_at_widget(anchor, Gdk.Gravity.SOUTH_WEST, Gdk.Gravity.NORTH_WEST, event)

    def run_viewer_action(
        self, project_id: str, key: str, action_id: str
    ) -> bool:
        """Run one file-tab menu action. False when it was refused or failed."""
        tab = self._tab_of(project_id, key)
        project = find_project(self.state, project_id)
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
            return self.save_viewer(project_id, key)
        elif action_id == tabmenu.SAVE_AS:
            return self.save_viewer_as(project_id, key)
        elif action_id == tabmenu.RELOAD:
            tab.reload()
        elif action_id == tabmenu.DISCARD_RELOAD:
            if dialogs.confirm(
                self.window,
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
            self.open_terminal_at(filepaths.directory(path))
        elif action_id == tabmenu.FILE_INFO:
            self._show_file_info(project, tab)
        elif action_id == tabmenu.LINE_NUMBERS:
            tab.set_show_line_numbers(not tab.show_line_numbers())
        elif action_id == tabmenu.CLOSE_TAB:
            return self.close_viewer(project, key)
        elif action_id == tabmenu.CLOSE_OTHERS:
            self.close_other_viewers(project_id, key)
        return True

    def _launch_uri(self, uri: str, what: str) -> None:
        try:
            Gio.AppInfo.launch_default_for_uri(uri, None)
        except GLib.Error as exc:
            dialogs.show_error(self.window, f"Could not open {what}", exc.message)

    def _show_file_info(self, project: Project, tab) -> None:
        path = tab.path
        try:
            info = os.stat(path)
        except OSError as exc:
            dialogs.show_error(
                self.window,
                "File unavailable",
                f"{path}: {exc.strerror or exc}",
            )
            return
        is_link = os.path.islink(path)
        dialogs.show_info(
            self.window,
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

    def close_other_viewers(self, project_id: str, key: str) -> None:
        """Close the project's other file tabs, keeping this one."""
        others = [
            (other_project, other_key)
            for other_project, other_key, _tab in list(self.workspace.viewer_entries())
            if other_project == project_id and other_key != key
        ]
        for other_project, other_key in others:
            project = find_project(self.state, other_project)
            if project is None:
                continue
            if not self.close_viewer(project, other_key):
                break

    def _confirm_dirty_viewers(self, project_id: str | None = None) -> bool:
        """Ask about every unsaved viewer. True means it is fine to proceed."""
        for viewer_project, key, tab in list(self.workspace.viewer_entries()):
            if project_id is not None and viewer_project != project_id:
                continue
            if not isinstance(tab, ViewerTab) or not tab.is_dirty():
                continue
            choice = dialogs.ask_save_changes(
                self.window, os.path.basename(tab.path) or tab.path
            )
            if choice == "cancel":
                return False
            if choice == "save" and not self.save_viewer(viewer_project, key):
                return False
        return True

    def _on_window_delete(self, *_args) -> bool:
        return not self._confirm_dirty_viewers()

    def close_viewer(self, project: Project, key: str) -> bool:
        """Close a viewer tab. False means the user cancelled or a save failed."""
        tab = self._tab_of(project.id, key)
        if tab is not None and tab.is_dirty():
            choice = dialogs.ask_save_changes(
                self.window, os.path.basename(tab.path) or tab.path
            )
            if choice == "cancel":
                return False
            if choice == "save" and not self.save_viewer(project.id, key):
                return False
        self.workspace.remove_viewer(project.id, key)
        return True

    # ---- add terminal -------------------------------------------------

    def on_add_terminal(self) -> None:
        self._create_terminal_tab(None)

    def open_terminal_at(self, directory: str) -> None:
        """Create a terminal whose shell starts in ``directory``."""
        if not os.path.isdir(directory):
            dialogs.show_error(
                self.window,
                "Directory unavailable",
                f"{directory} is not an accessible directory.",
            )
            return
        self._create_terminal_tab(directory)

    def _create_terminal_tab(self, directory: str | None) -> None:
        if self._creating or self.window is None:
            return
        if self.workspace.grid_active():
            # No project is the target of a grid view; the button is disabled,
            # and this guards the keyboard and any programmatic caller (STB-05).
            self._sync_add_terminal_button()
            return
        if not self._begin_lifecycle("creating a terminal"):
            return
        project_id = self.state.selected_project_id
        project = find_project(self.state, project_id) if project_id else None
        if project is None:
            self._end_lifecycle("creating a terminal")
            return
        if not os.path.isdir(project.path):
            dialogs.show_error(
                self.window,
                "Project directory unavailable",
                f"{project.path} is not an accessible directory.",
            )
            self._end_lifecycle("creating a terminal")
            return
        if not self.tmux_path:
            dialogs.show_error(
                self.window,
                "tmux unavailable",
                "ATerm could not resolve a working tmux executable.",
            )
            self._end_lifecycle("creating a terminal")
            return

        name = next_terminal_name(project)
        self._creating = True
        self._sync_add_terminal_button()

        # Persist the identity on this thread, before any worker exists.
        project_id = project.id
        project_identity = id(project)
        try:
            terminal = register_terminal(
                project,
                name,
                save=lambda: save_config(self.config_path, self.state),
                still_valid=lambda: id(find_project(self.state, project_id))
                == project_identity,
            )
        except Exception as exc:  # noqa: BLE001
            self._creating = False
            self._sync_add_terminal_button()
            dialogs.show_error(self.window, "Could not create terminal", str(exc))
            self._end_lifecycle("creating a terminal")
            return

        self._store.index_layout()

        terminal_id = terminal.id
        session_name = terminal.session_name
        target_directory = directory or project.path

        def work():
            self.sessions.create(
                self.tmux_path,
                session_name,
                target_directory,
                run=run_metadata,
                command=create_session_command,
                presence=server_presence,
                scope_available=systemd_run_available,
            )
            return terminal_id

        self._creating_terminals.add(terminal.id)
        self._run_background(
            work,
            self._finish_terminal_creation,
            project,
            terminal,
            self._lifecycle_generation,
            self._switcher_focus_epoch,
        )

    def _finish_terminal_creation(
        self, future, project: Project, terminal=None, generation: int | None = None,
        focus_epoch: int | None = None,
    ) -> bool:
        self._end_lifecycle("creating a terminal")
        self._creating = False
        if terminal is not None:
            self._creating_terminals.discard(terminal.id)
        # The control is re-synced first: any return below must not leave "+"
        # disabled with the "Creating a terminal…" tooltip behind (ARC-50 audit).
        self._sync_add_terminal_button()

        if generation is not None and generation != self._lifecycle_generation:
            # The layout this creation belonged to has been replaced; attaching,
            # deleting or reporting on it would touch a world that is gone.
            return False
        if self._closing:
            return False
        try:
            outcome = future.result()
        except Exception as exc:  # noqa: BLE001 - report every creation failure
            outcome = exc

        if isinstance(outcome, (Terminal, str)):
            terminal_id = outcome.id if isinstance(outcome, Terminal) else outcome
            live = self._store.terminal(terminal_id)
            if live is not None:
                self._attach_terminal(*live, focus_epoch=focus_epoch)
        else:
            # An exception is not proof the session is absent: new-session may
            # have timed out after the server accepted it, or tmux may have
            # been unreachable. Ask the server exactly, in the worker, and
            # decide on the answer (STB-07). The identity was persisted before
            # the attempt, so a definite failure has to remove it here.
            live = self._live_terminal(terminal) if terminal is not None else None
            if live is None:
                self.navigator.load(self.state)
                dialogs.show_error(
                    self.window, "Could not create terminal", str(outcome)
                )
                return False
            project, terminal = live
            if isinstance(outcome, TerminalDiscardedError):
                # The session is gone for a reason ATerm established itself, so
                # no probe is needed and none could help it: ending the last
                # session stops the server and "no server running" reads as
                # unknown (SEC-11 audit, acodex's sole-measured.log).
                self._forget_terminal(project, terminal)
                dialogs.show_error(
                    self.window, "Could not create terminal", str(outcome)
                )
                return False
            if isinstance(outcome, TerminalKeptError):
                # The session exists and could not be ended, so removing the
                # record would leave it live and untracked (SEC-11).
                self._keep_terminal_as_unknown(project, terminal)
                dialogs.show_error(
                    self.window, "Could not create terminal", str(outcome)
                )
                return False
            if not self.tmux_path:
                self._keep_terminal_as_unknown(project, terminal)
                dialogs.show_error(
                    self.window,
                    "Could not create terminal",
                    f"{outcome}\n\ntmux is unavailable, so ATerm cannot check "
                    "whether the session exists. The terminal is kept as "
                    "unverified; use Retry on its tab.",
                )
                return False
            argv = has_session_argv(self.tmux_path, terminal.session_name)
            self._run_background(
                lambda: run_metadata(argv),
                self._finish_creation_check,
                project,
                terminal,
                outcome,
                focus_epoch,
            )
        return False

    def _finish_creation_check(
        self, future, project: Project, terminal: Terminal, failure,
        focus_epoch: int | None = None,
    ) -> bool:
        """Classify a failed creation by asking the server, then act on it."""
        if self._closing:
            return False
        live = self._live_terminal(terminal)
        if live is None:
            return False
        project, terminal = live
        try:
            result = future.result()
        except Exception:  # noqa: BLE001 - a failed probe decides nothing
            result = None
        verdict = classify_session_probe(result)
        if verdict == "present":
            # The session exists: attach to it. Nothing is removed or killed.
            self._attach_terminal(project, terminal, focus_epoch=focus_epoch)
            return False
        if verdict == "missing":
            self._forget_terminal(project, terminal)
        else:
            self._keep_terminal_as_unknown(project, terminal)
        dialogs.show_error(self.window, "Could not create terminal", str(failure))
        return False

    def _forget_terminal(self, project: Project, terminal: Terminal) -> None:
        """Remove a terminal whose session the server confirmed is absent."""
        if terminal in project.terminals:
            project.terminals.remove(terminal)
            self._store.index_layout()
            self._store.terminal_states.pop(terminal.id, None)
            try:
                save_config(self.config_path, self.state)
            except ConfigError as exc:
                dialogs.show_error(
                    self.window, "Cannot save configuration", str(exc)
                )
        self.navigator.load(self.state)
        self._sync_terminal_overview()

    def _keep_terminal_as_unknown(
        self, project: Project, terminal: Terminal
    ) -> None:
        """Keep the record and show the tab as unverified, with a Retry."""
        self._show_unknown_terminal(project, terminal)
        self.navigator.load(self.state)

    def _add_terminal_tab(
        self, project: Project, terminal: Terminal, tab: TerminalTab, *,
        reveal: bool, select: bool = True,
    ) -> None:
        terminal_id = terminal.id
        tab.on_exit = lambda code: self._with_terminal(
            terminal_id, self._on_terminal_exit, code, tab
        )
        tab.on_state_changed = lambda state: self._store.set_terminal_state(
            terminal_id, state
        )
        tab.history_submit = lambda argv: self.runner.submit(argv, timeout=0.75)
        self.workspace.add_terminal(
            project,
            terminal,
            tab,
            on_close=self.close_terminal,
            on_rename=self._prompt_rename_terminal,
            on_context_menu=lambda event: self._show_terminal_menu(terminal_id, event),
            reveal=reveal and self._terminal_switcher is None,
            select=select and self._terminal_switcher is None,
        )
        tab_state = tab.state()
        state = TerminalState.CONNECTING if tab_state == "terminal" else TerminalState(tab_state)
        if self._store.terminal_states.get(terminal_id) == state:
            self.workspace.set_terminal_state(project.id, terminal_id, state)
        self._store.set_terminal_state(terminal_id, state)
        if terminal.monitor_activity:
            self._set_activity_observer(project.id, terminal.id, tab, True)
            self._queue_activity_refresh()

    def _on_terminal_state(self, terminal_id: str, state: TerminalState) -> None:
        if self._terminal_switcher is not None:
            self._terminal_switcher.update_state(terminal_id, state)
        live = self._store.terminal(terminal_id)
        if live is not None:
            self.workspace.set_terminal_state(live[0].id, terminal_id, state)
            self._sync_terminal_overview()
        if terminal_id in self._observations:
            self._queue_activity_refresh()

    def _sync_terminal_overview(self) -> None:
        self._queue_reconnect_summary()
        visible_states = self._store.terminal_states
        summaries = {}
        any_marked = False
        for group in self.state.groups:
            group_counts = Counter()
            marked_count = 0
            for project in group.projects:
                counts = Counter(
                    state for terminal in project.terminals
                    if (state := visible_states.get(terminal.id)) is not None
                )
                group_counts.update(counts)
                marked_count += sum(terminal.marked for terminal in project.terminals)
                if status := terminal_status_summary(counts):
                    summaries[KIND_PROJECT, project.id] = status
            status = terminal_status_summary(group_counts)
            if marked_count:
                any_marked = True
                marks = f"{marked_count} Marked"
                status = f"{marks}\n{status}" if status else marks
            if status:
                summaries[KIND_GROUP, group.id] = status
        self.navigator.set_terminal_summaries(summaries)
        if self._jump_marked_item is not None:
            self._jump_marked_item.set_sensitive(any_marked)
        self._sync_marked_list()
        if not isinstance(self.window, Gtk.Window):
            return
        selected = self.state.selected_project_id
        project = find_project(self.state, selected) if selected is not None else None
        title = WINDOW_TITLE
        if project is not None:
            title = f"{project.name} - {title}"
            if status := summaries.get((KIND_PROJECT, project.id)):
                title += f" · {status}"
        if title != self.window.get_title():
            self.window.set_title(title)

    def _attach_terminal(
        self, project: Project, terminal: Terminal, *, focus_epoch: int | None = None
    ) -> None:
        if self.workspace.tab_for(project.id, terminal.id) is not None:
            return
        terminal_id = terminal.id
        tab = TerminalTab(project, terminal, self.tmux_path or "")
        tab.on_spawn_failed = lambda error: self._with_terminal(
            terminal_id, self._on_attach_failed, tab, error
        )
        selected = project.id == self.state.selected_project_id
        can_select = self._switcher_allows_focus(focus_epoch)
        self._add_terminal_tab(
            project, terminal, tab, reveal=selected and can_select, select=can_select
        )
        tab.attach()
        if not can_select:
            return
        if self.workspace.grid_active():
            # The grid is the page on screen; focusing a tab it does not show
            # would leave the keyboard nowhere (STB-02).
            self.workspace.focus_grid_available(tab)
        elif selected:
            tab.grab_focus()

    def _on_attach_failed(self, project, terminal, tab, error) -> None:
        if self._closing:
            return
        live = self._live_terminal(terminal)
        if live is None:
            return
        project, terminal = live
        if self.workspace.tab_for(project.id, terminal.id) is not tab:
            return
        self._activity_attachment_ended(terminal.id)
        # Query the real state before claiming anything about the process.
        self._check_session_state(
            project,
            terminal,
            tab,
            f"Could not attach to the session ({error})",
        )
        dialogs.show_error(
            self.window,
            "Could not attach terminal",
            f"tmux could not attach to {terminal.session_name}.\n\n{error}",
        )

    def _on_terminal_exit(
        self, project: Project, terminal: Terminal, code: int, source_tab=None
    ) -> None:
        if self._closing:
            return
        tab = self.workspace.tab_for(project.id, terminal.id)
        if tab is None or (source_tab is not None and tab is not source_tab):
            return
        self._activity_attachment_ended(terminal.id)
        note = None
        if code != 0:
            detail = f"exit {code}" if code > 0 else f"signal {-code}"
            note = f"Attachment client exited ({detail})"
        self._check_session_state(project, terminal, tab, note)

    def _activity_attachment_ended(self, terminal_id: str) -> None:
        observation = self._observations.get(terminal_id)
        if observation is not None:
            observation.detach()
            self._queue_activity_refresh()

    def _check_session_state(
        self,
        project: Project,
        terminal: Terminal,
        tab,
        note: str | None,
        retry: bool = False,
    ) -> None:
        """Query the session with pane_dead awareness before claiming a state."""
        terminal_id = terminal.id
        if self._closing or not self.tmux_path:
            tab.show_unknown(
                lambda: self._with_terminal(terminal_id, self._reattach, tab),
                "Session state could not be verified. The session may still be running.",
            )
            return
        if self.workspace.tab_for(project.id, terminal.id) is not tab:
            return
        self._run_background(
            lambda: discover_sessions(self.tmux_path),
            self._finish_state_check,
            project,
            terminal,
            tab,
            note,
            retry,
        )

    def _finish_state_check(
        self, future, project: Project, terminal: Terminal, tab, note, retry=False
    ) -> bool:
        if self._closing:
            return False
        if self.workspace.tab_for(project.id, terminal.id) is not tab:
            return False
        terminal_id = terminal.id

        def reattach() -> None:
            self._with_terminal(terminal_id, self._reattach, tab)
        try:
            discovery = future.result()
        except Exception as exc:  # noqa: BLE001
            tab.show_unknown(
                reattach,
                f"Session state could not be verified ({exc}).",
            )
            return False
        live = discovery.is_live(terminal.session_name)
        if discovery.error or (
            not live and not discovery.definitely_ended(terminal.session_name)
        ):
            tab.show_unknown(
                reattach,
                "Session state could not be verified. The session may still be running.",
            )
            return False
        if live:
            if retry:
                # Retry means "try again", not "show me a button to try again":
                # the probe proved tmux answers, so attach now (STB-04 audit).
                self._reattach(project, terminal, tab)
            else:
                # A client that exited while the session lives is Detached: the
                # session is running, and one click brings it back.
                message = f"{note}. The session is still running." if note else None
                tab.show_detached(
                    reattach,
                    message=message,
                )
        else:
            tab.show_ended(_ended_session_message(discovery, note))
        if terminal.id in self._observations:
            self._queue_activity_refresh()
        self._clear_bar_if_recovered()
        return False

    def _reattach(self, project: Project, terminal: Terminal, tab) -> None:
        if self._closing or not self.tmux_path:
            return
        if self.workspace.tab_for(project.id, terminal.id) is not tab:
            return
        tab.reattach()

    # ---- close terminal ----------------------------------------------

    def refresh_grid(self) -> None:
        """Keep a visible group grid in step with the open terminals."""
        self.workspace.refresh_grid()

    def close_terminal(self, project: Project, terminal: Terminal) -> None:
        if not self._begin_lifecycle("closing a terminal"):
            return
        generation = self._lifecycle_generation
        live_terminal = self._live_terminal(terminal)
        if live_terminal is None:
            self._end_lifecycle("closing a terminal")
            return
        project, terminal = live_terminal
        tab = self.workspace.tab_for(project.id, terminal.id)
        session_name = terminal.session_name
        if tab is not None and tab.state() == "ended" and self.tmux_path:
            # The tab says End, which is a report, not proof: ask the server
            # before deleting the record (STB-17).
            self._run_background(
                lambda: run_metadata(
                    has_session_argv(self.tmux_path, session_name)
                ),
                self._finish_ended_close,
                project,
                terminal,
                generation,
                self._switcher_focus_epoch,
            )
            return
        live = not (tab is not None and tab.state() == "ended")
        if not live or not self.tmux_path:
            self._confirm_and_close(project, terminal, live, [], tab, generation)
            return
        self._run_background(
            lambda: self._query_processes(session_name),
            self._finish_process_query,
            project,
            terminal,
            live,
            tab,
            generation,
        )

    def _query_many_processes(self, session_names) -> dict[str, list[str]]:
        """Processes per session, from one ps snapshot. Runs in a worker.

        The load dialog needs a line per hidden terminal; asking the process
        table once and the pane list per session keeps that to one snapshot
        however many terminals are hidden.
        """
        if not self.tmux_path or not session_names:
            return {}
        table_result = run_metadata(process_table_argv())
        if table_result.returncode != 0:
            return {name: [] for name in session_names}
        table = parse_process_table(table_result.stdout)
        found: dict[str, list[str]] = {}
        for name in session_names:
            panes = run_metadata(list_panes_argv(self.tmux_path, name))
            if panes.returncode != 0:
                found[name] = []
                continue
            commands: list[str] = []
            for pid in parse_pane_pids(panes.stdout):
                commands.extend(descendant_commands(pid, table))
            found[name] = sorted(set(commands))
        return found

    def _query_processes(self, session_name: str) -> list[str]:
        """Return the pane shell and descendant process commands."""
        if not self.tmux_path:
            return []
        panes = run_metadata(list_panes_argv(self.tmux_path, session_name))
        if panes.returncode != 0:
            return []
        pids = parse_pane_pids(panes.stdout)
        if not pids:
            return []
        table_result = run_metadata(process_table_argv())
        if table_result.returncode != 0:
            return []
        table = parse_process_table(table_result.stdout)
        commands: list[str] = []
        for pid in pids:
            commands.extend(descendant_commands(pid, table))
        return sorted(set(commands))

    def _finish_ended_close(
        self, future, project, terminal, generation: int | None = None,
        focus_epoch: int | None = None,
    ) -> bool:
        """An Ended tab is re-checked: alive means attach, gone means remove."""
        # close_terminal claimed the slot before the re-check. Every path that
        # ends here releases it; only the hand-on to the confirmation keeps it,
        # because the confirmation and the kill own it from there (ARC-50).
        held = "closing a terminal"
        if self._closing:
            self._end_lifecycle(held)
            return False
        live_terminal = self._live_terminal(terminal)
        if live_terminal is None:
            self._end_lifecycle(held)
            return False
        project, terminal = live_terminal
        try:
            result = future.result()
        except Exception:  # noqa: BLE001 - unresolved is not gone
            # A timeout or an exec failure says nothing about whether the
            # session exists. Deleting on that guess would claim an Ended
            # session we never confirmed; keep the record and the tab and let
            # the operator try again (STB-17).
            dialogs.show_error(
                self.window,
                "Could not check the session",
                "ATerm could not tell whether this session still exists, so the "
                "terminal was kept. Try again.",
            )
            self._end_lifecycle(held)
            return False
        if result.returncode == 0:
            self.workspace.remove_terminal(
                project.id, terminal.id, reveal=self._switcher_allows_focus(focus_epoch)
            )
            self._attach_terminal(project, terminal, focus_epoch=focus_epoch)
            self._end_lifecycle(held)
            return False
        tab = self.workspace.tab_for(project.id, terminal.id)
        # The generation the close started under still governs the removal:
        # a layout that was replaced in the meantime must not lose a record
        # to a check that described the world before it (ARC-50).
        if generation is not None and generation != self._lifecycle_generation:
            self._end_lifecycle(held)
            return False
        self._confirm_and_close(project, terminal, False, [], tab, generation)
        return False

    def _finish_process_query(
        self, future, project: Project, terminal: Terminal, live: bool, tab,
        generation: int | None = None,
    ) -> bool:
        # The token is handed on to the confirmation, which holds it through
        # the kill; only the paths that end here release it (ARC-50).
        held = "closing a terminal"
        if self._closing:
            self._end_lifecycle(held)
            return False
        live_terminal = self._live_terminal(terminal)
        if live_terminal is None:
            self._end_lifecycle(held)
            return False
        project, terminal = live_terminal
        if tab is not None and self.workspace.tab_for(
            project.id, terminal.id
        ) is not tab:
            self._end_lifecycle(held)
            return False
        try:
            processes = future.result()
        except Exception:  # noqa: BLE001 - a process list is best effort
            processes = []
        self._confirm_and_close(project, terminal, live, processes, tab, generation)
        return False

    def _confirm_and_close(
        self, project: Project, terminal: Terminal, live: bool, processes, tab,
        generation: int | None = None,
    ) -> None:
        # The slot stays held through the confirmation and the kill, so a load
        # or a creation cannot start while the session is being terminated.
        # Every path that reaches no kill releases it here; the kill's
        # completion releases it in _finish_close (ARC-50).
        held = "closing a terminal"
        if self._closing:
            self._end_lifecycle(held)
            return
        live_terminal = self._live_terminal(terminal)
        if live_terminal is None:
            self._end_lifecycle(held)
            return
        project, terminal = live_terminal
        if tab is not None and self.workspace.tab_for(
            project.id, terminal.id
        ) is not tab:
            self._end_lifecycle(held)
            return
        if not dialogs.confirm_close(
            self.window,
            terminal.name,
            terminal.session_name,
            processes,
            live=live,
        ):
            self._end_lifecycle(held)
            return
        if not live:
            self._remove_terminal_and_persist(project, terminal)
            self._end_lifecycle(held)
            return
        if not self.tmux_path:
            dialogs.show_error(
                self.window,
                "tmux unavailable",
                "ATerm cannot terminate this session without tmux.",
            )
            self._end_lifecycle(held)
            return
        session_name = terminal.session_name
        tmux_path = self.tmux_path
        self._run_background(
            lambda: kill_exact(tmux_path, session_name, run=run_metadata),
            self._finish_close,
            project,
            terminal,
            generation,
        )

    def _finish_close(
        self, future, project: Project, terminal: Terminal, generation: int | None = None
    ) -> bool:
        self._end_lifecycle("closing a terminal")
        if self._closing:
            return False
        if generation is not None and generation != self._lifecycle_generation:
            # The layout was replaced while this close was in flight; the
            # terminal it names belongs to a world that no longer exists.
            return False
        live_terminal = self._live_terminal(terminal)
        if live_terminal is None:
            return False
        project, terminal = live_terminal
        try:
            result = future.result()
        except Exception as exc:  # noqa: BLE001
            dialogs.show_error(self.window, "Could not close terminal", str(exc))
            return False
        if result.returncode != 0 and not session_gone(
            result.returncode, result.stderr
        ):
            dialogs.show_error(
                self.window,
                "Could not close terminal",
                (result.stderr or "").strip()
                or "tmux did not terminate the session.",
            )
            return False

        # A missing session is already gone; removing the tab is truthful.
        self._remove_terminal_and_persist(project, terminal)
        return False

    def _remove_terminal_and_persist(
        self, project: Project, terminal: Terminal
    ) -> None:
        self.workspace.remove_terminal(project.id, terminal.id)
        self.refresh_grid()
        live_terminal = self._live_terminal(terminal)
        if live_terminal is not None:
            project, terminal = live_terminal
            if terminal in project.terminals:
                project.terminals.remove(terminal)
                self._store.index_layout()
                self._store.terminal_states.pop(terminal.id, None)
        self._sync_terminal_overview()
        try:
            save_config(self.config_path, self.state)
        except ConfigError as exc:
            dialogs.show_error(
                self.window,
                "Terminal removed, but configuration was not saved",
                str(exc),
            )

    # ---- background helper -------------------------------------------

    def _run_background(self, function, on_done, *args) -> None:
        self._submit(self.runner, function, on_done, *args)

    def _run_file_background(self, function, on_done, *args) -> None:
        """File reads and scans; never the pool tmux control work uses."""
        self._submit(self.file_runner, function, on_done, *args)

    @staticmethod
    def _submit(runner, function, on_done, *args) -> None:
        future = runner.submit_callable(function)
        future.add_done_callback(
            lambda completed: GLib.idle_add(on_done, completed, *args)
        )


def create_application(tmux_path: str | None = None) -> AtermApplication:
    return AtermApplication(tmux_path)


def _section_title(text: str) -> Gtk.Label:
    """A small heading above a panel."""
    label = Gtk.Label()
    label.set_markup(f"<b>{GLib.markup_escape_text(text)}</b>")
    label.set_xalign(0.0)
    label.set_margin_start(8)
    label.set_margin_top(6)
    label.set_margin_bottom(2)
    return label


def _split_evenly(paned: Gtk.Paned) -> None:
    """Give both children half the height the first time it is allocated."""
    done = {"value": False}

    def on_allocate(widget, allocation) -> None:
        if done["value"] or allocation.height < 120:
            return
        done["value"] = True
        widget.set_position(max(1, allocation.height // 2))

    paned.connect("size-allocate", on_allocate)


def build_menu_bar(app: AtermApplication) -> Gtk.MenuBar:
    """Build the File, View, and Help menus."""
    bar = Gtk.MenuBar()

    def item(label, callback):
        entry = Gtk.MenuItem(label=label)
        entry.connect("activate", lambda *_: callback())
        return entry

    file_item = Gtk.MenuItem(label="File")
    file_menu = Gtk.Menu()
    file_item.set_submenu(file_menu)

    save_item = item("Save Layout As…", app.on_save_set)
    file_menu.append(save_item)

    load_item = Gtk.MenuItem(label="Load Layout")
    load_menu = Gtk.Menu()
    load_item.set_submenu(load_menu)
    file_menu.append(load_item)

    delete_item = Gtk.MenuItem(label="Delete Layout…")
    delete_menu = Gtk.Menu()
    delete_item.set_submenu(delete_menu)
    file_menu.append(delete_item)

    def rebuild_session_menus(*_args):
        for menu in (load_menu, delete_menu):
            for child in list(menu.get_children()):
                menu.remove(child)
        try:
            saved = list_sets(app.config_path)
        except Exception:  # noqa: BLE001 - a broken set must not break the menu
            saved = []
        if not saved:
            for menu in (load_menu, delete_menu):
                empty = Gtk.MenuItem(label="No saved layouts")
                empty.set_sensitive(False)
                menu.append(empty)
        else:
            for saved_set in saved:
                if saved_set.unreadable:
                    # It is listed so the user can see it exists and is broken,
                    # and can still delete it; loading it could only fail (STB-09).
                    broken = item(f"{saved_set.name} (unreadable)", lambda: None)
                    broken.set_sensitive(False)
                    broken.set_tooltip_text(
                        "This layout file could not be read, so it cannot be "
                        "loaded. Delete it to clear the entry."
                    )
                    load_menu.append(broken)
                else:
                    load_menu.append(
                        item(
                            saved_set.name,
                            lambda set_id=saved_set.id, name=saved_set.name: app.on_load_set(
                                set_id, name
                            ),
                        )
                    )
                delete_menu.append(
                    item(
                        saved_set.name,
                        lambda set_id=saved_set.id, name=saved_set.name: app.on_delete_set(
                            set_id, name
                        ),
                    )
                )
        for menu in (load_menu, delete_menu):
            menu.show_all()

    file_item.connect("activate", rebuild_session_menus)
    rebuild_session_menus()

    file_menu.append(Gtk.SeparatorMenuItem())
    file_menu.append(item("Quit (sessions keep running)", app.on_quit))
    file_menu.append(
        item("Quit and Close All Sessions…", app.on_quit_and_close_sessions)
    )
    bar.append(file_item)

    view_item = Gtk.MenuItem(label="View")
    view_menu = Gtk.Menu()
    view_item.set_submenu(view_menu)
    switcher = Gtk.MenuItem(label="Go to Terminal…")
    switcher.set_action_name("app.go-to-terminal")
    view_menu.append(switcher)
    view_menu.append(item("Activity Dashboard", app.show_activity_dashboard))
    view_menu.append(item("Recover Terminals", app.show_terminal_recovery))
    view_menu.append(item("Marked Terminals", app.show_marked_terminals))
    app._jump_marked_item = item("Jump to Next Marked Terminal", app.jump_to_next_marked_terminal)
    app._jump_marked_item.set_sensitive(app._store.next_marked_terminal(None) is not None)
    view_menu.append(app._jump_marked_item)
    bar.append(view_item)

    help_item = Gtk.MenuItem(label="Help")
    help_menu = Gtk.Menu()
    help_item.set_submenu(help_menu)
    help_menu.append(item("About ATerm", app.on_about))
    bar.append(help_item)
    bar.show_all()
    return bar


def _route_terminal_f10(window: Gtk.Window, event: Gdk.EventKey) -> bool:
    """Deliver F10 before GTK applies its menu-bar accelerator."""
    if event.keyval != Gdk.KEY_F10 or not isinstance(window.get_focus(), Vte.Terminal):
        return False
    window.propagate_key_event(event)
    return True


def build_window(app: AtermApplication) -> Gtk.ApplicationWindow:
    """Build the single primary window: navigator | files, and the workspace."""
    window = Gtk.ApplicationWindow(application=app, title=WINDOW_TITLE)
    window.set_default_size(DEFAULT_WIDTH, DEFAULT_HEIGHT)
    window.connect("key-press-event", _route_terminal_f10)

    navigator_pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    navigator_pane.set_size_request(-1, 220)
    navigator_title = _section_title("PROJECTS")
    focused_title = "<b>PROJECTS</b> · Keyboard focus"
    plain_title = navigator_title.get_label()
    navigator_title.set_markup(focused_title)
    navigator_title.show()
    width, _ = navigator_title.get_preferred_width()
    navigator_title.set_size_request(width, -1)
    navigator_title.set_markup(plain_title)

    def update_navigator_title(view, _property) -> None:
        navigator_title.set_markup(focused_title if view.has_focus() else plain_title)

    app.navigator.view.connect("notify::has-focus", update_navigator_title)
    navigator_pane.pack_start(navigator_title, False, False, 0)
    navigator_toolbar = Gtk.Box(
        orientation=Gtk.Orientation.HORIZONTAL, spacing=4
    )
    app.add_group_button = Gtk.Button(label="Add Group")
    app.add_group_button.connect("clicked", lambda *_: app.on_add_group())
    app.add_project_button = Gtk.Button(label="Add Project")
    app.add_project_button.connect("clicked", lambda *_: app.on_add_project())
    navigator_toolbar.pack_start(app.add_group_button, False, False, 0)
    navigator_toolbar.pack_start(app.add_project_button, False, False, 0)
    # Saved sessions live in the File menu now, not as a toolbar button.
    navigator_pane.pack_start(navigator_toolbar, False, False, 0)
    navigator_pane.pack_start(app.navigator, True, True, 0)
    app.navigator.view.connect(
        "button-press-event", app._on_navigator_button
    )
    app.navigator.view.connect("popup-menu", app._on_navigator_popup)

    left = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
    # The compositor can resize the window after the initial even split.
    # Let both panes grow so GTK retains the divider's proportion.
    left.pack1(navigator_pane, True, False)

    file_pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    file_pane.pack_start(_section_title("FILES"), False, False, 0)
    file_toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    app.refresh_files_button = Gtk.Button(label="Refresh Files")
    app.refresh_files_button.set_tooltip_text(
        "Re-read the selected project's directory"
    )
    app.refresh_files_button.set_sensitive(False)
    app.refresh_files_button.connect(
        "clicked", lambda *_: app.refresh_file_tree()
    )
    file_toolbar.pack_start(app.refresh_files_button, False, False, 0)
    file_pane.pack_start(file_toolbar, False, False, 0)
    file_pane.pack_start(app.file_tree, True, True, 0)
    left.pack2(file_pane, True, True)
    _split_evenly(left)

    workspace_pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    app.workspace_pane = workspace_pane
    toolbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
    app.add_terminal_button = Gtk.Button(label="+")
    app.add_terminal_button.set_sensitive(False)
    app.add_terminal_button.connect("clicked", lambda *_: app.on_add_terminal())
    # A tooltip on an insensitive GtkButton is not shown in GTK 3, and the
    # button is insensitive by design in a grid. The tooltip lives on a
    # sensitive wrapper so the reason is readable (C-04).
    app.add_terminal_wrapper = Gtk.EventBox()
    app.add_terminal_wrapper.set_visible_window(False)
    app.add_terminal_wrapper.add(app.add_terminal_button)
    toolbar.pack_start(app.add_terminal_wrapper, False, False, 4)
    workspace_pane.pack_start(toolbar, False, False, 0)
    workspace_pane.pack_start(app.workspace, True, True, 0)

    outer = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
    outer.pack1(left, False, False)
    outer.pack2(workspace_pane, True, True)

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    app.menu_bar = build_menu_bar(app)
    root.pack_start(app.menu_bar, False, False, 0)
    root.pack_start(outer, True, True, 0)
    window.add(root)
    return window


def main(argv: list[str] | None = None) -> int:
    status = run_checks()
    if not status.ok:
        return report_failures(status.failures)
    application = create_application(status.tmux_path)
    return application.run(argv if argv is not None else sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
