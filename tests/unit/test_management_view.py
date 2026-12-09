"""The native management window keeps stale and unknown rows inspect-only."""

from concurrent.futures import Future
from dataclasses import replace
from types import SimpleNamespace
import time

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

from display_marker import needs_display
from aterm.management_view import ManagementWindow

pytestmark = needs_display


def test_real_inventory_controls_refuse_unknown_rows_and_stale_server(live_server, tmp_path):
    live_server.new_session('aterm_t_one', str(tmp_path))
    live_server.new_session('aterm_t_other', str(tmp_path))
    jobs, invoked = [], []
    owners = {'aterm_t_one': 'Project / One'}
    actions = SimpleNamespace(available=True, capabilities=lambda _name: (True, True),
                              detach=lambda name: invoked.append(name), close_terminal=lambda name: invoked.append(name))
    parent = Gtk.Window()
    window = ManagementWindow(parent, submit=lambda *job: jobs.append(job), tmux_path=lambda: live_server.tmux,
        owners=lambda: dict(owners), generation=lambda: 0, open_terminal=lambda name: invoked.append(name),
        recover=lambda: None, events=lambda: (), actions=actions)
    def finish():
        work, done, *args = jobs.pop(0)
        future = Future()
        future.set_result(work())
        done(future, *args)
    try:
        finish()
        assert window._inventory.complete
        rows = {row[0]: row.iter for row in window.model}
        window.table.get_selection().select_iter(rows['aterm_t_one'])
        assert window.open_button.get_sensitive() and window.detach_button.get_sensitive() and window.close_button.get_sensitive()
        assert not window.stop_button.get_sensitive() and not window.restart_button.get_sensitive()
        window.table.get_selection().select_iter(rows['aterm_t_other'])
        assert not window.open_button.get_sensitive() and not window.detach_button.get_sensitive() and not window.close_button.get_sensitive()
        window._open(action='detach')
        finish()
        assert not invoked
        live_server.run('kill-session', '-t', '=aterm_t_other')
        window.refresh()
        finish()
        assert window.stop_button.get_sensitive() and window.restart_button.get_sensitive()
        window._inventory = replace(window._inventory, captured=time.monotonic() - 20)
        window._age()
        assert not window.stop_button.get_sensitive() and not window.open_button.get_sensitive()
    finally:
        window.destroy()
        parent.destroy()
