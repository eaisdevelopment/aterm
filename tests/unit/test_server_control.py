"""Real private servers refuse stale/unknown scopes, including a last-moment new session."""

from dataclasses import replace
import time

import pytest

from aterm.management import read_inventory
from aterm.server_control import inspect_server_target, start_empty_server, stop_server_verified
from aterm.tmux import TmuxError, bounded_metadata, discover_sessions


def test_unknown_and_changed_sessions_cannot_be_stopped(live_server, tmp_path):
    live_server.new_session('aterm_t_one', str(tmp_path))
    owners = {'aterm_t_one': 'Project / One'}
    target = inspect_server_target(live_server.tmux, owners)
    original = live_server.pane_pid('aterm_t_one')
    live_server.new_session('aterm_t_unowned', str(tmp_path))
    with pytest.raises(TmuxError, match='unknown sessions'):
        stop_server_verified(live_server.tmux, target, owners, still_current=lambda: True)
    assert live_server.pane_pid('aterm_t_one') == original and live_server.has_session('aterm_t_unowned')
    live_server.run('kill-session', '-t', '=aterm_t_unowned')
    live_server.run('rename-session', '-t', '=aterm_t_one', 'aterm_t_renamed')
    with pytest.raises(TmuxError):
        stop_server_verified(live_server.tmux, target, owners, still_current=lambda: True)
    assert live_server.has_session('aterm_t_renamed')
    live_server.run('kill-session', '-t', '=aterm_t_renamed')


def test_command_queue_refuses_session_created_after_final_inspection(live_server, tmp_path):
    live_server.new_session('aterm_t_one', str(tmp_path))
    target = inspect_server_target(live_server.tmux, {'aterm_t_one': 'One'})
    inserted = []
    def race(argv):
        if 'if-shell' in argv:
            inserted.append(True)
            live_server.new_session('aterm_t_unowned', str(tmp_path))
        return bounded_metadata(argv)
    with pytest.raises(TmuxError, match='changed'):
        stop_server_verified(live_server.tmux, target, {'aterm_t_one': 'One'}, still_current=lambda: True, run=race)
    assert inserted == [True] and live_server.has_session('aterm_t_one') and live_server.has_session('aterm_t_unowned')


def test_command_queue_refuses_pane_created_after_final_inspection(live_server, tmp_path):
    live_server.new_session('aterm_t_one', str(tmp_path))
    owners = {'aterm_t_one': 'One'}
    target = inspect_server_target(live_server.tmux, owners)
    original = live_server.pane_pid('aterm_t_one')
    inserted = []
    def race(argv):
        if 'if-shell' in argv:
            result = live_server.run('split-window', '-d', '-t', '=aterm_t_one:', '-P', '-F', '#{pane_id}')
            assert result.returncode == 0, result.stderr
            inserted.append(result.stdout.strip())
        return bounded_metadata(argv)
    with pytest.raises(TmuxError, match='changed'):
        stop_server_verified(live_server.tmux, target, owners, still_current=lambda: True, run=race)
    panes = live_server.run('list-panes', '-t', '=aterm_t_one:', '-F', '#{pane_id}:#{pane_pid}')
    assert panes.returncode == 0 and len(panes.stdout.splitlines()) == 2
    assert len(inserted) == 1 and any(row == inserted[0] for row in
                                    (line.split(':')[0] for line in panes.stdout.splitlines()))
    assert original in [int(line.split(':')[1]) for line in panes.stdout.splitlines()]


def test_stop_retains_no_server_and_restart_creates_only_an_empty_server(live_server, tmp_path):
    live_server.new_session('aterm_t_one', str(tmp_path))
    owners = {'aterm_t_one': 'One'}
    target = inspect_server_target(live_server.tmux, owners)
    result = stop_server_verified(live_server.tmux, target, owners, still_current=lambda: True,
                                  restart=True, config_path=tmp_path / 'config.json', history_limit=321)
    assert result.restarted and not live_server.has_session('aterm_t_one')
    empty = read_inventory(live_server.tmux, owners)
    assert empty.complete and empty.present and not empty.sessions
    assert empty.server.start_ticks != target.inventory.server.start_ticks or empty.server.pid != target.inventory.server.pid
    discovery = discover_sessions(live_server.tmux)
    assert discovery.complete and discovery.definitely_ended('aterm_t_one')
    target = inspect_server_target(live_server.tmux, owners)
    stop_server_verified(live_server.tmux, target, owners, still_current=lambda: True)
    assert read_inventory(live_server.tmux, owners).present is False


def test_cancel_stale_or_pid_reuse_scope_never_terminates(live_server, tmp_path):
    live_server.new_session('aterm_t_one', str(tmp_path))
    owners = {'aterm_t_one': 'One'}
    target = inspect_server_target(live_server.tmux, owners)
    for bad, current in [(target, False), (replace(target, inventory=replace(target.inventory,
        captured=time.monotonic() - 20)), True), (replace(target, inventory=replace(target.inventory,
        server=replace(target.inventory.server, start_ticks=target.inventory.server.start_ticks + 1))), True)]:
        with pytest.raises(TmuxError):
            stop_server_verified(live_server.tmux, bad, owners, still_current=lambda: current)
    assert live_server.has_session('aterm_t_one')


def test_intervening_server_is_not_reconfigured_or_reported_as_started(live_server, tmp_path):
    live_server.new_session('aterm_t_unowned', str(tmp_path))
    original = live_server.pane_pid('aterm_t_unowned')
    with pytest.raises(TmuxError, match='preserved'):
        start_empty_server(live_server.tmux, tmp_path / 'config.json', 321)
    assert live_server.pane_pid('aterm_t_unowned') == original
    assert live_server.run('show-options', '-g', '-v', 'history-limit').stdout.strip() == '10000'
    assert not list(tmp_path.glob('.aterm-server-*'))
