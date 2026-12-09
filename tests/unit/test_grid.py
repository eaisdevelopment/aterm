from display_marker import needs_display

from aterm.grid import grid_shape


WIDE = (1000, 700)   # the real workspace area
TALL = (500, 1000)


def test_four_cells_on_a_wide_area_are_two_by_two():
    assert grid_shape(4, *WIDE) == (2, 2)


def test_six_cells_on_a_wide_area_give_three_columns():
    assert grid_shape(6, *WIDE) == (3, 2)


def test_nine_cells_are_a_square():
    assert grid_shape(9, *WIDE) == (3, 3)


def test_three_cells_use_two_columns_with_one_spare():
    assert grid_shape(3, *WIDE) == (2, 2)


def test_a_single_terminal_fills_the_area():
    assert grid_shape(1, *WIDE) == (1, 1)


def test_two_terminals_split_side_by_side_on_a_wide_area():
    assert grid_shape(2, *WIDE) == (2, 1)


def test_a_tall_area_stacks_two_terminals_instead_of_splitting_them():
    assert grid_shape(2, *TALL) == (1, 2)


def test_an_empty_group_still_returns_a_valid_shape():
    assert grid_shape(0, *WIDE) == (1, 1)


def test_many_cells_never_leave_more_than_one_spare_slot():
    for count in range(1, 40):
        columns, rows = grid_shape(count, *WIDE)
        assert columns * rows >= count
        assert columns * rows - count < columns


def test_no_degenerate_dimensions_are_returned():
    for count in range(0, 20):
        columns, rows = grid_shape(count, 0, 0)
        assert columns >= 1 and rows >= 1


# ---- widget and workspace integration -------------------------------------

import gi

gi.require_version("Gtk", "3.0")

from gi.repository import Gtk

from aterm.grid import TerminalGrid
from aterm.model import Group, Project, Terminal
from aterm.state import TerminalState
from aterm.workspace import Workspace


class _FakeTab:
    def __init__(self, name):
        self.name = name
        self.widget = Gtk.Label(label=name)

    def grab_focus(self):
        pass

    def destroy(self):
        self.widget.destroy()

    def disconnect_handlers(self):
        pass


@needs_display
def test_grid_status_keeps_each_terminals_activity_across_visits_and_updates():
    workspace = Workspace()
    group, project = _group_with_project()
    terminals = [Terminal(id=f"t_{i}", name=f"Agent {i}") for i in (1, 2)]
    tabs = [_FakeTab(terminal.name) for terminal in terminals]
    for terminal, tab in zip(terminals, tabs):
        workspace.add_terminal(project, terminal, tab, on_close=lambda *_: None)
        workspace.set_terminal_state(project.id, terminal.id, TerminalState.ATTACHED)
    workspace.set_terminal_activity(project.id, terminals[0].id, "Quiet 10m+", "#e5a50a")
    workspace.set_terminal_activity(project.id, terminals[1].id, "Quiet 30m+", "#e01b24")
    try:
        for _ in range(2):
            workspace.enter_grid(group)
            for tab, text, colour in zip(tabs, ("Quiet 10m+", "Quiet 30m+"),
                                         ("#e5a50a", "#e01b24")):
                status = workspace._grid._cell_labels[tab.widget.get_parent()].status
                assert colour in status.get_label()
                assert status.get_tooltip_text() == f"Attached · {text}"
                assert status.get_accessible().get_description() == text
            workspace.exit_grid()

        workspace.enter_grid(group)
        status = workspace._grid._cell_labels[tabs[0].widget.get_parent()].status
        workspace.set_terminal_activity(project.id, terminals[0].id, "Quiet 30m+", "#e01b24")
        assert "#e01b24" in status.get_label()
        for state in (TerminalState.DETACHED, TerminalState.ENDED):
            workspace.set_terminal_state(project.id, terminals[0].id, state)
            assert 'foreground=' not in status.get_label()
            assert status.get_accessible().get_description() == "Quiet 30m+"
        workspace.set_terminal_activity(project.id, terminals[0].id, None)
        workspace.set_terminal_state(project.id, terminals[0].id, TerminalState.ATTACHED)
        assert 'foreground=' not in status.get_label()
        assert status.get_tooltip_text() == "This tab is connected to the session."
    finally:
        workspace.exit_grid()
        workspace.destroy()


@needs_display
def test_the_grid_lays_cells_out_in_the_chosen_shape():
    grid = TerminalGrid()
    grid.set_cells([(f"t{i}", Gtk.Label(label=str(i))) for i in range(6)])

    grid.reflow(1000, 700)

    assert grid.area.get_child_at(2, 0) is not None   # third column exists
    assert grid.area.get_child_at(0, 1) is not None   # second row exists
    assert grid.area.get_child_at(3, 0) is None       # only three columns


