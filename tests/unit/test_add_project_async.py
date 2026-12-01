"""Adding a project must not stat the path on the GTK thread (UX-13 follow-up).

`os.path.isdir` on a FUSE mount that has gone slow blocked the GTK loop for
1.7 s. The check belongs in the worker, with the other filesystem verdicts,
and the dialog belongs in the completion.
"""

from __future__ import annotations

import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

import aterm.app as app_module
from aterm import dialogs
from aterm.app import create_application
from aterm.config import load_config, save_config
from aterm.model import AppState, Group


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class _Future:
    def __init__(self, value=None, error=None):
        self._value, self._error = value, error

    def result(self):
        if self._error:
            raise self._error
        return self._value


def _app(tmp_path):
    app = create_application("/usr/bin/true")
    app.config_path = tmp_path / "aterm" / "config.json"
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[])])
    save_config(app.config_path, app.state)
    app.window = object()
    return app


def _inline(app, monkeypatch):
    """Run the work on a worker thread, then complete on this thread."""
    def runner(work, done, *args):
        outcome = {}

        def run():
            try:
                outcome["value"] = work()
            except Exception as exc:  # noqa: BLE001
                outcome["error"] = exc

        thread = threading.Thread(target=run)
        thread.start()
        thread.join(5)
        done(_Future(**outcome), *args)

    monkeypatch.setattr(app, "_run_background", runner)


def test_the_directory_check_runs_off_the_gtk_thread(tmp_path, monkeypatch):
    app = _app(tmp_path)
    _inline(app, monkeypatch)
    main_thread = threading.current_thread()
    calls = []
    real_isdir = app_module.os.path.isdir

    def watched_isdir(path):
        calls.append(threading.current_thread() is main_thread)
        return real_isdir(path)

    monkeypatch.setattr(app_module.os.path, "isdir", watched_isdir)

    app.add_project_path(str(tmp_path))

    assert calls, "the check must still happen somewhere"
    assert calls == [False], "isdir ran on the GTK thread"


def test_a_missing_directory_still_reports_directory_unavailable(tmp_path, monkeypatch):
    app = _app(tmp_path)
    _inline(app, monkeypatch)
    errors = []
    monkeypatch.setattr(
        dialogs, "show_error", lambda window, title, detail: errors.append((title, detail))
    )
    monkeypatch.setattr(app_module.os.path, "isdir", lambda path: False)

    app.add_project_path(str(tmp_path / "gone"))

    assert errors and errors[0][0] == "Directory unavailable"
    assert [p.name for p in load_config(app.config_path).groups[0].projects] == []
