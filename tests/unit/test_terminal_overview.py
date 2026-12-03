"""A terminal observation immediately updates every visible state display."""

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from aterm import dialogs
from aterm.app import create_application
from aterm import app as app_module
from aterm.config import ConfigError, load_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.navigator import COL_STATUS_SUMMARY
from aterm.state import TerminalState
from aterm.terminal import TerminalTab


_display = Gtk.init_check()
pytestmark = pytest.mark.skipif(
    not (_display[0] if isinstance(_display, tuple) else _display),
    reason="no display available",
)


@pytest.fixture
def overview(tmp_path):
    app = create_application()
    app.config_path = tmp_path / "config" / "config.json"
    first = Terminal("t_first", "Build")
    second = Terminal("t_second", "Watch")
    builds = Project("p_builds", "Builds", str(tmp_path), [first])
    checks = Project("p_checks", "Checks", str(tmp_path), [second])
    group = Group("g_main", "Work", [builds, checks])
    app.state = AppState([group])
    app.window = Gtk.Window()
    app.window.add(app.workspace)
    app.navigator.load(app.state)
    app.navigator.select_project(builds.id)
    tabs = {}
    for project, record in ((builds, first), (checks, second)):
        tab = TerminalTab(project, record, "/usr/bin/true")
        app._add_terminal_tab(project, record, tab, reveal=False)
        tabs[record.id] = tab
    try:
        yield app, group, tabs
    finally:
        app.workspace.exit_grid()
        app.workspace.reset()
        app.window.destroy()
        app.runner.close()
        app.file_runner.close()


def test_all_five_states_update_tab_grid_and_scope_labels_immediately(overview):
    app, group, tabs = overview
    tab = tabs["t_first"]
    app.show_group_grid(group.id)
    workspace = app.workspace._projects["p_builds"]
    tab_status = workspace.tabs["t_first"].status_label
    grid_status = app.workspace._grid._cell_labels[tab.widget.get_parent()].status
    parent = tab.widget.get_parent()
    rows = app.navigator.store

    for state, glyph, name, counts in (
        (TerminalState.CONNECTING, "◌", "Connecting", None),
        (TerminalState.ATTACHED, "●", "Attached", None),
        (TerminalState.DETACHED, "○", "Detached", "1 Detached"),
        (TerminalState.ENDED, "×", "Ended", "1 Ended"),
        (TerminalState.UNKNOWN, "?", "Unknown", "1 Unknown"),
    ):
        tab._report_state(state)
        for label in (tab_status, grid_status):
            assert label.get_text() == f"{glyph} {name}"
            assert label.get_tooltip_text()
            assert label.get_accessible().get_name() == name
            classes = label.get_style_context().list_classes()
            assert [style for style in classes if style.startswith("terminal-")] == [
                f"terminal-{state.name.lower()}"
            ]
        assert rows["0"][COL_STATUS_SUMMARY] == counts
        assert rows["0:0"][COL_STATUS_SUMMARY] == counts
        assert rows["0:1"][COL_STATUS_SUMMARY] is None
        expected_title = "Builds - ATerm"
        if counts:
            expected_title += f" · {counts}"
        assert app.window.get_title() == expected_title
        assert tab.widget.get_parent() is parent
        assert app.workspace.visible_child_name() == "grid"


def test_scope_counts_follow_selection_and_terminal_removal(overview, monkeypatch):
    app, group, tabs = overview
    tabs["t_first"].show_detached(lambda: None)
    tabs["t_second"].show_ended("Session ended")
    assert app.navigator.store["0"][COL_STATUS_SUMMARY] == "1 Detached · 1 Ended"
    assert app.window.get_title() == "Builds - ATerm · 1 Detached"

    checks = group.projects[1]
    app.navigator.select_project(checks.id)
    assert app.window.get_title() == "Checks - ATerm · 1 Ended"
    monkeypatch.setattr(dialogs, "confirm_close", lambda *args, **kwargs: True)
    app.close_terminal(checks, checks.terminals[0])
    assert app.navigator.store["0"][COL_STATUS_SUMMARY] == "1 Detached"
    assert app.navigator.store["0:1"][COL_STATUS_SUMMARY] is None
    assert app.window.get_title() == "Checks - ATerm"


def test_mark_label_and_group_count_follow_the_durable_record(overview, monkeypatch):
    app, group, _tabs = overview
    project = group.projects[0]
    terminal = project.terminals[0]
    mark = app.workspace._projects[project.id].tabs[terminal.id].mark_label
    assert not mark.get_visible()

    assert app.set_terminal_mark(terminal.id, True)
    assert mark.get_visible() and mark.get_text() == "Marked"
    assert app.navigator.store["0"][COL_STATUS_SUMMARY] == "1 Marked"
    assert load_config(app.config_path).groups[0].projects[0].terminals[0].marked
    original = app.config_path.read_bytes()
    errors = []

    def refuse(path, _state):
        raise ConfigError(path, "File is read-only")

    with monkeypatch.context() as m:
        m.setattr(app_module, "save_config", refuse)
        m.setattr(app_module.dialogs, "show_error", lambda _window, _title, detail: errors.append(detail))
        assert not app.set_terminal_mark(terminal.id, False)
    assert errors and "File is read-only" in errors[0]
    assert mark.get_visible()
    assert terminal.marked and app.config_path.read_bytes() == original

    assert app.set_terminal_mark(terminal.id, False)
    assert not mark.get_visible()
    assert app.navigator.store["0"][COL_STATUS_SUMMARY] is None


def test_an_ended_terminal_keeps_its_mark_while_its_tab_exists(overview):
    app, group, tabs = overview
    terminal = group.projects[0].terminals[0]
    assert app.set_terminal_mark(terminal.id, True)

    tabs[terminal.id].show_ended("Session ended")

    assert terminal.marked
    assert app.navigator.store["0"][COL_STATUS_SUMMARY] == "1 Marked\n1 Ended"
