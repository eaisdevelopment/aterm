import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from gui_helpers import make_viewer_controller

from display_marker import needs_display

from aterm import dialogs
from aterm.config import ConfigError, load_config, save_config
from aterm.layout_editor import LayoutEditor
from aterm.model import AppState, Group, Project, Terminal, find_project
from aterm.state import StateStore


pytestmark = needs_display


@pytest.fixture
def layout(tmp_path):
    config_path = tmp_path / "aterm" / "config.json"
    state = AppState(
        groups=[
            Group(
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
            ),
            Group(
                id="g_2",
                name="B",
                projects=[Project(id="p_3", name="Three", path="/tmp/three")],
            ),
        ]
    )
    save_config(config_path, state)
    viewers = make_viewer_controller(state)
    editor = LayoutEditor(
        StateStore(state),
        viewers.workspace,
        viewers,
        persist=lambda layout: save_config(config_path, layout),
        window=lambda: None,
        closing=lambda: False,
        submit=lambda *_args: pytest.fail("unexpected file work"),
    )
    try:
        yield editor, state, config_path, viewers.workspace
    finally:
        viewers.workspace.reset()
        viewers.workspace.destroy()


def test_add_group_persists_after_existing_groups(layout):
    editor, state, config_path, _workspace = layout
    assert editor.add_group("C") is True
    assert [g.name for g in state.groups] == ["A", "B", "C"]
    assert [g.name for g in load_config(config_path).groups] == ["A", "B", "C"]


def test_rename_project_preserves_identity_and_path(layout):
    editor, state, config_path, _workspace = layout
    before = find_project(state, "p_1")
    assert editor.rename_project("p_1", "Renamed") is True
    assert find_project(state, "p_1") is before
    assert before.path == "/tmp/one"
    loaded = load_config(config_path)
    assert find_project(loaded, "p_1").name == "Renamed"


def test_move_project_reorders_within_its_group(layout):
    editor, state, config_path, _workspace = layout
    state.selected_project_id = "p_1"
    assert editor.set_project_order("manual") is True
    assert editor.move_project("p_2", -1) is True
    assert state.selected_project_id == "p_1"
    assert [p.id for p in state.groups[0].projects] == ["p_2", "p_1"]
    loaded = load_config(config_path)
    assert [p.id for p in loaded.groups[0].projects] == ["p_2", "p_1"]


def test_move_project_to_another_group_preserves_identity(layout):
    editor, state, _config_path, _workspace = layout
    before = find_project(state, "p_1")
    assert editor.move_project_to_group("p_1", "g_2") is True
    assert find_project(state, "p_1") is before
    assert before.path == "/tmp/one"
    assert [p.id for p in state.groups[1].projects] == ["p_3", "p_1"]


def test_move_group_reorders_display_only(layout):
    editor, state, config_path, _workspace = layout
    assert editor.move_group("g_2", -1) is True
    assert [g.id for g in state.groups] == ["g_2", "g_1"]
    loaded = load_config(config_path)
    assert [g.id for g in loaded.groups] == ["g_2", "g_1"]


def test_remove_project_with_terminals_is_refused(layout, monkeypatch):
    editor, state, _config_path, _workspace = layout
    errors = []
    monkeypatch.setattr(
        dialogs, "show_error", lambda *a, **k: errors.append(a)
    )
    assert editor.remove_project_entry("p_2") is False
    assert find_project(state, "p_2") is not None
    assert errors


def test_remove_empty_project_removes_only_the_entry(layout):
    editor, state, config_path, _workspace = layout
    assert editor.remove_project_entry("p_1") is True
    assert find_project(state, "p_1") is None
    loaded = load_config(config_path)
    assert find_project(loaded, "p_1") is None
    assert find_project(loaded, "p_2") is not None


class _FakeTab:
    def __init__(self):
        self.widget = Gtk.Label(label="tab")
        self.destroyed = 0

    def grab_focus(self):
        return None

    def destroy(self):
        self.destroyed += 1

    def disconnect_handlers(self):
        return None


def test_rename_terminal_persists_name_without_changing_identity(layout):
    editor, state, config_path, workspace = layout
    project = state.groups[0].projects[1]
    terminal = project.terminals[0]
    workspace.add_terminal(
        project, terminal, _FakeTab(), on_close=lambda *_: None
    )

    assert editor.rename_terminal(terminal.id, "Build") is True
    assert terminal.name == "Build"
    assert terminal.session_name == "aterm_t_1"
    assert (
        workspace.terminal_label_text(project.id, terminal.id) == "Build"
    )
    loaded = load_config(config_path)
    assert find_project(loaded, project.id).terminals[0].name == "Build"


def test_remove_project_closes_its_viewers(layout):
    editor, state, _config_path, workspace = layout
    project = state.groups[0].projects[0]
    tab = _FakeTab()
    workspace.add_viewer(
        project, "/tmp/file", tab, "file", on_close=lambda *_: None
    )

    assert editor.remove_project_entry(project.id) is True
    assert tab.destroyed == 1
    assert workspace.tab_for_viewer(project.id, "/tmp/file") is None


def test_save_failure_rolls_back_metadata(layout, monkeypatch):
    editor, state, config_path, _workspace = layout
    errors = []
    monkeypatch.setattr(
        dialogs, "show_error", lambda *a, **k: errors.append(a)
    )

    def fail_save(*args, **kwargs):
        raise ConfigError(config_path, "disk full")

    monkeypatch.setattr("test_group_actions.save_config", fail_save)
    assert editor.rename_project("p_1", "Renamed") is False
    assert find_project(state, "p_1").name == "One"
    assert errors


def test_order_changes_preserve_selection_and_manual_array(layout):
    editor, state, config_path, _workspace = layout
    state.selected_project_id = "p_1"
    assert not editor.move_project("p_2", -1)
    assert editor.set_project_order("manual")
    assert editor.place_project("p_2", "p_1", before=True)
    assert state.selected_project_id == "p_1"
    assert editor.set_project_order("alphabetical")
    assert [p.id for p in state.groups[0].projects] == ["p_2", "p_1"]
    assert state.selected_project_id == "p_1"
    assert load_config(config_path).project_order == "alphabetical"


def test_failed_order_write_restores_mode_and_sequence(layout, monkeypatch):
    editor, state, config_path, _workspace = layout
    state.selected_project_id = "p_1"
    before = config_path.read_bytes()
    monkeypatch.setattr(dialogs, "show_error", lambda *_args: None)
    def fail(_state):
        raise ConfigError(config_path, "disk full")
    editor._persist = fail
    assert not editor.set_project_order("manual")
    assert state.project_order == "alphabetical"
    state.project_order = "manual"
    assert not editor.place_project("p_2", "p_1", before=True)
    assert [p.id for p in state.groups[0].projects] == ["p_1", "p_2"]
    assert state.selected_project_id == "p_1" and config_path.read_bytes() == before
