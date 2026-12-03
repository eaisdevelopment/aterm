"""Measure the end-to-end reload of a 15 MiB log for PRF-04.

Run on a private display with the same isolation as viewer_measure.py.
Use the PRF-07 file shapes and an unmapped viewer. Dispatch the completed
read directly to measure the read and buffer update without timing GTK's
idle queue or drawing.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from statistics import median
import subprocess
import tempfile
from threading import Event
import time
from unittest.mock import patch

from viewer_measure import SHAPES, ViewerTab

from aterm import viewer, watchcap

TARGET_BYTES = 15 * 1024 * 1024
TAIL = "appended sample é\n".encode("utf-8")


def measure(path: Path, line: str, append: bool) -> float:
    start_bytes = TARGET_BYTES - len(TAIL)
    initial = (line * (start_bytes // len(line) + 1)).encode("ascii")[:start_bytes]
    path.write_bytes(initial)
    snapshot = viewer.read_text_snapshot(str(path))
    tab = ViewerTab(str(path), snapshot.text, signature=snapshot.signature)
    tab.disconnect_handlers()
    try:
        if tab.is_editable():
            raise RuntimeError("the 15 MiB fixture must be read-only")
        expected = initial + TAIL if append else b"!" + initial[1:] + TAIL
        if append:
            with path.open("ab") as stream:
                stream.write(TAIL)
        else:
            path.write_bytes(expected)
        dispatched = Event()
        completions = []

        def schedule(callback, completed, **_options):
            completions.append((callback, completed))
            dispatched.set()

        with patch.object(viewer.GLib, "idle_add", schedule):
            started = time.perf_counter()
            tab.reload()
            if not dispatched.wait(timeout=20):
                raise RuntimeError("the read worker did not submit a completion")
        apply, completed = completions[0]
        apply(completed)
        elapsed = time.perf_counter() - started
        if tab.text().encode("utf-8") != expected or tab.reload_count != 1:
            raise RuntimeError("the measured reload did not display the fixture")
        return elapsed * 1000
    finally:
        tab.destroy()


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="aterm-prf04-") as directory:
        revision = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], text=True).strip()
        monitor, _ = watchcap.can_watch(directory)
        print(json.dumps({
            "revision": revision, "display": os.environ.get("GDK_BACKEND"),
            "directory_watch_available": monitor, "bytes": TARGET_BYTES,
        }), flush=True)
        path = Path(directory) / "sample.txt"
        for name, line in SHAPES.items():
            for append in (True, False):
                samples = [measure(path, line, append) for _ in range(3)]
                print(json.dumps({
                    "shape": name, "change": "append" if append else "rewrite",
                    "samples_ms": [round(sample, 2) for sample in samples],
                    "median_ms": round(median(samples), 2),
                }), flush=True)


if __name__ == "__main__":
    main()
