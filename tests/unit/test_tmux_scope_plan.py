"""STB-15: how a first server is created, and when it is not (acodex ruling)."""

from __future__ import annotations

import pytest

from aterm import tmux


@pytest.mark.parametrize(
    "presence,available,expected",
    [
        (True, True, "plain"),      # a server is running: attach to it
        (True, False, "plain"),
        (False, True, "scope"),     # definite absence, scope available
        (False, False, "plain"),    # the existing direct fallback
        (None, True, "scope"),      # unclear: one scoped attempt is allowed
        (None, False, "refuse"),    # unclear and no scope: never unscoped
    ],
)
def test_the_creation_plan(presence, available, expected):
    assert tmux.creation_plan(presence, available) == expected


def test_a_refused_plan_creates_nothing():
    with pytest.raises(tmux.TmuxError):
        tmux.create_session_command(
            "/usr/bin/tmux-synthetic", "aterm_t_x", "/tmp/p", plan="refuse"
        )


def test_the_scope_names_the_aterm_slice_and_keeps_literal_dollars():
    argv = tmux.scope_argv(["/usr/bin/tmux-synthetic", "new-session", "/tmp/$HOME"])

    assert "--slice=aterm.slice" in argv
    # Without this, systemd-run expands $HOME and the session starts elsewhere.
    assert "--expand-environment=no" in argv
    assert argv[-1] == "/tmp/$HOME", "the directory must reach tmux literally"
    assert any(a.startswith("--unit=aterm-tmux-") for a in argv)