@needs_display
def test_the_last_grid_cell_follows_the_wider_cell_in_its_row():
    grid = TerminalGrid()
    grid.set_cells([(f"t{i}", Gtk.Label(label=str(i))) for i in range(5)])

    grid.reflow(1000, 700)

    assert grid.shape() == (3, 2)
    wider_frame = grid.cells[3][2]
    last_frame = grid.cells[4][2]
    assert grid.area.child_get_property(wider_frame, "left-attach") == 0
    assert grid.area.child_get_property(wider_frame, "width") == 2
    assert grid.area.child_get_property(last_frame, "left-attach") == 2
    assert grid.area.get_child_at(2, 1) is last_frame


@needs_display
def test_reflowing_to_a_tall_area_stacks_cells_instead():
    grid = TerminalGrid()
    grid.set_cells([(f"t{i}", Gtk.Label(label=str(i))) for i in range(2)])

    grid.reflow(500, 1000)

    assert grid.area.get_child_at(0, 1) is not None
    assert grid.area.get_child_at(1, 0) is None


@needs_display
def test_entering_the_grid_moves_the_live_terminal_widgets_in():
    workspace = Workspace()
    group, project = _group_with_project()
    first = _FakeTab("one")
    second = _FakeTab("two")
    workspace.add_terminal(
        project, Terminal(id="t_1", name="one"), first, on_close=lambda *_: None
    )
    workspace.add_terminal(
        project, Terminal(id="t_2", name="two"), second, on_close=lambda *_: None
    )

    workspace.enter_grid(group)

    assert workspace.grid_active() is True
    assert workspace.visible_child_name() == "grid"
    assert first.widget.get_ancestor(Gtk.Grid) is not None
    assert second.widget.get_ancestor(Gtk.Grid) is not None


@needs_display
def test_leaving_the_grid_puts_the_terminals_back_in_their_tabs():
    workspace = Workspace()
    group, project = _group_with_project()
    tab = _FakeTab("one")
    workspace.add_terminal(
        project, Terminal(id="t_1", name="one"), tab, on_close=lambda *_: None
    )

    workspace.enter_grid(group)
    workspace.exit_grid()

    assert workspace.grid_active() is False
    assert workspace.visible_child_name() == project.id
    assert tab.widget.get_ancestor(Gtk.Grid) is None
    assert tab.widget.get_parent() is not None


@needs_display
def test_the_grid_covers_every_project_in_the_group():
    workspace = Workspace()
    group = Group(
        id="g_1",
        name="G",
        projects=[
            Project(id="p_1", name="One", path="/tmp/p_1"),
            Project(id="p_2", name="Two", path="/tmp/p_2"),
        ],
    )
    first = _FakeTab("one")
    second = _FakeTab("two")
    workspace.add_terminal(
        group.projects[0],
        Terminal(id="t_1", name="one"),
        first,
        on_close=lambda *_: None,
    )
    workspace.add_terminal(
        group.projects[1],
        Terminal(id="t_2", name="two"),
        second,
        on_close=lambda *_: None,
    )

    workspace.enter_grid(group)

    assert first.widget.get_ancestor(Gtk.Grid) is not None
    assert second.widget.get_ancestor(Gtk.Grid) is not None


@needs_display
def test_an_empty_group_shows_a_placeholder_instead_of_a_blank_grid():
    workspace = Workspace()
    group, _project = _group_with_project()

    workspace.enter_grid(group)

    assert workspace.grid_active() is True
    assert workspace.grid_has_placeholder() is True


def _group_with_project():
    project = Project(id="p_1", name="One", path="/tmp/p_1")
    return Group(id="g_1", name="G", projects=[project]), project


@needs_display
def test_adding_a_terminal_while_the_grid_is_open_adds_a_cell():
    workspace = Workspace()
    group, project = _group_with_project()
    first = _FakeTab("one")
    workspace.add_terminal(
        project, Terminal(id="t_1", name="one"), first, on_close=lambda *_: None
    )
    workspace.enter_grid(group)
    second = _FakeTab("two")

    workspace.add_terminal(
        project, Terminal(id="t_2", name="two"), second, on_close=lambda *_: None
    )

    assert second.widget.get_ancestor(Gtk.Grid) is not None
    assert first.widget.get_ancestor(Gtk.Grid) is not None


