"""WM-04/05: real GTK tab indicators and sortable resource headings."""

from concurrent.futures import Future
from dataclasses import replace
import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from display_marker import needs_display
from aterm.activity import ActivityStatus
from aterm.model import Project, Terminal
from aterm.resource_monitor import Sample, Process
from aterm.resource_view import ResourceView
from aterm.state import TerminalState
from aterm.workspace import Workspace

pytestmark = needs_display


def sample(processes):
    return Sample(time.monotonic(), 0.0, (0., 0., 0.), 100, 90, 0, 0,
                  tuple(processes), (), True, True, (), "")


def test_column_clicks_sort_and_keep_direction_on_new_samples():
    view = ResourceView(lambda *_: None, lambda: None, lambda: {}, lambda _: None)
    try:
        rows = [Process(i, 10, 1, f"p{i}", 100-i, 0, float(i)) for i in range(1, 31)]
        def deliver(rows):
            future = Future()
            future.set_result(sample(rows))
            view._finish(future)
        deliver(rows)
        assert view.model[0][0] == "1"  # Original default remains largest RSS.
        view._sort_columns["rss"].emit("clicked")
        assert view.model[0][0] == "30"  # First click is ascending, even on default.
        view._sort_columns["cpu"].emit("clicked")
        assert view.model[0][0] == "1"
        view._sort_columns["cpu"].emit("clicked")
        assert view.model[0][0] == "30"
        assert view._sort_columns["cpu"].get_sort_order() == Gtk.SortType.DESCENDING
        deliver([replace(row, cpu=100 if row.pid == 21 else 0) for row in rows])
        assert view.model[0][0] == "21"
        assert len(view.model) == 20
        assert "CPU, descending" in view.table.get_accessible().get_name()
    finally:
        view.destroy()


def test_compact_sort_controls_keep_numeric_order_and_unknown_cpu_last():
    view = ResourceView(lambda *_: None, lambda: None, dict, lambda _: None)
    try:
        rows = [Process(10, 1, 1, "Beta", 300, 0, 20.),
                Process(20, 1, 1, "alpha", 100, 0, 50.),
                Process(30, 1, 1, "Gamma", 200, 0, None)]
        result = Future()
        result.set_result(sample(rows))
        view._finish(result)
        view.show_all()
        view.fit_columns(200)
        assert view._process_stack.get_visible_child_name() == "compact"
        for key, ascending, descending in (("name", [20, 10, 30], [30, 10, 20]),
                                           ("cpu", [10, 20, 30], [20, 10, 30]),
                                           ("rss", [20, 30, 10], [10, 30, 20])):
            button = view._compact_sort[key]
            button.clicked()
            assert [int(row[0]) for row in view.model] == ascending
            assert "↑" in button.get_label()
            button.clicked()
            assert [int(row[0]) for row in view.model] == descending
            assert "↓" in button.get_label()
            assert "descending" in view.compact_table.get_accessible().get_name()
    finally:
        view.destroy()


def test_each_terminal_glyph_has_its_own_activity_color_and_neutral_reset():
    class Tab:
        def __init__(self):
            self.widget = Gtk.Label(label="ordinary terminal placeholder")
        def grab_focus(self):
            pass
    workspace = Workspace()
    project = Project("p_web", "Website", "/tmp")
    terminals = [Terminal("t_build", "Build"), Terminal("t_test", "Tests")]
    try:
        for terminal in terminals:
            workspace.add_terminal(project, terminal, Tab(), on_close=lambda *_: None)
            workspace.set_terminal_state(project.id, terminal.id, TerminalState.ATTACHED)
        for terminal, status in zip(terminals, (ActivityStatus.RECENT, ActivityStatus.QUIET_10M)):
            workspace.set_terminal_activity(project.id, terminal.id, status.label, status.colour)
        entries = workspace._projects[project.id].tabs
        assert ActivityStatus.RECENT.colour in entries[terminals[0].id].status_label.get_label()
        assert ActivityStatus.QUIET_10M.colour in entries[terminals[1].id].status_label.get_label()
        assert "Quiet 10m+" in entries[terminals[1].id].tab.widget.get_accessible().get_description()
        workspace.set_terminal_state(project.id, terminals[1].id, TerminalState.ENDED)
        assert entries[terminals[1].id].status_label.get_label() == "× Ended"
        workspace.set_terminal_activity(project.id, terminals[0].id, None)
        assert entries[terminals[0].id].status_label.get_label() == "● Attached"
    finally:
        workspace.destroy()
