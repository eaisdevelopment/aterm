"""The StateStore maintains record identity and publishes states by ID."""

import ast
import symtable
from pathlib import Path

from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal, move_project
from aterm.state import StateStore, TerminalState


def test_rollback_restores_original_records_and_membership():
    terminal = Terminal("t_1", "Agent")
    project = Project("p_1", "Project", "/tmp", [terminal])
    source = Group("g_1", "Source", [project])
    target = Group("g_2", "Target")
    layout = AppState([source, target], project.id)
    store = StateStore(layout)
    original_terminals = project.terminals

    restore = store.checkpoint()
    move_project(layout, project.id, target.id)
    layout.groups = [target]
    layout.selected_project_id = None
    terminal.rename("Temporary name")
    project.terminals = []
    restore()

    assert store.layout is layout
    assert layout.groups[0] is source
    assert layout.groups[1] is target
    assert layout.selected_project_id == project.id
    assert source.projects[0] is project
    assert target.projects == []
    assert project.terminals is original_terminals
    assert project.terminals[0] is terminal
    assert terminal.name == "Agent"
    live_project, live_terminal = store.terminal(terminal.id)
    assert live_project is project
    assert live_terminal is terminal


def test_status_is_id_keyed_even_for_a_terminal_outside_the_layout():
    events = []
    store = StateStore(AppState(), lambda terminal_id, state: events.append((terminal_id, state)))

    store.set_terminal_state("t_outside", TerminalState.DETACHED)
    store.set_terminal_state("t_outside", TerminalState.DETACHED)
    store.set_terminal_state("t_outside", TerminalState.ENDED)

    assert store.terminal("t_outside") is None
    assert store.terminal_states["t_outside"] is TerminalState.ENDED
    assert events == [
        ("t_outside", TerminalState.DETACHED),
        ("t_outside", TerminalState.ENDED),
    ]


def test_rollback_preserves_outside_ownership_and_terminal_identity():
    terminal = Terminal("t_outside", "Agent")
    entry = OutsideTerminal(terminal, "p_original", "Original")
    layout = AppState(outside_layout=[entry])
    store = StateStore(layout)
    original = layout.outside_layout

    restore = store.checkpoint()
    layout.outside_layout.clear()
    layout.outside_layout = []
    terminal.rename("Unsaved name")
    restore()

    assert layout.outside_layout is original
    assert original[0] is entry
    assert entry.terminal is terminal
    assert terminal.name == "Agent"


def test_callbacks_use_ids_for_layout_records():
    source_dir = Path(__file__).resolve().parents[2] / "aterm"
    model_names = {"group", "project", "terminal", "groups", "projects", "terminals"}
    violations = []

    def check_scope(scope, filename):
        if isinstance(scope, symtable.Function):
            for name in model_names.intersection(scope.get_frees()):
                violations.append(f"{filename}:{scope.get_lineno()} captures {name}")
        for child in scope.get_children():
            check_scope(child, filename)

    for filename in ("app.py", "recovery_controller.py", "workspace.py"):
        source = (source_dir / filename).read_text(encoding="utf-8")
        check_scope(symtable.symtable(source, filename, "exec"), filename)
        for node in ast.walk(ast.parse(source, filename)):
            if isinstance(node, (ast.FunctionDef, ast.Lambda)):
                for value in node.args.defaults + node.args.kw_defaults:
                    if isinstance(value, ast.Name) and value.id in model_names:
                        violations.append(f"{filename}:{value.lineno} defaults to {value.id}")

    assert not violations, "\n".join(violations)
