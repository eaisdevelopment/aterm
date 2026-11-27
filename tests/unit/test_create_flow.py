import pytest

from gi.repository import Gio

from aterm.config import load_config, save_config
from aterm.model import AppState, Group, Project
from aterm.terminal import (
    TerminalCreationError,
    build_spawn_arguments,
    create_terminal,
)
from aterm.tmux import CommandResult


def _project() -> Project:
    return Project(id="p_1", name="One", path="/tmp/one")


def _ok(stdout: str = "", stderr: str = "") -> CommandResult:
    return CommandResult(0, stdout, stderr)


def test_create_order_is_save_then_create_then_probe():
    calls = []
    project = _project()

    terminal = create_terminal(
        project,
        "Terminal 1",
        save=lambda: calls.append("save"),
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
        create_terminal(
            project,
            "Terminal 1",
            save=fail_save,
            create_session=lambda name, directory: calls.append("create") or _ok(),
            has_session=lambda name: calls.append("has") or True,
        )

    assert project.terminals == []
    assert calls == []


def test_creation_failure_keeps_the_association_and_reports_stderr():
    project = _project()

    with pytest.raises(TerminalCreationError) as excinfo:
        create_terminal(
            project,
            "Terminal 1",
            save=lambda: None,
            create_session=lambda name, directory: CommandResult(
                1, "", "duplicate session: " + name
            ),
            has_session=lambda name: pytest.fail("must not probe after a failed create"),
        )

    assert "duplicate session" in str(excinfo.value)
    assert len(project.terminals) == 1


def test_missing_session_after_successful_create_is_reported():
    project = _project()

    with pytest.raises(TerminalCreationError) as excinfo:
        create_terminal(
            project,
            "Terminal 1",
            save=lambda: None,
            create_session=lambda name, directory: _ok(),
            has_session=lambda name: False,
        )

    assert "was not created" in str(excinfo.value)
    assert len(project.terminals) == 1


def test_create_failure_with_probe_exception_is_surfaced():
    project = _project()

    def boom(name):
        raise RuntimeError("tmux wedged")

    with pytest.raises(RuntimeError):
        create_terminal(
            project,
            "Terminal 1",
            save=lambda: None,
            create_session=lambda name, directory: _ok(),
            has_session=boom,
        )
    assert len(project.terminals) == 1


def test_association_is_on_disk_before_the_session_is_created(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    state = AppState(
        groups=[
            Group(
                id="g_1",
                name="A",
                projects=[
                    Project(
                        id="p_1", name="One", path=str(tmp_path / "project")
                    )
                ],
            )
        ]
    )
    project = state.groups[0].projects[0]
    seen = {}

    def create_session(session_name, directory):
        loaded = load_config(path)
        terminal = loaded.groups[0].projects[0].terminals[0]
        seen["name"] = terminal.name
        seen["session_name"] = terminal.session_name
        assert terminal.session_name == session_name
        return _ok()

    create_terminal(
        project,
        "Terminal 1",
        save=lambda: save_config(path, state),
        create_session=create_session,
        has_session=lambda name: True,
    )

    assert seen["name"] == "Terminal 1"
    assert seen["session_name"].startswith("aterm_t_")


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
        "/home/dev/.local/bin/tmux",
        "-L",
        "aterm",
        "-f",
        "/dev/null",
        "attach-session",
        "-t",
        "=aterm_t_1",
    ]
    assert args[3] is None  # envv inherited; VTE injects TERM
    assert args[7] == -1  # long-lived client, no spawn timeout
    assert len(args) == 11


def test_creation_aborts_if_the_project_disappears_after_save():
    project = _project()
    calls = []

    with pytest.raises(TerminalCreationError):
        create_terminal(
            project,
            "Terminal 1",
            save=lambda: None,
            create_session=lambda name, directory: calls.append("create") or _ok(),
            has_session=lambda name: True,
            still_valid=lambda: False,
        )

    assert calls == []
    assert project.terminals == []


def test_session_names_are_unique_across_terminals():
    project = _project()
    kwargs = dict(
        save=lambda: None,
        create_session=lambda name, directory: _ok(),
        has_session=lambda name: True,
    )
    first = create_terminal(project, "Terminal 1", **kwargs)
    second = create_terminal(project, "Terminal 2", **kwargs)

    assert first.id != second.id
    assert first.session_name != second.session_name
