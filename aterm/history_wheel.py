"""Route a VTE wheel burst using read-only metadata for its attachment."""

from __future__ import annotations

import math
import time
from collections import deque
from concurrent.futures import Future
from typing import Callable

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib  # noqa: E402

from aterm.tmux import CommandResult, HistoryPane, parse_history_pane  # noqa: E402

BURST_DELAY_MS = 35
METADATA_MAX_AGE = 0.25
BURST_MAX_AGE = 0.75


def vertical_delta(event: Gdk.EventScroll) -> float | None:
    if event.direction == Gdk.ScrollDirection.UP:
        return -1.0
    if event.direction == Gdk.ScrollDirection.DOWN:
        return 1.0
    if event.direction == Gdk.ScrollDirection.SMOOTH:
        x, y = event.delta_x, event.delta_y
        if math.isfinite(y) and abs(y) > abs(x):
            return y
    return None


class HistoryWheel:
    """Own cached pane flags, queued scroll events and one worker probe."""

    def __init__(
        self,
        read_flags: Callable[[], Future[CommandResult]],
        navigate: Callable[[HistoryPane, int], None],
        forward: Callable[[Gdk.Event], bool],
        history_idle: Callable[[], bool],
    ) -> None:
        self._read_flags = read_flags
        self._navigate = navigate
        self._forward = forward
        self._history_idle = history_idle
        self._pane: HistoryPane | None = None
        self._checked_at = 0.0
        self._probe: Future[CommandResult] | None = None
        self._timer: int | None = None
        self._events: deque[tuple[float, Gdk.Event]] = deque(maxlen=64)
        self._started_at = 0.0
        self._forwarding = False
        self._closed = False

    def _fresh(self) -> bool:
        return self._pane is not None and time.monotonic() - self._checked_at <= METADATA_MAX_AGE

    def refresh(self) -> None:
        if self._closed or self._fresh() or self._probe is not None:
            return
        try:
            self._probe = self._read_flags()
        except RuntimeError:
            self._events.clear()
            return
        self._probe.add_done_callback(
            lambda completed: GLib.idle_add(self._finish_probe, completed)
        )

    def _finish_probe(self, request: Future[CommandResult]) -> bool:
        if request is not self._probe:
            return GLib.SOURCE_REMOVE
        self._probe = None
        try:
            result = request.result()
            self._pane = parse_history_pane(result.stdout) if result.returncode == 0 else None
        except Exception:  # noqa: BLE001 - unknown flags must not forward to VTE
            self._pane = None
        self._checked_at = time.monotonic()
        if self._pane is None:
            self._events.clear()
        elif self._timer is None:
            self._flush()
        return GLib.SOURCE_REMOVE

    def scroll(self, event: Gdk.EventScroll) -> bool:
        delta = vertical_delta(event)
        if delta is None or self._forwarding:
            return False
        if self._closed:
            return True
        if (
            not self._events and self._history_idle() and self._fresh()
            and self._pane.program_receives_wheel and not self._pane.alternate
        ):
            return False
        if not self._events:
            self._started_at = time.monotonic()
        self._events.append((delta, event.copy()))
        self._schedule_flush()
        return True

    def _schedule_flush(self) -> None:
        if self._timer is None:
            self._timer = GLib.timeout_add(BURST_DELAY_MS, self._flush)

    def _flush(self) -> bool:
        self._timer = None
        if not self._events:
            return GLib.SOURCE_REMOVE
        if time.monotonic() - self._started_at > BURST_MAX_AGE:
            self._events.clear()
        elif not self._history_idle():
            self._schedule_flush()
        elif not self._fresh():
            self.refresh()
        else:
            events = list(self._events)
            self._events.clear()
            pane = self._pane
            if pane.program_receives_wheel:
                # Deliver the original GTK events through VTE's normal handler.
                # The guard prevents them from coming back through this queue.
                self._forwarding = True
                try:
                    for _delta, event in events:
                        self._forward(event)
                finally:
                    self._forwarding = False
            else:
                delta = sum(delta for delta, _event in events)
                if delta and (delta < 0 or pane.copy_mode):
                    steps = min(100, math.ceil(abs(delta) * 3))
                    self._navigate(pane, steps if delta > 0 else -steps)
        return GLib.SOURCE_REMOVE

    def invalidate(self) -> None:
        self._pane = None
        probe = self._probe
        self._probe = None
        if probe is not None:
            probe.cancel()
        if self._events and not self._closed:
            self._schedule_flush()

    def close(self) -> None:
        self._closed = True
        self.invalidate()
        self._events.clear()
        if self._timer is not None:
            GLib.source_remove(self._timer)
            self._timer = None
