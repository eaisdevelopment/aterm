"""Keep terminal records when an exact check or confirmed close fails."""

from concurrent.futures import Future
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from aterm import dialogs, terminal_close
from aterm.config import load_config, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.state import StateStore
from aterm.terminal_close import TerminalClose, query_terminal_processes
from aterm.tmux import CommandResult, TmuxError


@pytest.fixture
def close(tmp_path, monkeypatch):
    config_path = tmp_path / "config.json"
    terminal = Terminal("t_1", "Build")
    project = Project("p_1", "Work", str(tmp_path), [terminal])
    store = StateStore(AppState([Group("g_1", "Group", [project])]))
    save_config(config_path, store.layout)
    fixture = SimpleNamespace(
        config_path=config_path, terminal=terminal, project=project, store=store,
        workspace=Mock(), path="/usr/bin/true", jobs=[], errors=[], confirmations=[], attached=[],
    )
    fixture.workspace.focus_epoch = 0
    fixture.workspace.allows_automatic_focus.return_value = True
    fixture.workspace.tab_for.return_value = Mock()
    fixture.workspace.tab_for.return_value.state.return_value = "ended"
    fixture.controller = TerminalClose(
        store,
        fixture.workspace,
        persist=lambda layout: save_config(config_path, layout),
        window=lambda: None,
        tmux_path=lambda: fixture.path,
        closing=lambda: False,
        begin=store.claim_operation,
        attach=lambda _project, record, **_: fixture.attached.append(record),
        refresh_overview=lambda: None,
        submit=lambda *job: fixture.jobs.append(job),
    )

    def confirm(_window, name, session, processes, *, live):
        fixture.confirmations.append((name, session, processes, live))
        return True

    monkeypatch.setattr(dialogs, "confirm_close", confirm)
    monkeypatch.setattr(
        dialogs, "show_error", lambda _window, title, detail: fixture.errors.append((title, detail)),
    )
    return fixture


def _deliver(job, value=None, *, error=None):
    _work, done, *args = job
    future = Future()
    if error is None:
        future.set_result(value)
    else:
        future.set_exception(error)
    done(future, *args)


def _record_in_config(fixture):
    return load_config(fixture.config_path).groups[0].projects[0].terminals


def test_ended_tab_reattaches_when_the_exact_session_still_exists(close, monkeypatch):
    calls = []
    monkeypatch.setattr(
        terminal_close, "run_metadata", lambda argv: calls.append(argv) or CommandResult(0, "", ""),
    )
    close.controller.start(close.terminal.id)
    job = close.jobs.pop()
    _deliver(job, job[0]())

    assert calls == [["/usr/bin/true", "-L", "aterm", "has-session", "-t", "=aterm_t_1"]]
    assert close.attached == [close.terminal]
    assert not close.confirmations
    assert _record_in_config(close)
    assert close.store.operation is None


def test_ended_tab_requires_confirmation_before_removing_a_proven_missing_record(close):
    close.controller.start(close.terminal.id)
    _deliver(close.jobs.pop(), CommandResult(1, "", "can't find session: aterm_t_1"))

    assert close.confirmations == [("Build", "aterm_t_1", [], False)]
    assert not close.jobs
    assert not close.project.terminals
    assert not _record_in_config(close)
    close.workspace.remove_terminal.assert_called_once_with("p_1", "t_1")
    assert close.store.operation is None


@pytest.mark.parametrize(
    ("result", "error"),
    [
        (None, TmuxError("timed out")),
        (CommandResult(1, "", "error connecting to socket: Permission denied"), None),
        (CommandResult(1, "", "error connecting to socket: Connection refused"), None),
    ],
)
def test_unverified_ended_check_keeps_the_record_and_allows_retry(close, result, error):
    close.controller.start(close.terminal.id)
    _deliver(close.jobs.pop(), result, error=error)

    assert close.errors[0][0] == "Could not check the session"
    assert not close.confirmations
    assert close.project.terminals == [close.terminal]
    assert _record_in_config(close)
    close.workspace.remove_terminal.assert_not_called()
    assert close.store.operation is None
    close.controller.start(close.terminal.id)
    assert len(close.jobs) == 1


def test_cancelling_the_proven_missing_close_retains_the_record(close, monkeypatch):
    monkeypatch.setattr(dialogs, "confirm_close", lambda *_args, **_kwargs: False)
    close.controller.start(close.terminal.id)
    _deliver(close.jobs.pop(), CommandResult(1, "", "can't find session: aterm_t_1"))

    assert close.project.terminals == [close.terminal]
    assert close.store.operation is None


