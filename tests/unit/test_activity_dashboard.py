"""GTK dashboard updates preserve row identity and workspace navigation."""

import time
from concurrent.futures import Future
from types import SimpleNamespace

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from aterm import activity_controller, config, dialogs
from aterm.activity import IDLE_PROMPT, ActivityBadge, ActivityRow, ActivityStatus
from aterm.activity_controller import ActivityController
from aterm.activity_dashboard import ActivityDashboard
from aterm.config import ConfigError, load_config
from aterm.layout_editor import LayoutEditor
from aterm.model import AppState, Group, Project, Terminal
from aterm.navigator import COL_ACTIVITY_LABEL, COL_ACTIVITY_TOOLTIP, Navigator
from aterm.state import StateStore
from aterm.tmux import CommandResult
from aterm.viewer_controller import ViewerController
from aterm.workspace import Workspace


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _row(project_id, terminal_id, status):
    return ActivityRow(project_id, terminal_id, "Same name", "Agent", status, 30, None, True)


def test_refresh_keeps_selection_on_the_same_terminal():
    opened = []
    parent = Gtk.Window()
    dashboard = ActivityDashboard(
        parent, lambda project, terminal: opened.append((project, terminal)) is None
    )
    try:
        dashboard.show_all()
        first = _row("p_a", "t_a", ActivityStatus.RECENT)
        second = _row("p_b", "t_b", ActivityStatus.QUIET)
        dashboard.show_rows([first, second])
        dashboard.focus_list()
        selection = dashboard._view.get_selection()
        selection.select_path(Gtk.TreePath.new_from_indices([1]))

        dashboard.show_rows([second, first])
        model, selected = selection.get_selected()
        assert model.get_value(selected, 1) == "t_b"
        assert dashboard.get_focus() is dashboard._view
        dashboard._view.row_activated(
            model.get_path(selected), dashboard._view.get_column(0)
        )
        assert opened == [("p_b", "t_b")]
    finally:
        dashboard.destroy()
        parent.destroy()


def test_navigator_badge_has_status_description_without_reordering(tmp_path):
    navigator = Navigator()
    project = Project(id="p_a", name="Project", path=str(tmp_path))
    navigator.load(AppState(groups=[Group(id="g_a", name="Group", projects=[project])]))
    navigator.view.expand_all()
    navigator.set_activity_badges({"p_a": ActivityBadge(ActivityStatus.QUIET_10M, "Build & test")})

    child = navigator.store[Gtk.TreePath.new_from_indices([0, 0])]
    assert child[COL_ACTIVITY_LABEL] == "Quiet 10m+"
    assert child[COL_ACTIVITY_TOOLTIP] == "Quiet 10m+ · Build &amp; test"
    cell = navigator.view.get_accessible().ref_at(1, 0)
    assert cell.get_name() == "Project"
    assert cell.get_description() == "Quiet 10m+ · Build & test"

    navigator.set_activity_badges({})
    assert child[COL_ACTIVITY_LABEL] is None
    assert child[COL_ACTIVITY_TOOLTIP] is None
    assert cell.get_description() == ""
    navigator.destroy()


class _ObservedTab:
    def __init__(self):
        self.widget = Gtk.Label(label="Terminal")
        self.observe = None
        self.prompts = []

    def state(self):
        return "terminal"

    def grab_focus(self):
        pass

    def set_activity_monitor(self, callback):
        self.observe = callback

    def idle_prompt_ready(self):
        return True

    def send_idle_prompt(self, text):
        self.prompts.append(text)
        return True


@pytest.fixture
def activity_workspace(tmp_path):
    parent = Gtk.Window()
    workspace = Workspace()
    navigator = Navigator(workspace.show_project)
    store = StateStore(AppState())
    config_path = tmp_path / "config.json"
    pending = []

    def submit(function, callback, *args):
        pending.append((function, callback, args))

    viewers = ViewerController(
        workspace,
        state=lambda: store.layout,
        window=lambda: parent,
        submit=submit,
        open_terminal_at=lambda *_: None,
        is_closing=lambda: False,
    )
    layout = LayoutEditor(
        store,
        workspace,
        viewers,
        persist=lambda state: config.save_config(config_path, state),
        window=lambda: parent,
        closing=lambda: False,
        submit=submit,
    )
    activity = ActivityController(
        store,
        workspace,
        navigator,
        layout,
        window=lambda: parent,
        closing=lambda: False,
        tmux_path=lambda: "/unused/tmux",
        submit=submit,
    )

    def load(groups):
        state = AppState(groups=groups)
        store.replace_layout(state)
        config.save_config(config_path, state)
        navigator.load(state)
        tabs = {}
        for group in state.groups:
            for project in group.projects:
                for terminal in project.terminals:
                    tab = _ObservedTab()
                    workspace.add_terminal(
                        project, terminal, tab, on_close=lambda *_: None, reveal=False
                    )
                    activity.watch_tab(project, terminal, tab)
                    tabs[terminal.id] = tab
        return tabs

    yield SimpleNamespace(
        activity=activity, navigator=navigator, workspace=workspace,
        load=load, config_path=config_path, pending=pending,
    )
    activity.shutdown()
    workspace.destroy()
    navigator.destroy()
    parent.destroy()


