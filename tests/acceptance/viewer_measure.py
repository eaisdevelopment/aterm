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
import subprocess
import sys
import tempfile
import time

# Before any ATerm or gi import. This script starts neither the app nor tmux,
# so it needs no private TMUX_TMPDIR, but it must not read the owner's
# configuration either (2026-12-01).
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from isolation import require_isolated_environment  # noqa: E402

require_isolated_environment("viewer_measure.py", needs_tmux=False)

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")

from gi.repository import GLib  # noqa: E402

from aterm.viewer import ViewerError, ViewerTab, read_text_file  # noqa: E402

TIMEOUT = 120.0
SIZES = tuple(
    int(value) for value in (os.environ.get("PRF07_SIZES", "1,10,50").split(","))
)
# PRF-07 asks for both file shapes the plan names: a few very long lines, and
# many short ones. The viewer lays out one paragraph per line, so the shape is
# a real variable and not a detail.
SHAPES = {
    "few long lines": "A" * 4000 + "\n",
    "many short lines": "2026-12-01 INFO an ordinary log line for the measurement\n",
}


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


def one_size(mebibytes: int, shape: str) -> dict:
    line = SHAPES[shape]
    directory = tempfile.mkdtemp(prefix=f"aterm-prf07-{mebibytes}m-")
    path = os.path.join(directory, "log.txt")
    # Exactly the named size. The editing cap is 1 MiB, and a fixture that
    # overshoots by one line makes the 1 MiB row read-only for the wrong
    # reason (acodex, 2026-12-01).
    size = mebibytes * 1024 * 1024
    payload = (line * (size // len(line) + 1)).encode("utf-8")[:size]
    with open(path, "wb") as handle:
        handle.write(payload)

    result = {"shape": shape, "MiB": str(mebibytes), "bytes": str(os.path.getsize(path))}
    content = {}

    def open_it():
        content["text"] = read_text_file(path)

    try:
        result[ "read"] = timed("read", open_it)
    except ViewerError as exc:
        # The STB-06 cap is in: an over-cap file is refused at open, and saying
        # so is the measurement, not a failure (PRF-07 run 2).
        result["read"] = f"refused: {exc}".split(": ", 1)[-1]
        result["open (set_text)"] = "not attempted"
        result["keystroke"] = "not attempted"
        return result

    tab = {}

    def build():
        tab["viewer"] = ViewerTab(path, content["text"])

    result["open (set_text)"] = timed("open", build)
    viewer = tab["viewer"]

    if not viewer.is_editable():
        # Above the editing cap the viewer opens read-only on purpose: there is
        # no buffer to type into and nothing to save. Report that rather than
        # attempting a Save As that must fail and turn the row into an exit
        # code (acodex, 2026-12-01).
        for column in (
            "keystroke",
            "text() one read",
            "_record_snapshot",
            "_refresh_dirty",
            "peak RSS after 20 pauses",
            "save",
        ):
            result[column] = "unavailable (read-only, over the editing cap)"
        result["reload"] = timed(
            "reload", lambda: viewer._apply_text(content["text"])
        )
        viewer.destroy()
        return result

    def keystroke():
        buffer = viewer.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "x")
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)

    result["keystroke"] = timed("keystroke", keystroke)

    # Split the keystroke: both halves read the whole buffer, so measure each
    # one directly rather than guessing which dominates (PRF-07, D-14).
    result["text() one read"] = timed("read", lambda: viewer.text())
    result["_record_snapshot"] = timed("snapshot", lambda: viewer._record_snapshot())
    result["_refresh_dirty"] = timed("dirty", lambda: viewer._refresh_dirty())

    # Twenty typing pauses, then the process high-water mark.
    for _ in range(20):
        buffer = viewer.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "x")
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)
    peak = "?"
    try:
        with open("/proc/self/status", encoding="utf-8") as status:
            for line in status:
                if line.startswith("VmHWM:"):
                    peak = line.split()[1] + " kB"
                    break
    except OSError:
        peak = "unavailable"
    result["peak RSS after 20 pauses"] = peak

    result["reload"] = timed("reload", lambda: viewer._apply_text(content["text"]))

    copy = os.path.join(directory, "copy.txt")
    viewer.save_as(copy)
    result["save"] = timed("save", lambda: viewer.save())

    viewer.destroy()
    return result


def refusal_on_reload(mebibytes: int = 50) -> str:
    """Open a small file, grow it past the cap, reload, and report what happens."""
    directory = tempfile.mkdtemp(prefix="aterm-prf07-reload-")
    path = os.path.join(directory, "log.txt")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("small\n")
    viewer = ViewerTab(path, "small\n")
    before = viewer.text()
    line = SHAPES["many short lines"]
    with open(path, "w", encoding="utf-8") as handle:
        written = 0
        while written < mebibytes * 1024 * 1024:
            handle.write(line)
            written += len(line)
    viewer.reload()
    deadline = time.monotonic() + TIMEOUT
    status = ""
    while time.monotonic() < deadline:
        while GLib.MainContext.default().pending():
            GLib.MainContext.default().iteration(False)
        status = viewer.status_label.get_text() or ""
        if "too large" in status:
            break
        time.sleep(0.01)
    kept = viewer.text() == before
    viewer.destroy()
    return (
        f"reload of a {mebibytes} MiB file: status={status!r}, buffer kept={kept}"
    )


def main() -> None:
    rows = [one_size(size, shape) for shape in SHAPES for size in SIZES]
    columns = [
        "shape", "MiB", "bytes", "read", "open (set_text)", "keystroke",
        "text() one read", "_record_snapshot", "_refresh_dirty",
        "peak RSS after 20 pauses", "reload", "save",
    ]
    print("| " + " | ".join(columns) + " |")
    print("|" + "|".join(["---"] * len(columns)) + "|")
    for row in rows:
        print("| " + " | ".join(row.get(column, "") for column in columns) + " |")
    print()
    print("inotify watches held:", _inotify_watches())
    print(refusal_on_reload())


def _inotify_watches() -> int:
    """Watches held by every process this user can read (usage, not the limit)."""
    total = 0
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        directory = f"/proc/{pid}/fdinfo"
        try:
            names = os.listdir(directory)
        except OSError:
            continue
        for name in names:
            try:
                with open(os.path.join(directory, name), encoding="utf-8") as handle:
                    for line in handle:
                        if line.startswith("inotify wd:"):
                            total += 1
            except OSError:
                continue
    return total


def host_state() -> str:
    """The commit, display server and inotify usage the numbers depend on."""
    def run(*args):
        try:
            return subprocess.run(
                args, capture_output=True, text=True, timeout=10
            ).stdout.strip()
        except Exception:  # noqa: BLE001 - reported as unavailable
            return ""

    commit = run("git", "rev-parse", "--short", "HEAD") or "unknown"
    limit = run("cat", "/proc/sys/fs/inotify/max_user_watches") or "?"
    used = _inotify_watches()
    display = os.environ.get("GDK_BACKEND") or os.environ.get("WAYLAND_DISPLAY") or "?"
    return (
        f"commit {commit}; display {display}; "
        f"inotify watches {used:,} used of {int(limit):,}"
    )


if __name__ == "__main__":
    print(host_state())
    main()
