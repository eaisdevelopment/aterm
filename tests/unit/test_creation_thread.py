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


class _Future:
    def __init__(self, value=None, error=None):
        self._value, self._error = value, error

    def result(self):
        if self._error:
            raise self._error
        return self._value


class _Result:
    def __init__(self, returncode=0, stderr=""):
        self.returncode = returncode
        self.stderr = stderr
        self.stdout = ""


def _app(tmp_path):
    app = create_application("/usr/bin/true")
    app.tmux_path = "/usr/bin/true"
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    app.state.selected_project_id = project.id
    save_config(app.config_path, app.state)
    app.window = object()  # only used as a dialog parent, which the tests stub
    return app, project


def test_the_terminal_is_persisted_before_any_worker_runs(tmp_path, monkeypatch):
    app, project = _app(tmp_path)
    scheduled = []
    monkeypatch.setattr(
        app, "_run_background", lambda work, done, *args: scheduled.append(work)
    )

    app._create_terminal_tab(None)

    saved = load_config(app.config_path).groups[0].projects[0].terminals
    assert [t.session_name for t in saved] == [t.session_name for t in project.terminals]
    assert saved, "the identity must be on disk before the session is attempted"
    assert len(scheduled) == 1, "exactly one worker is scheduled"


def test_the_worker_creates_the_session_without_saving(tmp_path, monkeypatch):
    app, project = _app(tmp_path)
    scheduled = []
    monkeypatch.setattr(
        app, "_run_background", lambda work, done, *args: scheduled.append(work)
    )
    app._create_terminal_tab(None)
    saves = []
    monkeypatch.setattr(
        "aterm.app.save_config",
        lambda path, state: saves.append("save"),
    )
    calls = []
    monkeypatch.setattr(
        "aterm.app.run_metadata",
        lambda argv: calls.append(argv) or _Result(0),
    )

    scheduled[0]()

    assert saves == [], "the worker must not persist state"
    assert any("new-session" in " ".join(argv) for argv in calls)
    assert any("has-session" in " ".join(argv) for argv in calls)


def test_a_failed_session_removes_the_persisted_terminal(tmp_path, monkeypatch):
    app, project = _app(tmp_path)
    scheduled = []
    monkeypatch.setattr(
        app, "_run_background", lambda work, done, *args: scheduled.append((work, done, args))
    )
    errors = []
    monkeypatch.setattr(
        dialogs, "show_error", lambda parent, title, detail: errors.append(title)
    )
    app._create_terminal_tab(None)
    work, done, _args = scheduled.pop(0)
    monkeypatch.setattr("aterm.app.run_metadata", lambda argv: _Result(1, "boom"))

    failure = None
    try:
        work()
    except Exception as exc:  # noqa: BLE001
        failure = exc
    done(_Future(error=failure), project, project.terminals[0])

    # Since STB-07 a failure is not proof of absence: the completion asks the
    # server. Only an exact miss removes the record, which is what this test
    # now pins - the old assertion assumed every exception cleaned the config.
    probe_work, probe_done, probe_args = scheduled.pop(0)
    probe_done(_Future(_Result(1, "can't find session: aterm_t_x")), *probe_args)

    assert project.terminals == []
    assert load_config(app.config_path).groups[0].projects[0].terminals == []
    assert errors, "the failure must be reported"
