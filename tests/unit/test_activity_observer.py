"""Verify screen baselines across attachment and history redraws."""

from unittest.mock import Mock

import pytest
from gi.repository import GLib

from aterm.activity_observer import ActivityObserver, _Screen


@pytest.fixture
def observer_events(monkeypatch):
    terminal = Mock()
    terminal.get_mapped.return_value = True
    report = Mock()
    observer = ActivityObserver(terminal, report, [])
    GLib.source_remove(observer._pending)
    observer._pending = None
    monkeypatch.setattr(observer, "_on_contents_changed", Mock())
    try:
        yield observer, report
    finally:
        observer.close()


def _frame(digest: bytes, origin: int) -> _Screen:
    return _Screen((80, 24), digest, origin, True, True, origin + 23)


def _deliver(observer: ActivityObserver, frame: _Screen, timestamp: float, mode: str = "0"):
    process = Mock()
    process.communicate_utf8_finish.return_value = True, mode, None
    process.get_successful.return_value = True
    observer._mode_proc = process
    observer._finish_mode_read(process, None, (frame, timestamp, False))


def test_returning_live_frame_does_not_count_a_delayed_history_redraw(observer_events):
    observer, report = observer_events
    live = _frame(b"live", 8)
    history = _frame(b"copy mode", 12)
    returning = _frame(b"live", 17)
    _deliver(observer, live, 1.0)
    observer.begin_history_navigation()
    observer.finish_history_navigation()
    _deliver(observer, history, 1.1, mode="1")
    _deliver(observer, history, 1.2)
    _deliver(observer, returning, 1.35)
    assert observer._frame == live
    _deliver(observer, returning, 1.5)
    assert observer._frame == returning
    report.assert_called_once_with("baseline", 1.0)

    _deliver(observer, _frame(b"live", 18), 1.7)
    report.assert_called_with("text", 1.7)


def test_streaming_after_history_can_resume_without_repeating_a_frame(observer_events):
    observer, report = observer_events
    _deliver(observer, _frame(b"live", 8), 1.0)
    observer.begin_history_navigation()
    observer.finish_history_navigation()
    _deliver(observer, _frame(b"first", 9), 1.1)
    _deliver(observer, _frame(b"second", 10), 1.3)
    assert observer._frame == _frame(b"live", 8)

    _deliver(observer, _frame(b"third", 11), 1.6)
    assert observer._frame == _frame(b"third", 11)
    _deliver(observer, _frame(b"fourth", 12), 1.8)
    report.assert_called_with("text", 1.8)


def test_new_output_while_the_live_view_settles_counts(observer_events):
    observer, report = observer_events
    _deliver(observer, _frame(b"live", 8), 1.0)
    observer.begin_history_navigation()
    observer.finish_history_navigation()
    _deliver(observer, _frame(b"history redraw", 9), 1.1)
    output = _frame(b"new output", 10)
    _deliver(observer, output, 1.25)
    report.assert_called_once_with("baseline", 1.0)
    _deliver(observer, output, 1.4)
    report.assert_called_with("text", 1.4)


def test_attachment_uses_the_first_painted_frame_as_the_baseline(observer_events):
    observer, report = observer_events
    blank = _Screen((80, 24), b"blank", 0, True, False, 0)
    _deliver(observer, blank, 1.0)
    assert observer._frame is None
    report.assert_not_called()

    first_paint = _frame(b"restored screen", 3)
    _deliver(observer, first_paint, 1.15)
    assert observer._frame == first_paint
    report.assert_called_once_with("baseline", 1.15)
    _deliver(observer, _frame(b"actually new output", 4), 1.4)
    report.assert_called_with("text", 1.4)


def test_empty_terminal_establishes_a_baseline_after_a_bounded_wait(observer_events):
    observer, report = observer_events
    blank = _Screen((80, 24), b"blank", 0, True, False, 0)
    _deliver(observer, blank, 1.0)
    _deliver(observer, blank, 1.2)
    report.assert_not_called()
    _deliver(observer, blank, 1.5)
    report.assert_called_once_with("baseline", 1.5)
    _deliver(observer, _frame(b"first program output", 0), 1.8)
    report.assert_called_with("text", 1.8)
