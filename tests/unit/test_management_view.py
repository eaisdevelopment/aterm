"""The native management window keeps stale and unknown rows inspect-only."""

from concurrent.futures import Future
from dataclasses import replace
from types import SimpleNamespace
import time

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

from display_marker import needs_display
import pytest
from aterm.management_view import ManagementWindow
from aterm.management import Inventory
from tests.waiting import iterate_gtk, wait_until

pytestmark = needs_display


def history_view():
    jobs, requests = [], []
    actions = SimpleNamespace(available=True, capabilities=lambda _name: (False, False),
                              request_history=lambda parent: requests.append(parent),
                              request_export=lambda parent, snapshot, events: requests.append((parent, snapshot)))
    parent = Gtk.Window()
    window = ManagementWindow(parent, submit=lambda *job: jobs.append(job), tmux_path=lambda: None,
        owners=dict, generation=lambda: 0, open_terminal=lambda _: None,
        recover=lambda: None, events=tuple, actions=actions)
    def finish():
        _work, done, *args = jobs.pop(0)
        future = Future()
        future.set_result(Inventory(time.monotonic(), False, True, None, None, ()))
        done(future, *args)
    finish()
    window.show_all()
    assert wait_until(window.get_mapped, iterate=iterate_gtk)
    return parent, window, jobs, requests, finish


@pytest.mark.parametrize('control', ['history_button', 'export_button'])
def test_inventory_refresh_keeps_history_button_focused_and_available(control):
    parent, window, jobs, _requests, _finish = history_view()
    try:
        button = getattr(window, control)
        button.grab_focus()
        assert window.get_focus() is button
        window.refresh()  # Hold the inventory worker until after the user's key.
        assert len(jobs) == 1
        assert button.get_sensitive()
        assert window.get_focus() is button
        assert not window.stop_button.get_sensitive()
    finally:
        window.destroy()
        parent.destroy()


def test_export_uses_the_completed_snapshot_while_next_observation_is_pending():
    parent, window, jobs, requests, _finish = history_view()
    try:
        previous = window._inventory
        window.refresh()
        window.export_button.clicked()
        assert requests == [(window, previous)]
        assert len(jobs) == 1
    finally:
        window.destroy()
        parent.destroy()


def test_settings_cannot_overlap_selected_session_verification_or_server_action():
    parent, window, _jobs, requests, _finish = history_view()
    try:
        # _open marks this state while its selected-session verification runs.
        window._busy, window._reading = True, False
        window._selection_changed()
        assert not window.history_button.get_sensitive()
        assert not window.export_button.get_sensitive()
        for action in ('history', 'export', 'stop', 'restart'):
            window._run_setting(action)
        assert not requests
    finally:
        window.destroy()
        parent.destroy()


def test_history_request_is_not_dropped_during_inventory_refresh():
    parent, window, jobs, requests, finish = history_view()
    try:
        window.refresh()
        window.history_button.clicked()
        assert requests == [window]
        assert len(jobs) == 1  # The existing read remains serialized.
        finish()
        assert window.history_button.get_sensitive()
    finally:
        window.destroy()
        parent.destroy()


def test_completed_observation_does_not_reenable_controls_inside_history_action():
    parent, window, jobs, requests, finish = history_view()
    try:
        def request_history(parent):
            assert window._setting
            finish()  # The pending inventory completes during the dialog operation.
            assert not window._busy and not window._reading
            assert not window.history_button.get_sensitive()
            assert not window.export_button.get_sensitive()
            window.refresh()
            assert not jobs  # No new read starts until the explicit operation ends.
            window._run_setting('export')
            requests.append(parent)
        window._actions.request_history = request_history
        window.refresh()
        window.history_button.clicked()
        assert requests == [window]
        assert len(jobs) == 1
        assert not window._setting and window._reading
    finally:
        window.destroy()
        parent.destroy()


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
