from unittest.mock import Mock

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm import dialogs
from aterm.config import load_config, save_config
from aterm.layout_editor import LayoutEditor
from aterm.model import AppState, Group, Project
from aterm.navigator import Navigator
from aterm.state import StateStore


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


@pytest.fixture
def layout(tmp_path):
    config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path / "one"))
    (tmp_path / "one").mkdir()
    state = AppState(
        groups=[
            Group(id="g_1", name="A", projects=[project]),
            Group(id="g_2", name="banana"),
        ]
    )
    save_config(config_path, state)
    navigator = Navigator(lambda _project_id: None)
    navigator.load(state)
    editor = LayoutEditor(
        StateStore(state, on_layout_change=lambda _selected: navigator.load(state)),
        Mock(),
        Mock(),
        persist=lambda layout: save_config(config_path, layout),
        window=lambda: None,
        closing=lambda: False,
        submit=lambda *_args: pytest.fail("unexpected file work"),
    )
    try:
        yield editor, state, config_path, navigator
    finally:
        navigator.destroy()


def test_deleting_an_empty_group_removes_it_from_config_and_navigator(
    layout, monkeypatch
):
    editor, state, config_path, navigator = layout
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)

    assert editor.delete_group("g_2") is True

    assert [g.name for g in state.groups] == ["A"]
    reloaded = load_config(config_path)
    assert [g.name for g in reloaded.groups] == ["A"]
    rows = [row[2] for row in navigator.store]
    assert "banana" not in rows


def test_deleting_a_group_with_projects_is_refused(layout, monkeypatch):
    editor, state, _config_path, _navigator = layout
    errors = []
    monkeypatch.setattr(
        dialogs,
        "show_error",
        lambda parent, title, detail: errors.append((title, detail)),
    )
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)

    assert editor.delete_group("g_1") is False

    assert [g.name for g in state.groups] == ["A", "banana"]
    assert errors and "not empty" in errors[0][0].lower()


def test_cancelling_the_confirmation_keeps_the_group(layout, monkeypatch):
    editor, state, config_path, _navigator = layout
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: False)

    assert editor.delete_group("g_2") is False

    assert [g.name for g in state.groups] == ["A", "banana"]
    assert [g.name for g in load_config(config_path).groups] == ["A", "banana"]


def test_deleting_an_unknown_group_changes_nothing(layout):
    editor, state, _config_path, _navigator = layout

    assert editor.delete_group("g_missing") is False

    assert [g.name for g in state.groups] == ["A", "banana"]
