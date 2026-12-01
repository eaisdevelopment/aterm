"""A created session must start where ATerm asked it to (SEC-11).

tmux expands formats in ``-c``; SEC-01 escaped ``#``, and this is the read-back
that proves the escaping did what was intended: after the session exists and
before any client attaches, the pane reports its start path, and a mismatch is
a creation error naming both paths.
"""

from __future__ import annotations

import os

import pytest

from aterm.model import Project, Terminal
from aterm.terminal import TerminalCreationError, create_session_for
from aterm.tmux import CommandResult, pane_start_path_argv


class _Result(CommandResult):
    pass


def _terminal():
    return Terminal(id="t_1", name="T1", session_name="aterm_t_1")


def _project(tmp_path):
    return Project(id="p_1", name="One", path=str(tmp_path))


def test_the_read_back_is_asked_for_the_session_it_just_created():
    argv = pane_start_path_argv("/usr/bin/tmux", "aterm_t_1")

    assert argv == [
        "/usr/bin/tmux",
        "-L",
        "aterm",
        "display-message",
        "-p",
        "-t",
        "=aterm_t_1:",
        "#{pane_start_path}",
    ]


def test_a_mismatch_is_a_creation_error_naming_both_paths(tmp_path):
    expected = str(tmp_path)
    other = str(tmp_path / "elsewhere")
    os.makedirs(other, exist_ok=True)

    with pytest.raises(TerminalCreationError) as info:
        create_session_for(
            _terminal(),
            _project(tmp_path),
            create_session=lambda name, directory: _Result(0, "", ""),
            has_session=lambda name: True,
            pane_start_path=lambda name: other,
        )

    message = str(info.value)
    assert expected in message and other in message


def test_a_matching_read_back_leaves_creation_alone(tmp_path):
    create_session_for(
        _terminal(),
        _project(tmp_path),
        create_session=lambda name, directory: _Result(0, "", ""),
        has_session=lambda name: True,
        pane_start_path=lambda name: str(tmp_path),
    )


def test_an_exact_target_is_used_for_the_read_back():
    """Without "=", aterm_t_1 prefix-matches aterm_t_10 and reads its pane."""
    argv = pane_start_path_argv("/usr/bin/tmux", "aterm_t_1")

    assert argv[argv.index("-t") + 1] == "=aterm_t_1:"


def test_a_mismatch_ends_the_session_it_cannot_track(tmp_path):
    """The record is removed, so the session must not be left running."""
    killed = []

    def create(session_name, directory):
        return CommandResult(0, "", "")

    def kill(session_name):
        killed.append(session_name)
        return CommandResult(0, "", "")

    with pytest.raises(TerminalCreationError):
        create_session_for(
            _terminal(),
            _project(tmp_path),
            create_session=create,
            has_session=lambda name: True,
            pane_start_path=lambda name: str(tmp_path / "elsewhere"),
            kill_session=kill,
        )

    assert killed == ["aterm_t_1"]


def test_a_kill_that_raises_keeps_the_record_instead_of_orphaning_it(tmp_path):
    """SEC-11: a session that cannot be ended must stay tracked."""
    from aterm.terminal import TerminalKeptError

    def kill(_name):
        raise RuntimeError("tmux went away")

    with pytest.raises(TerminalKeptError) as info:
        create_session_for(
            _terminal(),
            _project(tmp_path),
            create_session=lambda name, target: CommandResult(0, "", ""),
            has_session=lambda name: True,
            pane_start_path=lambda name: str(tmp_path / "elsewhere"),
            kill_session=kill,
        )

    assert "could not be ended" in str(info.value)


def test_a_kill_that_fails_keeps_the_record_instead_of_orphaning_it(tmp_path):
    from aterm.terminal import TerminalKeptError

    with pytest.raises(TerminalKeptError):
        create_session_for(
            _terminal(),
            _project(tmp_path),
            create_session=lambda name, target: CommandResult(0, "", ""),
            has_session=lambda name: True,
            pane_start_path=lambda name: str(tmp_path / "elsewhere"),
            kill_session=lambda name: CommandResult(1, "", "can't find session"),
        )


def test_a_mismatch_that_was_ended_is_a_plain_creation_error(tmp_path):
    """The record may be removed only when the session is really gone."""
    from aterm.terminal import TerminalCreationError

    with pytest.raises(TerminalCreationError) as info:
        create_session_for(
            _terminal(),
            _project(tmp_path),
            create_session=lambda name, target: CommandResult(0, "", ""),
            has_session=lambda name: True,
            pane_start_path=lambda name: str(tmp_path / "elsewhere"),
            kill_session=lambda name: CommandResult(0, "", ""),
        )

    assert not type(info.value).__name__ == "TerminalKeptError"
    assert "started in" in str(info.value)
