import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

from aterm.model import AppState, Group, Project
from aterm.navigator import COL_ID, COL_KIND, COL_NAME, Navigator


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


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


def test_a_path_with_markup_characters_is_escaped_for_the_tooltip(tmp_path):
    """The tooltip column is Pango markup: an unescaped & is invalid and warns."""
    import gi as _gi

    _gi.require_version("Pango", "1.0")
    from gi.repository import Pango

    from aterm.model import Group, Project

    directory = tmp_path / "R&D <lab>"
    directory.mkdir()
    project = Project(id="p_1", name="One", path=str(directory))
    state = AppState(groups=[Group(id="g_1", name="G", projects=[project])])
    seen = []
    nav = Navigator(on_project_selected=lambda project_id, focus: seen.append(project_id))
    nav.load(state)

    group_iter = nav.store.get_iter_first()
    project_iter = nav.store.iter_children(group_iter)
    column = nav.store.get_value(project_iter, 4)

    assert column is not None and column != str(directory)
    # It must parse as Pango markup, which the raw path does not.
    ok, _attrs, _text, _accel = Pango.parse_markup(column, -1, "\0")
    assert ok is True
