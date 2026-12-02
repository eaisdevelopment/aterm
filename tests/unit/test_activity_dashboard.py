"""GTK dashboard updates preserve row identity and workspace navigation."""

import time

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from aterm import app as app_module
from aterm.activity import ActivityBadge, ActivityRow, ActivityStatus, Observation
from aterm.activity_dashboard import ActivityDashboard
from aterm.config import ConfigError, load_config, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.navigator import COL_ACTIVITY_LABEL, COL_ACTIVITY_TOOLTIP, Navigator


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

    def state(self):
        return "terminal"

    def grab_focus(self):
        pass

    def set_activity_monitor(self, callback):
        self.observe = callback


def test_project_badge_identifies_the_highest_priority_monitored_terminal(tmp_path):
    app = app_module.create_application()
    terminals = [
        Terminal(id="t_active", name="Active agent", monitor_activity=True),
        Terminal(id="t_yellow", name="Waiting agent", monitor_activity=True),
        Terminal(id="t_red", name="Quietest monitored agent", monitor_activity=True),
        Terminal(id="t_shell", name="Ordinary shell"),
    ]
    project = Project(id="p_a", name="Project", path=str(tmp_path), terminals=terminals)
    app.state = AppState(groups=[Group(id="g_a", name="Group", projects=[project])])
    app.navigator.load(app.state)
    now = time.monotonic()
    for terminal, age in zip(terminals, (10, 350, 750, 1200)):
        app.workspace.add_terminal(
            project, terminal, _ObservedTab(), on_close=lambda *_: None, reveal=False
        )
        app._observations[terminal.id] = Observation(now - age, now - age)

    app._update_activity()
    row = app.navigator.store[Gtk.TreePath.new_from_indices([0, 0])]
    assert row[COL_ACTIVITY_TOOLTIP] == "Quiet 10m+ · Quietest monitored agent"

    app._observations["t_red"].record("text", time.monotonic())
    app._update_activity()
    assert row[COL_ACTIVITY_TOOLTIP] == "Quiet 5m+ · Waiting agent"
    app.runner.close()
    app.file_runner.close()


def test_toggle_persists_before_observing_and_routes_by_id(tmp_path, monkeypatch):
    app = app_module.create_application()
    app.config_path = tmp_path / "config.json"
    projects = [
        Project(
            id=f"p_{suffix}", name="Shared", path=str(tmp_path),
            terminals=[Terminal(id=f"t_{suffix}", name="Agent")],
        )
        for suffix in ("a", "b")
    ]
    app.state = AppState(groups=[
        Group(id="g_a", name="First", projects=projects[:1]),
        Group(id="g_b", name="Second", projects=projects[1:]),
    ])
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    tabs = [_ObservedTab(), _ObservedTab()]
    for project, tab in zip(projects, tabs):
        app.workspace.add_terminal(
            project, project.terminals[0], tab, on_close=lambda *_: None, reveal=False
        )

    def fail_save(path, _state):
        raise ConfigError(path, "test write failed")

    monkeypatch.setattr(app_module.dialogs, "show_error", lambda *_: None)
    with monkeypatch.context() as failed:
        failed.setattr(app_module, "save_config", fail_save)
        assert not app.set_terminal_monitor("t_b", True)
    assert tabs[1].observe is None
    assert app._activity_rows(0) == []

    assert app.set_terminal_monitor("t_b", True)
    assert load_config(app.config_path).groups[1].projects[0].terminals[0].monitor_activity
    tabs[1].observe("baseline", 0)
    tabs[1].observe("enter", 500)
    row, = app._activity_rows(600)
    assert row.project_name == "Second › Shared"
    assert row.status == ActivityStatus.QUIET_10M
    assert row.enter_age == 100

    assert app._open_activity_terminal("p_b", "t_b")
    assert app.workspace.visible_project_id() == "p_b"
    assert app.workspace.current_terminal_id("p_b") == "t_b"
    assert app._activity_rows(600) == [row]

    assert app.set_terminal_monitor("t_b", False)
    assert tabs[1].observe is None
    assert app._activity_rows(600) == []
    app.runner.close()
    app.file_runner.close()
