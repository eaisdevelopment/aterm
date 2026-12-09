"""Session load failure/cancellation retain ownership, attachments and dirty buffers."""

from types import SimpleNamespace

import pytest

from aterm import session_files_controller as module
from aterm.config import ConfigError, load_config, save_config
from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal
from aterm.session_files_controller import SessionFilesController
from aterm.state import StateStore
from aterm.tmux import Discovery
from aterm.workspace_document import snapshot_workspace


@pytest.mark.parametrize('action', ['save', 'load'])
def test_slow_chosen_path_keeps_main_context_responsive(tmp_path, monkeypatch, action):
    """Filesystem canonicalization must let GTK dispatch input while it waits."""
    import threading
    from gi.repository import GLib
    from aterm.background_work import BackgroundWork
    from aterm.startup_recovery import wait_for_startup_work
    from aterm.tmux import AsyncRunner

    controller, _store, path, _config, _trace, _notices, _errors, _window = fixture_controller(
        tmp_path, monkeypatch)
    monkeypatch.setattr(module, 'wait_for_startup_work', wait_for_startup_work)
    work = BackgroundWork(AsyncRunner())
    controller._submit_file = work.submit_file
    original_resolve = module.Path.resolve
    dispatched, responsive = threading.Event(), []

    def dispatch_input():
        dispatched.set()
        return GLib.SOURCE_REMOVE

    def slow_resolve(selected, *args, **kwargs):
        if selected == path:
            GLib.idle_add(dispatch_input)
            # A bounded delayed filesystem response: GTK must dispatch before
            # this response becomes available, not after canonicalization ends.
            responsive.append(dispatched.wait(2))
        return original_resolve(selected, *args, **kwargs)

    monkeypatch.setattr(module.Path, 'resolve', slow_resolve)
    try:
        assert getattr(controller, f'request_{action}')()
        assert responsive == [True]
    finally:
        work.close()


@pytest.mark.parametrize('interruption', ['generation', 'closing'])
def test_stale_path_validation_cannot_start_the_load(tmp_path, monkeypatch, interruption):
    """A path result from an old lifecycle never starts the next file operation."""
    import threading
    from gi.repository import GLib
    from aterm.background_work import BackgroundWork
    from aterm.startup_recovery import wait_for_startup_work
    from aterm.tmux import AsyncRunner

    controller, store, path, config, trace, notices, errors, window = fixture_controller(
        tmp_path, monkeypatch)
    previous, before = store.layout, config.read_bytes()
    closed, dispatched, submissions = [False], threading.Event(), []
    controller._closing = lambda: closed[0]
    work = BackgroundWork(AsyncRunner())
    monkeypatch.setattr(module, 'wait_for_startup_work', wait_for_startup_work)

    def submit(action, done):
        submissions.append(action)
        return work.submit_file(action, done)

    controller._submit_file = submit
    original_resolve = module.Path.resolve

    def invalidate():
        if interruption == 'generation':
            store.bump_generation()
        else:
            closed[0] = True
        dispatched.set()
        return GLib.SOURCE_REMOVE

    def slow_resolve(selected, *args, **kwargs):
        if selected == path:
            GLib.idle_add(invalidate)
            dispatched.wait(2)
        return original_resolve(selected, *args, **kwargs)

    monkeypatch.setattr(module.Path, 'resolve', slow_resolve)
    try:
        assert not controller.request_load()
        assert len(submissions) == 1  # Path validation alone, never a document read.
        assert store.layout is previous and config.read_bytes() == before
        assert not trace and not notices and not errors and store.operation is None
        assert controller._folder is None
        if not closed[0]:
            assert window.sensitive
    finally:
        work.close()


