"""A failed config write must leave existing tab callbacks usable (ARCH-01)."""

from types import SimpleNamespace

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from gui_helpers import make_viewer_controller

from aterm import dialogs
from aterm.config import ConfigError, load_config, save_config
from aterm.layout_editor import LayoutEditor
from aterm.model import AppState, Group, Project, Terminal
from aterm.state import StateStore
from aterm.terminal_close import TerminalClose


_display = Gtk.init_check()
pytestmark = pytest.mark.skipif(
    not (_display[0] if isinstance(_display, tuple) else _display),
    reason="no display available",
)


class FakeTab:
    """A stand-in for a terminal widget with a known ended session."""

    def __init__(self):
        self.widget = Gtk.Label(label="tab")

    def state(self):
        return "ended"

    def grab_focus(self):
        return None

    def destroy(self):
        return None

    def disconnect_handlers(self):
        return None


@pytest.fixture
def tab_edit(tmp_path, monkeypatch):
    config_path = tmp_path / "aterm" / "config.json"
    terminal = Terminal("t_1", "Terminal 1")
    project = Project("p_1", "One", str(tmp_path), [terminal])
    state = AppState([Group("g_1", "A", [project])])
    store = StateStore(state)
    save_config(config_path, state)
    viewers = make_viewer_controller(state)
    workspace = viewers.workspace
    writes = 0

    def persist(layout):
        nonlocal writes
        writes += 1
        if writes == 1:
            raise ConfigError(config_path, "disk full")
        save_config(config_path, layout)

    editor = LayoutEditor(
        store, workspace, viewers,
        persist=persist,
        window=lambda: None,
        closing=lambda: False,
        submit=lambda *_args: pytest.fail("unexpected file work"),
    )
    close = TerminalClose(
        store, workspace,
        persist=persist,
        window=lambda: None,
        tmux_path=lambda: None,
        closing=lambda: False,
        begin=store.claim_operation,
        attach=lambda *_args: pytest.fail("unexpected attach"),
        refresh_overview=lambda: None,
        submit=lambda *_args: pytest.fail("unexpected session work"),
    )
    monkeypatch.setattr(dialogs, "show_error", lambda *_args: None)
    workspace.add_terminal(
        project, terminal, FakeTab(),
        on_close=lambda _project, record: close.start(record.id),
    )
    try:
        yield SimpleNamespace(
            config_path=config_path, terminal=terminal, workspace=workspace, editor=editor, close=close,
        )
    finally:
        workspace.reset()
        workspace.destroy()


def _stored_names(config_path):
    return [terminal.name for terminal in load_config(config_path).groups[0].projects[0].terminals]


def test_a_rename_retried_from_the_same_tab_reaches_disk(tab_edit):
    terminal = tab_edit.terminal
    assert tab_edit.editor.rename_terminal(terminal.id, "First") is False
    assert tab_edit.editor.rename_terminal(terminal.id, "Second") is True

    assert _stored_names(tab_edit.config_path) == ["Second"]
    assert tab_edit.workspace.terminal_label_text("p_1", terminal.id) == "Second"


def test_a_close_after_a_failed_write_removes_the_entry(tab_edit, monkeypatch):
    monkeypatch.setattr(dialogs, "confirm_close", lambda *_args, **_kwargs: True)
    terminal = tab_edit.terminal
    assert tab_edit.editor.rename_terminal(terminal.id, "First") is False
    tab_edit.close.start(terminal.id)

    assert _stored_names(tab_edit.config_path) == []
    assert tab_edit.workspace.tab_for("p_1", terminal.id) is None
