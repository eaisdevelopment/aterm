"""Close only the session list that the operator verified and confirmed."""

from concurrent.futures import Future
from copy import deepcopy
from types import SimpleNamespace

import pytest

from aterm import bulk_session_close, dialogs
from aterm.bulk_session_close import BulkSessionClose
from aterm.config import load_config, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.sessions import SessionService, owned_terminals, session_names
from aterm.state import StateStore
from aterm.tmux import CommandResult, TmuxError


@pytest.fixture
def bulk(tmp_path, monkeypatch):
    config_path = tmp_path / "aterm" / "config.json"
    projects = [
        Project(f"p_{i}", name, str(tmp_path), [Terminal(f"t_{i}", f"{name} agent")])
        for i, name in ((1, "Alpha"), (2, "Beta"))
    ]
    store = StateStore(AppState([Group("g_1", "Group", projects)]))
    save_config(config_path, store.layout)
    fixture = SimpleNamespace(
        store=store, config_path=config_path, tmux_path="/usr/bin/true",
        jobs=[], errors=[], quit=[], destroyed=[], dirty_ok=True,
    )
    fixture.controller = BulkSessionClose(
        store,
        SessionService(),
        persist=lambda layout: save_config(config_path, layout),
        window=lambda: None,
        tmux_path=lambda: fixture.tmux_path,
        creation_busy=lambda: False,
        closing=lambda: False,
        begin=store.claim_operation,
        confirm_dirty=lambda: fixture.dirty_ok,
        quit=lambda: fixture.quit.append(True),
        destroy=lambda: fixture.destroyed.append(True),
        submit=lambda *job: fixture.jobs.append(job),
    )
    monkeypatch.setattr(dialogs, "confirm", lambda *_args: True)
    monkeypatch.setattr(
        dialogs, "show_error", lambda _window, title, detail: fixture.errors.append((title, detail)),
    )
    return fixture


def _deliver(job, value):
    _work, done, *args = job
    future = Future()
    future.set_result(value)
    done(future, *args)


def _run(job):
    work, _done, *_args = job
    _deliver(job, work())


def _names(layout):
    return session_names(owned_terminals(layout))


def test_the_dialog_names_project_and_terminal_with_their_processes(bulk, monkeypatch):
    captured = []

    def confirm(_window, title, detail, _label):
        captured.append((title, detail))
        return False

    monkeypatch.setattr(dialogs, "confirm", confirm)
    bulk.controller.start()
    _deliver(bulk.jobs.pop(), {"aterm_t_1": ["claude", "node"], "aterm_t_2": None})

    _, detail = captured[0]
    assert "Alpha agent: claude, node" in detail
    assert "process list unavailable" in detail
    assert "aterm_t_1" not in detail
    assert "current layout" in detail
    assert not bulk.jobs
    assert not bulk.destroyed
    assert bulk.store.operation is None


def test_a_changed_target_set_is_not_killed(bulk, monkeypatch):
    def confirm_and_change(_window, _title, _detail, _label):
        bulk.store.layout.groups[0].projects[0].terminals.append(Terminal("t_9", "Late"))
        return True

    monkeypatch.setattr(dialogs, "confirm", confirm_and_change)
    bulk.controller.start()
    _deliver(bulk.jobs.pop(), {})

    assert not bulk.jobs
    assert bulk.errors[0][0] == "Nothing was closed"
    assert bulk.store.operation is None


def test_a_timeout_on_one_kill_still_kills_the_others(bulk, monkeypatch, tmp_path):
    bulk.store.layout.groups[0].projects.append(
        Project("p_3", "Gamma", str(tmp_path), [Terminal("t_3", "Gamma agent")])
    )
    calls = []

    def run(argv):
        calls.append(argv)
        if argv[-1] == "=aterm_t_2":
            raise TmuxError("tmux command timed out after 5s")
        return CommandResult(0, "", "")

    monkeypatch.setattr(bulk_session_close, "run_metadata", run)
    bulk.controller.start()
    _deliver(bulk.jobs.pop(), {})
    _run(bulk.jobs.pop())

    assert [argv[-1] for argv in calls] == ["=aterm_t_1", "=aterm_t_2", "=aterm_t_3"]
    assert _names(bulk.store.layout) == ("aterm_t_2",)
    assert _names(load_config(bulk.config_path)) == ("aterm_t_2",)
    assert bulk.errors == [("Some sessions could not be closed", "aterm_t_2")]


