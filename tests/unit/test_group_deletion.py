import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm import dialogs
from aterm.app import create_application
from aterm.config import load_config, save_config
from aterm.model import AppState, Group, Project


def _display_available() -> bool:
    result = Gtk.init_check()
    return isinstance(result, tuple) and bool(result[0]) or bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _app(tmp_path, *, empty_group=True):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path / "one"))
    (tmp_path / "one").mkdir()
    groups = [Group(id="g_1", name="A", projects=[project])]
    if empty_group:
        groups.append(Group(id="g_2", name="banana", projects=[]))
    app.state = AppState(groups=groups)
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    return app


def test_deleting_an_empty_group_removes_it_from_config_and_navigator(
    tmp_path, monkeypatch
):
    app = _app(tmp_path)
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)

    assert app.delete_group("g_2") is True

    assert [g.name for g in app.state.groups] == ["A"]
    reloaded = load_config(app.config_path)
    assert [g.name for g in reloaded.groups] == ["A"]
    rows = [row[2] for row in app.navigator.store]
    assert "banana" not in rows


def test_deleting_a_group_with_projects_is_refused(tmp_path, monkeypatch):
    app = _app(tmp_path)
    errors = []
    monkeypatch.setattr(
        dialogs,
        "show_error",
        lambda parent, title, detail: errors.append((title, detail)),
    )
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)

    assert app.delete_group("g_1") is False

    assert [g.name for g in app.state.groups] == ["A", "banana"]
    assert errors and "not empty" in errors[0][0].lower()


def test_cancelling_the_confirmation_keeps_the_group(tmp_path, monkeypatch):
    app = _app(tmp_path)
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: False)

    assert app.delete_group("g_2") is False

    assert [g.name for g in app.state.groups] == ["A", "banana"]
    assert [g.name for g in load_config(app.config_path).groups] == ["A", "banana"]


def test_deleting_an_unknown_group_changes_nothing(tmp_path):
    app = _app(tmp_path)

    assert app.delete_group("g_missing") is False

    assert [g.name for g in app.state.groups] == ["A", "banana"]
