"""Exercise real panel widgets with controlled workers and no live user sessions."""

from concurrent.futures import Future
from dataclasses import replace
import time

import pytest

from display_marker import needs_display
from aterm.config import load_config, save_config
from aterm.model import AppState
from aterm.resource_monitor import Process, Sample
from aterm.resource_view import ResourceView
from aterm.state import StateStore
from aterm.supervisor_panel import OPERATION, SupervisorPanel
from aterm.supervisor_state import current_supervisor
from aterm.tmux import Discovery

pytestmark = needs_display


def future(value=None, error=None):
    result = Future()
    if error:
        result.set_exception(error)
    else:
        result.set_result(value)
    return result


def sample(**changes):
    row = Sample(time.monotonic(), 0, (0, 0, 0), 1000, 0, 0, 0,
                 (Process(7, 10, 1, 'worker', 0, 0, 0, 'p_one', 'One / Terminal'),),
                 (), True, True, (), '')
    return replace(row, **changes)


def test_resources_preserve_zero_age_to_stale_and_ignore_destroyed_result():
    badges = []
    view = ResourceView(lambda *_: None, lambda: None,
                        lambda: {'aterm_t_one': ('p_one', 'One / Terminal')}, badges.append)
    try:
        view._finish(future(sample()))
        assert '0.0%' in view.host.get_text()
        assert '0.0 MiB / 0.0 MiB' in view.host.get_text()
        assert view.model[0][3] == '0.0 MiB'
        assert badges[-1]['p_one'][0] == 'Low'
        view._sample = replace(view._sample, captured=time.monotonic() - 20)
        view._age()
        assert view.freshness.get_text().startswith('Stale')
        assert badges[-1]['p_one'][0] == 'Unknown'
        view._finish(future(error=OSError('offline')))
        assert view.freshness.get_text().startswith('Stale')
        old = view.host.get_text()
        view.close()
        view._finish(future(sample(memory_total=999999999)))
        assert view.host.get_text() == old
    finally:
        view.destroy()


def test_unavailable_pane_count_is_not_a_fresh_zero():
    view = ResourceView(lambda *_: None, lambda: None, dict, lambda _: None)
    try:
        view._finish(future(sample(tmux_complete=False)))
        assert 'unavailable or partial' in view.state.get_text()
        assert not view.state.get_text().startswith('0 sessions')
    finally:
        view.destroy()


def test_refresh_has_only_one_inflight_request_and_caps_visible_rows():
    pending = []
    view = ResourceView(lambda *args: pending.append(args), lambda: None, dict, lambda _: None)
    try:
        for _ in range(10):
            view.refresh()
        assert len(pending) == 1
        rows = tuple(Process(i, 10, 1, 'worker', i, 0) for i in range(1, 100))
        view._finish(future(sample(processes=rows)))
        assert len(view.model) == 20
    finally:
        view.destroy()


def test_replaced_layout_discards_old_attribution_before_painting():
    pending, painted = [], []
    owners = [{'aterm_t_one': ('p_one', 'Old / Terminal')}]
    view = ResourceView(lambda *args: pending.append(args), lambda: None, lambda: owners[0], painted.append)
    try:
        view.refresh()
        owners[0] = {'aterm_t_two': ('p_one', 'New / Terminal')}
        view._finish(future(sample()))
        assert len(pending) == 2  # a replacement request, never parallel sampling
        assert len(view.model) == 0
        assert all(badge['p_one'][0] == 'Unknown' for badge in painted)
    finally:
        view.destroy()


def test_supervisor_save_precedes_create_and_close_fences_completion(tmp_path):
    store = StateStore(AppState())
    path = tmp_path / 'config.json'
    pending = []
    panel = SupervisorPanel(store, lambda state: save_config(path, state),
                            lambda *args: pending.append(args), lambda: '/usr/bin/tmux', lambda: False)
    try:
        panel.restore()
        assert pending == [] and current_supervisor(store.layout) is None
        panel.start()
        assert store.operation == OPERATION
        terminal = current_supervisor(store.layout)
        assert current_supervisor(load_config(path)).id == terminal.id
        assert len(pending) == 1
        _, callback, arg = pending.pop()
        panel.close()
        callback(future(), arg)
        assert panel._tab is None
        assert store.operation is None
    finally:
        panel.destroy()


def test_supervisor_refuses_ambiguous_reconnect_without_creating(tmp_path):
    store = StateStore(AppState())
    pending = []
    panel = SupervisorPanel(store, lambda _: None, lambda *args: pending.append(args),
                            lambda: '/usr/bin/tmux', lambda: False)
    try:
        panel.start()
        terminal = current_supervisor(store.layout)
        panel._release()
        pending.clear()
        panel.start()
        _, callback, old, existing_only = pending.pop()
        callback(future(Discovery(False, {}, 'unavailable')), old, existing_only)
        assert not pending
        assert current_supervisor(store.layout) is terminal
        assert 'unavailable' in panel.status.get_text()
    finally:
        panel.destroy()

