"""STB-09: Save As survives a deleted file, and one bad layout cannot empty the menu."""

from __future__ import annotations

import json

import pytest

from aterm.sets import SetError, list_sets, save_set
from aterm.tabmenu import SAVE_AS, actions_for
from aterm.model import AppState, Group, Project


def _state(name="One"):
    return AppState(groups=[Group(id="g_1", name="G", projects=[Project(id="p_1", name=name, path="/tmp/one")])])


def _actions(editable=True, exists=False, dirty=True):
    return {
        action.id: action
        for action in actions_for(
            editable=editable,
            exists=exists,
            line_numbers=False,
            has_other_tabs=False,
            dirty=dirty,
        )
    }


def test_save_as_is_offered_for_a_deleted_file_with_unsaved_edits():
    """The deleted file's only way out is Save As, so it must be enabled."""
    actions = _actions(editable=True, exists=False, dirty=True)

    assert actions[SAVE_AS].enabled is True


def test_a_save_on_a_deleted_file_stays_disabled():
    """Save itself would recreate the file the user deleted."""
    from aterm.tabmenu import SAVE

    actions = _actions(editable=True, exists=False, dirty=True)

    assert actions[SAVE].enabled is False


def test_an_unreadable_layout_is_listed_beside_the_good_ones(tmp_path):
    config = tmp_path / "aterm" / "config.json"
    config.parent.mkdir(parents=True)
    good = save_set(config, "Good", _state("Good"))
    directory = good.path.parent
    (directory / "set_ffffffffffffffff.json").write_bytes(b"\xff\xfe not utf-8")

    listed = list_sets(config)

    names = {item.name for item in listed}
    assert "Good" in names
    assert len(listed) == 2, "an unreadable layout is still a layout the user saved"
    broken = next(item for item in listed if item.id == "set_ffffffffffffffff")
    assert broken.unreadable is True


def test_a_deeply_nested_layout_is_unreadable_not_a_crash(tmp_path):
    config = tmp_path / "aterm" / "config.json"
    config.parent.mkdir(parents=True)
    good = save_set(config, "Good", _state("Good"))
    directory = good.path.parent
    deep = "[" * 4000 + "]" * 4000
    (directory / "set_eeeeeeeeeeeeeeee.json").write_text(deep, encoding="utf-8")

    listed = list_sets(config)

    assert any(item.unreadable for item in listed)
    assert any(item.name == "Good" for item in listed)


def test_loading_a_named_unreadable_layout_raises_set_error(tmp_path):
    from aterm.sets import load_set

    config = tmp_path / "aterm" / "config.json"
    config.parent.mkdir(parents=True)
    good = save_set(config, "Good", _state("Good"))
    (good.path.parent / "set_dddddddddddddddd.json").write_bytes(b"\xff\xfe")

    with pytest.raises(SetError):
        load_set(config, "set_dddddddddddddddd")


def test_the_conflict_text_names_the_save_as_route(tmp_path):
    from aterm.dialogs import conflict_text

    _title, detail = conflict_text(str(tmp_path / "notes.txt"))

    assert "Save As" in detail
