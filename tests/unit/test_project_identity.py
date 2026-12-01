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


def _inline(app, monkeypatch):
    """Run the duplicate check immediately, as the completion path expects."""

    class _Done:
        def __init__(self, value=None, error=None):
            self._value, self._error = value, error

        def result(self):
            if self._error:
                raise self._error
            return self._value

    def runner(work, done, *args):
        try:
            value = work()
        except Exception as exc:  # noqa: BLE001 - the app reports it
            done(_Done(error=exc), *args)
            return
        done(_Done(value=value), *args)

    monkeypatch.setattr(app, "_run_file_background", runner)


def test_adding_the_same_directory_twice_is_refused(tmp_path, monkeypatch):
    app, project, first = _app(tmp_path)
    errors = _errors(monkeypatch)
    _inline(app, monkeypatch)

    added = app.add_project_path(str(first))

    # The path is usable, so the call is accepted; the verdict arrives in the
    # completion, where nothing is added.
    assert added is True
    assert [p.id for p in app.state.groups[0].projects] == ["p_1"]
    title, detail = errors[0][1], errors[0][2]
    assert "already" in (title + detail).lower()
    assert project.name in detail


def test_adding_the_same_directory_through_a_symlink_is_refused(tmp_path, monkeypatch):
    app, project, first = _app(tmp_path)
    errors = _errors(monkeypatch)
    _inline(app, monkeypatch)
    link = tmp_path / "api-link"
    os.symlink(first, link)

    added = app.add_project_path(str(link))

    assert added is True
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


class _Done:
    def __init__(self, value=None, error=None):
        self._value, self._error = value, error

    def result(self):
        if self._error:
            raise self._error
        return self._value


def test_the_slow_realpath_check_never_runs_on_the_gtk_thread(tmp_path, monkeypatch):
    """os.path.realpath can hang on a stalled mount, and this repo is on one."""
    import threading

    app, project, first = _app(tmp_path)
    _errors(monkeypatch)
    pending = []
    monkeypatch.setattr(
        app,
        "_run_file_background",
        lambda work, done, *args: pending.append((work, done, args)),
    )
    threads = []
    real = os.path.realpath

    def spy(path, *args, **kwargs):
        threads.append(threading.current_thread())
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os.path, "realpath", spy)

    app.add_project_path(str(first))

    assert pending, "the duplicate check must be handed to a worker"
    assert threads == [], "realpath must not run on the calling thread"

    work, done, args = pending[0]
    worker = threading.Thread(target=lambda: done(_Done(work()), *args))
    worker.start()
    worker.join()

    assert threads and all(t is not threading.main_thread() for t in threads)
    assert len(app.state.groups[0].projects) == 1, "the duplicate is still refused"



def test_two_adds_started_together_add_the_directory_once(tmp_path, monkeypatch):
    """Each duplicate check sees the state before the other add completes."""
    app, _project, _first = _app(tmp_path)
    errors = _errors(monkeypatch)
    second = tmp_path / "billing"
    second.mkdir()

    class _NoDuplicate:
        def result(self):
            return None  # the worker ran before either add reached the state

    app._finish_add_project(_NoDuplicate(), str(second), "g_1")
    app._finish_add_project(_NoDuplicate(), str(second), "g_1")

    paths = [os.path.normpath(p.path) for p in app.state.groups[0].projects]
    assert paths.count(os.path.normpath(str(second))) == 1
    assert errors, "the second add must be refused, not silently dropped"
