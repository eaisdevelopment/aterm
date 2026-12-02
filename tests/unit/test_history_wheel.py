"""A wheel burst uses one pane probe, then routes to history or the program."""

from concurrent.futures import Future
from types import SimpleNamespace

import pytest

from aterm.history_wheel import Gdk, GLib, HistoryWheel
from aterm.tmux import CommandResult, HistoryPane, history_wheel_argv, parse_history_pane


def test_wheel_metadata_rejects_dead_or_unverified_panes():
    assert parse_history_pane("%0 0 1 1 0") == HistoryPane("%0", True, True, False)
    assert parse_history_pane("%0 1 0 0 1") is None
    assert parse_history_pane("%0 0 0 1") is None
    assert parse_history_pane("wrong 0 0 1 1") is None


def test_wheel_command_rechecks_the_pane_before_switching_modes():
    pane = HistoryPane("%17", False, True, False)
    argv = history_wheel_argv("tmux", "aterm_t_a", pane, -6)
    assert argv[:7] == ["tmux", "-L", "aterm", "if-shell", "-F", "-t", "=aterm_t_a:"]
    assert "#{==:#{pane_id},%17}" in argv[7]
    assert "mouse_any_flag" in argv[7]
    assert argv[8] == "copy-mode -e -t =aterm_t_a: ; send-keys -t =aterm_t_a: -N 6 -X scroll-up"


@pytest.mark.parametrize("mouse,active", [(False, True), (True, True), (True, False)])
def test_burst_is_coalesced_or_forwards_original_events(mouse, active, monkeypatch):
    requests, timers, navigation, forwarded = [], [], [], []
    monkeypatch.setattr(GLib, "timeout_add", lambda _delay, callback: timers.append(callback) or 1)
    monkeypatch.setattr(GLib, "idle_add", lambda *_args: 2)

    def read_flags():
        future = Future()
        future.set_running_or_notify_cancel()
        requests.append(future)
        return future

    route = HistoryWheel(
        read_flags, lambda pane, steps: navigation.append((pane, steps)),
        forwarded.append, lambda: True,
    )
    events = [object(), object(), object()]
    for original in events:
        event = SimpleNamespace(direction=Gdk.ScrollDirection.UP, copy=lambda: original)
        assert route.scroll(event)
    assert len(timers) == 1
    timers.pop()()
    assert len(requests) == 1
    if not active:
        route.close()
    requests[0].set_result(CommandResult(0, f"%0 0 0 1 {int(mouse)}", ""))
    route._finish_probe(requests[0])
    assert navigation == ([(HistoryPane("%0", False, True, False), -9)] if active and not mouse else [])
    assert forwarded == (events if active and mouse else [])
