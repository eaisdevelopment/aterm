"""Bulk quit asks ps once, however many terminals it is about to end (STB-06)."""

import os

from aterm.sessions import SessionService
from aterm.tmux import CommandResult


def test_bulk_quit_runs_exactly_one_ps_for_three_terminals():
    ps_calls = []
    pane_calls = []

    def spy(argv):
        if os.path.basename(argv[0]) == "ps":
            ps_calls.append(argv)
            return CommandResult(0, "1 0 bash\n2 1 claude\n", "")
        pane_calls.append(argv)
        return CommandResult(0, "2\n", "")

    names = ("aterm_t_1", "aterm_t_2", "aterm_t_3")
    commands = SessionService.collect_session_processes("/usr/bin/true", names, run=spy)

    assert commands.keys() == set(names)
    assert len(ps_calls) == 1
    assert len(pane_calls) == 3
