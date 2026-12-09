"""WM-07 recovery retention, stale work and failures preserve valid metadata."""

import hashlib
import threading

import pytest

from aterm import workspace_backups as backups
from aterm.model import AppState, Group
from aterm.workspace_backups import WorkspaceHistory
from aterm.workspace_document import decode_workspace, snapshot_workspace


def snapshot(name):
    return snapshot_workspace(AppState([Group('g_one', name)]), {})


def test_new_history_is_empty_and_does_not_create_a_directory(tmp_path):
    history = WorkspaceHistory(tmp_path / 'config.json')
    assert history.inspect().latest is None
    assert not history.path.exists()


def test_retains_latest_thirty_distinct_states_and_revisiting_old_state_becomes_latest(tmp_path):
    history = WorkspaceHistory(tmp_path / 'config.json')
    for sequence in range(1, 36):
        saved = history.record(sequence, snapshot(str(sequence)))
        assert saved.stat().st_mode & 0o777 == 0o600
    scan = history.inspect()
    assert len(scan.points) == 30 and not scan.problems
    assert decode_workspace(scan.latest).layout.groups[0].name == '35'
    assert len(list(history.path.iterdir())) == 30
    before = history.record(36, snapshot('35'))
    assert before.name == scan.points[0].name and len(list(history.path.iterdir())) == 30
    history.record(37, snapshot('10'))
    after = history.inspect()
    assert len(after.points) == 30 and len(list(history.path.iterdir())) == 30
    assert decode_workspace(after.latest).layout.groups[0].name == '10'
    assert len({p.digest for p in after.points}) == 30


def test_delayed_old_requests_cannot_replace_a_newer_durable_point(tmp_path):
    history = WorkspaceHistory(tmp_path / 'config.json')
    history.record(2, snapshot('new'))
    before = history.inspect()
    assert history.record(1, snapshot('old')) is None
    assert history.record(2, snapshot('duplicate sequence')) is None
    assert history.inspect() == before


def test_failed_write_preserves_the_complete_previous_history(tmp_path, monkeypatch):
    history = WorkspaceHistory(tmp_path / 'config.json')
    for sequence in range(1, 31):
        history.record(sequence, snapshot(str(sequence)))
    before = {p.name: p.read_bytes() for p in history.path.iterdir()}
    def fail(*_args, **_kwargs):
        raise OSError('injected disk failure')
    monkeypatch.setattr(backups, 'write_atomic', fail)
    with pytest.raises(OSError, match='disk failure'):
        history.record(31, snapshot('not saved'))
    assert {p.name: p.read_bytes() for p in history.path.iterdir()} == before
    assert decode_workspace(history.inspect().latest).layout.groups[0].name == '30'


def test_corrupt_and_symlinked_points_are_preserved_without_traversal(tmp_path):
    history = WorkspaceHistory(tmp_path / 'config.json')
    history.record(1, snapshot('valid'))
    corrupt = history.path / ('workspace-99999999999999999998-' + '0'*64 + '.json')
    corrupt.write_bytes(b'not a session file')
    corrupt.chmod(0o600)
    outside = tmp_path / 'outside'
    outside.write_bytes(snapshot('outside'))
    digest = hashlib.sha256(outside.read_bytes()).hexdigest()
    link = history.path / f'workspace-99999999999999999999-{digest}.json'
    link.symlink_to(outside)
    scan = history.inspect()
    assert len(scan.problems) == 2 and len(scan.points) == 1
    assert decode_workspace(scan.latest).layout.groups[0].name == 'valid'
    assert link.is_symlink() and corrupt.read_bytes() == b'not a session file'
    assert decode_workspace(outside.read_bytes()).layout.groups[0].name == 'outside'
    history.record(2, snapshot('new valid'))
    assert decode_workspace(history.inspect().latest).layout.groups[0].name == 'new valid'
    assert link.is_symlink() and corrupt.read_bytes() == b'not a session file'


def test_history_refuses_symlinked_or_shared_directory(tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir(mode=0o700)
    history = WorkspaceHistory(tmp_path / 'config.json')
    history.path.symlink_to(outside, target_is_directory=True)
    with pytest.raises(OSError):
        history.record(1, snapshot('refused'))
    assert list(outside.iterdir()) == []
    history.path.unlink()
    history.path.mkdir(mode=0o755)
    with pytest.raises(PermissionError):
        history.record(2, snapshot('refused'))


def test_concurrent_worker_completion_keeps_the_highest_sequence(tmp_path):
    history = WorkspaceHistory(tmp_path / 'config.json')
    errors = []
    def run(sequence):
        try:
            history.record(sequence, snapshot(str(sequence)))
        except BaseException as exc:
            errors.append(exc)
    workers = [threading.Thread(target=run, args=(sequence,)) for sequence in range(1, 9)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=3)
    assert not errors and all(not worker.is_alive() for worker in workers)
    assert decode_workspace(history.inspect().latest).layout.groups[0].name == '8'


def test_clock_rollback_still_records_newest_accepted_state_last(tmp_path, monkeypatch):
    history = WorkspaceHistory(tmp_path / 'config.json')
    history.record(1, snapshot('first'))
    first = history.inspect().points[0]
    monkeypatch.setattr(backups.time, 'time_ns', lambda: 1)
    history.record(2, snapshot('second'))
    scan = history.inspect()
    assert scan.points[0].clock > first.clock
    assert decode_workspace(scan.latest).layout.groups[0].name == 'second'


def test_history_scan_has_a_directory_entry_bound(tmp_path, monkeypatch):
    history = WorkspaceHistory(tmp_path / 'config.json')
    history.record(1, snapshot('first'))
    (history.path / 'unrecognized-preserve').write_bytes(b'keep')
    monkeypatch.setattr(backups, 'MAX_HISTORY_ENTRIES', 1)
    with pytest.raises(ValueError, match='Too many entries'):
        history.record(2, snapshot('second'))
    assert (history.path / 'unrecognized-preserve').read_bytes() == b'keep'


def test_retention_preserves_a_point_changed_after_inspection(tmp_path, monkeypatch):
    history = WorkspaceHistory(tmp_path / 'config.json')
    old = history.record(1, snapshot('first'))
    monkeypatch.setattr(backups, 'MAX_RECOVERY_POINTS', 1)
    write = backups.write_atomic
    def change_old_after_write(*args, **kwargs):
        write(*args, **kwargs)
        old.write_bytes(b'unknown future metadata')
    monkeypatch.setattr(backups, 'write_atomic', change_old_after_write)
    with pytest.raises(ValueError):
        history.record(2, snapshot('second'))
    assert old.read_bytes() == b'unknown future metadata'
    assert decode_workspace(history.inspect().latest).layout.groups[0].name == 'second'
    assert history.record(1, snapshot('late old request')) is None


def test_new_point_never_overwrites_an_unrecognized_existing_file(tmp_path, monkeypatch):
    history = WorkspaceHistory(tmp_path / 'config.json')
    history.path.mkdir(mode=0o700)
    payload = snapshot('candidate')
    digest = hashlib.sha256(payload).hexdigest()
    clock = 1234567890
    path = history.path / f'workspace-{clock:020d}-{digest}.json'
    path.write_bytes(b'future metadata must survive')
    path.chmod(0o600)
    monkeypatch.setattr(backups.time, 'time_ns', lambda: clock)
    with pytest.raises(FileExistsError):
        history.record(1, payload)
    assert path.read_bytes() == b'future metadata must survive'
    assert list(history.path.iterdir()) == [path]
