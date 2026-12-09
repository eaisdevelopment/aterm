"""GTK application for ATerm.

The GUI owns presentation and attachment clients. It contains no session
shutdown logic: closing or killing it must leave the dedicated tmux server and
all sessions running.
"""

from __future__ import annotations

import os
import sys
from collections import Counter, deque
from concurrent.futures import Future
from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango, Vte  # noqa: E402

from aterm import __version__, dialogs  # noqa: E402
from aterm import icons  # noqa: E402
from aterm.management_actions import ManagementActions  # noqa: E402
from aterm.tmux_preferences import creation_history_limit  # noqa: E402
from aterm.accessibility import announce  # noqa: E402
from aterm.activity_controller import ActivityController  # noqa: E402
from aterm.all_terminals import AllTerminals  # noqa: E402
from aterm.background_work import BackgroundWork  # noqa: E402
from aterm.bulk_session_close import BulkSessionClose  # noqa: E402
from aterm.config import (  # noqa: E402
    resolve_config_path,
    save_config,
    secure_config_directory,
)
from aterm.deps import report_failures, run_checks  # noqa: E402
from aterm.files import FileTree  # noqa: E402
from aterm.layout_editor import LayoutEditor  # noqa: E402
from aterm.interface_controls import InterfaceTextSize  # noqa: E402
from aterm.interface_preferences import preferences_path  # noqa: E402
from aterm.layouts_controller import LayoutsController  # noqa: E402
from aterm.session_files_controller import SessionFilesController  # noqa: E402
from aterm.marked import MarksController  # noqa: E402
from aterm.model import (  # noqa: E402
    AppState,
    Project,
    Terminal,
    find_group,
    find_project,
    find_terminal,
    iter_projects,
)
from aterm.resource_view import ResourceView  # noqa: E402
from aterm.supervisor_panel import SupervisorPanel, protect_panel_focus  # noqa: E402
from aterm.telemetry_registration import RegistrationPublisher  # noqa: E402
from aterm.navigator import (  # noqa: E402
    KIND_GROUP,
    KIND_PROJECT,
    Navigator,
)
from aterm.recovery_controller import RecoveryController  # noqa: E402
from aterm.session_reconciliation import SessionReconciliation  # noqa: E402
from aterm.sessions import (  # noqa: E402
    SessionService,
)
from aterm.startup_recovery import recover_startup_config  # noqa: E402
from aterm.state import StateStore, TerminalState  # noqa: E402
from aterm.terminal import TerminalTab  # noqa: E402
from aterm.terminal_attachment import TerminalAttachment  # noqa: E402
from aterm.terminal_close import TerminalClose  # noqa: E402
from aterm.terminal_creation import TerminalCreation  # noqa: E402
from aterm.terminal_overview import TerminalOverview  # noqa: E402
from aterm.terminal_status import state_name  # noqa: E402
from aterm.terminal_switcher import SwitcherController  # noqa: E402
from aterm.tmux import (  # noqa: E402
    AsyncRunner,
    Discovery,
)
from aterm.version import runtime_version  # noqa: E402
from aterm.update_controller import UpdateController  # noqa: E402
from aterm.update_restart import schedule_restart  # noqa: E402
from aterm.viewer_controller import ViewerController  # noqa: E402
from aterm.window_geometry import WindowGeometryTracker  # noqa: E402
from aterm.workspace import Workspace  # noqa: E402
from aterm.workspace_state import (  # noqa: E402
    TabOrder, WorkspaceTabs, load_workspace_tabs, save_workspace_tabs, workspace_tabs_path,
)
from aterm.workspace_recovery import WorkspaceRecovery  # noqa: E402