@needs_display
def test_repeated_grid_visits_do_not_pile_up_signal_handlers(monkeypatch):
    """Regression: a 'map' handler connected per build accumulated on terminals."""
    workspace = Workspace()
    group, project = _group_with_project()
    tab = _FakeTab("one")
    workspace.add_terminal(
        project, Terminal(id="t_1", name="one"), tab, on_close=lambda *_: None
    )
    connect = tab.widget.connect
    map_handlers = []

    def connect_on_terminal(signal, *args):
        handler = connect(signal, *args)
        if signal == "map":
            map_handlers.append(handler)
        return handler

    # GTK accessibility can connect its own widget handlers. Track the
    # connections made by the grid to the terminal as it reflows.
    monkeypatch.setattr(tab.widget, "connect", connect_on_terminal)

    for _ in range(5):
        workspace.enter_grid(group)
        workspace.exit_grid()

    assert not any(
        tab.widget.handler_is_connected(handler) for handler in map_handlers
    )


def test_a_short_last_row_spans_the_remaining_columns():
    from aterm.grid import cell_widths

    assert cell_widths(3, 2) == [1, 1, 2]      # 3 cells in 2x2: last one spans
    assert cell_widths(6, 3) == [1, 1, 1, 1, 1, 1]
    assert cell_widths(5, 3) == [1, 1, 1, 2, 1]
    assert cell_widths(7, 3) == [1, 1, 1, 1, 1, 1, 3]
    assert cell_widths(1, 1) == [1]
    for count in range(1, 30):
        from aterm.grid import grid_shape

        columns, _rows = grid_shape(count, 1000, 700)
        widths = cell_widths(count, columns)
        assert sum(widths) == columns * (-(-count // columns))


@needs_display
def test_replacing_cells_does_not_destroy_the_widgets_they_showed():
    """STB-02: removing a cell box disposed it, and GTK destroys its children.

    The box held the tab's own widget (the TerminalTab stack, and the VTE
    inside it), so every reflow killed the attach client: the session lived on
    but its terminal was destroyed.
    """
    grid = TerminalGrid()
    first = Gtk.Label(label="first")
    destroyed = []
    first.connect("destroy", lambda *_: destroyed.append(True))
    grid.set_cells([("A", first)])

    grid.set_cells([("B", Gtk.Label(label="second"))])

    assert destroyed == [], "a live widget must survive being shown in other cells"
    assert first.get_parent() is None, "it should be detached, not parented to a dead box"


@needs_display
def test_same_shape_allocations_leave_existing_frames_realized():
    """A size-allocate must not detach the frame that holds the focus (STB-02)."""
    grid = TerminalGrid()
    window = Gtk.Window()
    window.add(grid)
    grid.set_cells([("one", Gtk.Button(label="one")), ("two", Gtk.Button(label="two"))])
    window.show_all()
    grid.reflow(900, 600)
    frames = [frame for _, _, frame in grid.cells]
    unrealized = []
    for frame in frames:
        assert frame.get_realized()
        frame.connect("unrealize", lambda cell: unrealized.append(cell))

    allocation = grid.get_allocation()
    for difference in range(30):
        allocation.width = 900 + difference
        allocation.height = 600
        grid.size_allocate(allocation)

    assert grid.shape() == (2, 1)
    assert [frame for _, _, frame in grid.cells] == frames
    assert unrealized == []
    window.destroy()


@needs_display
def test_a_shape_change_keeps_the_keyboard_in_the_cell_that_had_it():
    """Changing geometry or reusing a cell keeps its keyboard focus."""
    grid = TerminalGrid()
    window = Gtk.Window()
    window.add(grid)
    first = Gtk.Button(label="one")
    second = Gtk.Button(label="two")
    grid.set_cells([("one", first), ("two", second)])
    window.show_all()
    window.present()
    grid.reflow(400, 300)

    first.grab_focus()
    assert window.get_focus() is first
    first_frame = grid.cells[0][2]
    second_frame = grid.cells[1][2]
    assert first_frame.get_style_context().has_class("aterm-focused")
    assert grid._cell_labels[first_frame].focus.get_visible()
    assert grid._cell_labels[first_frame].focus.get_text() == "Focused"
    assert not second_frame.get_style_context().has_class("aterm-focused")

    # A real shape change: two cells side by side become two stacked.
    grid.reflow(200, 600)

    assert grid.shape() == (1, 2)
    assert window.get_focus() is first, "the focused cell lost the keyboard"
    assert first_frame.get_style_context().has_class("aterm-focused")

    grid.set_cells([("two", second), ("renamed", first)])
    assert grid.cells[1][2] is first_frame
    assert grid._cell_labels[first_frame].title.get_text() == "renamed"
    assert window.get_focus() is first

    second.grab_focus()
    assert second_frame.get_style_context().has_class("aterm-focused")
    assert grid._cell_labels[second_frame].focus.get_visible()
    assert not first_frame.get_style_context().has_class("aterm-focused")
    assert not grid._cell_labels[first_frame].focus.get_visible()
    window.destroy()
