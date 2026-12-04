import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

from gi.repository import GLib, Gtk
from gui_helpers import build_test_window

from display_marker import needs_display

from aterm import dialogs
from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.tmux import Discovery, TmuxError


pytestmark = needs_display


class _Future:
    def __init__(self, value):
        self._value = value

    def result(self):
        return self._value


class _Result:
    def __init__(self, returncode=0, stderr=""):
        self.returncode = returncode
        self.stderr = stderr
        self.stdout = ""


def _app(tmp_path):
    app = create_application("/usr/bin/true")
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    project.terminals = [Terminal(id="t_1", name="T1")]
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    save_config(app.config_path, app.state)
    return app


def _inline(app, monkeypatch):
    """Run each background job immediately, recording the work handed over."""
    order = []

    def runner(work, done, *args):
        order.append(work)
        done(_Future(work()), *args)

    monkeypatch.setattr(app, "_run_background", runner)
    return order


def test_reconciliation_runs_safety_then_reconciles_when_the_server_exists(
    tmp_path, monkeypatch
):
    app = _app(tmp_path)
    order = _inline(app, monkeypatch)
    reconciled = []
    safety = []

    monkeypatch.setattr(
        "aterm.app.discover_sessions",
        lambda path: Discovery(True, {"aterm_t_1": False}),
    )
    monkeypatch.setattr(
        "aterm.app.ensure_server_options", lambda path: safety.append(path) or _Result()
    )
    monkeypatch.setattr(app, "_reconcile", lambda discovery, **_: reconciled.append(discovery))

    app._start_reconciliation()

    assert len(order) == 2, "discovery and safety both run in the worker"
    assert safety == ["/usr/bin/true"]
    assert reconciled and reconciled[0].is_live("aterm_t_1") is True


def test_reconciliation_without_a_server_skips_the_safety_step(tmp_path, monkeypatch):
    app = _app(tmp_path)
    _inline(app, monkeypatch)
    reconciled = []
    safety = []
    monkeypatch.setattr(
        "aterm.app.discover_sessions", lambda path: Discovery(False, {})
    )
    monkeypatch.setattr(
        "aterm.app.ensure_server_options", lambda path: safety.append(path) or _Result()
    )
    monkeypatch.setattr(app, "_reconcile", lambda discovery, **_: reconciled.append(discovery))

    app._start_reconciliation()

    assert safety == []
    assert len(reconciled) == 1


def test_a_discovery_error_is_reported_but_still_reconciles(tmp_path, monkeypatch):
    app = _app(tmp_path)
    _inline(app, monkeypatch)
    errors = []
    reconciled = []
    monkeypatch.setattr(
        "aterm.app.discover_sessions",
        lambda path: Discovery(False, {}, error="tmux exploded"),
    )
    monkeypatch.setattr(
        dialogs, "show_error", lambda parent, title, detail: errors.append((title, detail))
    )
    monkeypatch.setattr(app, "_reconcile", lambda discovery, **_: reconciled.append(discovery))

    app._start_reconciliation()

    assert errors and "tmux exploded" in errors[0][1]
    assert len(reconciled) == 1, "an inspection failure must not abandon reconciliation"


def test_a_discovery_timeout_still_gives_every_terminal_a_tab(tmp_path, monkeypatch):
    """CRIT-03: a tmux timeout must not leave the projects empty and silent."""
    app = _app(tmp_path)
    errors = []
    unknown = []

    class _TimedOut:
        def result(self):
            raise TmuxError("tmux command timed out after 5s")

    # A real Future holds the worker's exception and re-raises it in result().
    def runner(_work, done, *args):
        done(_TimedOut(), *args)

    monkeypatch.setattr(app, "_run_background", runner)
    monkeypatch.setattr(
        dialogs, "show_error", lambda *args, **kwargs: errors.append(args)
    )
    monkeypatch.setattr(
        app,
        "_show_unknown_terminal",
        lambda project, terminal, **_: unknown.append(terminal.id),
    )

    app._start_reconciliation()

    assert errors
    assert unknown == ["t_1"]


def test_a_discovery_error_is_a_bar_with_retry_and_never_a_modal(tmp_path, monkeypatch):
    """STB-04: the window stays usable while tmux is unreachable."""
    app = _app(tmp_path)

    app.window = build_test_window(app)
    errors = []
    monkeypatch.setattr(
        dialogs, "show_error", lambda *args, **kwargs: errors.append(args)
    )
    unknown = []
    monkeypatch.setattr(
        app,
        "_show_unknown_terminal",
        lambda project, terminal, **_: unknown.append(terminal.id),
    )
    retried = []
    monkeypatch.setattr(
        app, "_start_reconciliation", lambda: retried.append(True)
    )

    app._finish_discovery(_Future(Discovery(False, {}, error="tmux is unreachable")))

    assert errors == [], "a discovery error must not block the window"
    assert app.info_bar is not None
    assert app.info_bar.get_visible() is True
    assert unknown == ["t_1"], "the terminals still get unverified tabs"
    app.info_bar.emit("response", -5)  # Retry
    assert retried == [True]


def test_a_later_success_clears_the_stale_warning_bar(tmp_path, monkeypatch):
    """STB-04 audit: the bar must not outlive the error it describes."""
    app = _app(tmp_path)

    app.window = build_test_window(app)
    monkeypatch.setattr(dialogs, "show_error", lambda *args, **kwargs: None)
    monkeypatch.setattr(app, "_show_unknown_terminal", lambda *args, **kwargs: None)
    app._finish_discovery(_Future(Discovery(False, {}, error="tmux is unreachable")))
    assert app.info_bar is not None

    # tmux answers again: the next discovery succeeds.
    app._finish_discovery(_Future(Discovery(False, {})))

    assert app.info_bar is None or app.info_bar.get_visible() is False, (
        "the warning about the old error is still on screen"
    )


def test_retry_finishing_after_switcher_cancel_preserves_input(tmp_path, monkeypatch):
    app = _app(tmp_path)
    project = app.state.groups[0].projects[0]
    current, = project.terminals
    missing = Terminal("t_missing", "Missing terminal")
    project.terminals.append(missing)
    app._store.index_layout()
    app.window = build_test_window(app)
    app.window.show_all()
    app.navigator.load(app.state)
    app.navigator.select_project(project.id)

    class AttachedTab:
        def __init__(self):
            self.widget = Gtk.Entry()

        def state(self):
            return "terminal"

        def grab_focus(self):
            self.widget.grab_focus()

    app.workspace.add_terminal(project, current, AttachedTab(), on_close=lambda *_: None)
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)
    app.navigator.view.grab_focus()

    jobs = []

    def queue(_work, done, *args):
        jobs.append((done, args))

    def complete(result):
        done, args = jobs.pop(0)
        done(_Future(result), *args)

    monkeypatch.setattr(app, "_run_background", queue)

    try:
        app.show_info_bar("Retry session discovery", on_retry=app._start_reconciliation)
        app.info_bar.emit("response", Gtk.ResponseType.OK)
        app.lookup_action("go-to-terminal").activate(None)
        dialog = app._terminal_switcher
        assert dialog is not None
        dialog.response(Gtk.ResponseType.CANCEL)
        assert app.window.get_focus() is app.navigator.view

        complete(Discovery(True, {current.session_name: False}))
        complete(_Result())
        while context.pending():
            context.iteration(False)

        assert app.workspace.tab_for(project.id, missing.id).state() == "ended"
        assert app.workspace.current_terminal_id(project.id) == current.id
        assert app.window.get_focus() is app.navigator.view
    finally:
        app.window.destroy()
        app.runner.close()
        app.file_runner.close()
