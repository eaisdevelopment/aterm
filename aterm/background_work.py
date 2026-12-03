"""Route filesystem and session work through separate pools and back to GTK."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future

from gi.repository import GLib

from aterm.tmux import AsyncRunner


class BackgroundWork:
    """Keep tmux operations responsive while filesystem workers are busy."""

    def __init__(self, session_runner: AsyncRunner) -> None:
        self._session_runner = session_runner
        self.file_runner = AsyncRunner(max_workers=2)

    def submit_session(
        self, work: Callable[[], object], done: Callable[..., object], *args: object
    ) -> None:
        self._submit(self._session_runner, work, done, *args)

    def submit_file(
        self, work: Callable[[], object], done: Callable[..., object], *args: object
    ) -> None:
        self._submit(self.file_runner, work, done, *args)

    def close(self) -> None:
        """Stop accepting new work while already submitted operations finish."""
        self._session_runner.close()
        self.file_runner.close()

    @staticmethod
    def _submit(
        runner: AsyncRunner, work: Callable[[], object], done: Callable[..., object],
        *args: object,
    ) -> None:
        future: Future = runner.submit_callable(work)
        future.add_done_callback(
            lambda completed: GLib.idle_add(done, completed, *args)
        )
