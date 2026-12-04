import gi

gi.require_version("Gtk", "3.0")


from display_marker import needs_display

from aterm.model import AppState, Group, Project
from aterm.navigator import COL_ID, COL_KIND, COL_NAME, Navigator


pytestmark = needs_display


def _state() -> AppState:
    return AppState(
        groups=[
            Group(
                id="g_1",
                name="A",
                projects=[
                    Project(id="p_1", name="One", path="/tmp/one"),
                    Project(id="p_2", name="Two", path="/tmp/two"),
                ],
            ),
            Group(
                id="g_2",
                name="B",
                projects=[Project(id="p_3", name="Three", path="/tmp/three")],
            ),
        ]
    )


def _group_iter(nav: Navigator, index: int):
    return nav.store.iter_nth_child(None, index)


def test_grid_tooltip_targets_the_group_icon():
    nav = Navigator()
    nav.load(_state())
    row = _group_iter(nav, 0)
    path = nav.store.get_path(row)
    seen = []

    class View:
        def get_tooltip_context(self, x, y, keyboard_tip):
            return True, x, y, nav.store, path, row

        def get_path_at_pos(self, x, y):
            column = nav.view.get_column(x)
            return path, column, 0, y

        def set_tooltip_cell(self, tooltip, row_path, column, renderer):
            seen.append((row_path.to_string(), column, renderer))

    class Tooltip:
        def set_text(self, value):
            seen.append(value)

    view, tooltip = View(), Tooltip()
    assert not nav._on_project_tooltip(view, 0, 0, False, tooltip)
    assert nav._on_project_tooltip(view, 1, 0, False, tooltip)
    assert seen == [
        "Show this group's terminal grid",
        ("0", nav.view.get_column(1), None),
    ]


def test_load_builds_groups_then_projects_in_order():
    nav = Navigator(on_project_selected=lambda project_id, focus: None)
    nav.load(_state())

    assert nav.store.iter_n_children(None) == 2
    first = _group_iter(nav, 0)
    assert nav.store.get_value(first, COL_KIND) == "group"
    assert nav.store.get_value(first, COL_NAME) == "A"
    assert nav.store.iter_n_children(first) == 2
    assert nav.store.get_value(
        nav.store.iter_nth_child(first, 0), COL_NAME
    ) == "One"
    assert nav.store.get_value(
        nav.store.iter_nth_child(first, 1), COL_NAME
    ) == "Two"

    second = _group_iter(nav, 1)
    assert nav.store.get_value(second, COL_KIND) == "group"
    assert nav.store.get_value(
        nav.store.iter_nth_child(second, 0), COL_ID
    ) == "p_3"


def test_projects_sort_by_casefolded_name_without_changing_layout_or_selection():
    state = _state()
    first, second = state.groups
    first.name, second.name = "Z group", "A group"
    first.projects = [
        Project("p_z", "zebra", "/tmp/zebra"),
        Project("p_a", "alpha", "/tmp/alpha"),
        Project("p_d", "STRASSE", "/tmp/strasse-one"),
        Project("p_f", "Straße", "/tmp/strasse-two"),
        Project("p_c", "Beta", "/tmp/beta"),
    ]
    state.selected_project_id = "p_f"
    seen = []
    nav = Navigator(on_project_selected=lambda project_id, focus: seen.append((project_id, focus)))
    nav.load(state)

    def displayed():
        group = _group_iter(nav, 0)
        return [row[COL_ID] for row in nav.store[nav.store.get_path(group)].iterchildren()]

    assert displayed() == ["p_a", "p_c", "p_d", "p_f", "p_z"]
    assert [row[COL_NAME] for row in nav.store] == ["Z group", "A group"]
    assert [project.id for project in first.projects] == ["p_z", "p_a", "p_d", "p_f", "p_c"]
    assert nav.selected_project_id() == "p_f"
    assert seen == [("p_f", True)]

    first.projects[3].rename("aardvark")
    nav.load(state)

    assert displayed() == ["p_f", "p_a", "p_c", "p_d", "p_z"]
    assert nav.selected_project_id() == "p_f"
    assert seen == [("p_f", True)]


def test_group_rows_cannot_be_selected_and_project_selection_notifies():
    seen = []
    nav = Navigator(on_project_selected=lambda project_id, focus: seen.append((project_id, focus)))
    nav.load(_state())

    selection = nav.view.get_selection()
    group_iter = _group_iter(nav, 0)
    selection.select_iter(group_iter)
    assert seen == []
    assert nav.selected_project_id() is None

    nav.view.expand_row(nav.store.get_path(group_iter), False)
    project_iter = nav.store.iter_nth_child(group_iter, 0)
    selection.select_iter(project_iter)
    assert seen == [("p_1", False)]
    assert nav.selected_project_id() == "p_1"


def test_select_project_expands_its_group_and_notifies():
    seen = []
    nav = Navigator(on_project_selected=lambda project_id, focus: seen.append((project_id, focus)))
    nav.load(_state())
    seen.clear()

    assert nav.select_project("p_3") is True
    assert seen == [("p_3", True)]
    assert nav.selected_project_id() == "p_3"
    assert nav.view.row_expanded(nav.store.get_path(_group_iter(nav, 1)))


def test_selected_project_survives_reload():
    seen = []
    nav = Navigator(on_project_selected=lambda project_id, focus: seen.append((project_id, focus)))
    nav.load(_state())
    nav.select_project("p_2")
    seen.clear()

    nav.load(_state())
    assert nav.selected_project_id() == "p_2"
    # The row is reselected, but the selection did not change, so the app is
    # not asked to switch again (ARCH-02).
    assert seen == []


def test_reactivating_the_selected_project_refreshes_it():
    seen = []
    nav = Navigator(on_project_selected=lambda project_id, focus: seen.append((project_id, focus)))
    nav.load(_state())
    group = _group_iter(nav, 0)
    nav.view.expand_row(nav.store.get_path(group), False)
    project = nav.store.iter_nth_child(group, 0)
    nav.view.get_selection().select_iter(project)
    assert seen == [("p_1", False)]

    seen.clear()
    nav.view.emit("row-activated", nav.store.get_path(project), None)

    assert seen == [("p_1", True)]


def test_reloading_with_the_same_selection_does_not_notify_again():
    """A metadata commit must not re-send a selection that did not change.

    The notification re-roots the file tree and leaves the grid, so every
    rename would otherwise move the user's place (ARCH-02).
    """
    seen = []
    nav = Navigator(on_project_selected=lambda project_id, focus: seen.append(project_id))
    nav.load(_state())
    nav.select_project("p_2")
    seen.clear()

    nav.load(_state())

    assert nav.selected_project_id() == "p_2"
    assert seen == []


def test_reloading_keeps_expanded_groups_open():
    nav = Navigator(on_project_selected=lambda project_id, focus: None)
    nav.load(_state())
    second = _group_iter(nav, 1)
    path = nav.store.get_path(second)
    nav.view.expand_row(path, False)

    nav.load(_state())

    restored = _group_iter(nav, 1)
    assert nav.view.row_expanded(nav.store.get_path(restored))
