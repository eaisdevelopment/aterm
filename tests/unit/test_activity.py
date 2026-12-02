"""Activity bands use elapsed time and reset only on observations."""

import pytest

from aterm.activity import ActivityRow, ActivityStatus, Observation, elapsed_text


@pytest.mark.parametrize(
    ("elapsed", "expected"),
    [
        (0, ActivityStatus.WATCHING),
        (59.999, ActivityStatus.WATCHING),
        (60, ActivityStatus.QUIET),
        (299.999, ActivityStatus.QUIET),
        (300, ActivityStatus.QUIET_5M),
        (599.999, ActivityStatus.QUIET_5M),
        (600, ActivityStatus.QUIET_10M),
    ],
)
def test_bands_at_boundaries(elapsed, expected):
    observation = Observation()
    observation.record("baseline", 0)
    assert observation.status("terminal", elapsed) is expected


def test_text_and_enter_are_independent():
    observation = Observation(baseline=0)
    observation.record("enter", 599)
    assert observation.status("terminal", 600) is ActivityStatus.QUIET_10M
    observation.record("text", 600)
    assert observation.status("terminal", 600) is ActivityStatus.RECENT
    assert observation.status("terminal", 660) is ActivityStatus.QUIET
    assert observation.last_enter == 599


def test_reattach_has_a_fresh_baseline_and_retains_enter_this_run():
    observation = Observation(baseline=0, last_text=10, last_enter=5)
    observation.detach()
    assert observation.status("detached", 800) is ActivityStatus.UNAVAILABLE
    assert observation.status("unknown", 800) is ActivityStatus.UNAVAILABLE
    assert observation.status("ended", 800) is ActivityStatus.ENDED
    assert observation.age(800) is None

    observation.record("baseline", 800)
    assert observation.status("terminal", 800) is ActivityStatus.WATCHING
    assert observation.last_enter == 5
    assert observation.last_text is None


def test_sort_handles_ties_and_unobserved_enter():
    def row(terminal_id, status, activity_age=None, enter_age=None):
        return ActivityRow(
            "p1", terminal_id, "Project", terminal_id, status,
            activity_age, enter_age, activity_age is not None,
        )

    rows = [
        row("blue-new", ActivityStatus.RECENT, 20, 9),
        row("blue-unobserved", ActivityStatus.RECENT, 4),
        row("ended", ActivityStatus.ENDED),
        row("red", ActivityStatus.QUIET_10M, 605),
        row("yellow", ActivityStatus.QUIET_5M, 301),
        row("red-older", ActivityStatus.QUIET_10M, 800),
        row("blue-old-b", ActivityStatus.RECENT, 3, 1100),
        row("blue-old-a", ActivityStatus.RECENT, 11, 1100),
    ]
    assert [row.terminal_id for row in sorted(rows, key=ActivityRow.sort_key)] == [
        "red-older", "red", "yellow", "blue-old-a", "blue-old-b", "blue-new",
        "blue-unobserved", "ended",
    ]
    assert elapsed_text(None) == "—"
    assert elapsed_text(600.9) == "10m 00s"