def test_a_dirty_viewer_cancel_also_releases_the_guard(bulk):
    bulk.dirty_ok = False
    bulk.controller.start()
    assert bulk.store.operation is not None
    _deliver(bulk.jobs.pop(), {})

    assert bulk.store.operation is None
    assert not bulk.jobs
    assert not bulk.destroyed
    assert _names(bulk.store.layout) == ("aterm_t_1", "aterm_t_2")


def test_close_all_sessions_schedules_exact_targets_and_clears_the_entries(bulk, monkeypatch):
    killed = []
    monkeypatch.setattr(
        bulk_session_close, "run_metadata",
        lambda argv: killed.append(argv) or CommandResult(0, "", ""),
    )

    bulk.controller.start()
    _deliver(bulk.jobs.pop(), {})
    assert len(bulk.jobs) == 1
    assert not killed, "tmux subprocesses are handed to the worker"
    _run(bulk.jobs.pop())

    assert killed == [
        ["/usr/bin/true", "-L", "aterm", "kill-session", "-t", f"=aterm_t_{i}"]
        for i in (1, 2)
    ]
    assert not _names(load_config(bulk.config_path))
    assert not _names(bulk.store.layout)
    assert bulk.destroyed == [True]


def test_an_already_ended_session_is_not_reported_as_a_failure(bulk, monkeypatch):
    monkeypatch.setattr(
        bulk_session_close, "run_metadata",
        lambda _argv: CommandResult(1, "", "can't find session: whatever"),
    )
    bulk.controller.start()
    _deliver(bulk.jobs.pop(), {})
    _run(bulk.jobs.pop())

    assert not _names(bulk.store.layout)
    assert not bulk.errors


def test_missing_tmux_releases_the_slot_without_scheduling_a_close(bulk):
    bulk.tmux_path = None
    original = bulk.config_path.read_bytes()
    bulk.controller.start()

    assert not bulk.jobs
    assert not bulk.destroyed
    assert bulk.store.operation is None
    assert bulk.config_path.read_bytes() == original
    assert bulk.errors[0][0] == "tmux unavailable"


def test_stale_inspection_cannot_reach_confirmation_or_release_a_new_request(bulk, monkeypatch):
    confirmations = []
    monkeypatch.setattr(dialogs, "confirm", lambda *args: confirmations.append(args) or False)
    bulk.controller.start()
    stale = bulk.jobs.pop()
    bulk.store.release_operation()
    bulk.store.bump_generation()
    bulk.store.replace_layout(deepcopy(bulk.store.layout))
    bulk.controller.start()

    _deliver(stale, {})

    assert not confirmations
    assert bulk.store.operation is not None
    _deliver(bulk.jobs.pop(), {})
    assert confirmations
    assert bulk.store.operation is None


def test_layout_replacement_during_confirmation_stops_the_close(bulk, monkeypatch):
    def replace_layout(*_args):
        bulk.store.bump_generation()
        bulk.store.replace_layout(deepcopy(bulk.store.layout))
        return True

    monkeypatch.setattr(dialogs, "confirm", replace_layout)
    bulk.controller.start()
    _deliver(bulk.jobs.pop(), {})

    assert not bulk.jobs
    assert bulk.store.operation is None


def test_stale_kill_completion_cannot_edit_a_replacement_layout_or_quit(bulk):
    bulk.controller.start()
    _deliver(bulk.jobs.pop(), {})
    close = bulk.jobs.pop()
    bulk.store.bump_generation()
    bulk.store.replace_layout(deepcopy(bulk.store.layout))
    original = bulk.config_path.read_bytes()

    _deliver(close, ({"aterm_t_1"}, []))

    assert _names(bulk.store.layout) == ("aterm_t_1", "aterm_t_2")
    assert bulk.config_path.read_bytes() == original
    assert not bulk.destroyed
    assert bulk.store.operation is None


def test_empty_layout_uses_normal_quit_without_contacting_tmux(bulk):
    for project in bulk.store.layout.groups[0].projects:
        project.terminals.clear()
    bulk.tmux_path = None

    bulk.controller.start()

    assert bulk.quit == [True]
    assert not bulk.jobs
    assert not bulk.destroyed
    assert not bulk.errors
    assert bulk.store.operation is None