APP_ID = "io.github.aterm.Aterm"
WINDOW_TITLE = "ATerm"
DEFAULT_WIDTH = 1440
DEFAULT_HEIGHT = 700
CONFIG_RECOVERY_URL = "https://github.com/eaisdevelopment/aterm#recovering-a-damaged-configjson-by-hand"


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
        self.sessions = SessionService()
        self.work = BackgroundWork(self.sessions.runner)
        self.interface_text = InterfaceTextSize(preferences_path(self.config_path), self.work.submit_file)
        self._telemetry_publisher: RegistrationPublisher | None = None
        self._telemetry_heartbeat: int | None = None
        self._about_version: Future | None = None
        self._restoring_files: dict[str, deque[str]] = {}
        self._restoring_order: WorkspaceTabs = {}
        self._workspace_started = False
        self.navigator = Navigator(
            self.on_project_selected, on_show_grid=self.show_group_grid,
            on_set_order=lambda mode: self.layout_editor.set_project_order(mode),
            on_place_project=lambda *args, **kwargs: self.layout_editor.place_project(*args, **kwargs),
        )
        self.workspace = Workspace(
            on_add_project=lambda: self.on_add_project(),
            on_tab_order_changed=self._on_tab_order_changed,
            on_metadata_changed=lambda: self.workspace_recovery.capture(),
            on_tab_reveal=lambda: self.all_terminals.close(restore_focus=False),
        )
        self.all_terminals = AllTerminals(
            self._store, self.workspace, self.navigator,
            open_recovery=self.show_terminal_recovery,
            on_visibility=self._sync_add_terminal_button,
        )
        self.switcher = SwitcherController(
            self._store, self.workspace, self.navigator,
            window=lambda: self.window, closing=lambda: self._closing,
        )
        switcher_action = Gio.SimpleAction.new("go-to-terminal", None)
        switcher_action.connect("activate", lambda *_: self.switcher.show())
        self.add_action(switcher_action)
        self.set_accels_for_action("app.go-to-terminal", ["<Primary><Shift>P"])
        self.overview = TerminalOverview(
            self._store, self.workspace, self.navigator,
            window=lambda: self.window, window_title=WINDOW_TITLE,
            on_refreshed=self._overview_refreshed,
        )
        self.marks = MarksController(
            self._store, self.workspace, self.navigator,
            persist=self._persist_configuration,
            window=lambda: self.window,
            closing=lambda: self._closing,
            refresh_overview=self.overview.refresh,
        )
        self.workspace.set_on_grid_exit(self._sync_add_terminal_button)
        self.workspace.set_on_reset(self._bump_generation)
        self.viewers = ViewerController(
            self.workspace,
            state=lambda: self.state,
            window=lambda: self.window,
            submit=self.work.submit_file,
            open_terminal_at=self.open_terminal_at,
            is_closing=lambda: self._closing,
        )
        self.layout_editor = LayoutEditor(
            self._store,
            self.workspace,
            self.viewers,
            persist=self._persist_configuration,
            window=lambda: self.window,
            closing=lambda: self._closing,
            submit=self.work.submit_file,
        )
        self.activity = ActivityController(
            self._store,
            self.workspace,
            self.navigator,
            self.layout_editor,
            window=lambda: self.window,
            closing=lambda: self._closing,
            tmux_path=lambda: self.tmux_path,
            submit=lambda *args: self.work.submit_session(*args),
        )
        self.attachment = TerminalAttachment(
            self._store,
            self.workspace,
            tmux_path=lambda: self.tmux_path,
            window=lambda: self.window,
            closing=lambda: self._closing,
            submit=lambda *args: self.work.submit_session(*args),
            add_tab=self._add_terminal_tab,
            attachment_ended=self.activity.attachment_ended,
            state_verified=self._after_attachment_check,
        )
        self.terminal_creation = TerminalCreation(
            self._store,
            self.sessions,
            persist=self._persist_configuration,
            tmux_path=lambda: self.tmux_path,
            submit=lambda *args: self.work.submit_session(*args),
            closing=lambda: self._closing,
            begin=self._begin_lifecycle,
            error=lambda title, detail: dialogs.show_error(self.window, title, detail),
            attach=lambda *live, **focus: self.attachment.attach(*live, **focus),
            show_unknown=lambda *live, **focus: self.attachment.show_unknown(*live, **focus),
            refresh_layout=self._refresh_after_creation,
            sync_control=self._sync_add_terminal_button,
            focus_epoch=lambda: self.workspace.focus_epoch,
            history_limit=lambda: creation_history_limit(self.config_path),
        )
        self.terminal_close = TerminalClose(
            self._store,
            self.workspace,
            persist=self._persist_configuration,
            window=lambda: self.window,
            tmux_path=lambda: self.tmux_path,
            closing=lambda: self._closing,
            begin=self._begin_lifecycle,
            attach=lambda *live, **focus: self.attachment.attach(*live, **focus),
            refresh_overview=self.overview.refresh,
            submit=lambda *args: self.work.submit_session(*args),
        )
        self.bulk_session_close = BulkSessionClose(
            self._store,
            self.sessions,
            persist=self._persist_configuration,
            window=lambda: self.window,
            tmux_path=lambda: self.tmux_path,
            creation_busy=lambda: self.terminal_creation.busy,
            closing=lambda: self._closing,
            begin=self._begin_lifecycle,
            confirm_dirty=lambda: self.viewers.confirm_dirty(),
            quit=lambda: self.on_quit(),
            destroy=self._destroy_after_session_close,
            submit=lambda *args: self.work.submit_session(*args),
        )
        self.recovery = RecoveryController(
            self._store,
            self.workspace,
            window=lambda: None if self._closing else self.window,
            config_path=lambda: self.config_path,
            tmux_path=lambda: self.tmux_path,
            submit_session=lambda *args: self.work.submit_session(*args),
            submit_file=lambda *args: self.work.submit_file(*args),
            mutate_and_save=self.layout_editor.mutate_and_save,
            begin=self._begin_lifecycle,
            attach=lambda project, terminal: self.attachment.attach(project, terminal),
            add_project=lambda: self.on_add_project(),
            persist=self._persist_configuration,
        )
        self.reconciliation = SessionReconciliation(
            self._store,
            self.workspace,
            tmux_path=lambda: self.tmux_path,
            submit=lambda *args: self.work.submit_session(*args),
            closing=lambda: self._closing,
            creation_pending=lambda terminal_id: self.terminal_creation.is_pending(terminal_id),
            warning=lambda message, retry: self.show_info_bar(message, on_retry=retry),
            error=lambda title, detail: dialogs.show_error(self.window, title, detail),
            attach=lambda *live, **focus: self.attachment.attach(*live, **focus),
            show_unknown=lambda *live, **focus: self.attachment.show_unknown(*live, **focus),
            show_ended=lambda *live, **focus: self.attachment.show_ended(*live, **focus),
            completed=self._after_reconciliation,
            verified=self.recovery.prune,
        )
        self.layouts = LayoutsController(
            self._store,
            self.workspace,
            self.viewers,
            config_path=lambda: self.config_path,
            window=lambda: self.window,
            busy=lambda: self.terminal_creation.busy or self._closing,
            closing=lambda: self._closing,
            begin_lifecycle=self._begin_lifecycle,
            end_lifecycle=self._store.release_operation,
            submit=lambda *args: self.work.submit_session(*args),
            tmux_path=lambda: self.tmux_path,
            install_layout=self._install_saved_layout,
            persist=self._persist_configuration,
        )
        self.file_tree = FileTree(
            self.viewers.open_file, submit=self.work.file_runner.submit_callable
        )
        self.add_project_button: Gtk.Button | None = None
        self.add_group_button: Gtk.Button | None = None
        self.add_terminal_button: Gtk.Button | None = None
        self.workspace_pane: Gtk.Box | None = None
        self.info_bar: Gtk.InfoBar | None = None
        self.refresh_files_button: Gtk.Button | None = None
        self._reconnect_summary: set[str] = set()
        self._reconnect_summary_source: int | None = None
        self._closing = False
        self._opening_config = False
        self.restart_target: Path | None = None
        self.updates = UpdateController(
            self.work.submit_file, closing=lambda: self._closing,
            restart=self.on_restart_updated,
        )
        self.right_panel: Gtk.Paned | None = None
        self.supervisor = SupervisorPanel(
            self._store, self._persist_configuration,
            self.work.submit_session, lambda: self.tmux_path, lambda: self._closing,
            history_submit=self.runner.submit,
            history_limit=lambda: creation_history_limit(self.config_path),
        )
        self.resources = ResourceView(
            self.work.submit_file, lambda: self.tmux_path, self._resource_owners,
            self.navigator.set_resource_badges,
        )
        self.management_window = None
        self._backup_bar = None
        self.workspace_recovery = WorkspaceRecovery(
            self._store, config_path=lambda: self.config_path,
            state_tabs=self._snapshot_workspace_tabs, window=lambda: self.window,
            submit_file=self.work.submit_file, submit_session=self.work.submit_session,
            tmux_path=lambda: self.tmux_path, notice=self._workspace_backup_notice,
        )
        self.session_files = SessionFilesController(
            self._store, self.workspace, self.viewers,
            config_path=lambda: self.config_path, window=lambda: self.window,
            closing=lambda: self._closing, begin=self._begin_lifecycle,
            submit_file=self.work.submit_file, inspect_sessions=self.workspace_recovery.inspect_sessions,
            state_tabs=self._snapshot_workspace_tabs, persist=self._persist_configuration,
            install=self._install_session_document, notice=self.show_info_bar,
        )
        self.management_actions = ManagementActions(
            self._store, self.workspace, attachment=self.attachment,
            close_terminal=self.terminal_close.start, config_path=lambda: self.config_path,
            owners=lambda: {name: label for name, (_, label) in self._resource_owners().items()},
            begin=self._begin_lifecycle, closing=lambda: self._closing,
            submit_file=self.work.submit_file, submit_session=self.work.submit_session,
            tmux_path=lambda: self.tmux_path, after_server=self._after_managed_server,
        )

    def _persist_configuration(self, state: AppState) -> None:
        """Notify backup storage only after the configuration write succeeds."""
        save_config(self.config_path, state)
        self.workspace_recovery.capture(state)

    def _workspace_backup_notice(self, detail: str | None) -> None:
        if detail is None:
            if self._backup_bar is not None and self.info_bar is self._backup_bar:
                self.info_bar.destroy()
                self.info_bar = None
            self._backup_bar = None
        elif self.window is not None and not self._closing:
            self.show_info_bar(f"Automatic workspace backup failed: {detail}",
                               on_retry=lambda: self.workspace_recovery.capture(force=True))
            self._backup_bar = self.info_bar

    def show_management(self) -> None:
        """Open management on demand; startup never enumerates extra sessions."""
        if self.window is None or self._closing:
            return
        if self.management_window is None:
            from aterm.management_view import ManagementWindow
            dialog = ManagementWindow(
                self.window, submit=self.work.submit_session,
                tmux_path=lambda: self.tmux_path,
                owners=lambda: {name: label for name, (_, label) in self._resource_owners().items()},
                generation=lambda: self._store.generation,
                open_terminal=self._open_managed_terminal,
                recover=self.show_terminal_recovery,
                events=lambda: tuple(self.resources._sampler.events),
                actions=self.management_actions,
            )
            self.management_window = dialog
            dialog.connect("destroy", lambda *_: setattr(self, "management_window", None))
            dialog.show_all()
        self.management_window.present()

    def _open_managed_terminal(self, session_name: str) -> None:
        for project in iter_projects(self.state):
            for terminal in project.terminals:
                if terminal.session_name == session_name:
                    self.navigator.select_project(project.id)
                    self.workspace.show_terminal(project.id, terminal.id)
                    return
        self.show_terminal_recovery()

    def _after_managed_server(self) -> None:
        """Re-observe old tabs and ownership after the explicit server action finishes."""
        for project in iter_projects(self.state):
            for terminal in project.terminals:
                tab = self.workspace.tab_for(project.id, terminal.id)
                if tab is not None:
                    self.attachment.check(terminal.id, tab)
        self.reconciliation.start()

    def _resource_owners(self) -> dict[str, tuple[str, str]]:
        """Copy current layout labels for a read-only worker's attribution."""
        owners = {
            terminal.session_name: (project.id, f"{project.name} / {terminal.name}")
            for project in iter_projects(self.state) for terminal in project.terminals
        }
        owners.update({entry.terminal.session_name: (
            entry.project_id, f"{entry.project_name} / {entry.terminal.name}",
        ) for entry in self.state.outside_layout})
        return owners

    @property
    def runner(self) -> AsyncRunner:
        return self.sessions.runner

    @property
    def state(self) -> AppState:
        return self._store.layout

    @state.setter
    def state(self, layout: AppState) -> None:
        self._store.replace_layout(layout)

    # ---- lifecycle -----------------------------------------------------

    def do_activate(self) -> None:  # noqa: N802 - GTK vfunc name
        if self.window is None:
            if self._opening_config:
                return
            self._closing = False
            self._opening_config = True
            try:
                state = recover_startup_config(
                    self.config_path, help_url=CONFIG_RECOVERY_URL, work=self.work
                )
            finally:
                self._opening_config = False
            if state is None:
                self.quit()
                return
            self.state = state
            secure_config_directory(self.config_path.parent)
            icons.apply_default_icon()
            self.window = build_window(self)
            self.window.connect("destroy", self._on_window_destroyed)
            WindowGeometryTracker(self.window, self.config_path)
            self.interface_text.start()
            self.window.show_all()
            self.window.set_sensitive(False)
            document = self.workspace_recovery.prepare_startup()
            if document is None or self.window is None:
                if self.window is not None:
                    self.window.destroy()
                self.quit()
                return
            self.state = document.layout
            self.window.set_sensitive(True)
            self.navigator.load(self.state)
            self.activity.refresh()
            self.reconciliation.start()
            self.window.show_all()
            GLib.idle_add(self.resources.start)
            GLib.idle_add(self.supervisor.restore)
            self._start_telemetry_registration()
            self._restore_open_files(document.tabs)
            self.workspace_recovery.start()
            GLib.idle_add(self.updates.start)
        self.window.present()

    def _start_telemetry_registration(self) -> None:
        """Publish GUI heartbeat identity on workers through optional private storage."""
        runtime = os.environ.get("ATERM_TELEMETRY_RUNTIME") or os.environ.get("XDG_RUNTIME_DIR")
        publisher = RegistrationPublisher(
            Path(runtime) if runtime else None, self.work.file_runner.submit_callable, __version__,
        )
        self._telemetry_publisher = publisher
        publisher.publish()

        def heartbeat() -> bool:
            if self.window is None or self._closing:
                self._telemetry_heartbeat = None
                return GLib.SOURCE_REMOVE
            publisher.publish()
            return GLib.SOURCE_CONTINUE

        self._telemetry_heartbeat = GLib.timeout_add_seconds(5, heartbeat)

    def _restore_open_files(self, saved: WorkspaceTabs | None = None) -> None:
        self._workspace_started = True
        if saved is None:
            saved = load_workspace_tabs(workspace_tabs_path(self.config_path))
        for project in iter_projects(self.state):
            order = saved.get(project.id, [])
            if not order:
                continue
            terminals = [terminal.id for terminal in project.terminals]
            self._restoring_order[project.id] = _order_with_current_terminals(order, terminals)
            self.workspace.apply_tab_order(project.id, self._restoring_order[project.id])
            paths = deque(value for kind, value in order if kind == "file")
            if paths:
                self._restoring_files[project.id] = paths
                self._restore_next_file(project.id)

    def _restore_next_file(self, project_id: str) -> None:
        paths = self._restoring_files[project_id]
        project = find_project(self.state, project_id)
        if project is None:
            del self._restoring_files[project_id]
            return

        def restored() -> None:
            if self._restoring_files.get(project_id) is not paths:
                return
            paths.popleft()
            if paths:
                self._restore_next_file(project_id)
            else:
                del self._restoring_files[project_id]
                self._apply_restored_tab_order(project_id)

        self.viewers.open_in_project(project, paths[0], restored=restored)

    def _apply_restored_tab_order(self, project_id: str) -> None:
        if order := self._restoring_order.get(project_id):
            self.workspace.apply_tab_order(project_id, order)

    def _on_tab_order_changed(self, project_id: str) -> None:
        project = find_project(self.state, project_id)
        if project is None:
            return
        self._restoring_order.pop(project_id, None)
        order = self.workspace.tab_order(project_id)
        terminal_ids = [value for kind, value in order if kind == "terminal"]
        if not self.layout_editor.reorder_terminals(project_id, terminal_ids):
            current = [terminal.id for terminal in project.terminals]
            self.workspace.apply_tab_order(project_id, _order_with_current_terminals(order, current))

    def _snapshot_workspace_tabs(self) -> WorkspaceTabs:
        tabs: WorkspaceTabs = {}
        for project in iter_projects(self.state):
            order = self.workspace.tab_order(project.id)
            present = set(order)
            expected = [("terminal", terminal.id) for terminal in project.terminals]
            expected.extend(("file", path) for path in self._restoring_files.get(project.id, ()))
            missing = [ref for ref in expected if ref not in present]
            if missing and (saved := self._restoring_order.get(project.id)):
                active = order + missing
                all_refs = set(active)
                recorded = set(saved)
                order = [ref for ref in saved if ref in all_refs]
                order.extend(ref for ref in active if ref not in recorded)
            else:
                order.extend(missing)
            if order:
                tabs[project.id] = order
        return tabs

    def _close_with_workspace_snapshot(self) -> None:
        if self.window is None or self._closing:
            return
        self.workspace_recovery.capture()
        self._closing = True
        if not self._workspace_started:
            self._destroy_for_quit()
            return
        path = workspace_tabs_path(self.config_path)
        tabs = self._snapshot_workspace_tabs()
        self.window.set_sensitive(False)
        self.work.submit_file(lambda: save_workspace_tabs(path, tabs), self._finish_window_close)

    def _finish_window_close(self, future: Future[None]) -> bool:
        if self.window is not None:
            try:
                future.result()
            except OSError as exc:
                dialogs.show_error(self.window, "Could not remember open file tabs", str(exc))
                if self.restart_target is not None:
                    self.restart_target = None
                    self._closing = False
                    self.window.set_sensitive(True)
                    return GLib.SOURCE_REMOVE
            self.workspace_recovery.flush(self._finish_workspace_backup_close)
        return GLib.SOURCE_REMOVE

    def _finish_workspace_backup_close(self, error: str | None) -> None:
        if self.window is None:
            return
        if error is not None:
            dialogs.show_error(self.window, "Could not update the workspace backup", error)
        self._destroy_for_quit()

    def _destroy_for_quit(self) -> None:
        if self.restart_target is not None:
            try:
                schedule_restart(self.restart_target)
            except OSError as exc:
                self.restart_target = None
                self._closing = False
                self.window.set_sensitive(True)
                dialogs.show_error(self.window, "Could not restart ATerm", str(exc))
                return
        self.window.destroy()

    def _on_window_close_requested(self, *_args) -> bool:
        if not self._closing and self.viewers.confirm_dirty():
            self._close_with_workspace_snapshot()
        return True

    def _on_window_destroyed(self, *_args) -> None:
        self._closing = True
        self.workspace_recovery.close()
        self.resources.close()
        self.supervisor.close()
        self.updates.close()
        if self._telemetry_heartbeat is not None:
            GLib.source_remove(self._telemetry_heartbeat)
            self._telemetry_heartbeat = None
        if self._telemetry_publisher is not None:
            self._telemetry_publisher.close()
            self._telemetry_publisher = None
        self.activity.shutdown()
        # No tmux kill here: sessions belong to tmux.
        # GTK will destroy the VTE widgets and SIGKILL their attach clients;
        # disconnect first so that teardown is not reported as a session exit.
        for tab in self.workspace.tabs():
            tab.disconnect_handlers()
        self.window = None
        self.work.close()

    def do_command_line(self, command_line) -> int:  # noqa: N802 - GTK vfunc name
        self.activate()
        return 0

    # ---- project selection --------------------------------------------

    def show_group_grid(self, group_id: str) -> None:
        """Show every terminal of a group tiled side by side."""
        group = find_group(self.state, group_id)
        if group is None:
            return
        self.all_terminals.close(restore_focus=False)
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
        if self.all_terminals.active:
            button.set_sensitive(False)
            button.set_label("+")
            self._set_add_terminal_tooltip("Return to a project to add a terminal.")
            return
        if self.terminal_creation.busy:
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
            from aterm.ui_style import role
            role(label, "value")
            label.set_ellipsize(Pango.EllipsizeMode.END)
        self._set_add_terminal_tooltip(f"New terminal in {project.name}")

    def on_project_selected(
        self, project_id: str | None, focus_terminal: bool = True
    ) -> None:
        """Show a project. ``focus_terminal`` is false for keyboard browsing."""
        # Showing a project leaves the grid on its own: the workspace restores
        # the terminals it was holding (UX-01).
        self.state.selected_project_id = project_id
        self.workspace_recovery.capture()
        self.overview.refresh()
        self._sync_add_terminal_button()
        if self.refresh_files_button is not None:
            self.refresh_files_button.set_sensitive(project_id is not None)
        if project_id is None:
            self.file_tree.set_root(None)
            self.workspace.show_project(None)
            return
        project = find_project(self.state, project_id)
        if project is not None:
            self.file_tree.set_root(project.path, project.id)
            self.workspace.ensure_project(project)
        else:
            self.file_tree.set_root(None)
        self.workspace.show_project(project_id, focus=focus_terminal)

    def refresh_file_tree(self) -> None:
        """Re-read the selected project's root without switching projects."""
        project_id = self.state.selected_project_id
        project = find_project(self.state, project_id) if project_id else None
        if project is not None:
            self.file_tree.set_root(project.path, project.id)

    def _show_terminal_menu(self, terminal_id: str, event) -> None:
        live = find_terminal(self.state, terminal_id)
        if live is None:
            return
        menu = Gtk.Menu()
        rename = Gtk.MenuItem(label="Rename Terminal…")

        def rename_clicked_terminal(_item) -> None:
            target = find_terminal(self.state, terminal_id)
            if target is not None:
                self._prompt_rename_terminal(*target)

        rename.connect("activate", rename_clicked_terminal)
        menu.append(rename)
        project_id = live[0].id
        tab = self.workspace.tab_for(project_id, terminal_id)
        find = Gtk.MenuItem(label="Find in Terminal History…")
        find.set_sensitive(isinstance(tab, TerminalTab) and tab.can_find_history())

        def find_in_clicked_terminal(_item) -> None:
            if (
                isinstance(tab, TerminalTab) and tab.can_find_history()
                and self.workspace.tab_for(project_id, terminal_id) is tab
                and self.workspace.show_terminal(project_id, terminal_id)
            ):
                tab.open_history_find()

        find.connect("activate", find_in_clicked_terminal)
        menu.append(find)
        menu.append(Gtk.SeparatorMenuItem())
        monitor = Gtk.CheckMenuItem(label="Monitor activity")
        monitor.set_active(live[1].monitor_activity)
        monitor.connect(
            "toggled", lambda item: self.activity.set_terminal_monitor(terminal_id, item.get_active())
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
            lambda item: self.activity.set_terminal_slave_driver(terminal_id, item.get_active()),
        )
        menu.append(slave_driver)
        menu.append(self.marks.create_mark_item(terminal_id, live[1].marked))
        from aterm.ui_style import style_menu
        style_menu(menu, self.window)
        menu.show_all()
        menu.popup_at_pointer(event)

    def _install_saved_layout(self, state: AppState, *, selected_project_id: str | None = None) -> None:
        """Apply the saved state and reconcile its existing tmux sessions."""
        self.all_terminals.close(restore_focus=False)
        self.activity.reset_layout()
        self.state = state
        self.state.selected_project_id = selected_project_id
        self.navigator.load(self.state, preserve_selection=False)
        self.activity.refresh()
        self.on_project_selected(selected_project_id)
        # Reconciliation attaches live sessions and marks missing ones ended.
        # It never creates a replacement session.
        self.reconciliation.start()

    def _install_session_document(self, document) -> None:
        """Install only a validated, durably persisted document after the dirty guard."""
        self._install_saved_layout(document.layout, selected_project_id=document.layout.selected_project_id)
        self._restore_open_files(document.tabs)
        self.workspace_recovery.capture()

    def _bump_generation(self) -> None:
        """Invalidate every completion that belongs to the previous world."""
        self._store.bump_generation()
        self._restoring_files.clear()
        self._restoring_order.clear()
        self._reconnect_summary.clear()
        self.recovery.dismiss()
        self.marks.dismiss()

    def show_terminal_recovery(self) -> None:
        self.recovery.show()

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
        from aterm.ui_style import style_notice
        style_notice(bar)
        self.workspace_pane.reorder_child(bar, 0)
        bar.show_all()
        self.info_bar = bar

    def _after_reconciliation(
        self, discovery: Discovery | None, restored: set[str], *, focus_epoch: int | None = None,
    ) -> None:
        # Restoring tabs across projects must leave the selected project visible.
        if self.workspace.allows_automatic_focus(focus_epoch):
            self.workspace.show_project(self.state.selected_project_id)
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

    # ---- group and project metadata ----------------------------------

    def on_add_group(self) -> None:
        if self.window is None:
            return
        name = dialogs.ask_display_name(self.window, "Add Group", "Group")
        if name:
            self.layout_editor.add_group(name)

    def rename_project(self, project_id: str, name: str) -> bool:
        if not self.layout_editor.rename_project(project_id, name):
            return False
        self.workspace.refresh_project_accessibility(project_id)
        return True

    def _live_terminal(self, terminal: Terminal) -> tuple[Project, Terminal] | None:
        """Resolve the terminal against the current layout by ID."""
        return self._store.terminal(terminal.id)

    def rename_terminal(
        self, project: Project, terminal: Terminal, name: str
    ) -> bool:
        return self.layout_editor.rename_terminal(terminal.id, name)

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
                self.overview.refresh()
                self.activity.refresh()
                self.workspace_recovery.capture()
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
            self.overview.refresh()
        self._sync_add_terminal_button()
        self.activity.refresh()
        self.workspace_recovery.capture()

    def _prompt_rename_group(self, group_id: str) -> None:
        group = find_group(self.state, group_id)
        if group is None or self.window is None:
            return
        name = dialogs.ask_display_name(self.window, "Rename Group", group.name)
        if name:
            self.layout_editor.rename_group(group_id, name)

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
            if project_id is not None:
                self.all_terminals.close(restore_focus=False)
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

    def _on_navigator_row_activated(
        self, _view: Gtk.TreeView, path: Gtk.TreePath, _column: Gtk.TreeViewColumn,
    ) -> None:
        kind, _node_id = self.navigator.node_at_path(path)
        if kind == KIND_PROJECT:
            self.all_terminals.close(restore_focus=False)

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
                "Delete Group", lambda: self.layout_editor.delete_group(node_id),
                "Move or remove its projects first." if group.projects else None,
            )
            add(
                "Move Group Up", lambda: self.layout_editor.move_group(node_id, -1),
                "First group." if self.state.groups[0].id == node_id else None,
            )
            add(
                "Move Group Down", lambda: self.layout_editor.move_group(node_id, 1),
                "Last group." if self.state.groups[-1].id == node_id else None,
            )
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
            group = None
            for candidate_group in self.state.groups:
                if any(candidate.id == node_id for candidate in candidate_group.projects):
                    group = candidate_group
                    break
            if group is None:
                return
            alphabetical = ("Choose Manual order from the Projects heading."
                            if self.state.project_order == "alphabetical" else None)
            add("Move Up", lambda: self.layout_editor.move_project(node_id, -1),
                alphabetical or ("First project." if group.projects[0].id == node_id else None))
            add("Move Down", lambda: self.layout_editor.move_project(node_id, 1),
                alphabetical or ("Last project." if group.projects[-1].id == node_id else None))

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
                        lambda _item, gid=group.id: self.layout_editor.move_project_to_group(
                            node_id, gid
                        ),
                    )
                    submenu.append(item)
                move_item = Gtk.MenuItem(label="Move to Group")
                move_item.set_submenu(submenu)
                menu.append(move_item)

            add(
                "Remove Project",
                lambda: self.layout_editor.remove_project_entry(node_id),
                "Close its terminal tabs first." if project.terminals else None,
            )

        menu.attach_to_widget(self.navigator.view, None)
        menu.connect("selection-done", lambda widget: widget.destroy())
        from aterm.ui_style import style_menu
        style_menu(menu, self.window)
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

    def add_project_path(self, path: str, group_id: str | None = None) -> bool:
        return self.layout_editor.add_project_path(path, group_id)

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

    # ---- exit, about --------------------------------------------------

    def on_quit(self) -> None:
        """Quit, leaving every tmux session running for the next launch."""
        if self.window is not None:
            self.window.close()

    def on_restart_updated(self, root: Path) -> None:
        """Use normal dirty-file and workspace persistence gates, leaving tmux alive."""
        if self.window is None or self._closing or not self.viewers.confirm_dirty():
            return
        self.restart_target = root
        self._close_with_workspace_snapshot()

    def on_about(self) -> None:
        details = dialogs.about_details()
        dialog = Gtk.AboutDialog(transient_for=self.window, modal=True)
        dialog.set_program_name(details["program_name"])
        dialog.set_version(details["version"])
        dialog.set_comments(details["comments"])
        dialog.set_website(details["website"])
        dialog.set_license(details["license"])
        dialog.set_authors(["Essential AI Solutions LTD"])
        icons.apply_about_logo(dialog)
        if self._about_version is None:
            self._about_version = self.work.file_runner.submit_callable(runtime_version)

        dialog_open = True

        def show_version(result: Future) -> bool:
            if dialog_open and not result.cancelled():
                dialog.set_version(result.result())
            return GLib.SOURCE_REMOVE

        self._about_version.add_done_callback(
            lambda completed: GLib.idle_add(show_version, completed)
        )
        try:
            from aterm.ui_style import run_dialog
            run_dialog(dialog)
        finally:
            dialog_open = False
            dialog.destroy()

    def on_quit_and_close_sessions(self) -> None:
        self.bulk_session_close.start()

    def _destroy_after_session_close(self) -> None:
        self._close_with_workspace_snapshot()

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
        if self.window is None:
            return
        if self.workspace.grid_active():
            # The grid has no project target (STB-05).
            self._sync_add_terminal_button()
            return
        self.terminal_creation.start(directory)

    def _refresh_after_creation(self) -> None:
        self.navigator.load(self.state)
        self.overview.refresh()

    def _add_terminal_tab(
        self, project: Project, terminal: Terminal, tab: TerminalTab, *,
        reveal: bool, select: bool = True,
    ) -> None:
        terminal_id = terminal.id
        tab.history_submit = lambda argv: self.runner.submit(argv, timeout=0.75)
        self.workspace.add_terminal(
            project,
            terminal,
            tab,
            on_close=self.close_terminal,
            on_rename=self._prompt_rename_terminal,
            on_context_menu=lambda event: self._show_terminal_menu(terminal_id, event),
            reveal=reveal,
            select=select,
        )
        self.overview.watch_tab(project.id, terminal_id, tab)
        self.all_terminals.refresh()
        self.activity.watch_tab(project, terminal, tab)
        self._apply_restored_tab_order(project.id)

    def _on_terminal_state(self, terminal_id: str, state: TerminalState) -> None:
        self.switcher.state_changed(terminal_id, state)
        self.overview.state_changed(terminal_id, state)
        self.activity.attachment_changed(terminal_id)

    def _overview_refreshed(self, any_marked: bool) -> None:
        self.all_terminals.refresh()
        self._queue_reconnect_summary()
        self.marks.refresh(any_marked)

    def _after_attachment_check(self, terminal_id: str) -> None:
        self.activity.attachment_changed(terminal_id)
        self._clear_bar_if_recovered()

    # ---- close terminal ----------------------------------------------

    def refresh_grid(self) -> None:
        """Keep a visible group grid in step with the open terminals."""
        self.workspace.refresh_grid()

    def close_terminal(self, project: Project, terminal: Terminal) -> None:
        self.terminal_close.start(terminal.id)


