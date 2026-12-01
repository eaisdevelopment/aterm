"""Measure the viewer at 1, 10 and 50 MiB (PRF-07).

Open, keystroke, reload and save, each timed on the same file, on a real
display. Run from the repository root:

    PYTHONPATH=$PWD python3 tests/acceptance/viewer_measure.py

Prints a markdown table. A step that does not finish within TIMEOUT is
reported as ">Ns" rather than as a number, because a timeout is a result too.
"""

from __future__ import annotations

import os
import signal
import tempfile
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")

from gi.repository import GLib  # noqa: E402

from aterm.viewer import ViewerTab, read_text_file  # noqa: E402

TIMEOUT = 120.0
SIZES = (1, 10, 50)


class _Timeout(Exception):
    pass


def _alarm(_signum, _frame):
    raise _Timeout()


def timed(label, action):
    signal.signal(signal.SIGALRM, _alarm)
    signal.setitimer(signal.ITIMER_REAL, TIMEOUT)
    start = time.perf_counter()
    try:
        action()
        elapsed = time.perf_counter() - start
        return f"{elapsed:.2f} s"
    except _Timeout:
        return f">{TIMEOUT:.0f} s (timed out)"
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def one_size(mebibytes: int) -> list[str]:
    directory = tempfile.mkdtemp(prefix=f"aterm-prf07-{mebibytes}m-")
    path = os.path.join(directory, "log.txt")
    line = "2026-12-01 INFO an ordinary log line for the measurement\n"
    with open(path, "w", encoding="utf-8") as handle:
        written = 0
        while written < mebibytes * 1024 * 1024:
            handle.write(line)
            written += len(line)

    result = {"MiB": str(mebibytes), "bytes": str(os.path.getsize(path))}
    content = {}

    def open_it():
        content["text"] = read_text_file(path)

    result["read"] = timed("read", open_it)

    tab = {}

    def build():
        tab["viewer"] = ViewerTab(path, content["text"])

    result["open (set_text)"] = timed("open", build)
    viewer = tab["viewer"]

    def keystroke():
        buffer = viewer.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "x")
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)

    result["keystroke"] = timed("keystroke", keystroke)

    result["reload"] = timed("reload", lambda: viewer._apply_text(content["text"]))

    copy = os.path.join(directory, "copy.txt")
    viewer.save_as(copy)
    result["save"] = timed("save", lambda: viewer.save())

    viewer.destroy()
    return result


def main() -> None:
    rows = [one_size(size) for size in SIZES]
    columns = ["MiB", "bytes", "read", "open (set_text)", "keystroke", "reload", "save"]
    print("| " + " | ".join(columns) + " |")
    print("|" + "|".join(["---"] * len(columns)) + "|")
    for row in rows:
        print("| " + " | ".join(row.get(column, "") for column in columns) + " |")


if __name__ == "__main__":
    main()
