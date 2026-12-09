"""WM-07 startup choices and serialized capture protect accepted workspace state."""

from concurrent.futures import Future
from dataclasses import replace

import pytest

from aterm import workspace_recovery as recovery
from aterm.config import ConfigError, load_config, save_config
from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal
from aterm.state import StateStore
from aterm.workspace_backups import WorkspaceHistory
from aterm.workspace_document import decode_workspace, snapshot_workspace
from aterm.workspace_recovery import WorkspaceRecovery
from aterm.tmux import Discovery
from aterm.workspace_state import save_workspace_tabs, workspace_tabs_path


class Worker:
    def __init__(self):
        self.jobs = []

    def submit(self, work, done, *args):
        self.jobs.append((work, done, args))

    def finish(self):
        work, done, args = self.jobs.pop(0)
        future = Future()
        try:
            future.set_result(work())
        except Exception as exc:
            future.set_exception(exc)
        done(future, *args)


def make_recovery_fixture(tmp_path):
    state = AppState([Group('g_one', 'Work', [Project('p_one', 'Project', str(tmp_path), [
        Terminal('t_one', 'First'),
    ])])], selected_project_id='p_one')
    path = tmp_path / 'config.json'
    save_config(path, state)
    tabs = {'p_one': [('terminal', 't_one'), ('file', str(tmp_path / 'file.txt'))]}
    store, worker, notices = StateStore(state), Worker(), []
    controller = WorkspaceRecovery(store, config_path=lambda: path, state_tabs=lambda: tabs,
                                   window=lambda: object(), submit_file=worker.submit,
                                   submit_session=worker.submit, tmux_path=lambda: None,
                                   notice=notices.append)
    return state, store, controller, worker, notices, path, tabs


def test_construction_is_inert_and_captures_freeze_before_worker_execution(tmp_path):
    state, _store, controller, worker, _notices, path, _tabs = make_recovery_fixture(tmp_path)
    controller.capture()
    assert not worker.jobs and not path.with_name('recovery').exists()
    controller.start()
    state.groups[0].rename('Second accepted state')
    controller.capture()
    flushed = []
    controller.flush(flushed.append)
    assert len(worker.jobs) == 1 and not flushed
    worker.finish()
    history = WorkspaceHistory(path)
    assert decode_workspace(history.inspect().latest).layout.groups[0].name == 'Work'
    assert len(worker.jobs) == 1 and not flushed
    worker.finish()
    assert decode_workspace(history.inspect().latest).layout.groups[0].name == 'Second accepted state'
    assert flushed == [None]


def test_history_queue_keeps_latest_thirty_pending_distinct_states(tmp_path):
    state, _store, controller, worker, _notices, path, _tabs = make_recovery_fixture(tmp_path)
    controller.start()
    for index in range(1, 51):
        state.groups[0].rename(str(index))
        controller.capture()
    assert len(worker.jobs) == 1 and len(controller._pending) == 30
    while worker.jobs:
        worker.finish()
    scan = WorkspaceHistory(path).inspect()
    assert len(scan.points) == 30
    assert decode_workspace(scan.latest).layout.groups[0].name == '50'


def test_failed_backup_reports_once_and_retry_can_clear_the_failure(tmp_path, monkeypatch):
    _state, _store, controller, worker, notices, _path, _tabs = make_recovery_fixture(tmp_path)
    controller.start()
    record = controller._history.record
    def fail(*_args):
        raise OSError('injected full disk')
    monkeypatch.setattr(controller._history, 'record', fail)
    worker.finish()
    assert len(notices) == 1 and 'full disk' in notices[0]
    errors = []
    controller.flush(errors.append)
    assert errors == notices
    monkeypatch.setattr(controller._history, 'record', record)
    controller.capture(force=True)
    worker.finish()
    assert notices[-1] is None


