"""AD-04: text recency and Enter timing, from acodex's live VTE findings."""

from __future__ import annotations

import pytest

from aterm.activity_observer import (
    ActivityObserver,
    activity_text,
    following_viewport,
    is_plain_return,
)

# XTEST's plain Return carried this state on the owner's machine (acodex).
XTEST_PLAIN_RETURN_STATE = 33554432
SHIFT_MASK = 1 << 0
CONTROL_MASK = 1 << 2
ALT_MASK = 1 << 3


def test_plain_return_is_accepted_with_stray_mode_bits():
    assert is_plain_return(0xFF0D, XTEST_PLAIN_RETURN_STATE) is True


def test_shift_return_is_not_plain():
    assert is_plain_return(0xFF0D, SHIFT_MASK) is False


def test_control_and_alt_return_are_not_plain():
    assert is_plain_return(0xFF0D, CONTROL_MASK) is False
    assert is_plain_return(0xFF0D, ALT_MASK) is False


def test_another_key_is_not_return():
    assert is_plain_return(ord("a"), 0) is False


def test_the_viewport_counts_as_following_only_at_the_bottom():
    assert following_viewport(value=900, page_size=100, upper=1000) is True
    assert following_viewport(value=10, page_size=100, upper=1000) is False


def test_a_short_buffer_is_always_following():
    assert following_viewport(value=0, page_size=100, upper=40) is True


def test_following_samples_the_viewport_so_below_cursor_writes_are_seen():
    """The alt-screen case: the cursor sits at the top, output appears below."""
    assert activity_text(
        following=True, anchor_text="> ", viewport_text="> done\nresult\n"
    ) == "> done\nresult\n"


def test_scrolled_back_samples_the_anchored_range():
    assert activity_text(
        following=False, anchor_text="stable", viewport_text="churn"
    ) == "stable"


def test_observe_reports_the_first_change_and_timestamps_it():
    observer = ActivityObserver()
    assert observer.observe("a", now=10.0) is False  # the first sample is a baseline
    assert observer.observe("a", now=11.0) is False
    assert observer.observe("ab", now=12.0) is True
    assert observer.last_change_at == 12.0


def test_note_enter_records_the_moment():
    observer = ActivityObserver()
    observer.note_enter(now=20.0)
    assert observer.last_enter_at == 20.0


def test_reset_drops_the_baseline_but_keeps_the_times():
    observer = ActivityObserver()
    observer.observe("a", now=1.0)
    observer.observe("b", now=2.0)
    observer.reset()
    assert observer.observe("b", now=3.0) is False
    assert observer.last_change_at == 2.0


def test_note_change_timestamps_without_sampling():
    observer = ActivityObserver()
    observer.note_change(now=30.0)
    assert observer.last_change_at == 30.0
