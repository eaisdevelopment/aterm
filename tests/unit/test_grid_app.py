import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from gui_helpers import build_test_window, wait_for_listed_file

from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project, Terminal


def _display_available() -> bool:
    result = Gtk.init_check()
    return isinstance(result, tuple) and bool(result[0]) or bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class _Tab:
    def __init__(self, name):
        self.widget = Gtk.Label(label=name)

    def grab_focus(self):
        pass

    def destroy(self):
        self.widget.destroy()

    def disconnect_handlers(self):
        pass


def _app(tmp_path):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path / "one"))
    (tmp_path / "one").mkdir()
    group = Group(id="g_1", name="PO", projects=[project])
    app.state = AppState(groups=[group])
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    app.navigator.select_project(project.id)
    app.workspace.add_terminal(
        project, Terminal(id="t_1", name="one"), _Tab("one"), on_close=lambda *_: None
    )
    return app, group, project


def test_the_group_action_tiles_that_groups_terminals(tmp_path):
    app, group, project = _app(tmp_path)

    app.show_group_grid(group.id)

    assert app.workspace.grid_active() is True
    assert app.workspace.visible_child_name() == "grid"


def test_renaming_another_project_keeps_the_grid_and_file_root(tmp_path):
    app, group, project = _app(tmp_path)
    marker = tmp_path / "one" / "grid-project.txt"
    marker.touch()
    app.refresh_file_tree()
    other = Project(id="p_2", name="Two", path=str(tmp_path))
    group.projects.append(other)
    app.navigator.load(app.state)
    app.show_group_grid(group.id)
    terminal = app.workspace.tab_for(project.id, "t_1")
    parent = terminal.widget.get_parent()

    assert app.rename_project(other.id, "Renamed") is True

    assert app.workspace.visible_child_name() == "grid"
    assert app.state.selected_project_id == project.id
    assert wait_for_listed_file(app, str(marker))
    assert terminal.widget.get_parent() is parent


def test_selecting_a_project_returns_to_the_normal_tabs(tmp_path):
    app, group, project = _app(tmp_path)
    app.show_group_grid(group.id)

    app.on_project_selected(project.id)

    assert app.workspace.grid_active() is False
    assert app.workspace.visible_child_name() == project.id


def test_an_unknown_group_does_not_enter_the_grid(tmp_path):
    app, group, project = _app(tmp_path)

    app.show_group_grid("g_missing")

    assert app.workspace.grid_active() is False


def test_opening_a_file_while_the_grid_is_open_restores_the_terminals(tmp_path):
    """UX-01: the grid keeps the VTE widgets; showing a project must take them back."""
    app, group, project = _app(tmp_path)
    app.show_group_grid(group.id)
    entry = app.workspace._projects[project.id].tabs["t_1"]
    terminal_widget = entry.tab.widget

    app.workspace.add_viewer(
        project,
        "/tmp/notes.txt",
        _Tab("notes"),
        "notes.txt",
        on_close=lambda *_: None,
    )

    assert app.workspace.grid_active() is False
    assert terminal_widget.get_parent() is entry.page
    assert app.workspace.visible_child_name() == project.id


def _built(tmp_path):

    app, group, project = _app(tmp_path)
    app.window = build_test_window(app)
    app.navigator.select_project(project.id)
    return app, group, project


def test_entering_a_grid_makes_add_terminal_insensitive(tmp_path):
    """A '+' in grid mode had no defined target, and could launch into another project."""
    app, group, _project = _built(tmp_path)

    app.show_group_grid(group.id)

    assert app.add_terminal_button.get_sensitive() is False
    tooltip = (app.add_terminal_button.get_tooltip_text() or "").lower()
    assert "choose a project" in tooltip


def test_no_terminal_is_created_while_the_grid_is_shown(tmp_path, monkeypatch):
    app, group, project = _built(tmp_path)
    app.show_group_grid(group.id)
    created = []
    monkeypatch.setattr(
        "aterm.terminal_creation.register_terminal",
        lambda *args, **kwargs: created.append(True),
    )
    # Nothing beyond the guard may run: this test asks only whether creation
    # was attempted at all.
    monkeypatch.setattr(app.work, "submit_session", lambda *args, **kwargs: None)

    app.on_add_terminal()

    assert created == []
    assert len(project.terminals) == 0


def test_the_add_button_names_its_target_project(tmp_path):
    app, _group, project = _built(tmp_path)

    app.on_project_selected(project.id)

    assert project.name in app.add_terminal_button.get_label()
    assert app.add_terminal_button.get_sensitive() is True


class _Future:
    def __init__(self, value=None, error=None):
        self._value, self._error = value, error

    def result(self):
        if self._error:
            raise self._error
        return self._value


def test_a_creation_finishing_during_a_grid_leaves_add_insensitive(tmp_path, monkeypatch):
    """The completion path set sensitivity directly and forgot the grid."""
    app, group, _project = _built(tmp_path)
    app.tmux_path = "/usr/bin/true"
    pending = []
    monkeypatch.setattr(app.work, "submit_session", lambda *job: pending.append(job))
    monkeypatch.setattr(app.attachment, "attach", lambda *args: None)
    app.on_add_terminal()
    _work, done, *args = pending.pop(0)

    app.show_group_grid(group.id)
    done(_Future(), *args)

    assert app.add_terminal_button.get_sensitive() is False


def test_back_to_tabs_reenables_add_for_the_project(tmp_path):
    """Leaving the grid through its own button must re-sync the control."""
    app, group, project = _built(tmp_path)

    app.show_group_grid(group.id)
    app.workspace.exit_grid()

    assert app.add_terminal_button.get_sensitive() is True
    assert project.name in app.add_terminal_button.get_label()