def test_project_badge_identifies_the_highest_priority_monitored_terminal(
    tmp_path, activity_workspace,
):
    harness = activity_workspace
    terminals = [
        Terminal(id="t_active", name="Active agent", monitor_activity=True),
        Terminal(id="t_yellow", name="Waiting agent", monitor_activity=True),
        Terminal(id="t_red", name="Quietest monitored agent", monitor_activity=True),
        Terminal(id="t_shell", name="Ordinary shell"),
    ]
    project = Project(id="p_a", name="Project", path=str(tmp_path), terminals=terminals)
    tabs = harness.load([Group(id="g_a", name="Group", projects=[project])])
    now = time.monotonic()
    for terminal, age in zip(terminals[:3], (10, 350, 750)):
        observe = tabs[terminal.id].observe
        observe("baseline", now - age - 1)
        observe("text", now - age)
    assert tabs["t_shell"].observe is None

    harness.activity.refresh()
    row = harness.navigator.store[Gtk.TreePath.new_from_indices([0, 0])]
    assert row[COL_ACTIVITY_TOOLTIP] == "Quiet 10m+ · Quietest monitored agent"

    tabs["t_red"].observe("text", time.monotonic())
    harness.activity.refresh()
    assert row[COL_ACTIVITY_TOOLTIP] == "Quiet 5m+ · Waiting agent"


def test_toggle_persists_before_observing_and_routes_by_id(
    tmp_path, monkeypatch, activity_workspace,
):
    harness = activity_workspace
    activity = harness.activity
    projects = [
        Project(
            id=f"p_{suffix}", name="Shared", path=str(tmp_path),
            terminals=[Terminal(id=f"t_{suffix}", name="Agent")],
        )
        for suffix in ("a", "b")
    ]
    tabs = harness.load([
        Group(id="g_a", name="First", projects=projects[:1]),
        Group(id="g_b", name="Second", projects=projects[1:]),
    ])

    def fail_save(path, _state):
        raise ConfigError(path, "test write failed")

    monkeypatch.setattr(dialogs, "show_error", lambda *_: None)
    with monkeypatch.context() as failed:
        failed.setattr(config, "save_config", fail_save)
        assert not activity.set_terminal_monitor("t_b", True)
    assert tabs["t_b"].observe is None
    assert activity.rows(0) == []

    assert activity.set_terminal_monitor("t_b", True)
    assert load_config(harness.config_path).groups[1].projects[0].terminals[0].monitor_activity
    tabs["t_b"].observe("baseline", 0)
    tabs["t_b"].observe("enter", 500)
    row, = activity.rows(600)
    assert row.project_name == "Second › Shared"
    assert row.status == ActivityStatus.QUIET_10M
    assert row.enter_age == 100

    assert activity.open_terminal("p_b", "t_b")
    assert harness.workspace.visible_project_id() == "p_b"
    assert harness.workspace.current_terminal_id("p_b") == "t_b"
    assert activity.rows(600) == [row]

    assert activity.set_terminal_monitor("t_b", False)
    assert tabs["t_b"].observe is None
    assert activity.rows(600) == []


def test_idle_prompt_rechecks_pane_after_quiet_period_changes(
    tmp_path, monkeypatch, activity_workspace,
):
    clock = SimpleNamespace(now=600)
    monkeypatch.setattr(
        activity_controller, "time", SimpleNamespace(monotonic=lambda: clock.now)
    )
    harness = activity_workspace
    terminal = Terminal("t_agent", "Agent", monitor_activity=True, slave_driver=True)
    project = Project("p_agent", "Project", str(tmp_path), terminals=[terminal])
    tab = harness.load([Group("g_agent", "Group", projects=[project])])[terminal.id]
    tab.observe("baseline", 0)

    def finish_probe():
        _, callback, args = harness.pending.pop(0)
        future = Future()
        future.set_result(CommandResult(0, "0 0", ""))
        callback(future, *args)

    harness.activity._activity_tick()
    assert len(harness.pending) == 1
    tab.observe("text", 601)
    clock.now = 1201
    finish_probe()
    assert tab.prompts == []

    harness.activity._activity_tick()
    assert len(harness.pending) == 1
    finish_probe()
    assert tab.prompts == [IDLE_PROMPT]
