"""tmux work keeps its own executor, so a slow file read cannot starve it (STB-06).

The rest of SESS-03: one two-worker pool used to serve tmux metadata, directory
scans and viewer reads. Two blocked reads - a stale mount, a huge file - then
delayed every creation, close and reconnection behind them.
"""

from __future__ import annotations

import threading
import time

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")


from display_marker import needs_display

from aterm.app import create_application


pytestmark = needs_display


def _app():
    app = create_application("/usr/bin/true")
    app.tmux_path = "/usr/bin/true"
    return app


def test_the_file_and_tmux_executors_are_separate():
    app = _app()
    try:
        assert app.runner is not app.file_runner
    finally:
        app.runner.close()
        app.file_runner.close()


def test_a_saturated_file_executor_does_not_block_tmux_work():
    """Two reads stuck in the file pool used to hold every tmux call behind them."""
    app = _app()
    release = threading.Event()

    def stuck():
        release.wait(10)
        return "done"

    try:
        for _ in range(4):
            app.file_runner.submit_callable(stuck)

        started = time.monotonic()
        future = app.runner.submit_callable(lambda: "tmux ran")
        assert future.result(timeout=5) == "tmux ran"
        assert time.monotonic() - started < 2.0
    finally:
        release.set()
        app.runner.close()
        app.file_runner.close()


def test_viewer_reads_go_to_the_file_executor(monkeypatch):
    app = _app()
    seen = []

    class _Future:
        def add_done_callback(self, _callback):
            return None

    monkeypatch.setattr(
        app.file_runner, "submit_callable", lambda work: seen.append(work) or _Future()
    )
    try:
        app._run_file_background(lambda: "read", lambda *args: None)
        assert seen, "the viewer read must not share the tmux pool"
    finally:
        app.runner.close()
        app.file_runner.close()
