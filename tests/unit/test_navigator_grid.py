import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

from tests.waiting import iterate_gtk, wait_until

from aterm.activity import ActivityBadge, ActivityStatus
from aterm.model import AppState, Group, Project
from aterm.navigator import GRID_ICON, Navigator


def _display_available() -> bool:
    result = Gtk.init_check()
    return isinstance(result, tuple) and bool(result[0]) or bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _state():
    return AppState(
        groups=[
            Group(
                id="g_1",
                name="PO",
                projects=[Project(id="p_1", name="One", path="/tmp/p_1")],
            )
        ]
    )


def test_group_rows_carry_the_grid_icon_and_projects_do_not():
    navigator = Navigator()
    navigator.load(_state())
    navigator.view.expand_all()
    navigator.set_activity_badges({"p_1": ActivityBadge(ActivityStatus.RECENT, "Agent")})

    group_path = Gtk.TreePath.new_first()
    project_path = Gtk.TreePath.new_from_string("0:0")

    assert navigator.grid_icon_at(group_path) == GRID_ICON
    assert navigator.grid_icon_at(project_path) == ""
    grid_cell = navigator.view.get_accessible().ref_at(0, 1)
    assert grid_cell.get_name() == "Show terminal grid for PO"


def test_activating_the_group_icon_asks_for_that_groups_grid():
    shown = []
    navigator = Navigator(on_show_grid=shown.append)
    navigator.load(_state())

    assert navigator.activate_grid_at(Gtk.TreePath.new_first()) is True
    assert shown == ["g_1"]


def test_activating_the_icon_on_a_project_row_does_nothing():
    shown = []
    navigator = Navigator(on_show_grid=shown.append)
    navigator.load(_state())

    assert navigator.activate_grid_at(Gtk.TreePath.new_from_string("0:0")) is False
    assert shown == []


def test_the_grid_icon_never_squeezes_the_project_names():
    """Regression: a FIXED icon column swallowed the row and names became '…'."""
    window = Gtk.Window()
    window.set_default_size(260, 300)
    navigator = Navigator()
    navigator.load(_state())
    navigator.set_activity_badges({"p_1": ActivityBadge(ActivityStatus.RECENT, "Agent")})
    window.add(navigator)
    window.show_all()
    navigator.view.expand_all()
    painted = False

    def after_paint(_clock):
        nonlocal painted
        painted = True

    navigator.view.get_frame_clock().connect("after-paint", after_paint)
    navigator.view.queue_draw()
    assert wait_until(
        lambda: painted and navigator.view.get_column(0).get_width() > 120,
        iterate=iterate_gtk,
    )

    name_width = navigator.view.get_column(0).get_width()
    icon_width = navigator.view.get_column(1).get_width()

    assert name_width > 120, f"name column only {name_width}px"
    assert icon_width == 28
    assert len(navigator.view.get_columns()) == 2

    column = navigator.view.get_column(1)
    grid, badge = column.get_cells()
    group = Gtk.TreePath.new_first()
    child = Gtk.TreePath.new_from_string("0:0")
    column.cell_set_cell_data(navigator.store, navigator.store.get_iter(group), True, True)
    assert grid.get_visible() and not badge.get_visible()
    icon_position = column.cell_get_position(grid)
    column.cell_set_cell_data(navigator.store, navigator.store.get_iter(child), False, False)
    assert badge.get_visible() and not grid.get_visible()
    assert column.cell_get_position(badge) == icon_position
    window.destroy()
