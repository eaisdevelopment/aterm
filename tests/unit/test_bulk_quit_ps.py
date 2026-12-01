"""Bulk quit asks ps once, however many terminals it is about to end (STB-06)."""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm.app import create_application
from aterm.config import save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.tmux import CommandResult


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _app_with_three(tmp_path):
    app = create_application("/usr/bin/true")
    app.tmux_path = "/usr/bin/true"
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    project.terminals = [
        Terminal(id=f"t_{i}", name=f"T{i}", session_name=f"aterm_t_{i}")
        for i in (1, 2, 3)
    ]
    app.state = AppState(groups=[Group(id="g_1", name="G", projects=[project])])
    save_config(app.config_path, app.state)
    return app


def test_bulk_quit_runs_exactly_one_ps_for_three_terminals(tmp_path, monkeypatch):
    app = _app_with_three(tmp_path)
    ps_calls = []
    pane_calls = []

    def spy(argv, timeout=5.0):
        if os.path.basename(argv[0]) == "ps":
            ps_calls.append(argv)
            return CommandResult(0, "1 0 bash\n2 1 claude\n", "")
        pane_calls.append(argv)
        # every session reports the same pane pid, which is enough here
        return CommandResult(0, "2\n", "")

    monkeypatch.setattr("aterm.app.run_metadata", spy)

    app._collect_session_processes(app._owned_terminals())

    assert len(ps_calls) == 1, f"ps ran {len(ps_calls)} times; it must run once"
    assert len(pane_calls) == 3, "one pane query per session is still expected"
