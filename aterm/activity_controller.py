"""Keep activity clocks and idle prompts scoped to the open terminal tabs."""

from __future__ import annotations

import time
from collections import Counter
from concurrent.futures import CancelledError, Future
from typing import Callable

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from aterm.activity import IDLE_PROMPT, ActivityBadge, ActivityRow, ActivityStatus, Observation
from aterm.activity_dashboard import ActivityDashboard
from aterm.layout_editor import LayoutEditor
from aterm.model import Project, Terminal, iter_projects
from aterm.navigator import Navigator
from aterm.state import StateStore
from aterm.terminal import TerminalTab
from aterm.tmux import CommandResult, TmuxError, pane_mode_argv, run_metadata
from aterm.workspace import Workspace


class ActivityController:
    """Own dashboard updates, per-terminal observation and idle prompt delivery."""

    def __init__(
        self,
        store: StateStore,
        workspace: Workspace,
        navigator: Navigator,
        layout_editor: LayoutEditor,
        *,
        window: Callable[[], Gtk.Window | None],
        closing: Callable[[], bool],
        tmux_path: Callable[[], str | None],
        submit: Callable[..., None],
    ) -> None:
        self._store = store
        self._workspace = workspace
        self._navigator = navigator
        self._layout_editor = layout_editor
        self._window = window
        self._closing = closing
        self._tmux_path = tmux_path
        self._submit = submit
        self._observations: dict[str, Observation] = {}
        self._dashboard: ActivityDashboard | None = None
        self._activity_source: int | None = None
        self._activity_refresh_source: int | None = None

    def shutdown(self) -> None:
        """Stop queued presentation work when the application window closes."""
        for source in (self._activity_source, self._activity_refresh_source):
            if source is not None:
                GLib.source_remove(source)
        self._activity_source = self._activity_refresh_source = None
        self.reset_layout()

    def reset_layout(self) -> None:
        """Start fresh observations when replacing a layout, even if IDs match."""
        self._observations.clear()

    def watch_tab(self, project: Project, terminal: Terminal, tab: TerminalTab) -> None:
        if terminal.monitor_activity:
            self._set_observer(project.id, terminal.id, tab, True)
            self._queue_activity_refresh()

    def attachment_changed(self, terminal_id: str) -> None:
        if terminal_id in self._observations:
            self._queue_activity_refresh()

    def attachment_ended(self, terminal_id: str) -> None:
        observation = self._observations.get(terminal_id)
        if observation is not None:
            observation.detach()
            self._queue_activity_refresh()

    def show_dashboard(self) -> None:
        window = self._window()
        if window is None:
            return
        if self._dashboard is None:
            dashboard = ActivityDashboard(window, self.open_terminal)
            self._dashboard = dashboard
            dashboard.connect("destroy", self._on_activity_dashboard_destroyed)
            dashboard.show_all()
            self.refresh()
            dashboard.focus_list()
        self._dashboard.present()

    def _on_activity_dashboard_destroyed(self, dashboard: ActivityDashboard) -> None:
        if self._dashboard is dashboard:
            self._dashboard = None

    def open_terminal(self, project_id: str, terminal_id: str) -> bool:
        live = self._store.terminal(terminal_id)
        if live is None or live[0].id != project_id or not live[1].monitor_activity:
            return False
        if self._workspace.tab_for(project_id, terminal_id) is None:
            return False
        return self._navigator.select_project(project_id) and self._workspace.show_terminal(
            project_id, terminal_id
        )

    def rows(self, now: float) -> list[ActivityRow]:
        rows = []
        names = Counter(project.name for project in iter_projects(self._store.layout))
        for group in self._store.layout.groups:
            for project in group.projects:
                project_name = project.name
                if names[project.name] > 1:
                    project_name = f"{group.name} › {project.name}"
                for terminal in project.terminals:
                    if not terminal.monitor_activity:
                        continue
                    attachment = self._store.terminal_states.get(terminal.id)
                    if attachment is None:
                        tab = self._workspace.tab_for(project.id, terminal.id)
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
        rows = self.rows(time.monotonic())
        visible_ids = {row.terminal_id for row in rows}
        for terminal_id in self._observations.keys() - visible_ids:
            del self._observations[terminal_id]
        badges: dict[str, ActivityBadge] = {}
        for row in rows:
            self._workspace.set_terminal_activity(row.project_id, row.terminal_id,
                                                   row.status.label, row.status.colour)
            if row.project_id not in badges:
                badges[row.project_id] = ActivityBadge(row.status, row.terminal_name)
        self._navigator.set_activity_badges(badges)
        if self._dashboard is not None:
            self._dashboard.show_rows(rows)
        return bool(rows)

    def refresh(self) -> None:
        if self._window() is None or self._closing():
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
        tmux_path = self._tmux_path()
        if self._closing() or not tmux_path:
            return
        now = time.monotonic()
        for project in iter_projects(self._store.layout):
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
                tab = self._workspace.tab_for(project.id, terminal.id)
                if tab is None or not tab.idle_prompt_ready():
                    continue
                argv = pane_mode_argv(
                    tmux_path, terminal.session_name, include_dead=True
                )
                observation.nudge_pending = True
                self._submit(
                    lambda argv=argv: run_metadata(argv, timeout=0.75),
                    self._on_nudge_pane_state, project.id, terminal.id, tab, observation,
                    (observation.baseline, observation.last_text),
                )

    def _on_nudge_pane_state(
        self, future: Future[CommandResult], project_id: str, terminal_id: str,
        tab: TerminalTab, observation: Observation,
        quiet_period: tuple[float | None, float | None],
    ) -> None:
        observation.nudge_pending = False
        if (
            self._closing()
            or self._observations.get(terminal_id) is not observation
            or self._workspace.tab_for(project_id, terminal_id) is not tab
            or observation.nudge_sent
            or quiet_period != (observation.baseline, observation.last_text)
            or observation.status("terminal", time.monotonic()) is not ActivityStatus.QUIET_10M
        ):
            return
        live = self._store.terminal(terminal_id)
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
            self._window() is not None
            and not self._closing()
            and self._activity_refresh_source is None
        ):
            self._activity_refresh_source = GLib.idle_add(self._refresh_activity_once)

    def _refresh_activity_once(self) -> bool:
        self._activity_refresh_source = None
        self.refresh()
        return GLib.SOURCE_REMOVE

    def _receive_activity(
        self, project_id: str, terminal_id: str, tab: TerminalTab,
        event: str, timestamp: float,
    ) -> None:
        if self._closing() or self._workspace.tab_for(project_id, terminal_id) is not tab:
            return
        observation = self._observations.get(terminal_id)
        if observation is None:
            return
        previous = observation.status("terminal", timestamp)
        observation.record(event, timestamp)
        if event != "text" or previous is not ActivityStatus.RECENT:
            self._queue_activity_refresh()

    def _set_observer(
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

    def set_terminal_monitor(self, terminal_id: str, enabled: bool) -> bool:
        live = self._store.terminal(terminal_id)
        if live is None:
            return False
        project, terminal = live
        if terminal.monitor_activity == enabled:
            return True

        def mutate(terminal: Terminal) -> None:
            terminal.monitor_activity = enabled
            if not enabled:
                terminal.slave_driver = False

        if not self._layout_editor.mutate_and_save(
            mutate, self._store.layout.selected_project_id, terminal
        ):
            return False
        tab = self._workspace.tab_for(project.id, terminal_id)
        if tab is not None:
            self._set_observer(project.id, terminal_id, tab, enabled)
        if not enabled:
            self._workspace.set_terminal_activity(project.id, terminal_id, None)
        self.refresh()
        return True

    def set_terminal_slave_driver(self, terminal_id: str, enabled: bool) -> bool:
        """Persist permission to nudge this monitored terminal."""
        live = self._store.terminal(terminal_id)
        if live is None or (enabled and not live[1].monitor_activity):
            return False
        terminal = live[1]
        if terminal.slave_driver == enabled:
            return True

        def mutate(terminal: Terminal) -> None:
            terminal.slave_driver = enabled

        return self._layout_editor.mutate_and_save(
            mutate, self._store.layout.selected_project_id, terminal
        )