def test_closed_controller_ignores_late_completion_and_drops_pending_snapshots(tmp_path):
    state, _store, controller, worker, notices, _path, _tabs = make_recovery_fixture(tmp_path)
    controller.start()
    state.groups[0].rename('Pending')
    controller.capture()
    controller.close()
    worker.finish()
    controller.capture(force=True)
    assert not worker.jobs and not controller._pending and not notices


def test_retention_cleanup_keeps_current_file_tabs_when_given_a_replaced_layout(tmp_path):
    state, _store, controller, worker, _notices, path, tabs = make_recovery_fixture(tmp_path)
    state.outside_layout.append(OutsideTerminal(Terminal('t_old', 'Old'), 'p_old', 'Old'))
    controller.start()
    worker.finish()
    controller.capture(replace(state, outside_layout=[]))
    worker.finish()
    document = decode_workspace(WorkspaceHistory(path).inspect().latest)
    assert document.tabs == tabs and not document.layout.outside_layout


@pytest.mark.parametrize('choice', ['restore', 'fresh', 'current', None])
def test_startup_choice_preserves_history_and_omitted_ownership(tmp_path, monkeypatch, choice):
    state, store, controller, _worker, _notices, path, tabs = make_recovery_fixture(tmp_path)
    history = WorkspaceHistory(path)
    original = history.record(1, snapshot_workspace(state, tabs))
    history_bytes = original.read_bytes()
    state.groups[0].rename('Current name')
    state.groups[0].projects[0].terminals.append(Terminal('t_later', 'Later'))
    save_config(path, state)
    current_bytes = path.read_bytes()
    monkeypatch.setattr(recovery, 'wait_for_startup_work', lambda _submit, work: work())
    monkeypatch.setattr(controller, '_choose_startup', lambda *_: choice)
    result = controller.prepare_startup()
    assert original.read_bytes() == history_bytes and not controller._ready
    assert store.layout is state and state.groups[0].name == 'Current name'
    if choice is None:
        assert result is None and path.read_bytes() == current_bytes
    elif choice == 'current':
        assert result.layout is state and path.read_bytes() == current_bytes
        assert result.tabs == tabs
    elif choice == 'restore':
        assert result.layout.groups[0].name == 'Work'
        assert result.tabs == tabs
        assert [entry.terminal.id for entry in result.layout.outside_layout] == ['t_later']
        assert load_config(path).groups[0].name == 'Work'
    else:
        assert not result.layout.groups and result.tabs == {}
        assert [entry.terminal.id for entry in result.layout.outside_layout] == ['t_one', 't_later']
        assert not load_config(path).groups


def test_first_startup_uses_legacy_file_tabs_without_offering_recovery(tmp_path, monkeypatch):
    state, _store, controller, worker, _notices, path, tabs = make_recovery_fixture(tmp_path)
    save_workspace_tabs(workspace_tabs_path(path), tabs)
    monkeypatch.setattr(recovery, 'wait_for_startup_work', lambda _submit, work: work())
    result = controller.prepare_startup()
    assert result.layout is state and result.tabs == tabs
    assert not worker.jobs and not path.with_name('recovery').exists()


def test_failed_startup_persistence_keeps_current_config_and_allows_cancel(tmp_path, monkeypatch):
    state, _store, controller, _worker, _notices, path, tabs = make_recovery_fixture(tmp_path)
    WorkspaceHistory(path).record(1, snapshot_workspace(state, tabs))
    before = path.read_bytes()
    answers, errors = iter(['fresh', None]), []
    monkeypatch.setattr(recovery, 'wait_for_startup_work', lambda _submit, work: work())
    monkeypatch.setattr(controller, '_choose_startup', lambda *_: next(answers))
    def fail(*_args):
        raise ConfigError(path, 'injected failure')
    monkeypatch.setattr(recovery, 'save_config', fail)
    monkeypatch.setattr(recovery.dialogs, 'show_error', lambda *_args: errors.append(_args))
    assert controller.prepare_startup() is None
    assert path.read_bytes() == before and state.groups
    assert len(errors) == 1 and not controller._ready


