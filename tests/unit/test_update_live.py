"""Native-key update choices on an actual app/VTE preserve the private live pane.

Only release HTTP is replaced with a synthetic checked package. Gtk focus setup
is disclosed; button activation and the probe letter use XTEST or Weston's
private evdev keyboard. Restart scheduling is recorded here; the actual detached
waiter/exec boundary has its separate real-process test.
"""

import os
from pathlib import Path
import sys
import threading

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from display_marker import needs_display
from test_live_clipboard import _KEY_CODES, _press, _RECORDER
from test_updates import release_source  # noqa: F401 - pytest fixture
from tests.waiting import iterate_gtk, wait_until

from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm import updates

pytestmark = [needs_display, pytest.mark.skipif(
    not os.environ.get("ATERM_TEST_CLIPBOARD_KEYS"), reason="needs isolated native keyboard fixture")]


def test_native_update_choices_preserve_focus_input_and_the_same_live_pane(
    release_source, live_server, tmp_path, monkeypatch,
):
    terminal = Terminal("t_update_live", "Running work")
    project = Project("p_update_live", "Update probe", str(tmp_path), [terminal])
    trace = tmp_path / "terminal-input"
    started = live_server.run("new-session", "-d", "-s", terminal.session_name,
                              sys.executable, "-c", _RECORDER, str(trace))
    assert started.returncode == 0, started.stderr

    def identity():
        result = live_server.run("display-message", "-p", "-t", "=" + terminal.session_name,
                                 "#{pid}|#{session_id}|#{window_id}|#{pane_id}|#{pane_pid}")
        assert result.returncode == 0, result.stderr
        fields = result.stdout.strip().split("|")
        ticks = Path(f"/proc/{fields[-1]}/stat").read_text().rsplit(")", 1)[1].split()[19]
        return fields + [ticks]

    before = identity()
    gate = threading.Event()
    check = updates.check_for_update

    def slow_check():
        if not gate.wait(10):
            raise AssertionError("private update fixture did not release its worker")
        return check()

    monkeypatch.setattr("aterm.update_controller.check_for_update", slow_check)
    monkeypatch.delenv("ATERM_DISABLE_UPDATE_CHECK", raising=False)
    window_type = Gtk.ApplicationWindow
    monkeypatch.setattr(Gtk, "ApplicationWindow", lambda *, application, **kw: window_type(**kw))
    monkeypatch.setitem(_KEY_CODES, "space", 57)
    monkeypatch.setitem(_KEY_CODES, "k", 37)
    restarted = []
    monkeypatch.setattr("aterm.app.schedule_restart", restarted.append)
    config = tmp_path / "config.json"
    save_config(config, AppState([Group("g_update_live", "Work", [project])],
                                selected_project_id=project.id))
    app = create_application(live_server.tmux)
    app.config_path = config
    app.do_activate()
    again = None
    until = lambda predicate: wait_until(predicate, timeout=8, iterate=iterate_gtk)
    try:
        assert until(lambda: app.workspace.tab_for(project.id, terminal.id) is not None)
        tab = app.workspace.tab_for(project.id, terminal.id)
        assert until(lambda: tab.state() == "terminal" and trace.exists())
        tab.grab_focus()
        assert until(lambda: tab._vte.is_focus())
        _press(app.window, "k")
        assert until(lambda: trace.read_bytes() == b"k")  # typing works while HTTP is pending
        gate.set()
        assert until(lambda: app.updates.bar is not None)
        assert app.window.get_focus() is tab._vte

        def choose(response):
            button = app.updates.bar.get_widget_for_response(response)
            button.grab_focus()
            assert until(button.is_focus)
            _press(app.window, "space")

        choose(2)  # Later: native key, no installation
        assert until(lambda: not app.updates.bar.get_visible())
        assert not (tmp_path / "data/aterm/v1.4.0").exists()
        app.updates.check(manual=True)
        assert until(lambda: app.updates._release is not None and not app.updates._busy)
        choose(1)  # Install update: real verified export/desktop installer
        assert until(lambda: app.updates._installed is not None)
        installed = tmp_path / "data/aterm/v1.4.0"
        entry = tmp_path / "data/applications/io.github.aterm.Aterm.desktop"
        assert str(installed / "bin/aterm") in entry.read_text()
        assert identity() == before and trace.read_bytes() == b"k"
        choose(1)  # Restart now: normal dirty/snapshot/GUI close path
        assert until(lambda: app.window is None)
        assert restarted == [installed] and identity() == before

        monkeypatch.setenv("ATERM_DISABLE_UPDATE_CHECK", "1")
        again = create_application(live_server.tmux)
        again.config_path = config
        again.do_activate()
        assert until(lambda: again.workspace.tab_for(project.id, terminal.id) is not None)
        new_tab = again.workspace.tab_for(project.id, terminal.id)
        assert until(lambda: new_tab.state() == "terminal")
        assert identity() == before and trace.read_bytes() == b"k"
    finally:
        gate.set()
        for value in (again, app):
            if value is not None and value.window is not None:
                value.on_quit()
                assert until(lambda: value.window is None)
