import pytest

from aterm.model import (
    AppState,
    Group,
    Project,
    Terminal,
    add_group,
    find_group,
    find_project,
    move_project,
    remove_project,
    reorder_group,
    reorder_project,
)


def _state() -> AppState:
    g1 = Group(
        id="g_1",
        name="A",
        projects=[
            Project(id="p_1", name="One", path="/tmp/one"),
            Project(
                id="p_2",
                name="Two",
                path="/tmp/two",
                terminals=[Terminal(id="t_1", name="Terminal 1")],
            ),
        ],
    )
    g2 = Group(
        id="g_2",
        name="B",
        projects=[Project(id="p_3", name="Three", path="/tmp/three")],
    )
    return AppState(groups=[g1, g2])


def test_add_group_appends_with_a_stable_generated_id():
    state = _state()
    group = add_group(state, "New Group")
    assert state.groups[-1] is group
    assert group.name == "New Group"
    assert group.id.startswith("g_")
    assert find_group(state, group.id) is group


def test_add_group_rejects_an_empty_name():
    with pytest.raises(ValueError):
        add_group(_state(), "   ")


def test_reorder_group_changes_only_display_order():
    state = _state()
    assert reorder_group(state, "g_2", -1) is True
    assert [g.id for g in state.groups] == ["g_2", "g_1"]
    assert reorder_group(state, "g_2", -1) is False
    assert [g.id for g in state.groups] == ["g_2", "g_1"]


def test_reorder_project_changes_only_display_order():
    state = _state()
    assert reorder_project(state, "p_2", -1) is True
    assert [p.id for p in state.groups[0].projects] == ["p_2", "p_1"]
    assert reorder_project(state, "p_2", -1) is False
    assert [p.id for p in state.groups[0].projects] == ["p_2", "p_1"]


def test_move_project_between_groups_preserves_identity_path_and_terminals():
    state = _state()
    before = find_project(state, "p_2")
    move_project(state, "p_2", "g_2")
    assert find_project(state, "p_2") is before
    assert before.path == "/tmp/two"
    assert before.terminals[0].session_name == "aterm_t_1"
    assert [p.id for p in state.groups[0].projects] == ["p_1"]
    assert [p.id for p in state.groups[1].projects] == ["p_3", "p_2"]


def test_remove_project_removes_only_metadata():
    state = _state()
    removed = remove_project(state, "p_3")
    assert removed is not None
    assert removed.path == "/tmp/three"
    assert find_project(state, "p_3") is None
    assert state.groups[1].projects == []
