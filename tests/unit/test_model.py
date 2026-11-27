import re

import pytest

from aterm.model import (
    AppState,
    Group,
    Project,
    Terminal,
    derive_session_name,
    find_group,
    find_project,
    find_terminal,
    iter_projects,
    move_project,
    new_id,
    remove_project,
)

SESSION_RE = re.compile(r"^aterm_[A-Za-z0-9_-]+$")


def test_derive_session_name_is_deterministic_and_safe():
    assert derive_session_name("t_abc123") == "aterm_t_abc123"
    assert SESSION_RE.fullmatch(derive_session_name("t_abc123"))
    assert derive_session_name("t_abc123") == derive_session_name("t_abc123")


@pytest.mark.parametrize("bad", ["", "bad id", "a.b", "a:b", "a/b", "x" * 65])
def test_derive_session_name_rejects_unsafe_ids(bad):
    with pytest.raises(ValueError):
        derive_session_name(bad)


def test_terminal_fills_session_name_from_id():
    terminal = Terminal(id="t_1", name="Terminal 1")
    assert terminal.session_name == "aterm_t_1"


def test_terminal_rejects_mismatched_session_name():
    with pytest.raises(ValueError):
        Terminal(id="t_1", name="Terminal 1", session_name="aterm_t_other")


def test_rename_keeps_terminal_identity_and_session():
    terminal = Terminal(id="t_1", name="Terminal 1")
    terminal.rename("Build")
    assert terminal.name == "Build"
    assert terminal.id == "t_1"
    assert terminal.session_name == "aterm_t_1"


def test_new_id_is_unique_safe_and_kind_prefixed():
    ids = [new_id("t") for _ in range(500)]
    assert len(set(ids)) == 500
    assert all(re.fullmatch(r"t_[0-9a-f]{16}", value) for value in ids)


def test_new_id_rejects_bad_kind():
    with pytest.raises(ValueError):
        new_id("bad kind")


def _state():
    p1 = Project(
        id="p_1",
        name="One",
        path="/tmp/one",
        terminals=[Terminal(id="t_1", name="T1")],
    )
    p2 = Project(id="p_2", name="Two", path="/tmp/two")
    g1 = Group(id="g_1", name="A", projects=[p1])
    g2 = Group(id="g_2", name="B", projects=[p2])
    return AppState(groups=[g1, g2])


def test_iter_projects_preserves_order():
    assert [p.id for p in iter_projects(_state())] == ["p_1", "p_2"]


def test_find_helpers():
    state = _state()
    assert find_group(state, "g_2").name == "B"
    assert find_project(state, "p_2").name == "Two"
    assert find_terminal(state, "t_1")[0].id == "p_1"
    assert find_terminal(state, "missing") is None


def test_move_project_preserves_identity_path_and_sessions():
    state = _state()
    before = find_project(state, "p_1")
    move_project(state, "p_1", "g_2")
    assert [p.id for p in state.groups[0].projects] == []
    assert [p.id for p in state.groups[1].projects] == ["p_2", "p_1"]
    assert find_project(state, "p_1") is before
    assert before.path == "/tmp/one"
    assert before.terminals[0].session_name == "aterm_t_1"


def test_remove_project_removes_only_the_entry():
    state = _state()
    removed = remove_project(state, "p_1")
    assert removed is not None and removed.path == "/tmp/one"
    assert find_project(state, "p_1") is None
    assert [p.id for p in state.groups[0].projects] == []


def test_display_names_over_200_characters_are_rejected():
    long_name = "x" * 201
    with pytest.raises(ValueError):
        Group(id="g_1", name=long_name)
    with pytest.raises(ValueError):
        Project(id="p_1", name=long_name, path="/tmp/x")
    with pytest.raises(ValueError):
        Terminal(id="t_1", name=long_name)


@pytest.mark.parametrize("path", ["/", "/tmp/x\x00y", "/" + "a" * 4096])
def test_project_paths_outside_schema_bounds_are_rejected(path):
    with pytest.raises(ValueError):
        Project(id="p_1", name="One", path=path)
