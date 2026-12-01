"""Measure the viewer at 1, 10 and 50 MiB (PRF-07).

Reports, per size: open (read + decode + widget build), one keystroke at the end
of the buffer (the edit itself plus the undo snapshot it triggers), the dirty
check that every keystroke runs, reload (read + decode + apply) and save.

Run from the repository root, on a display (X11 or Wayland):

    python3 scripts/perf_viewer.py

No optimisation here, and no product change: this records numbers.
"""

from __future__ import annotations

import os
import statistics
import sys
import tempfile
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import GLib, Gtk  # noqa: E402

from aterm.viewer import ViewerTab, read_text_file  # noqa: E402

SIZES_MIB = (1, 10, 50)
LINE = ("the quick brown fox jumps over the lazy dog " * 2 + "\n").encode()


def make_file(directory: str, size_mib: int) -> tuple[str, int]:
    path = os.path.join(directory, f"doc-{size_mib}MiB.txt")
    target = size_mib * 1024 * 1024
    with open(path, "wb") as handle:
        written = 0
        chunk = LINE * 2000
        while written < target:
            handle.write(chunk)
            written += len(chunk)
    return path, os.path.getsize(path)


def timed(function):
    started = time.perf_counter()
    value = function()
    return (time.perf_counter() - started) * 1000.0, value


def measure(path: str) -> dict:
    result = {}
    result["open_ms"], text = timed(lambda: read_text_file(path))
    result["widget_ms"], tab = timed(lambda: ViewerTab(path, text))
    try:
        buffer = tab.text_view.get_buffer()

        def keystroke():
            # The undo snapshot runs from insert-text, before the edit lands.
            tab.UNDO_COALESCE_SECONDS = 0.0
            buffer.insert(buffer.get_end_iter(), "x")

        result["keystroke_ms"], _ = timed(keystroke)
        result["dirty_check_ms"], _ = timed(lambda: tab.text())
        result["reload_ms"], _ = timed(lambda: tab._apply_text(read_text_file(path)))
        tab.UNDO_COALESCE_SECONDS = 0.6
        result["save_ms"], _ = timed(lambda: tab.save(force=True))
    finally:
        tab.destroy()
    return result


def main() -> int:
    if not Gtk.init_check()[0]:
        print("no display: run under a desktop session or xvfb-run", file=sys.stderr)
        return 2
    directory = tempfile.mkdtemp(prefix="aterm-perf-")
    rows = []
    for size in SIZES_MIB:
        path, real = make_file(directory, size)
        row = measure(path)
        row["requested_mib"] = size
        row["bytes"] = real
        rows.append(row)
        os.unlink(path)

    print(f"ATerm viewer measurements, {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(
        "python", sys.version.split()[0],
        "| gtk", f"{Gtk.get_major_version()}.{Gtk.get_minor_version()}.{Gtk.get_micro_version()}",
        "| display", os.environ.get("XDG_SESSION_TYPE") or os.environ.get("GDK_BACKEND") or "unknown",
    )
    header = f"{'MiB':>5} {'bytes':>11} {'open':>9} {'widget':>9} {'keystroke':>10} {'dirty':>9} {'reload':>9} {'save':>9}"
    print(header)
    for row in rows:
        print(
            f"{row['requested_mib']:>5} {row['bytes']:>11} "
            f"{row['open_ms']:>9.1f} {row['widget_ms']:>9.1f} {row['keystroke_ms']:>10.1f} "
            f"{row['dirty_check_ms']:>9.1f} {row['reload_ms']:>9.1f} {row['save_ms']:>9.1f}"
        )
    print("all times in milliseconds, one run per size")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
