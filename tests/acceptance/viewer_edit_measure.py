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
from tests.waiting import iterate_gtk, wait_until  # noqa: E402


def measure(path: Path, lines: int, gutter_visible: bool) -> None:
    """Print timing and work counts for one viewer configuration."""
    content = "\n".join(["text"] * lines)
    path.write_text(content, encoding="utf-8")
    tab = ViewerTab(str(path), content)
    window = Gtk.Window(default_width=880, default_height=600)
    window.add(tab.widget)
    window.show_all()
    tab.set_show_line_numbers(gutter_visible)

    def visible_labels() -> list[Gtk.Label]:
        return [child for child in tab.text_view.get_children() if isinstance(child, Gtk.Label)]

    if gutter_visible and not wait_until(visible_labels, iterate=iterate_gtk):
        raise RuntimeError("The visible line numbers were not drawn")
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_start_iter(), "x")
    reads = 0
    gutter_changes = 0
    read_text = tab.text

    def count_read() -> str:
        nonlocal reads
        reads += 1
        return read_text()

    def count_gutter_change(_label, _property) -> None:
        nonlocal gutter_changes
        gutter_changes += 1

    tab.text = count_read
    for label in visible_labels():
        label.connect("notify::label", count_gutter_change)
    try:
        assert bool(visible_labels()) == gutter_visible
        durations = []
        for index in range(11):
            # Measure one snapshot boundary followed by ten coalesced edits.
            tab._last_snapshot_at = time.monotonic() if index else 0
            start = time.perf_counter_ns()
            buffer.insert(buffer.get_start_iter(), "x")
            durations.append((time.perf_counter_ns() - start) / 1_000_000)
            for _ in range(32):
                if not Gtk.events_pending():
                    break
                iterate_gtk()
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
        "Post-pause reads | Coalesced reads | Coalesced visible label changes |"
    )
    print("| ---: | :--- | ---: | ---: | ---: | ---: | ---: |")
    with tempfile.TemporaryDirectory(prefix="aterm-prf01-") as root:
        for lines in (20_000, 200_000):
            for visible in (False, True):
                measure(Path(root) / "work.txt", lines, visible)


if __name__ == "__main__":
    main()
