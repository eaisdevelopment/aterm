"""Verify that stale or unverified recovery leaves ownership and attachment intact."""

from concurrent.futures import Future
from unittest.mock import Mock

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from aterm import dialogs
from aterm.config import save_config
from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal
from aterm.recovery import RecoveryDialog
from aterm.recovery_controller import RecoveryController
from aterm.state import StateStore
from aterm.tmux import Discovery, SessionIdentity
from aterm.workspace import Workspace
from tests.waiting import iterate_gtk, wait_until


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


@pytest.mark.parametrize("change", ["dismissed", "layout replaced", "session replaced"])
def test_recovery_discards_stale_or_dismissed_verification(tmp_path, monkeypatch, change):
    project = Project("p_one", "One", str(tmp_path))
    terminal = Terminal("t_outside", "Outside")
    entry = OutsideTerminal(terminal, project.id, project.name)
    state = AppState([Group("g_one", "Group", [project])], outside_layout=[entry])
    store = StateStore(state)
    config = tmp_path / "config.json"
    save_config(config, state)
    original = config.read_bytes()
    pending = []
    persist = Mock()
    attach = Mock()
    window = Gtk.Window()
    window.show()
    monkeypatch.setattr(dialogs, "show_info", Mock())

    def submit(_worker, callback, *args):
        pending.append((callback, args))

    def complete(result):
        callback, args = pending.pop(0)
        future = Future()
        future.set_result(result)
        callback(future, *args)

    controller = RecoveryController(
        store,
        Workspace(),
        window=lambda: window,
        config_path=lambda: config,
        tmux_path=lambda: "/test/tmux",
        submit_session=submit,
        submit_file=submit,
        mutate_and_save=persist,
        begin=store.claim_operation,
        attach=attach,
        add_project=Mock(),
    )
    try:
        assert wait_until(window.get_mapped, iterate=iterate_gtk)
        controller.show()
        dialog = next(
            item for item in Gtk.Window.list_toplevels()
            if isinstance(item, RecoveryDialog) and item.get_transient_for() is window
        )
        name = terminal.session_name
        identity = SessionIdentity(name, 10, 11, "$0")
        complete(Discovery(True, {name: False}, identities={name: identity}))
        dialog._views[0].get_selection().select_path(Gtk.TreePath.new_from_indices([0]))
        assert dialog._action.get_sensitive()
        dialog._action.clicked()
        assert store.operation == "recovering a terminal"

        if change == "dismissed":
            dialog.response(Gtk.ResponseType.CLOSE)
        elif change == "layout replaced":
            store.bump_generation()
        complete(change != "session replaced")

        persist.assert_not_called()
        attach.assert_not_called()
        assert config.read_bytes() == original
        assert store.layout.outside_layout == [entry]
        assert not project.terminals
        assert store.operation is None
    finally:
        controller.dismiss()
        window.destroy()
