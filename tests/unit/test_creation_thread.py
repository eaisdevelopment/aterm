"""The GUI persists before the worker creates anything."""

import pytest

from creation_helpers import CreationFixture

from aterm.config import ConfigError
from aterm.model import Terminal
from aterm.sessions import TerminalCreationError
from aterm import terminal_creation
from aterm.tmux import CommandResult
from aterm.terminal_creation import next_terminal_name


def test_the_terminal_is_persisted_before_any_worker_runs(tmp_path):
    fixture = CreationFixture(tmp_path)
    fixture.controller.start()

    saved = fixture.saved_ids()
    assert saved == [terminal.id for terminal in fixture.project.terminals]
    assert saved
    assert len(fixture.pending) == 1


def test_the_worker_creates_the_session_without_saving(tmp_path, monkeypatch):
    fixture = CreationFixture(tmp_path)
    fixture.controller.start()
    saves = []
    monkeypatch.setattr(fixture, "persist", lambda state: saves.append(state))
    calls = []
    monkeypatch.setattr(
        terminal_creation, "run_metadata", lambda argv: calls.append(argv) or CommandResult(0, "", ""),
    )

    work, *_ = fixture.pending[0]
    work()

    assert saves == []
    assert any("new-session" in argv for argv in calls)
    assert any("has-session" in argv for argv in calls)


def test_a_failed_session_removes_the_persisted_terminal(tmp_path, monkeypatch):
    fixture = CreationFixture(tmp_path)
    fixture.controller.start()
    monkeypatch.setattr(terminal_creation, "run_metadata", lambda argv: CommandResult(1, "", "boom"))
    work, *_ = fixture.pending[0]

    with pytest.raises(TerminalCreationError) as failure:
        work()

    fixture.complete(error=failure.value)
    assert fixture.saved_ids()
    fixture.complete(value=CommandResult(1, "", "can't find session: aterm_t_x"))

    assert fixture.project.terminals == []
    assert fixture.saved_ids() == []
    assert fixture.errors


def test_a_failed_save_never_schedules_creation(tmp_path, monkeypatch):
    fixture = CreationFixture(tmp_path)

    def fail_save(_layout):
        raise ConfigError(fixture.config_path, "disk full")

    monkeypatch.setattr(fixture, "persist", fail_save)
    fixture.controller.start()

    assert fixture.project.terminals == []
    assert fixture.saved_ids() == []
    assert fixture.pending == []
    assert not fixture.controller.busy
    assert fixture.errors[0][0] == "Could not create terminal"


def test_next_terminal_name_fills_the_first_gap(tmp_path):
    fixture = CreationFixture(tmp_path)
    fixture.project.terminals.extend([
        Terminal("t_1", "Terminal 1"),
        Terminal("t_3", "Terminal 3"),
    ])
    assert next_terminal_name(fixture.project) == "Terminal 2"
