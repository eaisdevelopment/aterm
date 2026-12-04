"""Exercise worker order and terminal outcomes without running a GTK application."""

from concurrent.futures import Future
from types import SimpleNamespace

import pytest

from creation_helpers import CreationFixture

from aterm import session_reconciliation
from aterm.model import AppState, Group, Project, Terminal
from aterm.session_reconciliation import SessionReconciliation
from aterm.state import StateStore
from aterm.tmux import CommandResult, Discovery, TmuxError


def _reconciliation_for(store, creation_pending=lambda _terminal_id: False):
    jobs = []
    completed = []
    warnings = []
    errors = []
    attached = []
    unknown = []
    ended = []
    tabs = {}
    controller = SessionReconciliation(
        store,
        SimpleNamespace(focus_epoch=0, tab_for=lambda _project_id, terminal_id: tabs.get(terminal_id)),
        tmux_path=lambda: "/usr/bin/true",
        submit=lambda *job: jobs.append(job),
        closing=lambda: False,
        creation_pending=creation_pending,
        warning=lambda message, retry: warnings.append((message, retry)),
        error=lambda title, detail: errors.append((title, detail)),
        attach=lambda _project, terminal, **_: attached.append(terminal.id),
        show_unknown=lambda _project, terminal, **_: unknown.append(terminal.id),
        show_ended=lambda _project, terminal, reason, **_: ended.append((terminal.id, reason)),
        completed=lambda discovery, restored, **_: completed.append((discovery, restored)),
        verified=lambda _discovery: None,
    )
    return SimpleNamespace(
        controller=controller, store=store, jobs=jobs, completed=completed,
        warnings=warnings, errors=errors, attached=attached, unknown=unknown, ended=ended, tabs=tabs,
    )


@pytest.fixture
def reconciliation(tmp_path):
    project = Project("p_1", "One", str(tmp_path), [Terminal("t_1", "Terminal")])
    store = StateStore(AppState([Group("g_1", "Work", [project])]))
    return _reconciliation_for(store)


def _finish(jobs, *, error=None):
    work, done, *args = jobs.pop(0)
    future = Future()
    if error is None:
        future.set_result(work())
    else:
        future.set_exception(error)
    done(future, *args)


def test_reconciliation_runs_safety_then_reconciles_when_the_server_exists(
    reconciliation, monkeypatch,
):
    probe = reconciliation
    safety = []
    discovery = Discovery(True, {"aterm_t_1": False})
    monkeypatch.setattr(session_reconciliation, "discover_sessions", lambda _path: discovery)
    monkeypatch.setattr(
        session_reconciliation, "ensure_server_options",
        lambda path: safety.append(path) or CommandResult(0, "", ""),
    )
    probe.controller.start()
    _finish(probe.jobs)

    assert not probe.completed
    assert len(probe.jobs) == 1
    _finish(probe.jobs)
    assert safety == ["/usr/bin/true"]
    assert probe.completed == [(discovery, {"t_1"})]
    assert probe.attached == ["t_1"]


def test_reconciliation_without_a_server_skips_the_safety_step(reconciliation, monkeypatch):
    probe = reconciliation
    discovery = Discovery(False, {})
    monkeypatch.setattr(session_reconciliation, "discover_sessions", lambda _path: discovery)

    probe.controller.start()
    _finish(probe.jobs)

    assert not probe.jobs
    assert probe.completed == [(discovery, {"t_1"})]


def test_a_discovery_error_is_reported_but_still_reconciles(reconciliation, monkeypatch):
    probe = reconciliation
    discovery = Discovery(False, {}, error="tmux exploded")
    monkeypatch.setattr(session_reconciliation, "discover_sessions", lambda _path: discovery)

    probe.controller.start()
    _finish(probe.jobs)

    assert "tmux exploded" in probe.warnings[0][0]
    assert probe.unknown == ["t_1"]
    assert probe.completed == [(discovery, {"t_1"})]


def test_a_discovery_timeout_still_gives_every_terminal_a_tab(reconciliation):
    probe = reconciliation

    probe.controller.start()
    _finish(probe.jobs, error=TmuxError("tmux command timed out after 5s"))

    warning, retry = probe.warnings[0]
    assert "timed out" in warning
    assert probe.unknown == ["t_1"]
    assert probe.completed == [(None, {"t_1"})]
    retry()
    assert len(probe.jobs) == 1


def test_a_waiting_safety_check_cannot_reconcile_a_new_layout(reconciliation, monkeypatch):
    probe = reconciliation
    discovery = Discovery(True, {"aterm_t_1": False})
    monkeypatch.setattr(session_reconciliation, "discover_sessions", lambda _path: discovery)
    monkeypatch.setattr(
        session_reconciliation, "ensure_server_options",
        lambda _path: CommandResult(0, "", ""),
    )
    probe.controller.start()
    _finish(probe.jobs)
    assert len(probe.jobs) == 1
    new_project = Project("p_1", "Replacement", "/tmp", [Terminal("t_1", "Replacement")])
    probe.store.bump_generation()
    probe.store.replace_layout(AppState([Group("g_1", "Work", [new_project])]))

    _finish(probe.jobs)

    assert not probe.completed
    assert not probe.attached
    assert not probe.errors


def test_reconcile_attaches_live_and_marks_missing_ended(reconciliation):
    probe = reconciliation
    probe.store.layout.groups[0].projects[0].terminals.append(Terminal("t_2", "Other"))

    probe.controller.reconcile(Discovery(True, {"aterm_t_1": False}))

    assert probe.attached == ["t_1"]
    assert [terminal_id for terminal_id, _reason in probe.ended] == ["t_2"]


def test_reconcile_leaves_existing_attached_tabs_alone(reconciliation):
    probe = reconciliation
    probe.store.layout.groups[0].projects[0].terminals.append(Terminal("t_2", "Other"))
    probe.tabs["t_1"] = SimpleNamespace(state=lambda: "terminal")

    probe.controller.reconcile(Discovery(True, {"aterm_t_1": False, "aterm_t_2": False}))

    assert probe.attached == ["t_2"]
    assert not probe.ended
    assert not probe.unknown


def test_reconciliation_leaves_an_inflight_create_to_its_own_completion(tmp_path):
    creation = CreationFixture(tmp_path)
    reconciliation = _reconciliation_for(creation.store, creation.controller.is_pending)

    creation.controller.start()
    terminal, = creation.project.terminals
    assert creation.saved_ids() == [terminal.id]
    assert creation.controller.is_pending(terminal.id)

    reconciliation.controller.reconcile(Discovery(True, {}))
    assert reconciliation.ended == []
    assert reconciliation.unknown == []
    assert reconciliation.attached == []

    creation.complete()
    assert creation.attached == [terminal.id]
    assert creation.saved_ids() == [terminal.id]
    assert creation.store.operation is None
