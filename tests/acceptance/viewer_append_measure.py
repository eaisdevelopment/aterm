"""Measure the end-to-end reload of a 15 MiB log for PRF-04.

Run on a private display with the same isolation as viewer_measure.py.
Use the PRF-07 file shapes and an unmapped viewer. This measures the bounded
read and GTK buffer update, separately from monitor delivery and drawing.
"""

from __future__ import annotations

import json
from pathlib import Path
from statistics import median
import tempfile
import time

from viewer_measure import SHAPES, ViewerTab, host_state, iterate_gtk, wait_until

from aterm.viewer import read_text_snapshot

TARGET_BYTES = 15 * 1024 * 1024
TAIL = "appended sample é\n".encode("utf-8")


def measure(path: Path, line: str, append: bool) -> float:
    start_bytes = TARGET_BYTES - len(TAIL)
    initial = (line * (start_bytes // len(line) + 1)).encode("ascii")[:start_bytes]
    path.write_bytes(initial)
    snapshot = read_text_snapshot(str(path))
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
        elapsed = []
        apply = tab._apply_text

        def apply_measured(*args, **kwargs):
            apply(*args, **kwargs)
            elapsed.append(time.perf_counter() - started)

        tab._apply_text = apply_measured
        started = time.perf_counter()
        tab.reload()
        if not wait_until(lambda: elapsed, timeout=20, interval=0.002, iterate=iterate_gtk):
            raise RuntimeError(f"reload did not reach the viewer: {tab.status_label.get_text()}")
        if tab.text().encode("utf-8") != expected or tab.reload_count != 1:
            raise RuntimeError("the measured reload did not display the fixture")
        return elapsed[0] * 1000
    finally:
        tab.destroy()


def main() -> None:
    print(json.dumps({"host": host_state(), "bytes": TARGET_BYTES}), flush=True)
    with tempfile.TemporaryDirectory(prefix="aterm-prf04-") as directory:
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
