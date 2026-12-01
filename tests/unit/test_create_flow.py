"""The creation order, through the split the application actually uses.

`register_terminal` persists on the GTK thread and `create_session_for` runs in
the worker. This file used to drive `create_terminal`, a single function that
did both; the split is the invariant now, so the test follows it (ARC-05).
"""

from __future__ import annotations

import pytest

from aterm.model import Project
from aterm.terminal import (
    TerminalCreationError,
    create_session_for,
    register_terminal,
)
from aterm.tmux import CommandResult


def _project() -> Project:
    return Project(id="p_1", name="One", path="/tmp/one")


def _ok(stdout: str = "", stderr: str = "") -> CommandResult:
    return CommandResult(0, stdout, stderr)


def test_create_order_is_save_then_create_then_probe():
    calls = []
    project = _project()

    terminal = register_terminal(
        project, "Terminal 1", save=lambda: calls.append("save")
    )
    create_session_for(
        terminal,
        project,
        create_session=lambda name, directory: (
            calls.append(("create", name, directory)) or _ok()
        ),
        has_session=lambda name: calls.append(("has", name)) or True,
    )

    assert calls[0] == "save"
    assert calls[1] == ("create", terminal.session_name, "/tmp/one")
    assert calls[2] == ("has", terminal.session_name)
    assert terminal in project.terminals
    assert terminal.session_name == f"aterm_{terminal.id}"


def test_save_failure_removes_the_terminal_and_never_creates():
    calls = []
    project = _project()

    def fail_save():
        raise OSError("disk full")

    with pytest.raises(OSError):
        register_terminal(project, "Terminal 1", save=fail_save)

    assert project.terminals == []
    assert calls == [], "nothing may be created when the identity was not persisted"


def test_creation_failure_keeps_the_association_and_reports_stderr():
    project = _project()
    terminal = register_terminal(project, "Terminal 1", save=lambda: None)

    with pytest.raises(TerminalCreationError) as excinfo:
        create_session_for(
            terminal,
            project,
            create_session=lambda name, directory: CommandResult(
                1, "", "duplicate session: " + name
            ),
            has_session=lambda name: pytest.fail(
                "must not probe after a failed create"
            ),
        )

    assert "duplicate session" in str(excinfo.value)
    assert len(project.terminals) == 1