def fixture_controller(tmp_path, monkeypatch):
    old = AppState([Group('g_old', 'Old', [Project('p_old', 'Old', str(tmp_path), [
        Terminal('t_keep', 'Keep'), Terminal('t_omit', 'Omit'),
    ])])], selected_project_id='p_old')
    config = tmp_path / 'config.json'
    save_config(config, old)
    store, trace, notices, errors = StateStore(old), [], [], []
    window = SimpleNamespace(sensitive=True)
    window.get_sensitive = lambda: window.sensitive
    window.set_sensitive = lambda value: setattr(window, 'sensitive', value)
    workspace = SimpleNamespace(reset=lambda: (trace.append('reset'), store.bump_generation()))
    viewers = SimpleNamespace(confirm_dirty=lambda: (trace.append('dirty') or True),
                              clear_pending=lambda: trace.append('pending'))
    target = AppState([Group('g_new', 'New', [Project('p_new', 'New', str(tmp_path), [
        Terminal('t_keep', 'Renamed', monitor_activity=True, slave_driver=True),
        Terminal('t_missing', 'Ended', monitor_activity=True, slave_driver=True),
        Terminal('t_foreign', 'Unowned', monitor_activity=True, slave_driver=True),
    ])])], outside_layout=[OutsideTerminal(Terminal('t_forged', 'Forged'), 'p_forged', 'Forged')],
                      selected_project_id='p_new')
    path = tmp_path / 'external.json'
    path.write_bytes(snapshot_workspace(target, {'p_new': [('terminal', 't_keep'), ('file', '/missing/readme')]}))
    def persist(state):
        trace.append('persist')
        save_config(config, state)
    def install(document):
        assert load_config(config).groups[0].id == document.layout.groups[0].id
        trace.append('install')
        store.replace_layout(document.layout)
    controller = SessionFilesController(store, workspace, viewers, config_path=lambda: config,
        window=lambda: window, closing=lambda: False, begin=store.claim_operation,
        submit_file=lambda *_args: None, inspect_sessions=lambda: Discovery(False, {}, complete=False),
        state_tabs=lambda: {}, persist=persist, install=install, notice=notices.append)
    monkeypatch.setattr(module, 'wait_for_startup_work', lambda _submit, action: action())
    monkeypatch.setattr(module.dialogs, 'ask_session_path', lambda *_args, **_kwargs: str(path))
    monkeypatch.setattr(module.dialogs, 'confirm', lambda *_args: True)
    monkeypatch.setattr(module.dialogs, 'show_error', lambda *_args: errors.append(_args))
    return controller, store, path, config, trace, notices, errors, window


def test_load_persists_ownership_before_reset_and_disables_imported_input(tmp_path, monkeypatch):
    controller, store, path, config, trace, notices, errors, window = fixture_controller(tmp_path, monkeypatch)
    controller._inspect_sessions = lambda: Discovery(False, {}, complete=True)
    assert controller.request_load()
    assert trace == ['dirty', 'persist', 'reset', 'pending', 'install']
    assert store.layout.selected_project_id == 'p_new'
    assert [entry.terminal.id for entry in store.layout.outside_layout] == []  # Fresh absence permits pruning.
    assert all(not terminal.monitor_activity and not terminal.slave_driver
               for terminal in store.layout.groups[0].projects[0].terminals)
    assert str(path) in notices[-1] and not errors and window.sensitive and store.operation is None
    assert load_config(config).groups[0].id == 'g_new'


def test_unknown_sessions_remain_outside_and_file_records_never_grant_ownership(tmp_path, monkeypatch):
    controller, store, _path, _config, trace, notices, errors, _window = fixture_controller(tmp_path, monkeypatch)
    owned = store.layout.groups[0].projects[0].terminals[0]
    owned.monitor_activity = owned.slave_driver = True
    assert controller.request_load()
    loaded = store.layout.groups[0].projects[0].terminals
    assert [terminal.id for terminal in loaded] == ['t_keep']
    assert loaded[0].monitor_activity and loaded[0].slave_driver
    assert [entry.terminal.id for entry in store.layout.outside_layout] == ['t_omit']
    assert '2 saved terminal entries' in notices[-1] and not errors and 'install' in trace


