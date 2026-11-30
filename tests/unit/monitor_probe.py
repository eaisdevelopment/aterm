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

TIMEOUT_MS = 1500

_result: bool | None = None


def host_delivers_monitor_events() -> bool:
    """True when a write to a watched file produces a monitor event here."""
    global _result
    if _result is not None:
        return _result
    directory = tempfile.mkdtemp(prefix="aterm-monitor-probe-")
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
    "GIO delivers no file-monitor events on this host, so an external change "
    "cannot be observed: the per-user inotify watch quota is exhausted "
    "(check /proc/<pid>/fdinfo for inotify watches, or close editors with a "
    "file watcher). This is an environment limit, not a defect in ATerm, and "
    "CI runs this test with the no-skip rule."
)
