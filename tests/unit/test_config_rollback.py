"""A failed config write must not leave tab callbacks on detached objects.

`_commit` replaces `AppState` with a deep copy when the write fails, so the
objects a tab captured when it was built no longer belong to the live state.
Acting on them reported success while the stored configuration kept the old
value (ARCH-01).
"""

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

import aterm.app as app_module
from aterm.app import create_application
from aterm.config import ConfigError, load_config, save_config
from aterm.model import AppState, Group, Project, Terminal


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class FakeTab:
    """A stand-in for a terminal widget; the close path only reads its state."""

    def __init__(self):
        self.widget = Gtk.Label(label="tab")

    def state(self):
        return "ended"

    def grab_focus(self):
        return None

    def destroy(self):
        return None

    def disconnect_handlers(self):
        return None


def _app_with_tab(tmp_path):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    terminal = Terminal(id="t_1", name="Terminal 1")
    project = Project(
        id="p_1", name="One", path=str(tmp_path), terminals=[terminal]
    )
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    tab = FakeTab()
    # The callbacks the app really installs: they close over this project and
    # terminal, exactly as a tab built before a rollback would.
    app.workspace.add_terminal(
        project,
        terminal,
        tab,
        on_close=app.close_terminal,
        on_rename=app._prompt_rename_terminal,
    )
    return app, project, terminal, tab


def _fail_the_first_save(monkeypatch):
    real_save = save_config
    result = {"attempts": 0}

    def flaky_save(path, state):
        result["attempts"] += 1
        if result["attempts"] == 1:
            raise ConfigError(path, "disk full")
        return real_save(path, state)

    monkeypatch.setattr(app_module, "save_config", flaky_save)
    # The failure path reports through a modal dialog, which would block here.
    monkeypatch.setattr(
        app_module.dialogs, "show_error", lambda *args, **kwargs: None
    )
    return result


def _stored_names(app):
    stored = load_config(app.config_path)
    return [
        terminal.name
        for group in stored.groups
        for project in group.projects
        for terminal in project.terminals
    ]


def test_a_rename_retried_from_the_same_tab_reaches_disk(tmp_path, monkeypatch):
    app, project, terminal, _tab = _app_with_tab(tmp_path)
    _fail_the_first_save(monkeypatch)

    assert app.rename_terminal(project, terminal, "First") is False
    assert app.rename_terminal(project, terminal, "Second") is True

    assert _stored_names(app) == ["Second"]
    assert app.workspace.terminal_label_text("p_1", "t_1") == "Second"


def test_a_close_after_a_failed_write_removes_the_entry(tmp_path, monkeypatch):
    app, project, terminal, _tab = _app_with_tab(tmp_path)
    _fail_the_first_save(monkeypatch)
    monkeypatch.setattr(
        app_module.dialogs, "confirm_close", lambda *args, **kwargs: True
    )

    assert app.rename_terminal(project, terminal, "First") is False
    app.close_terminal(project, terminal)

    # The tab is gone; the stored configuration must not still list it, or a
    # restart would bring the terminal (and its session) back.
    assert _stored_names(app) == []
    assert app.workspace.tab_for("p_1", "t_1") is None