@pytest.mark.parametrize('failure', ['chooser', 'confirm', 'dirty', 'invalid', 'write', 'late', 'capacity'])
def test_cancel_failure_and_stale_results_leave_workspace_untouched(tmp_path, monkeypatch, failure):
    controller, store, path, config, trace, _notices, errors, window = fixture_controller(tmp_path, monkeypatch)
    previous, previous_bytes = store.layout, config.read_bytes()
    if failure == 'chooser':
        monkeypatch.setattr(module.dialogs, 'ask_session_path', lambda *_args, **_kwargs: None)
    elif failure == 'confirm':
        monkeypatch.setattr(module.dialogs, 'confirm', lambda *_args: False)
    elif failure == 'dirty':
        controller.viewers.confirm_dirty = lambda: False
    elif failure == 'invalid':
        path.write_bytes(b'unsupported')
    elif failure == 'write':
        def fail(_state):
            raise ConfigError(config, 'disk full')
        controller._persist = fail
    elif failure == 'capacity':
        store.layout.groups[0].projects[0].terminals.extend(
            Terminal(f't_extra{index}', str(index)) for index in range(257))
    else:
        def late():
            store.bump_generation()
            return None
        controller._inspect_sessions = late
    assert not controller.request_load()
    assert store.layout is previous and config.read_bytes() == previous_bytes
    assert 'reset' not in trace and 'install' not in trace and window.sensitive and store.operation is None
    assert bool(errors) == (failure in {'invalid', 'write', 'capacity'})


def test_save_cancelled_overwrite_preserves_file_and_freezes_snapshot(tmp_path, monkeypatch):
    controller, store, path, _config, _trace, notices, errors, _window = fixture_controller(tmp_path, monkeypatch)
    original = path.read_bytes()
    monkeypatch.setattr(module.dialogs, 'confirm', lambda *_args: False)
    assert not controller.request_save() and path.read_bytes() == original
    monkeypatch.setattr(module.dialogs, 'confirm', lambda *_args: True)
    captured = snapshot_workspace(store.layout, {})
    calls = []
    def mutate_between_workers(_submit, action):
        result = action()
        calls.append(None)
        if len(calls) == 1:
            store.layout.groups[0].name = 'Later'
        return result
    monkeypatch.setattr(module, 'wait_for_startup_work', mutate_between_workers)
    assert controller.request_save() and path.read_bytes() == captured
    assert str(path) in notices[-1] and not errors


def test_native_chooser_defaults_home_then_remembers_chosen_folder(tmp_path, monkeypatch):
    controller, _store, path, _config, _trace, _notices, _errors, _window = fixture_controller(tmp_path, monkeypatch)
    choices = []
    def choose(_parent, **kwargs):
        choices.append(kwargs)
        return str(path)
    monkeypatch.setattr(module.dialogs, 'ask_session_path', choose)
    assert controller.request_save() and controller.request_save()
    assert choices == [{'save': True, 'folder': str(module.Path.home())},
                       {'save': True, 'folder': str(tmp_path)}]


@pytest.mark.parametrize('filename', ['config.json', 'tmux.json'])
def test_active_settings_cannot_be_selected_as_a_session_file(tmp_path, monkeypatch, filename):
    controller, store, _path, config, trace, _notices, errors, _window = fixture_controller(tmp_path, monkeypatch)
    before = config.read_bytes()
    monkeypatch.setattr(module.dialogs, 'ask_session_path', lambda *_args, **_kwargs: str(config.with_name(filename)))
    assert not controller.request_save() and not controller.request_load()
    assert config.read_bytes() == before and not trace and len(errors) == 2
    assert store.operation is None


def test_busy_lifecycle_and_close_during_discovery_cannot_install(tmp_path, monkeypatch):
    controller, store, _path, config, trace, notices, errors, window = fixture_controller(tmp_path, monkeypatch)
    before = config.read_bytes()
    assert store.claim_operation('creating a terminal')
    assert not controller.request_load() and store.operation == 'creating a terminal'
    assert not trace and window.sensitive
    store.release_operation()
    closed = [False]
    controller._closing = lambda: closed[0]
    def close_during_discovery():
        closed[0] = True
        return Discovery(False, {})
    controller._inspect_sessions = close_during_discovery
    assert not controller.request_load()
    assert trace == ['dirty'] and config.read_bytes() == before and not notices and not errors
