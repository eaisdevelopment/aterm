"""One lifecycle token and a generation counter for every async completion (ARC-50).

The ad-hoc _creating and _closing booleans each answer one question. A layout
load during a discovery, or a create finishing after the layout was replaced,
is a question none of them can answer: the result belongs to a world that no
longer exists.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.sets import save_set
from aterm.tmux import Discovery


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
    app.tmux_path = "/usr/bin/true"
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    project.terminals = [Terminal(id="t_1", name="T1", session_name="aterm_t_1")]
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    save_config(app.config_path, app.state)
    app.window = object()
    return app, project


def test_a_discovery_from_a_replaced_layout_is_discarded(tmp_path, monkeypatch):
    """Acceptance 1: the completion must not act on a layout that is gone."""
    app, _project = _app(tmp_path)
    shown = []
    monkeypatch.setattr(
        app, "_reconcile", lambda discovery: shown.append(discovery)
    )
    monkeypatch.setattr(app, "_run_background", lambda *args, **kwargs: None)

    # A discovery is started, then a layout replaces the world it describes.
    app._start_reconciliation()
    stale = app._lifecycle_generation
    other = save_set(
        app.config_path,
        "Other",
        AppState(groups=[Group(id="g_9", name="New", projects=[
            Project(id="p_9", name="New", path="/tmp/nine")
        ])]),
    )
    assert app.load_named_set(other.id) is True

    # The old discovery now completes, still carrying the layout it described.
    app._finish_discovery(
        _Future(value=Discovery(True, {"aterm_t_1": True})), stale
    )

    assert shown == [], "a result from the old layout must be dropped"
    assert app._lifecycle_generation > stale


def test_a_creation_finishing_after_a_layout_load_is_dropped_silently(
    tmp_path, monkeypatch
):
    """Acceptance 2: it neither resurrects the terminal nor reports a failure."""
    from aterm.tmux import TmuxError

    app, project = _app(tmp_path)
    generated = []
    monkeypatch.setattr(app, "_run_background", lambda *args, **kwargs: generated.append(args))
    # The creation has been started and the load completes before its
    # completion is delivered: the guard that refuses a load during a creation
    # cannot help here, only the generation can.
    start_generation = app._lifecycle_generation

    other = save_set(
        app.config_path,
        "Other",
        AppState(groups=[Group(id="g_9", name="New", projects=[
            Project(id="p_9", name="New", path="/tmp/nine")
        ])]),
    )
    assert app.load_named_set(other.id) is True
    errors = []
    monkeypatch.setattr(
        "aterm.app.dialogs.show_error", lambda *args, **kwargs: errors.append(args)
    )

    app._finish_terminal_creation(
        _Future(error=TmuxError("creation timed out")),
        project,
        project.terminals[0],
        start_generation,
    )

    assert app._lifecycle_generation > start_generation
    assert errors == [], "a completion from the replaced layout must not report"
    assert all(
        terminal.id != "t_1"
        for group in app.state.groups
        for proj in group.projects
        for terminal in proj.terminals
    )


def test_a_second_lifecycle_mutation_is_refused_with_a_reason(tmp_path, monkeypatch):
    """Acceptance 3: one operation at a time, and the refusal is visible."""
    app, _project = _app(tmp_path)
    messages = []
    monkeypatch.setattr(
        "aterm.app.dialogs.show_error", lambda *args, **kwargs: messages.append(args)
    )

    assert app._begin_lifecycle("create") is True
    assert app._begin_lifecycle("load") is False

    assert messages, "the refusal must say why"
    app._end_lifecycle()
    assert app._begin_lifecycle("load") is True


def test_a_close_finishing_after_a_layout_load_is_dropped(tmp_path, monkeypatch):
    """ARC-50: the completion must not prune a terminal of the new layout.

    A close of p_1/t_1 is in flight; a layout load replaces the world; the
    close then completes. Removed by id alone, it would delete the entry from
    a layout that never asked for a close. The generation is what stops it.
    """
    from aterm.tmux import CommandResult

    app, project = _app(tmp_path)
    terminal = project.terminals[0]
    pending = []
    monkeypatch.setattr(
        app, "_run_background",
        lambda work, done, *args: pending.append((done, args)),
    )
    monkeypatch.setattr(app, "_query_processes", lambda session_name: [])

    app.close_terminal(project, terminal)
    done, args = pending[-1]
    stale = app._lifecycle_generation
    # The completion has not arrived yet; the slot must be free for the load
    # to be admitted, which is exactly the race this test describes.
    app._end_lifecycle()

    other = save_set(
        app.config_path,
        "Other",
        AppState(groups=[Group(id="g_9", name="New", projects=[
            Project(id="p_9", name="New", path="/tmp/nine")
        ])]),
    )
    assert app.load_named_set(other.id) is True
    assert app._lifecycle_generation > stale

    done(_Future(value=CommandResult(0, "", "")), *args)

    assert [p.id for g in app.state.groups for p in g.projects] == ["p_9"]


def test_a_bulk_kill_finishing_after_a_layout_load_is_dropped(tmp_path, monkeypatch):
    app, project = _app(tmp_path)
    terminal = project.terminals[0]
    pending = []
    monkeypatch.setattr(
        app, "_run_background",
        lambda work, done, *args: pending.append((done, args)),
    )
    monkeypatch.setattr(app, "_collect_session_processes", lambda terminals: {})

    app.on_quit_and_close_sessions()
    done, args = pending[-1]
    stale = app._lifecycle_generation
    app._end_lifecycle()

    other = save_set(
        app.config_path,
        "Other",
        AppState(groups=[Group(id="g_9", name="New", projects=[
            Project(id="p_9", name="New", path="/tmp/nine")
        ])]),
    )
    assert app.load_named_set(other.id) is True

    # The kill completion, carrying the generation it was started under.
    app._after_kill_sessions(_Future(value=({"aterm_t_1"}, [])), stale)

    assert [p.id for g in app.state.groups for p in g.projects] == ["p_9"]
    assert app._lifecycle_op is None


def test_an_unresolved_ended_close_releases_the_closing_slot(tmp_path, monkeypatch):
    """STB-17's ended re-check takes the slot; a timeout must give it back."""
    from aterm import dialogs as dialogs_module
    from aterm.tmux import TmuxError

    app, project = _app(tmp_path)
    monkeypatch.setattr(
        dialogs_module, "show_error", lambda *args, **kwargs: None
    )
    assert app._begin_lifecycle("closing a terminal") is True

    app._finish_ended_close(
        _Future(error=TmuxError("timed out")), project, project.terminals[0]
    )

    assert app._begin_lifecycle("closing a terminal") is True, "the slot leaked"
