import os
import subprocess

from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal
from aterm.state import TerminalState
from aterm.switcher_rows import SwitcherRow, build_rows, filter_rows


def test_build_rows_keeps_layout_order_and_current_terminal_states():
    layout = AppState(
        groups=[
            Group("g_a", "Production", [
                Project("p_a", "API", "/projects/api", [
                    Terminal("t_b", "Database"),
                    Terminal("t_a", "Shell"),
                ]),
                Project("p_empty", "Empty", "/projects/empty", [
                    Terminal("t_unavailable", "Missing tab"),
                ]),
            ]),
            Group("g_b", "Tools", [
                Project("p_b", "Tools", "/projects/tools", [Terminal("t_c", "Build")]),
            ]),
        ],
        outside_layout=[
            OutsideTerminal(Terminal("t_hidden", "Retained"), "p_old", "Old"),
        ],
    )
    available = {("p_a", "t_a"), ("p_a", "t_b"), ("p_b", "t_c")}
    states = {"t_a": TerminalState.DETACHED, "t_b": TerminalState.ATTACHED}

    rows = build_rows(layout, states, lambda project, terminal: (project, terminal) in available)

    assert rows == (
        SwitcherRow("p_a", "t_b", "Production", "API", "Database", TerminalState.ATTACHED),
        SwitcherRow("p_a", "t_a", "Production", "API", "Shell", TerminalState.DETACHED),
        SwitcherRow("p_b", "t_c", "Tools", "Tools", "Build", TerminalState.UNKNOWN),
    )


def test_switcher_follows_alphabetical_projects_and_preserves_terminal_order():
    group = Group("g", "Group", [
        Project("p_late", "zebras", "/projects/z", [Terminal("t_end", "End")]),
        Project("p_first", "alpha", "/projects/a", [Terminal("t_2", "Two"), Terminal("t_1", "One")]),
        Project("p_middle", "Beta", "/projects/b", [Terminal("t_mid", "Middle")]),
    ])
    rows = build_rows(AppState([group]), {}, lambda *_: True)

    assert [(row.project_id, row.terminal_id) for row in rows] == [
        ("p_first", "t_2"), ("p_first", "t_1"), ("p_middle", "t_mid"), ("p_late", "t_end"),
    ]
    assert [project.id for project in group.projects] == ["p_late", "p_first", "p_middle"]


def test_names_use_path_context_and_show_ids_for_remaining_collisions():
    first = Terminal("t_primary", "Build")
    second = Terminal("t_other", "Build")
    layout = AppState([Group("g_a", "Ops", [
        Project("p_west", "API", "/deploy/west/shared/api", [first, second]),
        Project("p_east", "API", "/deploy/east/shared/api", [Terminal("t_east", "Build")]),
        Project("p_lab", "API", "/labs/dev/api", [Terminal("t_lab", "Build")]),
    ])])

    rows = build_rows(layout, {}, lambda *_: True)

    assert [(row.project_name, row.terminal_name) for row in rows] == [
        ("API · /deploy/west/shared/api", "Build · t_primary"),
        ("API · /deploy/west/shared/api", "Build · t_other"),
        ("API · /deploy/east/shared/api", "Build"),
        ("API · dev", "Build"),
    ]
    assert (first.name, second.name) == ("Build", "Build")
    assert filter_rows(rows, "/WST/SHRD") == rows[:2]
    assert filter_rows(rows, "T_OTHER") == (rows[1],)


def test_filter_matches_case_folded_subsequences_in_visible_field_order():
    rows = (
        SwitcherRow(
            "p_a", "t_a", "Roadmap", "Platform", "Straße Build", TerminalState.CONNECTING,
        ),
        SwitcherRow(
            "p_b", "t_b", "Operations", "Platform", "Build", TerminalState.ENDED,
        ),
        SwitcherRow(
            "p_b", "t_c", "Operations", "Platform", "Shell", TerminalState.UNKNOWN,
        ),
    )

    assert filter_rows(rows, "  RMP pLt STRASSE  ") == rows[:1]
    assert filter_rows(rows, "bLD") == rows[:2]
    assert filter_rows(rows, "Straße Roadmap") == ()
    assert filter_rows(rows, "zzzz") == ()
    assert filter_rows(rows, "   ") == rows


def test_building_and_filtering_rows_require_no_filesystem_or_process_access(monkeypatch):
    layout = AppState([Group("g_a", "Ops", [
        Project("p_a", "API", "/imaginary/worktrees/shared/api", [Terminal("t_a", "Build")]),
        Project("p_b", "API", "/imaginary/elsewhere/shared/api", [Terminal("t_b", "Shell")]),
    ])])

    def unexpected_io(*_args, **_kwargs):
        raise AssertionError("terminal search attempted filesystem or subprocess access")

    with monkeypatch.context() as guard:
        guard.setattr("builtins.open", unexpected_io)
        guard.setattr(os, "stat", unexpected_io)
        guard.setattr(os, "lstat", unexpected_io)
        guard.setattr(subprocess, "Popen", unexpected_io)
        rows = build_rows(layout, {}, lambda *_: True)
        assert filter_rows(rows, "imaginary/worktrees/shared/api") == rows[:1]
