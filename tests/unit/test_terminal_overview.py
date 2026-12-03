"""A terminal observation immediately updates every visible state display."""

from types import SimpleNamespace
from unittest.mock import Mock

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from aterm import dialogs
from aterm.config import ConfigError, load_config, save_config
from aterm.marked import MarksController
from aterm.model import AppState, Group, Project, Terminal
from aterm.navigator import COL_STATUS_SUMMARY, Navigator
from aterm.state import StateStore, TerminalState
from aterm.terminal import TerminalTab
from aterm.terminal_close import TerminalClose
from aterm.terminal_overview import TerminalOverview
from aterm.workspace import Workspace


_display = Gtk.init_check()
pytestmark = pytest.mark.skipif(
    not (_display[0] if isinstance(_display, tuple) else _display),
    reason="no display available",
)


@pytest.fixture
def overview(tmp_path):
    config_path = tmp_path / "config" / "config.json"
    first = Terminal("t_first", "Build")
    second = Terminal("t_second", "Watch")
    builds = Project("p_builds", "Builds", str(tmp_path), [first])
    checks = Project("p_checks", "Checks", str(tmp_path), [second])
    group = Group("g_main", "Work", [builds, checks])
    workspace = Workspace()
    window = Gtk.Window()
    window.add(workspace)

    def project_selected(project_id, focus_terminal):
        store.layout.selected_project_id = project_id
        workspace.show_project(project_id, focus=focus_terminal)
        presenter.refresh()

    navigator = Navigator(project_selected)
    store = StateStore(
        AppState([group]), on_terminal_state=lambda *observation: presenter.state_changed(*observation)
    )
    presenter = TerminalOverview(
        store, workspace, navigator, window=lambda: window, window_title="ATerm",
        on_refreshed=lambda any_marked: marks.refresh(any_marked),
    )
    persist = Mock(side_effect=lambda state: save_config(config_path, state))
    marks = MarksController(
        store, workspace, navigator,
        persist=persist,
        window=lambda: window,
        closing=lambda: False,
        refresh_overview=presenter.refresh,
    )

    def no_session_work(*_args):
        pytest.fail("Removing an ended record unexpectedly attempted session work")

    close = TerminalClose(
        store, workspace,
        persist=lambda state: save_config(config_path, state),
        window=lambda: window,
        tmux_path=lambda: None,
        closing=lambda: False,
        begin=store.claim_operation,
        attach=no_session_work,
        refresh_overview=presenter.refresh,
        submit=no_session_work,
    )

    navigator.load(store.layout)
    navigator.select_project(builds.id)
    tabs = {}
    for project, record in ((builds, first), (checks, second)):
        tab = TerminalTab(project, record, "/usr/bin/true")
        workspace.add_terminal(project, record, tab, on_close=lambda *_args: None, reveal=False)
        presenter.watch_tab(project.id, record.id, tab)
        tabs[record.id] = tab
    try:
        yield SimpleNamespace(
            workspace=workspace, navigator=navigator, window=window, close=close, group=group, tabs=tabs,
            marks=marks, persist=persist, config_path=config_path,
        )
    finally:
        workspace.exit_grid()
        workspace.reset()
        window.destroy()
        navigator.destroy()


def test_all_five_states_update_tab_grid_and_scope_labels_immediately(overview):
    tab = overview.tabs["t_first"]
    overview.workspace.enter_grid(overview.group)
    workspace = overview.workspace._projects["p_builds"]
    tab_status = workspace.tabs["t_first"].status_label
    grid_status = overview.workspace._grid._cell_labels[tab.widget.get_parent()].status
    parent = tab.widget.get_parent()
    rows = overview.navigator.store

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
        assert overview.window.get_title() == expected_title
        assert tab.widget.get_parent() is parent
        assert overview.workspace.visible_child_name() == "grid"


def test_scope_counts_follow_selection_and_terminal_removal(overview, monkeypatch):
    overview.tabs["t_first"].show_detached(lambda: None)
    overview.tabs["t_second"].show_ended("Session ended")
    assert overview.navigator.store["0"][COL_STATUS_SUMMARY] == "1 Detached · 1 Ended"
    assert overview.window.get_title() == "Builds - ATerm · 1 Detached"

    checks = overview.group.projects[1]
    overview.navigator.select_project(checks.id)
    assert overview.window.get_title() == "Checks - ATerm · 1 Ended"
    monkeypatch.setattr(dialogs, "confirm_close", lambda *args, **kwargs: True)
    overview.close.start(checks.terminals[0].id)
    assert overview.navigator.store["0"][COL_STATUS_SUMMARY] == "1 Detached"
    assert overview.navigator.store["0:1"][COL_STATUS_SUMMARY] is None
    assert overview.window.get_title() == "Checks - ATerm"


def test_mark_label_and_group_count_follow_the_durable_record(overview, monkeypatch):
    project = overview.group.projects[0]
    terminal = project.terminals[0]
    overview.tabs[terminal.id].show_unknown(lambda: None)
    mark = overview.workspace._projects[project.id].tabs[terminal.id].mark_label
    assert not mark.get_visible()

    assert overview.marks.set_mark(terminal.id, True)
    assert mark.get_visible() and mark.get_text() == "Marked"
    assert overview.navigator.store["0"][COL_STATUS_SUMMARY] == "1 Marked\n1 Unknown"
    assert load_config(overview.config_path).groups[0].projects[0].terminals[0].marked
    original = overview.config_path.read_bytes()
    errors = []

    with monkeypatch.context() as patch:
        patch.setattr(overview.persist, "side_effect", ConfigError(overview.config_path, "File is read-only"))
        patch.setattr(dialogs, "show_error", lambda _window, _title, detail: errors.append(detail))
        assert not overview.marks.set_mark(terminal.id, False)
    assert errors and "File is read-only" in errors[0]
    assert mark.get_visible()
    assert terminal.marked and overview.config_path.read_bytes() == original

    assert overview.marks.set_mark(terminal.id, False)
    assert not mark.get_visible()
    assert overview.navigator.store["0"][COL_STATUS_SUMMARY] == "1 Unknown"


def test_an_ended_terminal_keeps_its_mark_while_its_tab_exists(overview):
    terminal = overview.group.projects[0].terminals[0]
    assert overview.marks.set_mark(terminal.id, True)
    overview.tabs[terminal.id].show_ended("Session ended")
    assert terminal.marked
    assert overview.navigator.store["0"][COL_STATUS_SUMMARY] == "1 Marked\n1 Ended"
