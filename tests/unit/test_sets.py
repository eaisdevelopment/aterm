import json

import pytest

from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal
from aterm.sets import (
    SetError,
    delete_set,
    list_sets,
    load_set,
    save_set,
    saved_terminal_hints,
    sets_directory,
)


def _state(project_name="One", terminal_name="Terminal 1"):
    return AppState(
        groups=[
            Group(
                id="g_1",
                name="Group",
                projects=[
                    Project(
                        id="p_1",
                        name=project_name,
                        path="/tmp/one",
                        terminals=[
                            Terminal(
                                id="t_1",
                                name=terminal_name,
                                session_name="aterm_t_1",
                            )
                        ],
                    )
                ],
            )
        ]
    )


def _config(tmp_path):
    return tmp_path / "aterm" / "config.json"


def test_save_and_load_round_trip(tmp_path):
    config = _config(tmp_path)
    saved = save_set(config, "Work", _state())

    assert saved.name == "Work"
    assert saved.path.parent == sets_directory(config)
    assert saved.path.exists()
    listed = list_sets(config)
    assert [item.name for item in listed] == ["Work"]

    loaded_set, state = load_set(config, saved.id)
    assert loaded_set.id == saved.id
    assert state.groups[0].projects[0].name == "One"
    assert state.groups[0].projects[0].terminals[0].session_name == "aterm_t_1"


def test_a_named_layout_snapshots_only_the_visible_hierarchy(tmp_path):
    state = _state()
    state.outside_layout.append(OutsideTerminal(Terminal("t_other", "Agent"), "p_other", "Other"))
    config = _config(tmp_path)

    saved = save_set(config, "Work", state)
    _, restored = load_set(config, saved.id)

    assert set(json.loads(saved.path.read_text())) == {"name", "groups", "project_order"}
    assert restored.groups == state.groups
    assert restored.outside_layout == []


def test_saved_layouts_leave_marks_in_the_config(tmp_path):
    state = _state()
    state.groups[0].projects[0].terminals[0].marked = True
    config = _config(tmp_path)
    saved = save_set(config, "Work", state)
    data = json.loads(saved.path.read_text())
    terminal = data["groups"][0]["projects"][0]["terminals"][0]
    assert "marked" not in terminal

    terminal["marked"] = True
    saved.path.write_text(json.dumps(data))
    _, layout = load_set(config, saved.id)
    assert layout.groups[0].projects[0].terminals[0].marked is False
    with pytest.raises(SetError, match="unknown fields.*marked"):
        save_set(config, "Work", state)


def test_saved_terminal_hints_require_agreement_between_layouts(tmp_path):
    config = _config(tmp_path)
    save_set(config, "First", _state(terminal_name="Agent"))
    save_set(config, "Second", _state(terminal_name="Agent"))
    assert saved_terminal_hints(config, {"aterm_t_1"}) == {"aterm_t_1": "Agent"}

    save_set(config, "Third", _state(terminal_name="Renamed"))
    assert saved_terminal_hints(config, {"aterm_t_1"}) == {}


def test_saving_the_same_name_overwrites_the_same_file(tmp_path):
    config = _config(tmp_path)
    first = save_set(config, "Work", _state("One"))
    second = save_set(config, "Work", _state("Two"))

    assert second.id == first.id
    assert len(list_sets(config)) == 1
    _, state = load_set(config, second.id)
    assert state.groups[0].projects[0].name == "Two"


@pytest.mark.parametrize("nested", [False, True])
def test_overwrite_keeps_a_saved_layout_with_unknown_fields(tmp_path, nested):
    config = _config(tmp_path)
    saved = save_set(config, "Work", _state())
    data = json.loads(saved.path.read_bytes())
    record = data["groups"][0]["projects"][0] if nested else data
    record["from_the_future"] = True
    original = json.dumps(data).encode("utf-8")
    saved.path.write_bytes(original)

    assert not list_sets(config)[0].unreadable
    with pytest.raises(SetError, match="unknown fields.*from_the_future"):
        save_set(config, "Work", _state("Two"))

    assert saved.path.read_bytes() == original


def test_list_marks_invalid_files_unreadable(tmp_path):
    """STB-09: a broken layout is listed as broken, not silently dropped."""
    config = _config(tmp_path)
    save_set(config, "Good", _state())
    directory = sets_directory(config)
    (directory / "set_0000000000000000.json").write_text("{ bad", encoding="utf-8")
    (directory / "set_1111111111111111.json").write_text(
        json.dumps({"name": "", "groups": []}), encoding="utf-8"
    )

    listed = list_sets(config)

    good = [item for item in listed if not item.unreadable]
    broken = [item for item in listed if item.unreadable]
    assert [item.name for item in good] == ["Good"]
    assert {item.id for item in broken} == {
        "set_0000000000000000",
        "set_1111111111111111",
    }


@pytest.mark.parametrize("name", ["", "   ", "x" * 201, None])
def test_invalid_names_are_rejected(tmp_path, name):
    with pytest.raises(SetError):
        save_set(_config(tmp_path), name, _state())


def test_missing_and_corrupt_sets_raise_set_error(tmp_path):
    config = _config(tmp_path)
    with pytest.raises(SetError):
        load_set(config, "set_0000000000000000")

    save_set(config, "Good", _state())
    path = sets_directory(config) / "set_2222222222222222.json"
    path.write_text("not json", encoding="utf-8")
    with pytest.raises(SetError):
        load_set(config, path.stem)


def test_delete_set(tmp_path):
    config = _config(tmp_path)
    saved = save_set(config, "Work", _state())

    assert delete_set(config, saved.id) is True
    assert list_sets(config) == []
    assert delete_set(config, saved.id) is False


def test_set_ids_cannot_escape_the_sets_directory(tmp_path):
    with pytest.raises(SetError):
        load_set(_config(tmp_path), "../config")
