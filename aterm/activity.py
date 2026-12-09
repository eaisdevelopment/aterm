"""Derive dashboard state from elapsed time and timestamp-only observations."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


IDLE_PROMPT = (
    "Did you finish your job? Why are you idle? "
    "Sync with peers and colleagues in Slack. Check your pipeline."
)


class ActivityStatus(Enum):
    WATCHING = (0, "Watching", "")
    UNAVAILABLE = (0, "Activity unavailable", "")
    ENDED = (0, "Ended", "")
    # Each hue also meets 3:1 against both selected chrome backgrounds.
    RECENT = (1, "Recent activity", "#3987e5")
    QUIET = (2, "Quiet", "#2d9945")
    QUIET_5M = (3, "Quiet 5m+", "#ab7f0c")
    QUIET_10M = (4, "Quiet 10m+", "#dc5c5c")

    def __init__(self, priority: int, label: str, colour: str) -> None:
        self.priority = priority
        self.label = label
        self.colour = colour


@dataclass(frozen=True)
class ActivityBadge:
    """The status and terminal name shown for a project."""

    status: ActivityStatus
    terminal_name: str

    @property
    def description(self) -> str:
        return f"{self.status.label} · {self.terminal_name}"


@dataclass
class Observation:
    """One enabled terminal's in-memory timestamps for this GUI run."""

    baseline: float | None = None
    last_text: float | None = None
    last_enter: float | None = None
    nudge_sent: bool = False
    nudge_pending: bool = False

    def record(self, event: str, timestamp: float) -> None:
        if event == "baseline":
            self.baseline = timestamp
            self.last_text = None
            self.nudge_sent = False
        elif event == "text" and self.baseline is not None:
            self.last_text = timestamp
            self.nudge_sent = False
        elif event == "enter":
            self.last_enter = timestamp

    def detach(self) -> None:
        """Discard the screen clock until a fresh baseline is observed."""
        self.baseline = None
        self.last_text = None

    def age(self, now: float) -> float | None:
        origin = self.last_text if self.last_text is not None else self.baseline
        return None if origin is None else max(0.0, now - origin)

    def status(self, attachment: str, now: float) -> ActivityStatus:
        if attachment == "ended":
            return ActivityStatus.ENDED
        if attachment != "terminal":
            return ActivityStatus.UNAVAILABLE
        elapsed = self.age(now)
        if elapsed is None:
            return ActivityStatus.UNAVAILABLE
        if elapsed >= 600:
            return ActivityStatus.QUIET_10M
        if elapsed >= 300:
            return ActivityStatus.QUIET_5M
        if elapsed >= 60:
            return ActivityStatus.QUIET
        return ActivityStatus.WATCHING if self.last_text is None else ActivityStatus.RECENT


@dataclass(frozen=True)
class ActivityRow:
    project_id: str
    terminal_id: str
    project_name: str
    terminal_name: str
    status: ActivityStatus
    activity_age: float | None
    enter_age: float | None
    has_update: bool

    def sort_key(self) -> tuple[int, float, str]:
        """Oldest quiet or last-submitted first within the relevant band."""
        if self.status == ActivityStatus.RECENT:
            age = self.enter_age
        elif self.status.priority > ActivityStatus.RECENT.priority:
            age = self.activity_age
        else:
            age = None
        return -self.status.priority, -age if age is not None else 1.0, self.terminal_id


def elapsed_text(seconds: float | None) -> str:
    """Format a whole-second age with the dashboard's unobserved marker."""
    if seconds is None:
        return "—"
    minutes, seconds = divmod(int(seconds), 60)
    if minutes == 0:
        return f"{seconds}s"
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}h {minutes:02d}m"
    return f"{minutes}m {seconds:02d}s"
