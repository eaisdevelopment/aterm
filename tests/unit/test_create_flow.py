"""The creation order, through the split the application actually uses.

`register_terminal` persists on the GTK thread and `create_session_for` runs in
the worker. This file used to drive `create_terminal`, a single function that
did both; the split is the invariant now, so the test follows it (ARC-05).
"""

from __future__ import annotations

import pytest

from gi.repository import Gio

from aterm.config import load_config, save_config
from aterm.model import AppState, Group, Project
from aterm.terminal import (
    TerminalCreationError,
    build_spawn_arguments,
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


def test_save_failure_removes_the_terminal():
    project = _project()

    def fail_save():
        raise OSError("disk full")

    with pytest.raises(OSError):
        register_terminal(project, "Terminal 1", save=fail_save)

    assert project.terminals == []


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


def test_missing_session_after_successful_create_is_reported():
    project = _project()
    terminal = register_terminal(project, "Terminal 1", save=lambda: None)

    with pytest.raises(TerminalCreationError, match="was not created"):
        create_session_for(
            terminal, project, create_session=lambda *_: _ok(), has_session=lambda _: False
        )

    assert project.terminals == [terminal]


def test_create_failure_with_probe_exception_is_surfaced():
    project = _project()
    terminal = register_terminal(project, "Terminal 1", save=lambda: None)

    def failed_probe(_name):
        raise RuntimeError("tmux wedged")

    with pytest.raises(RuntimeError, match="tmux wedged"):
        create_session_for(
            terminal, project, create_session=lambda *_: _ok(), has_session=failed_probe
        )

    assert project.terminals == [terminal]


def test_association_is_on_disk_before_the_session_is_created(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    project = _project()
    state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    terminal = register_terminal(project, "Terminal 1", save=lambda: save_config(path, state))
    seen = []

    def create_session(session_name, directory):
        loaded = load_config(path).groups[0].projects[0].terminals[0]
        assert loaded.id == terminal.id
        assert loaded.session_name == session_name
        seen.append(loaded.name)
        return _ok()

    create_session_for(
        terminal, project, create_session=create_session, has_session=lambda _: True
    )
    assert seen == ["Terminal 1"]


def test_spawn_arguments_attach_the_same_session_without_a_shell():
    args = build_spawn_arguments(
        "/tmp/project",
        "aterm_t_1",
        "/home/dev/.local/bin/tmux",
        Gio.Cancellable(),
        lambda *_: None,
    )
    assert args[1] == "/tmp/project"
    assert args[2] == [
        "/home/dev/.local/bin/tmux", "-L", "aterm", "-f", "/dev/null",
        "attach-session", "-t", "=aterm_t_1",
    ]
    assert args[3] is None
    assert args[7] == -1
    assert len(args) == 11


def test_registration_aborts_if_the_project_disappears_after_save():
    project = _project()

    with pytest.raises(TerminalCreationError):
        register_terminal(
            project, "Terminal 1", save=lambda: None, still_valid=lambda: False
        )

    assert project.terminals == []


def test_session_names_are_unique_across_terminals():
    project = _project()
    first = register_terminal(project, "Terminal 1", save=lambda: None)
    second = register_terminal(project, "Terminal 2", save=lambda: None)

    assert first.id != second.id
    assert first.session_name != second.session_name
