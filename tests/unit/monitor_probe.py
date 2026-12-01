"""Can this host deliver GIO file-monitor events at all? (QLT-53)

Three tests assert that a viewer reloads after an external change. They fail
on a host whose per-user inotify watch quota is exhausted - PyCharm's
fsnotifier alone once held 2,078,589 of 2,097,152 watches - while the code is
perfectly correct. A red run then says nothing about the code, and the next
session goes hunting a bug that is not there.

This probes the behaviour rather than the configuration: it watches a real
file, writes it, and waits a bounded time for an event. The limit counts are
deliberately *not* inspected - reading `max_user_watches` and calling the
limits fine is the mistake this file exists to prevent.
"""

from __future__ import annotations

import os
import tempfile

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gio, GLib  # noqa: E402

from aterm import watchcap  # noqa: E402

TIMEOUT_MS = 1500

_result: bool | None = None


def host_delivers_monitor_events() -> bool:
    """True when a write to a watched file produces a monitor event here."""
    global _result
    if _result is not None:
        return _result
    directory = tempfile.mkdtemp(prefix="aterm-monitor-probe-")
    # First the same question the application asks its viewer, so the gate and
    # the product cannot disagree about whether a watch is available.
    ok, _message = watchcap.can_watch(directory)
    if not ok:
        _result = False
        try:
            os.rmdir(directory)
        except OSError:
            pass
        return _result
    path = os.path.join(directory, "probe.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("before\n")
    monitor = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
    seen: list[bool] = []
    loop = GLib.MainLoop()

    def on_changed(*_args):
        seen.append(True)
        loop.quit()

    monitor.connect("changed", on_changed)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("after\n")
        GLib.timeout_add(TIMEOUT_MS, lambda: loop.quit() or False)
        loop.run()
    finally:
        monitor.cancel()
        try:
            os.unlink(path)
        except OSError:
            pass
        try:
            os.rmdir(directory)
        except OSError:
            pass
    _result = bool(seen)
    return _result


REASON = (
    "No inotify watch can be placed on this host, so an external change cannot "
    "be observed: inotify_add_watch fails with ENOSPC because the per-user "
    "watch quota is used up (fs.inotify.max_user_watches; check "
    "/proc/<pid>/fdinfo for the holders, or close editors that watch files). "
    "This is an environment limit, not a defect in ATerm, and CI runs this "
    "test with the no-skip rule."
)
