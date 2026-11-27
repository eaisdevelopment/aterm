import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

import aterm.app as app_module
from aterm.app import create_application
from aterm.config import ConfigError, load_config, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.sets import list_sets, save_set


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class FakeTab:
    def __init__(self):
        self.widget = Gtk.Label(label="tab")
        self.destroyed = 0

    def grab_focus(self):
        return None

    def destroy(self):
        self.destroyed += 1

    def disconnect_handlers(self):
        return None


def _state(project_name="One", project_id="p_1", path="/tmp/one"):
    return AppState(
        groups=[
            Group(
                id="g_1",
                name="Group",
                projects=[
                    Project(id=project_id, name=project_name, path=path)
                ],
            )
        ]
    )


def _app(tmp_path, state=None):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    app.state = state or _state()
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    app._start_reconciliation = lambda: None
    return app


def test_save_current_set_writes_a_named_set(tmp_path):
    app = _app(tmp_path)

    assert app.save_current_set("Work") is True

    assert [item.name for item in list_sets(app.config_path)] == ["Work"]


def test_load_named_set_replaces_metadata_and_resets_tabs(tmp_path, monkeypatch):
    app = _app(tmp_path)
    project = app.state.groups[0].projects[0]
    old_tab = FakeTab()
    app.workspace.add_terminal(
        project,
        Terminal(id="t_old", name="Old"),
        old_tab,
        on_close=lambda *_: None,
    )
    other = _state("New", "p_2", "/tmp/two")
    saved = save_set(app.config_path, "Other", other)

    reconciled = []
    app._start_reconciliation = lambda: reconciled.append(True)
    monkeypatch.setattr(
        app_module,
        "run_metadata",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("loading a set must not call tmux")
        ),
    )

    assert app.load_named_set(saved.id) is True

    assert old_tab.destroyed == 1
    assert [
        project.name for group in app.state.groups for project in group.projects
    ] == ["New"]
    assert app.state.selected_project_id is None
    assert reconciled == [True]
    persisted = load_config(app.config_path)
    assert [
        project.name
        for group in persisted.groups
        for project in group.projects
    ] == ["New"]


def test_load_failure_leaves_the_current_layout_untouched(
    tmp_path, monkeypatch
):
    app = _app(tmp_path)
    project = app.state.groups[0].projects[0]
    tab = FakeTab()
    app.workspace.add_terminal(
        project,
        Terminal(id="t_old", name="Old"),
        tab,
        on_close=lambda *_: None,
    )
    saved = save_set(app.config_path, "Other", _state("New", "p_2", "/tmp/two"))
    errors = []
    monkeypatch.setattr(
        app_module.dialogs,
        "show_error",
        lambda *args, **kwargs: errors.append(args),
    )

    def fail_save(*args, **kwargs):
        raise ConfigError(app.config_path, "disk full")

    monkeypatch.setattr(app_module, "save_config", fail_save)

    assert app.load_named_set(saved.id) is False

    assert errors
    assert tab.destroyed == 0
    assert app.state.groups[0].projects[0].name == "One"


def test_delete_named_set(tmp_path):
    app = _app(tmp_path)
    saved = save_set(app.config_path, "Work", app.state)

    assert app.delete_named_set(saved.id) is True
    assert list_sets(app.config_path) == []


def test_missing_set_reports_an_error(tmp_path, monkeypatch):
    app = _app(tmp_path)
    errors = []
    monkeypatch.setattr(
        app_module.dialogs,
        "show_error",
        lambda *args, **kwargs: errors.append(args),
    )

    assert app.load_named_set("set_0000000000000000") is False
    assert errors
