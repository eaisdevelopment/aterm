"""Focus follows an explicit choice, and only a widget that can receive it (STB-02).

UI-01 stopped a cursor move from handing the keyboard to a terminal. What is
left is the other half: no focus call may target a widget that is not mapped
(CRIT-08), and a background action - a reattach or a file opened in another
project - must not move the active input target.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm.app import build_window, create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.terminal import TerminalTab


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


class _Tab:
    """A terminal tab stand-in that records whether it was mapped at the call."""

    def __init__(self, name, mapped=True):
        self.widget = Gtk.Label(label=name)
        self.mapped = mapped
        self.calls = 0

    def grab_focus(self):
        self.calls += 1
        self.mapped_at_call = self.widget.get_mapped()

    def destroy(self):
        self.widget.destroy()

    def disconnect_handlers(self):
        pass


def _app(tmp_path):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    one = tmp_path / "one"
    two = tmp_path / "two"
    one.mkdir()
    two.mkdir()
    p1 = Project(id="p_1", name="One", path=str(one))
    p2 = Project(id="p_2", name="Two", path=str(two))
    app.state = AppState(groups=[Group(id="g_1", name="G", projects=[p1, p2])])
    save_config(app.config_path, app.state)
    app.window = build_window(app)
    app.window.show_all()
    app.navigator.load(app.state)
    app.navigator.select_project(p1.id)
    tab1 = _Tab("one")
    app.workspace.add_terminal(p1, Terminal(id="t_1", name="One"), tab1, on_close=lambda *_: None)
    return app, p1, p2, tab1


def test_keyboard_browsing_makes_no_focus_call_and_enter_makes_one(tmp_path):
    app, _p1, p2, tab1 = _app(tmp_path)
    tab2 = _Tab("two")
    app.workspace.add_terminal(p2, Terminal(id="t_2", name="Two"), tab2, on_close=lambda *_: None)
    tab1.calls = tab2.calls = 0

    # A cursor move selects the next project without choosing its terminal.
    app.navigator.select_project(p2.id) if False else None  # selection change only
    model_iter = app.navigator._find_project_iter(p2.id)
    app.navigator.view.get_selection().select_iter(model_iter)

    assert tab2.calls == 0, "browsing must not focus a terminal"

    # Enter on the row is a choice: exactly one call.
    app.navigator.view.emit(
        "row-activated", app.navigator.store.get_path(model_iter), None
    )
    assert tab2.calls == 1


def test_no_focus_call_targets_an_unmapped_widget(tmp_path):
    """CRIT-08: grid entry and exit reparent widgets; an unmapped one cannot take focus."""
    app, p1, _p2, tab1 = _app(tmp_path)
    tab1.mapped_at_call = None

    app.show_group_grid("g_1")
    app.workspace.exit_grid()

    assert tab1.mapped_at_call in (None, True), (
        "grab_focus was called on a widget that was not mapped"
    )


def test_a_background_file_open_does_not_move_the_focus(tmp_path):
    app, p1, p2, tab1 = _app(tmp_path)
    tab1.calls = 0
    path = p2.path + "/notes.txt"
    open(path, "w").write("hello\n")

    app._open_file_in(p2, path)
    # The read is asynchronous; give it a moment, then assert.
    import time

    for _ in range(20):
        if app.workspace.tab_for_viewer(p2.id, path) is not None:
            break
        time.sleep(0.05)

    assert tab1.calls == 0, "a file opened in another project must not steal focus"
