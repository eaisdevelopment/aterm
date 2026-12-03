import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from gui_helpers import build_test_window

from aterm import dialogs
from aterm.app import create_application
from aterm.config import load_config, save_config
from aterm.dialogs import about_details, close_all_sessions_text
from aterm.model import AppState, Group, Project, Terminal


def _display_available() -> bool:
    result = Gtk.init_check()
    return isinstance(result, tuple) and bool(result[0]) or bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class _Future:
    def __init__(self, value):
        self._value = value

    def result(self):
        return self._value


class _Result:
    def __init__(self, returncode=0, stderr=""):
        self.returncode = returncode
        self.stdout = ""
        self.stderr = stderr


def _app(tmp_path, terminals=2):
    app = create_application("/usr/bin/true")
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    project.terminals = [
        Terminal(id=f"t_{index}", name=f"T{index}") for index in range(terminals)
    ]
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    save_config(app.config_path, app.state)
    return app, project


def _run_inline(app, monkeypatch):
    def runner(work, on_done, *args):
        on_done(_Future(work()), *args)

    monkeypatch.setattr(app, "_run_background", runner)


def _labels(menu):
    out = []
    for child in menu.get_children():
        out.append(child.get_label())
    return out


def test_the_menu_bar_offers_file_view_and_help():
    app = create_application()
    window = build_test_window(app)
    labels = _labels(app.menu_bar)

    assert labels == ["File", "View", "Help"]
    view_menu = app.menu_bar.get_children()[1].get_submenu()
    assert _labels(view_menu) == [
        "Activity Dashboard", "Recover Terminals",
        "Marked Terminals", "Jump to Next Marked Terminal",
    ]
    file_menu = app.menu_bar.get_children()[0].get_submenu()
    file_labels = _labels(file_menu)
    assert "Quit (sessions keep running)" in file_labels
    assert "Quit and Close All Sessions…" in file_labels
    assert "Save Layout As…" in file_labels
    window.destroy()


def test_about_details_name_the_licence_holder():
    details = about_details()
    assert details["program_name"] == "ATerm"
    assert details["version"]
    assert "Essential AI Solutions LTD" in details["license"]


def test_close_all_text_lists_every_session_and_process():
    title, detail = close_all_sessions_text(
        [
            ("Group", "Alpha", "Alpha agent", ["bash", "claude"]),
            ("Group", "Beta", "Beta agent", None),
        ]
    )
    assert "2 terminal sessions" in title
    # Project and terminal names, never the raw session identity (STB-14).
    assert "Alpha agent: bash, claude" in detail
    assert "process list unavailable" in detail
    assert "aterm_t_" not in detail
    assert "not affected" in detail
    # PERS-02: the list is the layout, not every session on the server.
    assert "current layout" in detail


def test_quitting_without_touching_sessions_only_closes_the_window(monkeypatch):
    app = create_application()
    calls = []
    monkeypatch.setattr(
        app,
        "window",
        type("W", (), {"close": lambda self: calls.append("close")})(),
    )

    app.on_quit()

    assert calls == ["close"]


def test_close_all_sessions_refused_kills_nothing(tmp_path, monkeypatch):
    app, _project = _app(tmp_path)
    _run_inline(app, monkeypatch)
    killed = []
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: False)
    monkeypatch.setattr("aterm.app.run_metadata", lambda argv: killed.append(argv) or _Result())

    app._finish_close_all_sessions(_Future({}), app._owned_terminals())

    assert killed == []


def test_close_all_sessions_kills_each_session_and_clears_the_entries(tmp_path, monkeypatch):
    app, project = _app(tmp_path)
    _run_inline(app, monkeypatch)
    killed = []
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)
    monkeypatch.setattr("aterm.app.run_metadata", lambda argv: killed.append(argv) or _Result())
    monkeypatch.setattr(app, "window", type("W", (), {"destroy": lambda self: None})())
    terminals = app._owned_terminals()

    app._finish_close_all_sessions(_Future({"aterm_t_0": ["bash"]}), terminals)

    flat = [" ".join(argv) for argv in killed]
    assert len(flat) == len(terminals)
    assert all("kill-session" in line for line in flat)
    assert not any("kill-server" in line for line in flat)
    assert app.state.groups[0].projects[0].terminals == []
    assert load_config(app.config_path).groups[0].projects[0].terminals == []


def test_bulk_quit_stops_when_unsaved_edits_are_kept(tmp_path, monkeypatch):
    app, _project = _app(tmp_path)
    _run_inline(app, monkeypatch)
    killed = []
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda *a, **k: False)
    monkeypatch.setattr("aterm.app.run_metadata", lambda argv: killed.append(argv) or _Result())
    destroyed = []
    monkeypatch.setattr(
        app, "window", type("W", (), {"destroy": lambda self: destroyed.append(True)})()
    )

    app._finish_close_all_sessions(_Future({}), app._owned_terminals())

    assert killed == [], "no session may be killed while edits are being kept"
    assert destroyed == []
    assert app._owned_terminals(), "terminal entries must survive a cancelled exit"


