"""Recover a live session even when the creation worker reports a timeout."""

from concurrent.futures import ThreadPoolExecutor

from creation_helpers import CreationFixture

from aterm.tmux import TmuxError


def test_a_live_session_is_kept_and_attached_after_a_reported_timeout(tmp_path, live_server):
    fixture = CreationFixture(tmp_path, live_server.tmux)
    fixture.controller.start()
    terminal = fixture.project.terminals[0]
    live_server.new_session(terminal.session_name, str(tmp_path))
    pane_pid = live_server.pane_pid(terminal.session_name)

    fixture.complete(error=TmuxError("tmux command timed out after 5s"))
    work, done, *args = fixture.pending.pop(0)
    with ThreadPoolExecutor(max_workers=1) as worker:
        done(worker.submit(work), *args)

    assert fixture.attached == [terminal.id]
    assert fixture.saved_ids() == [terminal.id]
    assert live_server.pane_pid(terminal.session_name) == pane_pid
