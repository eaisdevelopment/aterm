"""Explicit management choices preserve prior files and sessions on cancellation."""

from pathlib import Path

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

from display_marker import needs_display
from aterm import management_actions as module
from aterm.management_actions import ManagementActions
from aterm.model import AppState, Group, Project, Terminal
from aterm.state import StateStore
from aterm.tmux_preferences import load_tmux_preferences
from test_management import inventory

pytestmark = needs_display


def make_actions(tmp_path, monkeypatch, tmux_path=None):
    store = StateStore(AppState([Group('g_one', 'Work', [Project('p_one', 'Project', str(tmp_path), [Terminal('t_one', 'One')])])]))
    notices = []
    controller = ManagementActions(store, None, attachment=None, close_terminal=lambda _id: None,
        config_path=lambda: tmp_path / 'config.json', owners=lambda: {'aterm_t_one': 'Project / One'},
        begin=store.claim_operation, closing=lambda: False, submit_file=lambda *_args: None,
        submit_session=lambda *_args: None, tmux_path=lambda: tmux_path, after_server=lambda: notices.append('server action'))
    monkeypatch.setattr(module, 'wait_for_startup_work', lambda _submit, work: work())
    monkeypatch.setattr(module.dialogs, 'show_error', lambda *_args: notices.append('error'))
    return controller, store, notices


def test_history_cancel_save_and_late_result_preserve_the_prior_choice(tmp_path, monkeypatch):
    controller, store, notices = make_actions(tmp_path, monkeypatch)
    parent = Gtk.Window()
    try:
        monkeypatch.setattr(module, 'run_dialog', lambda _dialog: Gtk.ResponseType.CANCEL)
        assert not controller.request_history(parent) and load_tmux_preferences(tmp_path / 'config.json').original is None
        def choose(dialog):
            spin = next(widget for widget in dialog.get_content_area().get_children() if isinstance(widget, Gtk.SpinButton))
            spin.set_value(321)
            return Gtk.ResponseType.OK
        monkeypatch.setattr(module, 'run_dialog', choose)
        assert controller.request_history(parent)
        original = (tmp_path / 'tmux.json').read_bytes()
        assert load_tmux_preferences(tmp_path / 'config.json').history_limit == 321
        def late(_submit, action):
            result = action()
            store.bump_generation()
            return result
        monkeypatch.setattr(module, 'wait_for_startup_work', late)
        assert not controller.request_history(parent) and (tmp_path / 'tmux.json').read_bytes() == original
        assert store.operation is None and not notices
    finally:
        parent.destroy()


def test_diagnostics_scope_cancel_and_new_filename_publication(tmp_path, monkeypatch):
    controller, store, notices = make_actions(tmp_path, monkeypatch)
    parent = Gtk.Window()
    path = tmp_path / 'diagnostics.json'
    class Chooser:
        def set_current_folder(self, folder):
            assert folder == str(Path.home()) or folder == str(tmp_path)
        def set_current_name(self, _name):
            pass
        def run(self):
            return Gtk.ResponseType.ACCEPT
        def get_filename(self):
            return str(path)
        def destroy(self):
            pass
    try:
        monkeypatch.setattr(module.dialogs, 'confirm', lambda *_args: False)
        assert not controller.request_export(parent, inventory(), ()) and not path.exists()
        monkeypatch.setattr(module.dialogs, 'confirm', lambda *_args: True)
        monkeypatch.setattr(module.Gtk, 'FileChooserNative', lambda **_kwargs: Chooser())
        monkeypatch.setattr(module.dialogs, 'show_info', lambda *_args: notices.append('export'))
        assert controller.request_export(parent, inventory(), ())
        original = path.read_bytes()
        assert path.stat().st_mode & 0o777 == 0o600 and b'aterm_t_build' in original
        assert not controller.request_export(parent, inventory(), ()) and path.read_bytes() == original
        assert notices == ['export', 'error'] and store.operation is None
    finally:
        parent.destroy()


def test_server_cancel_and_unknown_scope_keep_every_private_session(live_server, tmp_path, monkeypatch):
    live_server.new_session('aterm_t_one', str(tmp_path))
    original = live_server.pane_pid('aterm_t_one')
    controller, store, notices = make_actions(tmp_path, monkeypatch, live_server.tmux)
    parent = Gtk.Window()
    try:
        monkeypatch.setattr(controller, '_confirm_server', lambda *_args: False)
        assert not controller.request_server(parent)
        assert not notices and store.operation is None
        live_server.new_session('aterm_t_unowned', str(tmp_path))
        assert not controller.request_server(parent, restart=True)
        assert notices == ['error'] and live_server.pane_pid('aterm_t_one') == original
        assert live_server.has_session('aterm_t_unowned')
    finally:
        parent.destroy()
