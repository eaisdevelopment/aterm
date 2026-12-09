"""WM-07 recovery retention, stale work and failures preserve valid metadata."""

import hashlib
import errno
import os
from pathlib import Path
import stat
import threading

import pytest

from aterm import workspace_backups as backups
from aterm.config import load_config, save_config
from aterm.model import AppState, Group
from aterm.workspace_backups import WorkspaceHistory
from aterm.workspace_document import decode_workspace, snapshot_workspace


def snapshot(name):
    return snapshot_workspace(AppState([Group('g_one', name)]), {})


def test_new_history_is_empty_and_does_not_create_a_directory(tmp_path):
    history = WorkspaceHistory(tmp_path / 'config.json')
    assert history.inspect().latest is None
    assert not history.path.exists()


@pytest.mark.parametrize('linked_component', ['config-directory', 'xdg-ancestor'])
def test_history_keeps_supported_configuration_directory_links(tmp_path, linked_component):
    real = tmp_path / 'real'
    real.mkdir(mode=0o700)
    link = tmp_path / 'linked'
    link.symlink_to(real, target_is_directory=True)
    config_directory = link
    if linked_component == 'xdg-ancestor':
        (real / 'aterm').mkdir(mode=0o700)
        config_directory /= 'aterm'
    config = config_directory / 'config.json'
    layout = AppState([Group('g_one', 'Accepted')])
    save_config(config, layout)
    assert load_config(config).groups[0].name == 'Accepted'

    history = WorkspaceHistory(config)
    payload = snapshot('Accepted')
    point = history.record(1, payload)
    assert point.read_bytes() == history.inspect().latest == payload
    assert point.resolve().parent == config_directory.resolve() / 'recovery'
    assert link.is_symlink()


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
    history.path.chmod(0o755)
    assert stat.S_IMODE(history.path.stat().st_mode) == 0o755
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


@pytest.mark.parametrize('racing_entry', ['file', 'symlink'])
def test_point_appearing_after_last_check_is_preserved(tmp_path, monkeypatch, racing_entry):
    """A name appearing after validation must still win against publication."""
    history = WorkspaceHistory(tmp_path / 'config.json')
    previous = history.record(1, snapshot('previous'))
    previous_bytes = previous.read_bytes()
    outside = tmp_path / 'outside-preserve'
    outside.write_bytes(b'outside unchanged')
    published_name = []
    write = backups.write_atomic

    def race_after_check(path, payload, **kwargs):
        check = kwargs['before_replace']

        def checked_then_raced():
            check()
            destination = Path(path)
            published_name.append(destination.name)
            if racing_entry == 'symlink':
                destination.symlink_to(outside)
            else:
                with destination.open('xb') as stream:
                    stream.write(b'future metadata must survive')
                destination.chmod(0o600)

        return write(path, payload, **{**kwargs, 'before_replace': checked_then_raced})

    monkeypatch.setattr(backups, 'write_atomic', race_after_check)
    with pytest.raises(FileExistsError):
        history.record(2, snapshot('new point'))
    assert len(published_name) == 1
    raced = history.path / published_name[0]
    if racing_entry == 'symlink':
        assert raced.is_symlink()
    else:
        assert raced.read_bytes() == b'future metadata must survive'
    assert outside.read_bytes() == b'outside unchanged'
    assert previous.read_bytes() == previous_bytes
    assert history.inspect().latest == previous_bytes
    assert sorted(p.name for p in history.path.iterdir()) == sorted([previous.name, raced.name])


def test_first_point_syncs_the_parent_entry_before_publication(tmp_path, monkeypatch):
    """A successful first backup must make the recovery directory reachable after a crash."""
    history = WorkspaceHistory(tmp_path / 'config.json')
    parent = tmp_path.stat()
    synced = []
    real_fsync = os.fsync

    def record_sync(descriptor):
        info = os.fstat(descriptor)
        if stat.S_ISDIR(info.st_mode):
            synced.append((info.st_dev, info.st_ino))
        return real_fsync(descriptor)

    monkeypatch.setattr(backups.os, 'fsync', record_sync)
    point = history.record(1, snapshot('first'))
    child = history.path.stat()
    assert point.is_file()
    assert synced[0] == (parent.st_dev, parent.st_ino)
    assert (child.st_dev, child.st_ino) in synced[1:]


def test_parent_sync_failure_never_reports_a_durable_point(tmp_path, monkeypatch):
    history = WorkspaceHistory(tmp_path / 'config.json')
    parent = tmp_path.stat()
    real_fsync = os.fsync

    def refuse_parent(descriptor):
        info = os.fstat(descriptor)
        if (info.st_dev, info.st_ino) == (parent.st_dev, parent.st_ino):
            raise OSError(errno.EIO, 'injected parent directory sync failure')
        return real_fsync(descriptor)

    monkeypatch.setattr(backups.os, 'fsync', refuse_parent)
    for sequence in (1, 2):
        with pytest.raises(OSError, match='parent directory sync failure'):
            history.record(sequence, snapshot('not durable'))
        assert history.inspect().latest is None
        assert list(history.path.iterdir()) == []