def test_live_close_shows_processes_and_uses_one_exact_kill(close, monkeypatch):
    close.workspace.tab_for.return_value.state.return_value = "terminal"
    calls = []
    monkeypatch.setattr(
        terminal_close, "run_metadata", lambda argv: calls.append(argv) or CommandResult(0, "", ""),
    )
    close.controller.start(close.terminal.id)
    _deliver(close.jobs.pop(), ["bash", "sleep"])

    assert close.confirmations == [("Build", "aterm_t_1", ["bash", "sleep"], True)]
    assert not calls
    job = close.jobs.pop()
    _deliver(job, job[0]())

    assert calls == [["/usr/bin/true", "-L", "aterm", "kill-session", "-t", "=aterm_t_1"]]
    assert not _record_in_config(close)
    close.workspace.remove_terminal.assert_called_once_with("p_1", "t_1")
    assert close.store.operation is None


@pytest.mark.parametrize("detail", ["can't find session: aterm_t_1", "Permission denied"])
def test_kill_completion_removes_only_a_session_that_is_gone(close, detail):
    close.workspace.tab_for.return_value.state.return_value = "detached"
    close.controller.start(close.terminal.id)
    _deliver(close.jobs.pop(), [])
    _deliver(close.jobs.pop(), CommandResult(1, "", detail))

    if "can't find session" in detail:
        assert not _record_in_config(close)
        assert not close.errors
    else:
        assert _record_in_config(close)
        assert close.errors == [("Could not close terminal", detail)]


@pytest.mark.parametrize("ended", [False, True])
def test_layout_replacement_inside_confirmation_cancels_removal_or_kill(close, monkeypatch, ended):
    if not ended:
        close.workspace.tab_for.return_value.state.return_value = "terminal"

    def replace_layout(*_args, **_kwargs):
        close.store.bump_generation()
        close.store.replace_layout(deepcopy(close.store.layout))
        return True

    monkeypatch.setattr(dialogs, "confirm_close", replace_layout)
    close.controller.start(close.terminal.id)
    answer = CommandResult(1, "", "can't find session: aterm_t_1") if ended else []
    _deliver(close.jobs.pop(), answer)

    assert not close.jobs
    assert _record_in_config(close)
    close.workspace.remove_terminal.assert_not_called()
    assert close.store.operation is None


@pytest.mark.parametrize("result", [
    CommandResult(0, "", ""),
    CommandResult(1, "", "can't find session: aterm_t_1"),
])
def test_ended_check_from_a_replaced_layout_neither_reattaches_nor_removes(close, result):
    close.controller.start(close.terminal.id)
    close.store.bump_generation()
    close.store.replace_layout(deepcopy(close.store.layout))

    _deliver(close.jobs.pop(), result)

    assert not close.attached
    assert not close.confirmations
    assert _record_in_config(close)
    close.workspace.remove_terminal.assert_not_called()
    assert close.store.operation is None


def test_kill_completion_cannot_prune_the_same_id_in_a_replacement_layout(close):
    close.workspace.tab_for.return_value.state.return_value = "terminal"
    close.controller.start(close.terminal.id)
    _deliver(close.jobs.pop(), [])
    kill = close.jobs.pop()

    replacement = deepcopy(close.store.layout)
    record = replacement.groups[0].projects[0].terminals[0]
    record.rename("Replacement")
    close.store.bump_generation()
    close.store.replace_layout(replacement)
    save_config(close.config_path, replacement)

    _deliver(kill, CommandResult(0, "", ""))

    assert close.store.terminal(record.id)[1] is record
    assert _record_in_config(close) == [record]
    close.workspace.remove_terminal.assert_not_called()
    assert close.store.operation is None


def test_query_processes_walks_the_pane_tree(monkeypatch):
    responses = iter([
        CommandResult(0, "123\n", ""),
        CommandResult(0, "  123   1 bash\n  124 123 sleep\n", ""),
    ])
    monkeypatch.setattr(terminal_close, "run_metadata", lambda _argv: next(responses))

    assert query_terminal_processes("/usr/bin/true", "aterm_t_1") == ["bash", "sleep"]


def test_ended_record_can_be_removed_without_a_tmux_command(close):
    close.path = None
    close.controller.start(close.terminal.id)

    assert close.confirmations == [("Build", "aterm_t_1", [], False)]
    assert close.jobs == []
    assert not _record_in_config(close)
    close.workspace.remove_terminal.assert_called_once_with("p_1", "t_1")
