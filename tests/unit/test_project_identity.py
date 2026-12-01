"""A project is a directory, once: duplicates and same-name projects (UX-13)."""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm import dialogs
from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _app(tmp_path):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    first = tmp_path / "api"
    first.mkdir()
    project = Project(id="p_1", name="api", path=str(first))
    app.state = AppState(groups=[Group(id="g_1", name="Work", projects=[project])])
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    app.window = object()
    return app, project, first


def _errors(monkeypatch):
    seen = []
    monkeypatch.setattr(
        dialogs, "show_error", lambda *args, **kwargs: seen.append(args)
    )
    return seen


def test_adding_the_same_directory_twice_is_refused(tmp_path, monkeypatch):
    app, project, first = _app(tmp_path)
    errors = _errors(monkeypatch)

    added = app.add_project_path(str(first))

    assert added is False
    assert [p.id for p in app.state.groups[0].projects] == ["p_1"]
    title, detail = errors[0][1], errors[0][2]
    assert "already" in (title + detail).lower()
    assert project.name in detail


def test_adding_the_same_directory_through_a_symlink_is_refused(tmp_path, monkeypatch):
    app, project, first = _app(tmp_path)
    errors = _errors(monkeypatch)
    link = tmp_path / "api-link"
    os.symlink(first, link)

    added = app.add_project_path(str(link))

    assert added is False
    assert len(app.state.groups[0].projects) == 1
    assert errors


def test_two_projects_with_the_same_basename_are_told_apart(tmp_path):
    app, project, first = _app(tmp_path)
    second = tmp_path / "other" / "api"
    second.mkdir(parents=True)
    other = Project(id="p_2", name="api", path=str(second))
    app.state.groups[0].projects.append(other)

    app.navigator.load(app.state)

    labels = [
        label
        for label in app.navigator.project_labels()
        if label and label.startswith("api")
    ]
    assert len(labels) == 2
    assert labels[0] != labels[1]
    assert "other" in labels[1] or "other" in labels[0]


def test_a_unique_project_name_is_left_alone(tmp_path):
    app, project, first = _app(tmp_path)

    app.navigator.load(app.state)

    assert app.navigator.project_labels() == ["api"]
