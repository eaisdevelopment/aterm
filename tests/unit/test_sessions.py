"""Display-free decisions and exact targets for dedicated tmux sessions."""

import pytest

from aterm.model import AppState, Group, Project, Terminal
from aterm.sessions import (
    ReconcileAction,
    SessionService,
    owned_terminals,
    reconcile_action,
    register_terminal,
    session_names,
)
from aterm.tmux import (
    CommandResult, Discovery, create_session_argv, has_session_argv, pane_start_path_argv,
)


@pytest.mark.parametrize(
    ("discovery", "tab_state", "creating", "expected"),
    [
        (None, None, False, ReconcileAction.UNKNOWN),
        (Discovery(False, {}, "timeout"), "unknown", False, None),
        (Discovery(True, {}, complete=False), None, False, ReconcileAction.UNKNOWN),
        (Discovery(False, {}), None, False, ReconcileAction.ENDED),
        (Discovery(True, {"aterm_t_1": True}), "unknown", False, ReconcileAction.ENDED),
        (Discovery(True, {"aterm_t_1": False}), None, False, ReconcileAction.ATTACH),
        (Discovery(True, {"aterm_t_1": False}), "unknown", False, ReconcileAction.REATTACH),
        (Discovery(True, {"aterm_t_1": False}), "terminal", False, None),
        (Discovery(False, {}), None, True, None),
    ],
)
def test_reconcile_decision(discovery, tab_state, creating, expected):
    assert reconcile_action(discovery, "aterm_t_1", tab_state, creating) is expected


def test_create_checks_the_persisted_identity_and_directory(tmp_path):
    project = Project("p_1", "Project", str(tmp_path))
    calls = []
    terminal = register_terminal(project, "Agent", save=lambda: calls.append("save"))

    def run(argv):
        calls.append(argv)
        return CommandResult(0, str(tmp_path), "")

    SessionService.create(
        "tmux", terminal.session_name, str(tmp_path), run=run,
        presence=lambda _path: True, scope_available=lambda: False,
    )

    assert calls == [
        "save",
        create_session_argv("tmux", terminal.session_name, str(tmp_path)),
        has_session_argv("tmux", terminal.session_name),
        pane_start_path_argv("tmux", terminal.session_name),
    ]


def test_bulk_close_targets_only_current_layout_records():
    terminal = Terminal("t_1", "Visible")
    project = Project("p_1", "Project", "/tmp", [terminal])
    layout = AppState([Group("g_1", "Group", [project])])
    calls = []

    def run(argv):
        calls.append(argv)
        return CommandResult(0, "", "")

    assert SessionService.kill_sessions(
        "tmux", session_names(owned_terminals(layout)), run=run,
    ) == ({"aterm_t_1"}, [])
    assert calls == [["tmux", "-L", "aterm", "kill-session", "-t", "=aterm_t_1"]]
