import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

import aterm.app as app_module
from aterm.app import create_application
from aterm.config import ConfigError, load_config, save_config
from aterm.model import AppState, Group, Project, Terminal, find_project


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _app(tmp_path):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    app.state = AppState(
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
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    return app


def test_add_group_persists_and_selects_it(tmp_path):
    app = _app(tmp_path)
    assert app.add_group("C") is True
    assert [g.name for g in app.state.groups] == ["A", "B", "C"]
    assert [g.name for g in load_config(app.config_path).groups] == ["A", "B", "C"]


def test_rename_project_preserves_identity_and_path(tmp_path):
    app = _app(tmp_path)
    before = find_project(app.state, "p_1")
    assert app.rename_project("p_1", "Renamed") is True
    assert find_project(app.state, "p_1") is before
    assert before.path == "/tmp/one"
    loaded = load_config(app.config_path)
    assert find_project(loaded, "p_1").name == "Renamed"


def test_move_project_reorders_within_its_group(tmp_path):
    app = _app(tmp_path)
    assert app.move_project("p_2", -1) is True
    assert [p.id for p in app.state.groups[0].projects] == ["p_2", "p_1"]
    loaded = load_config(app.config_path)
    assert [p.id for p in loaded.groups[0].projects] == ["p_2", "p_1"]


def test_move_project_to_another_group_preserves_identity(tmp_path):
    app = _app(tmp_path)
    before = find_project(app.state, "p_1")
    assert app.move_project_to_group("p_1", "g_2") is True
    assert find_project(app.state, "p_1") is before
    assert before.path == "/tmp/one"
    assert [p.id for p in app.state.groups[1].projects] == ["p_3", "p_1"]


def test_move_group_reorders_display_only(tmp_path):
    app = _app(tmp_path)
    assert app.move_group("g_2", -1) is True
    assert [g.id for g in app.state.groups] == ["g_2", "g_1"]
    loaded = load_config(app.config_path)
    assert [g.id for g in loaded.groups] == ["g_2", "g_1"]


def test_remove_project_with_terminals_is_refused(tmp_path, monkeypatch):
    app = _app(tmp_path)
    errors = []
    monkeypatch.setattr(
        app_module.dialogs, "show_error", lambda *a, **k: errors.append(a)
    )
    assert app.remove_project_entry("p_2") is False
    assert find_project(app.state, "p_2") is not None
    assert errors


def test_remove_empty_project_removes_only_the_entry(tmp_path):
    app = _app(tmp_path)
    assert app.remove_project_entry("p_1") is True
    assert find_project(app.state, "p_1") is None
    loaded = load_config(app.config_path)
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


def test_rename_terminal_persists_name_without_changing_identity(tmp_path):
    app = _app(tmp_path)
    project = app.state.groups[0].projects[1]
    terminal = project.terminals[0]
    app.workspace.add_terminal(
        project, terminal, _FakeTab(), on_close=lambda *_: None
    )

    assert app.rename_terminal(project, terminal, "Build") is True
    assert terminal.name == "Build"
    assert terminal.session_name == "aterm_t_1"
    assert (
        app.workspace.terminal_label_text(project.id, terminal.id) == "Build"
    )
    loaded = load_config(app.config_path)
    assert find_project(loaded, project.id).terminals[0].name == "Build"


def test_remove_project_closes_its_viewers(tmp_path):
    app = _app(tmp_path)
    project = app.state.groups[0].projects[0]
    tab = _FakeTab()
    app.workspace.add_viewer(
        project, "/tmp/file", tab, "file", on_close=lambda *_: None
    )

    assert app.remove_project_entry(project.id) is True
    assert tab.destroyed == 1
    assert app.workspace.tab_for_viewer(project.id, "/tmp/file") is None


def test_save_failure_rolls_back_metadata(tmp_path, monkeypatch):
    app = _app(tmp_path)
    errors = []
    monkeypatch.setattr(
        app_module.dialogs, "show_error", lambda *a, **k: errors.append(a)
    )

    def fail_save(*args, **kwargs):
        raise ConfigError(app.config_path, "disk full")

    monkeypatch.setattr(app_module, "save_config", fail_save)
    assert app.rename_project("p_1", "Renamed") is False
    assert find_project(app.state, "p_1").name == "One"
    assert errors
