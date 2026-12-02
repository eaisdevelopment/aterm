"""Measure the synchronous cost of editing a large viewer buffer."""

from __future__ import annotations

from pathlib import Path
from statistics import median
import tempfile
import time

import gi

from isolation import require_isolated_environment

require_isolated_environment(__file__, needs_tmux=False)

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from aterm.viewer import ViewerTab  # noqa: E402


def measure(path: Path, lines: int, gutter_visible: bool) -> None:
    """Print timing and work counts for one viewer configuration."""
    content = "\n".join(["text"] * lines)
    path.write_text(content, encoding="utf-8")
    tab = ViewerTab(str(path), content)
    tab.set_show_line_numbers(True)
    tab.set_show_line_numbers(gutter_visible)
    window = Gtk.Window()
    window.add(tab.widget)
    window.show_all()
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_start_iter(), "x")
    reads = 0
    gutter_changes = 0
    read_text = tab.text

    def count_read() -> str:
        nonlocal reads
        reads += 1
        return read_text()

    def count_gutter_change(_buffer) -> None:
        nonlocal gutter_changes
        gutter_changes += 1

    tab.text = count_read
    tab.gutter.get_buffer().connect("changed", count_gutter_change)
    try:
        assert tab.gutter.get_mapped() == gutter_visible
        durations = []
        for index in range(11):
            # Measure one snapshot boundary followed by ten coalesced edits.
            tab._last_snapshot_at = time.monotonic() if index else 0
            start = time.perf_counter_ns()
            buffer.insert(buffer.get_start_iter(), "x")
            durations.append((time.perf_counter_ns() - start) / 1_000_000)
            if index == 0:
                first_reads, first_gutter_changes = reads, gutter_changes
        gutter = "visible" if gutter_visible else "hidden"
        print(
            f"| {lines} | {gutter} | {durations[0]:.3f} | {median(durations[1:]):.3f} | "
            f"{first_reads} | {reads - first_reads} | "
            f"{gutter_changes - first_gutter_changes} |"
        )
    finally:
        tab.destroy()
        window.destroy()


def main() -> None:
    """Run both roadmap sample sizes with the gutter shown and hidden."""
    print(
        "| Lines | Gutter | Post-pause edit ms | Median coalesced edit ms | "
        "Post-pause reads | Coalesced reads | Coalesced gutter change events |"
    )
    print("| ---: | :--- | ---: | ---: | ---: | ---: | ---: |")
    with tempfile.TemporaryDirectory(prefix="aterm-prf01-") as root:
        for lines in (20_000, 200_000):
            for visible in (False, True):
                measure(Path(root) / "work.txt", lines, visible)


if __name__ == "__main__":
    main()
