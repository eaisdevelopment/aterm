"""Keep session work responsive when filesystem operations stall."""

from __future__ import annotations

import threading
from queue import Queue

import pytest

from aterm.background_work import BackgroundWork
from aterm.sessions import SessionService
from tests.waiting import iterate_gtk, wait_until


@pytest.fixture
def work():
    background = BackgroundWork(SessionService().runner)
    yield background
    background.close()


def test_a_saturated_file_executor_does_not_block_tmux_work(work):
    started = Queue()
    release = threading.Event()
    file_done = []
    session_done = []

    def stuck():
        started.put(True)
        release.wait(10)

    try:
        scan = work.file_runner.submit_callable(stuck)
        work.submit_file(stuck, file_done.append)
        for _ in range(2):
            started.get(timeout=3)

        work.submit_session(lambda: "tmux ran", session_done.append)
        assert wait_until(lambda: bool(session_done), timeout=2, iterate=iterate_gtk)
        assert session_done[0].result() == "tmux ran"
        assert not scan.done()
        assert file_done == []
    finally:
        release.set()

    scan.result(timeout=3)
    assert wait_until(lambda: bool(file_done), iterate=iterate_gtk)


def test_file_result_reaches_the_main_context(work, tmp_path):
    path = tmp_path / "readme.txt"
    path.write_text("project contents", encoding="utf-8")
    main_thread = threading.get_ident()
    received = []

    def read():
        return threading.get_ident(), path.read_text(encoding="utf-8")

    def opened(future, opened_path):
        received.append((future.result(), threading.get_ident(), opened_path))

    work.submit_file(read, opened, path)
    assert wait_until(lambda: bool(received), iterate=iterate_gtk)
    (worker_thread, contents), reply_thread, opened_path = received[0]
    assert worker_thread != main_thread
    assert reply_thread == main_thread
    assert (contents, opened_path) == ("project contents", path)


def test_closing_the_workers_refuses_new_operations(work):
    work.close()
    for submit in (work.submit_session, work.submit_file):
        with pytest.raises(RuntimeError, match="cannot schedule new futures"):
            submit(lambda: None, lambda _future: None)
