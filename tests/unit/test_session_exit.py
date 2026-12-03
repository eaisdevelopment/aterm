from concurrent.futures import Future

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from gui_helpers import build_test_window
from tests.waiting import iterate_gtk, visible_dialog, wait_until

from aterm import dialogs
from aterm.app import create_application
from aterm.config import load_config, save_config
from aterm.dialogs import about_details, close_all_sessions_text
from aterm.model import AppState, Group, Project, Terminal


def _display_available() -> bool:
    result = Gtk.init_check()
    return isinstance(result, tuple) and bool(result[0]) or bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _app(tmp_path):
    app = create_application("/usr/bin/true")
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    project.terminals = [
        Terminal(id=f"t_{index}", name=f"T{index}") for index in range(2)
    ]
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    save_config(app.config_path, app.state)
    return app, project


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


def test_file_menu_bulk_quit_runs_the_operator_confirmed_close(tmp_path, monkeypatch):
    app, project = _app(tmp_path)
    window = build_test_window(app)
    app.window = window
    confirmed = []
    destroyed = []

    def confirm(_window, title, detail, _label):
        confirmed.append((title, detail))
        return True

    def immediate(work):
        result = Future()
        result.set_result(work())
        return result

    monkeypatch.setattr(dialogs, "confirm", confirm)
    monkeypatch.setattr(app.runner, "submit_callable", immediate)
    monkeypatch.setattr(app.sessions, "collect_session_processes", lambda *_args, **_kwargs: {})
    monkeypatch.setattr(
        app.sessions, "kill_sessions", lambda _path, names, **_kwargs: (set(names), [])
    )
    window.connect("destroy", lambda *_: destroyed.append(True))
    try:
        file_menu = app.menu_bar.get_children()[0].get_submenu()
        item = next(
            item for item in file_menu.get_children()
            if item.get_label() == "Quit and Close All Sessions…"
        )
        item.activate()

        assert wait_until(lambda: bool(destroyed), timeout=3, iterate=iterate_gtk)
        assert len(confirmed) == 1
        assert "2 terminal sessions" in confirmed[0][0]
        assert project.terminals == []
        assert load_config(app.config_path).groups[0].projects[0].terminals == []
    finally:
        if not destroyed:
            window.destroy()


def test_bulk_quit_holds_admission_until_confirmation_is_cancelled(tmp_path, monkeypatch):
    app, project = _app(tmp_path)
    app.window = object()
    app.state.selected_project_id = project.id
    pending = []
    loaded = []
    monkeypatch.setattr(app.work, "submit_session", lambda *job: pending.append(job))
    monkeypatch.setattr(dialogs, "confirm", lambda *_args: False)
    monkeypatch.setattr(dialogs, "show_error", lambda *_args: None)
    monkeypatch.setattr(
        "aterm.layouts_controller.load_set", lambda *_args: loaded.append(True)
    )

    app.on_quit_and_close_sessions()
    _work, done, *args = pending.pop()
    app.on_add_terminal()
    assert app.layouts.load("set_123") is False
    assert not loaded
    assert not pending
    assert len(project.terminals) == 2

    inspected = Future()
    inspected.set_result({})
    done(inspected, *args)

    app.on_add_terminal()
    assert len(pending) == 1
    assert len(project.terminals) == 3


def test_tab_status_checks_still_run_during_bulk_quit(tmp_path, monkeypatch):
    app, project = _app(tmp_path)
    terminal = project.terminals[0]
    tab = object()
    pending = []
    monkeypatch.setattr(dialogs, "show_error", lambda *_args: None)
    monkeypatch.setattr(app.workspace, "tab_for", lambda _pid, _tid: tab)
    monkeypatch.setattr(app.work, "submit_session", lambda *job: pending.append(job))

    app.on_quit_and_close_sessions()
    app.attachment.exited(terminal.id, 0, tab)
    app.attachment.check(terminal.id, tab)

    assert len(pending) == 3, "both tab checks run alongside the bulk inspection"
    app.on_quit_and_close_sessions()
    assert len(pending) == 3, "a tab check did not release the bulk operation"


def test_bulk_quit_is_refused_while_a_terminal_is_being_created(tmp_path, monkeypatch):
    """Regression: an in-flight new-session could outlive the wiped metadata."""
    app, _project = _app(tmp_path)
    errors = []
    scheduled = []
    monkeypatch.setattr(dialogs, "show_error", lambda parent, title, detail: errors.append(title))
    monkeypatch.setattr(app.work, "submit_session", lambda *a, **k: scheduled.append(a))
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
    window = build_test_window(app)
    app.window = window
    window.show_all()
    assert wait_until(window.get_mapped, iterate=iterate_gtk)
    expected = "v0.2.2-7-g1234567-dirty"
    descriptions = []

    def close_about(require_version):
        dialog = visible_dialog(window, Gtk.AboutDialog)
        if dialog is None:
            return GLib.SOURCE_CONTINUE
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
        window.destroy()
        app.work.close()
