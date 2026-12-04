"""Prove verified terminal Close cannot signal unrelated processes."""

import os
import select
import shlex
import signal
from contextlib import ExitStack, suppress

import pytest

from aterm import terminal_process_close
from aterm.terminal_process_close import close_verified, inspect_target
from aterm.tmux import CommandResult, TmuxError
from tests.waiting import wait_until


_TARGET = "aterm_t_close"
_DECOY = "aterm_t_close_neighbor"


def _run(server, *args):
    result = server.run(*args)
    assert result.returncode == 0, result.stderr


def _exited(fd, timeout=0):
    poller = select.poll()
    poller.register(fd, select.POLLIN)
    return bool(poller.poll(timeout))


def _pin(stack, pid):
    fd = os.pidfd_open(pid)
    stack.callback(os.close, fd)
    return fd


def _target(server, name=_TARGET):
    return inspect_target(server.tmux, name)


@pytest.mark.parametrize("wrapped", [False, True])
@pytest.mark.parametrize("has_neighbor", [False, True])
def test_private_close_reaps_direct_and_wrapped_panes_without_affecting_other_sessions(
    live_server, tmp_path, wrapped, has_neighbor,
):
    server = live_server
    if has_neighbor:
        _run(server, "new-session", "-d", "-s", _DECOY, "sleep", "30")
    child_pid = tmp_path / "child.pid"
    command = ["sleep", "30"]
    if wrapped:
        command = ["script", "-qec", f"echo $$ > {shlex.quote(str(child_pid))}; exec sleep 30", "/dev/null"]
    _run(server, "new-session", "-d", "-s", _TARGET, *command)
    before, neighbor = _target(server), _target(server, _DECOY)
    with ExitStack() as stack:
        pane_fd = _pin(stack, before.panes[0].pid)
        neighbor_fd = _pin(stack, neighbor.panes[0].pid) if neighbor is not None else None
        child_fd = None
        if wrapped:
            assert wait_until(lambda: child_pid.is_file() and child_pid.stat().st_size > 0)
            child_fd = _pin(stack, int(child_pid.read_text()))
        try:
            assert not close_verified(server.tmux, _TARGET, before, still_current=lambda: True)
            assert _target(server) is None
            assert _exited(pane_fd, 1000)
            assert child_fd is None or _exited(child_fd, 1000)
            if neighbor_fd is not None:
                assert _target(server, _DECOY) == neighbor
                assert not _exited(neighbor_fd)
            else:
                assert server.run("list-sessions").returncode != 0
        finally:
            if child_fd is not None:
                with suppress(ProcessLookupError):
                    signal.pidfd_send_signal(child_fd, signal.SIGKILL)


@pytest.mark.parametrize("link_after_inspection", [False, True])
def test_linked_pane_remains_live_after_closing_one_of_its_sessions(
    live_server, link_after_inspection,
):
    server = live_server
    _run(server, "new-session", "-d", "-s", _TARGET, "sleep", "30")
    _run(server, "new-session", "-d", "-s", _DECOY, "sleep", "30")
    def link():
        _run(server, "link-window", "-s", f"={_TARGET}:", "-t", f"={_DECOY}:1")

    if not link_after_inspection:
        link()
    before = _target(server)
    assert before.panes[0].shared is not link_after_inspection

    def run(argv):
        if link_after_inspection and argv[3:4] == ["if-shell"]:
            link()
        return server.raw(argv)

    with ExitStack() as stack:
        fd = _pin(stack, before.panes[0].pid)
        assert close_verified(server.tmux, _TARGET, before, still_current=lambda: True, run=run)
        assert _target(server) is None
        assert any(pane.pid == before.panes[0].pid for pane in _target(server, _DECOY).panes)
        assert not _exited(fd)


def test_guard_refuses_a_replacement_created_after_the_final_inspection(live_server):
    server = live_server
    _run(server, "new-session", "-d", "-s", _TARGET, "sleep", "30")
    _run(server, "new-session", "-d", "-s", _DECOY, "sleep", "30")
    before = _target(server)

    def replace_before_kill(argv):
        if argv[3:4] == ["if-shell"]:
            _run(server, "kill-session", "-t", "=" + _TARGET)
            _run(server, "new-session", "-d", "-s", _TARGET, "sleep", "30")
        return server.raw(argv)

    with pytest.raises(TmuxError, match="session changed"):
        close_verified(server.tmux, _TARGET, before, still_current=lambda: True, run=replace_before_kill)
    assert _target(server).identity != before.identity
    assert server.has_session(_DECOY)


def test_pidfd_unavailable_warns_and_still_closes_exact_session(live_server, monkeypatch):
    server = live_server
    _run(server, "new-session", "-d", "-s", _TARGET, "sleep", "30")
    _run(server, "new-session", "-d", "-s", _DECOY, "sleep", "30")
    before = _target(server)
    monkeypatch.delattr(os, "pidfd_open")
    monkeypatch.setattr(signal, "pidfd_send_signal", lambda *_: pytest.fail("unverified signal"))

    assert close_verified(server.tmux, _TARGET, before, still_current=lambda: True)
    assert _target(server) is None
    assert server.has_session(_DECOY)


def test_reused_pid_and_its_children_are_excluded_and_every_fd_is_released(monkeypatch):
    server, pane, restarted = 100, 101, 102
    row = CommandResult(0, f"{_TARGET} 11 {server} $0 10 %0 {pane} 0 0\n", "")
    target = inspect_target("/usr/bin/tmux", _TARGET, run=lambda _argv: row)
    by_pid = {
        server: terminal_process_close._Process(server, 1, 10),
        pane: terminal_process_close._Process(pane, server, 11),
        restarted: terminal_process_close._Process(restarted, pane, 12),
    }
    open_fds = []

    def pin(pid):
        if pid == restarted:
            by_pid[pid] = terminal_process_close._Process(pid, pane, 14)
        fd = os.open(os.devnull, os.O_RDONLY)
        open_fds.append(fd)
        return fd

    monkeypatch.setattr(terminal_process_close, "_process", by_pid.get)
    monkeypatch.setattr(os, "pidfd_open", pin)
    snapshot = CommandResult(0, f"{pane} {server} bash\n{restarted} {pane} sleep\n103 {restarted} sleep\n", "")

    with ExitStack() as stack:
        pins, uncertain = terminal_process_close._pin_tree(target, stack, lambda _argv: snapshot)
        assert [item.process.pid for item in pins] == [pane]
        assert uncertain
    assert len(open_fds) == 2
    for fd in open_fds:
        with pytest.raises(OSError):
            os.fstat(fd)