@pytest.mark.parametrize('closed', [True, False], ids=['closed', 'window-destroyed'])
def test_failed_startup_does_not_prompt_again_after_window_closes(tmp_path, monkeypatch, closed):
    state, _store, controller, _worker, _notices, path, tabs = make_recovery_fixture(tmp_path)
    point = WorkspaceHistory(path).record(1, snapshot_workspace(state, tabs))
    before, backup = path.read_bytes(), point.read_bytes()
    choices = []
    monkeypatch.setattr(recovery, 'wait_for_startup_work', lambda _submit, work: work())

    def choose(*_args):
        choices.append('fresh')
        assert len(choices) == 1, 'Recovery prompted again after its window closed'
        return 'fresh'

    def fail(*_args):
        raise ConfigError(path, 'injected write failure')

    def close_after_error(*_args):
        if closed:
            controller.close()
        else:
            monkeypatch.setattr(controller, '_window', lambda: None)

    monkeypatch.setattr(controller, '_choose_startup', choose)
    monkeypatch.setattr(recovery, 'save_config', fail)
    monkeypatch.setattr(recovery.dialogs, 'show_error', close_after_error)
    assert controller.prepare_startup() is None
    assert choices == ['fresh']
    assert path.read_bytes() == before and point.read_bytes() == backup
    assert not controller._ready


def test_document_records_are_not_authority_to_adopt_live_or_unknown_sessions(tmp_path):
    state, _store, _controller, _worker, _notices, _path, tabs = make_recovery_fixture(tmp_path)
    state.outside_layout.append(OutsideTerminal(Terminal('t_forged', 'Forged'), 'p_old', 'Old'))
    document = decode_workspace(snapshot_workspace(state, tabs))
    current = StateStore(AppState())
    discovery = Discovery(True, {'aterm_t_one': False, 'aterm_t_forged': False})
    prepared, omitted = recovery.prepare_document_load(current, document, discovery)
    assert omitted == 1
    assert not prepared.layout.groups[0].projects[0].terminals
    assert not prepared.layout.outside_layout
    assert prepared.tabs == {'p_one': [('file', str(tmp_path / 'file.txt'))]}


def test_start_fresh_refuses_to_drop_ownership_at_capacity(tmp_path, monkeypatch):
    state, _store, controller, _worker, _notices, path, _tabs = make_recovery_fixture(tmp_path)
    project = state.groups[0].projects[0]
    project.terminals[:] = [Terminal(f't_{index}', str(index)) for index in range(257)]
    save_config(path, state)
    WorkspaceHistory(path).record(1, snapshot_workspace(state, {}))
    before = path.read_bytes()
    choices, errors = iter(['fresh', None]), []
    monkeypatch.setattr(recovery, 'wait_for_startup_work', lambda _submit, work: work())
    monkeypatch.setattr(controller, '_choose_startup', lambda *_: next(choices))
    monkeypatch.setattr(recovery.dialogs, 'show_error', lambda *_args: errors.append(_args))
    assert controller.prepare_startup() is None
    assert len(project.terminals) == 257 and path.read_bytes() == before
    assert len(errors) == 1


def test_closed_startup_cannot_apply_a_late_session_discovery(tmp_path, monkeypatch):
    state, _store, controller, _worker, _notices, path, tabs = make_recovery_fixture(tmp_path)
    WorkspaceHistory(path).record(1, snapshot_workspace(state, tabs))
    before = path.read_bytes()
    monkeypatch.setattr(recovery, 'wait_for_startup_work', lambda _submit, work: work())
    monkeypatch.setattr(controller, '_choose_startup', lambda *_: 'fresh')
    def finish_after_close():
        controller.close()
        return Discovery(False, {})
    monkeypatch.setattr(controller, 'inspect_sessions', finish_after_close)
    assert controller.prepare_startup() is None
    assert path.read_bytes() == before and state.groups