def create_application(tmux_path: str | None = None) -> AtermApplication:
    """Use the desktop ID for GTK 3's native Wayland application identity."""
    GLib.set_prgname(APP_ID)
    return AtermApplication(tmux_path)


def _section_title(text: str) -> Gtk.Label:
    """A small heading above a panel."""
    label = Gtk.Label()
    label.set_markup(f"<b>{GLib.markup_escape_text(text)}</b>")
    label.set_xalign(0.0)
    label.set_line_wrap(True)
    label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
    label.set_width_chars(1)
    label.set_margin_start(8)
    label.set_margin_top(6)
    label.set_margin_bottom(2)
    from aterm.ui_style import role
    role(label, "heading")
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

    file_menu.append(item("Save Session As…", app.session_files.request_save))
    file_menu.append(item("Load Session…", app.session_files.request_load))
    file_menu.append(Gtk.SeparatorMenuItem())

    save_item = item("Save Layout As…", app.layouts.request_save)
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
            saved = app.layouts.list_saved()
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
                            lambda set_id=saved_set.id, name=saved_set.name: app.layouts.request_load(
                                set_id, name
                            ),
                        )
                    )
                delete_menu.append(
                    item(
                        saved_set.name,
                        lambda set_id=saved_set.id, name=saved_set.name: app.layouts.request_delete(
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
    view_menu.append(item("All Terminals", app.all_terminals.show_overview))
    view_menu.append(item("Activity Dashboard", app.activity.show_dashboard))
    resources_item = Gtk.CheckMenuItem(label="Supervisor and Resources")
    resources_item.set_active(True)
    resources_item.connect("toggled", lambda entry: (
        app.right_panel.set_visible(entry.get_active()) if app.right_panel is not None else None
    ))
    view_menu.append(resources_item)
    view_menu.append(item("Recover Terminals", app.show_terminal_recovery))
    view_menu.append(item("Marked Terminals", app.marks.show))
    view_menu.append(app.marks.create_jump_item())
    view_menu.append(Gtk.SeparatorMenuItem())
    view_menu.append(app.interface_text.menu_item)
    bar.append(view_item)

    management_item = Gtk.MenuItem(label="Management")
    management_menu = Gtk.Menu()
    management_item.set_submenu(management_menu)
    management_menu.append(item("tmux & Sessions…", app.show_management))
    bar.append(management_item)

    help_item = Gtk.MenuItem(label="Help")
    help_menu = Gtk.Menu()
    help_item.set_submenu(help_menu)
    help_menu.append(item("Check for Updates…", lambda: app.updates.check(manual=True)))
    help_menu.append(item("About ATerm", app.on_about))
    bar.append(help_item)
    bar.show_all()
    return bar


def _order_with_current_terminals(order: TabOrder, terminal_ids: list[str]) -> TabOrder:
    """Use workspace positions and the relative order from the active layout."""
    recorded = {value for kind, value in order if kind == "terminal"}
    terminal_refs = iter(("terminal", value) for value in terminal_ids if value in recorded)
    active = set(terminal_ids)
    return [
        ref if ref[0] == "file" else next(terminal_refs)
        for ref in order
        if ref[0] == "file" or ref[1] in active
    ]


def _route_terminal_f10(window: Gtk.Window, event: Gdk.EventKey) -> bool:
    """Deliver F10 before GTK applies its menu-bar accelerator."""
    if event.keyval != Gdk.KEY_F10 or not isinstance(window.get_focus(), Vte.Terminal):
        return False
    window.propagate_key_event(event)
    return True


def build_window(app: AtermApplication) -> Gtk.ApplicationWindow:
    """Build the single primary window: navigator | files, and the workspace."""
    window = Gtk.ApplicationWindow(application=app, title=WINDOW_TITLE)
    window.connect("delete-event", app._on_window_close_requested)
    window.set_default_size(DEFAULT_WIDTH, DEFAULT_HEIGHT)
    window.connect("key-press-event", _route_terminal_f10)

    navigator_pane = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    # Wrapped toolbar buttons must not collapse the tree below its status and
    # reorder columns; otherwise the drag handle lands outside the viewport.
    navigator_pane.set_size_request(240, 220)
    navigator_pane.pack_start(app.navigator.ordering.heading, False, False, 0)
    navigator_toolbar = Gtk.FlowBox()
    navigator_toolbar.set_selection_mode(Gtk.SelectionMode.NONE)
    navigator_toolbar.set_min_children_per_line(1)
    navigator_toolbar.set_max_children_per_line(2)
    navigator_toolbar.set_column_spacing(4)
    navigator_toolbar.set_row_spacing(4)
    app.add_group_button = Gtk.Button(label="Add Group")
    app.add_group_button.connect("clicked", lambda *_: app.on_add_group())
    app.add_project_button = Gtk.Button(label="Add Project")
    app.add_project_button.connect("clicked", lambda *_: app.on_add_project())
    navigator_toolbar.add(app.add_group_button)
    navigator_toolbar.add(app.add_project_button)
    # Saved sessions live in the File menu now, not as a toolbar button.
    navigator_pane.pack_start(navigator_toolbar, False, False, 0)
    navigator_pane.pack_start(app.navigator, True, True, 0)
    app.navigator.view.connect(
        "button-press-event", app._on_navigator_button
    )
    app.navigator.view.connect("popup-menu", app._on_navigator_popup)
    app.navigator.view.connect("row-activated", app._on_navigator_row_activated)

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
    from aterm.ui_style import role
    role(app.add_terminal_button.get_child(), "value")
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
    workspace_pane.pack_start(app.all_terminals, True, True, 0)

    app.right_panel = Gtk.Paned(orientation=Gtk.Orientation.VERTICAL)
    app.right_panel.pack1(app.supervisor, True, True)
    resource_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    resource_box.pack_start(_section_title("RESOURCES & EVENTS"), False, False, 0)
    resource_box.pack_start(app.resources, True, True, 0)
    resource_scroll = Gtk.ScrolledWindow()
    resource_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    resource_scroll.add(resource_box)
    app.right_panel.pack2(resource_scroll, True, True)
    protect_panel_focus(window, app.right_panel, app.workspace)

    center_and_right = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
    center_and_right.pack1(workspace_pane, True, False)
    center_and_right.pack2(app.right_panel, False, True)
    from aterm.panel_layout import ResponsiveSidebar
    app._sidebar_layout = ResponsiveSidebar(center_and_right, app.right_panel, resource_box, app.resources)
    outer = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
    outer.pack1(left, False, False)
    outer.pack2(center_and_right, True, True)

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    app.menu_bar = build_menu_bar(app)
    root.pack_start(app.menu_bar, False, False, 0)
    update_area = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    app.updates.attach(update_area)
    root.pack_start(update_area, False, False, 0)
    root.pack_start(outer, True, True, 0)
    window.add(root)
    from aterm.ui_style import ChromeStyle
    chrome = ChromeStyle(window)
    app.interface_text.attach(window, chrome.set_text_scale)
    return window


def main(argv: list[str] | None = None) -> int:
    status = run_checks()
    if not status.ok:
        return report_failures(status.failures)
    application = create_application(status.tmux_path)
    return application.run(argv if argv is not None else sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