def test_a_session_that_will_not_die_keeps_its_entry(tmp_path, monkeypatch):
    app, project = _app(tmp_path)
    _run_inline(app, monkeypatch)
    terminals = app._owned_terminals()
    doomed, stubborn = terminals[0].session_name, terminals[1].session_name
    errors = []
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda *a, **k: True)
    monkeypatch.setattr(dialogs, "show_error", lambda parent, title, detail: errors.append(detail))
    monkeypatch.setattr(app, "window", type("W", (), {"destroy": lambda self: None})())
    monkeypatch.setattr(
        "aterm.app.run_metadata",
        lambda argv: _Result(0) if doomed in argv[-1] else _Result(1, "still alive"),
    )

    app._finish_close_all_sessions(_Future({}), terminals)

    remaining = [t.session_name for t in app.state.groups[0].projects[0].terminals]
    assert remaining == [stubborn]
    assert [t.session_name for t in load_config(app.config_path).groups[0].projects[0].terminals] == [stubborn]
    assert errors and stubborn in errors[0]


def test_an_already_ended_session_is_not_reported_as_a_failure(tmp_path, monkeypatch):
    app, _project = _app(tmp_path, terminals=1)
    _run_inline(app, monkeypatch)
    errors = []
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda *a, **k: True)
    monkeypatch.setattr(dialogs, "show_error", lambda parent, title, detail: errors.append(title))
    monkeypatch.setattr(app, "window", type("W", (), {"destroy": lambda self: None})())
    monkeypatch.setattr(
        "aterm.app.run_metadata",
        lambda argv: _Result(1, "can't find session: whatever"),
    )

    app._finish_close_all_sessions(_Future({}), app._owned_terminals())

    assert app.state.groups[0].projects[0].terminals == []
    assert errors == [], "an already-ended session is a success, not a failure"


def test_the_kill_loop_is_scheduled_off_the_main_thread(tmp_path, monkeypatch):
    app, _project = _app(tmp_path)
    scheduled = []
    monkeypatch.setattr(dialogs, "confirm", lambda *a, **k: True)
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda *a, **k: True)
    monkeypatch.setattr(
        app, "_run_background", lambda work, done, *args: scheduled.append(work)
    )
    killed = []
    monkeypatch.setattr("aterm.app.run_metadata", lambda argv: killed.append(argv))

    app._finish_close_all_sessions(_Future({}), app._owned_terminals())

    assert scheduled, "the kill loop must be handed to the worker"
    assert killed == [], "no tmux subprocess may run on the main thread"


def test_bulk_quit_is_refused_while_a_terminal_is_being_created(tmp_path, monkeypatch):
    """Regression: an in-flight new-session could outlive the wiped metadata."""
    app, _project = _app(tmp_path)
    errors = []
    scheduled = []
    monkeypatch.setattr(dialogs, "show_error", lambda parent, title, detail: errors.append(title))
    monkeypatch.setattr(app, "_run_background", lambda *a, **k: scheduled.append(a))
    app.window = object()
    app.state.selected_project_id = app.state.groups[0].projects[0].id
    app.on_add_terminal()
    assert len(scheduled) == 1
    scheduled.clear()

    app.on_quit_and_close_sessions()

    assert scheduled == [], "no work may be scheduled while a terminal is being created"
    assert errors, "the user must be told to wait"


def test_about_resolves_git_description_once_on_a_worker(tmp_path, monkeypatch):
    import threading
    from functools import partial
    from types import SimpleNamespace

    from gi.repository import GLib

    from aterm import app as app_module, version

    (tmp_path / ".git").mkdir()
    monkeypatch.setattr(app_module, "runtime_version", partial(version.runtime_version, tmp_path))
    calls = []

    def git(argv, **kwargs):
        calls.append((argv, kwargs["cwd"], threading.get_ident()))
        return SimpleNamespace(returncode=0, stdout="v0.2.2-7-g1234567-dirty\n")

    monkeypatch.setattr(version.subprocess, "run", git)
    app = create_application()
    expected = "v0.2.2-7-g1234567-dirty"
    descriptions = []

    def close_about(require_version):
        dialog, = [window for window in Gtk.Window.list_toplevels()
                   if isinstance(window, Gtk.AboutDialog) and window.get_visible()]
        if require_version and dialog.get_version() != expected:
            return GLib.SOURCE_CONTINUE
        descriptions.append(dialog.get_version())
        dialog.response(Gtk.ResponseType.CLOSE)
        return GLib.SOURCE_REMOVE

    try:
        for _ in range(2):
            watcher = GLib.timeout_add(25, close_about, True)
            deadline = GLib.timeout_add_seconds(4, close_about, False)
            try:
                app.on_about()
            finally:
                context = GLib.MainContext.default()
                for source in (watcher, deadline):
                    if context.find_source_by_id(source) is not None:
                        GLib.source_remove(source)
        assert descriptions == [expected, expected]
        assert len(calls) == 1
        argv, cwd, thread = calls[0]
        assert argv[:2] == ["git", "describe"]
        assert cwd == tmp_path
        assert thread != threading.get_ident()
    finally:
        app.file_runner.close()
        app.runner.close()
