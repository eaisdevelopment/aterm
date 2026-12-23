"""Chosen-path exports publish complete private metadata and preserve racing/unknown files."""

import json
import os

import pytest

from aterm import session_files
from aterm.atomicfile import write_atomic
from aterm.model import AppState, Group
from aterm.session_files import inspect_destination, save_session_file
from aterm.workspace_document import WorkspaceDocumentError, decode_workspace, snapshot_workspace


def metadata(name='First'):
    return snapshot_workspace(AppState([Group('g_one', name)]), {})


def test_new_file_is_complete_private_and_explicitly_replaced(tmp_path):
    path = tmp_path / 'chosen session.json'
    destination = inspect_destination(path)
    assert destination.original is None and not path.exists()
    assert save_session_file(destination, metadata()) == path
    assert path.read_bytes() == metadata() and path.stat().st_mode & 0o777 == 0o600
    assert list(tmp_path.iterdir()) == [path]
    destination = inspect_destination(path)
    with pytest.raises(WorkspaceDocumentError, match='confirmation'):
        save_session_file(destination, metadata('Second'))
    assert path.read_bytes() == metadata()
    save_session_file(destination, metadata('Second'), replace=True)
    assert decode_workspace(path.read_bytes()).layout.groups[0].name == 'Second'
    assert path.stat().st_mode & 0o777 == 0o600 and list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize('kind', ['invalid', 'future', 'unknown', 'link', 'directory', 'fifo'])
def test_unknown_or_nonregular_destinations_are_preserved(tmp_path, kind):
    path = tmp_path / 'existing.json'
    if kind in ('invalid', 'future', 'unknown'):
        data = json.loads(metadata())
        if kind == 'future':
            data['version'] = 999
        elif kind == 'unknown':
            data['unsupported'] = True
        path.write_bytes(b'unknown bytes' if kind == 'invalid' else json.dumps(data).encode())
    elif kind == 'directory':
        path.mkdir()
    elif kind == 'fifo':
        os.mkfifo(path)
    else:
        other = tmp_path / 'other.json'
        other.write_bytes(metadata())
        path.symlink_to(other)
    if kind in ('invalid', 'future', 'unknown'):
        # Make a read's ordinary atime update deterministic on relatime mounts.
        os.utime(path, ns=(1, path.stat().st_mtime_ns))
    before = path.lstat()
    with pytest.raises((WorkspaceDocumentError, OSError)):
        inspect_destination(path)
    after = path.lstat()
    # Inspection may update read access time. Identity, permissions, ownership,
    # link count, size, modification/change times and original bytes must stay.
    assert after[:7] == before[:7]
    assert (after.st_mtime_ns, after.st_ctime_ns) == (before.st_mtime_ns, before.st_ctime_ns)
    if kind in ('invalid', 'future', 'unknown'):
        assert path.read_bytes() == (b'unknown bytes' if kind == 'invalid' else json.dumps(data).encode())


@pytest.mark.parametrize('existing', [True, False])
def test_changed_target_after_confirmation_is_not_replaced(tmp_path, monkeypatch, existing):
    path = tmp_path / 'chosen.json'
    if existing:
        path.write_bytes(metadata())
    destination = inspect_destination(path)
    original = session_files.write_atomic
    def racing_write(target, payload, **options):
        checked = options['before_replace']
        def change_before_publish():
            path.write_bytes(b'changed elsewhere')
            checked()
        options['before_replace'] = change_before_publish
        return original(target, payload, **options)
    monkeypatch.setattr(session_files, 'write_atomic', racing_write)
    with pytest.raises(WorkspaceDocumentError, match='file changed'):
        save_session_file(destination, metadata('Second'), replace=existing)
    assert path.read_bytes() == b'changed elsewhere'
    assert list(tmp_path.iterdir()) == [path]


def test_racing_creation_cannot_be_overwritten_even_after_final_check(tmp_path):
    path = tmp_path / 'chosen.json'
    with pytest.raises(FileExistsError):
        write_atomic(path, metadata(), replace_existing=False,
                     before_replace=lambda: path.write_bytes(b'racing file'))
    assert path.read_bytes() == b'racing file' and list(tmp_path.iterdir()) == [path]


def test_directory_swap_after_selection_preserves_both_locations(tmp_path):
    folder = tmp_path / 'chosen'
    folder.mkdir()
    path = folder / 'workspace.json'
    path.write_bytes(metadata())
    destination = inspect_destination(path)
    folder.rename(tmp_path / 'old')
    folder.mkdir()
    path.write_bytes(b'unrelated')
    with pytest.raises(WorkspaceDocumentError, match='folder changed'):
        save_session_file(destination, metadata('Second'), replace=True)
    assert path.read_bytes() == b'unrelated'
    assert (tmp_path / 'old' / path.name).read_bytes() == metadata()


def test_failed_atomic_write_preserves_previous_document(tmp_path, monkeypatch):
    path = tmp_path / 'chosen.json'
    path.write_bytes(metadata())
    destination = inspect_destination(path)
    def fail(*_args, **_kwargs):
        raise OSError('disk full')
    monkeypatch.setattr(session_files, 'write_atomic', fail)
    with pytest.raises(OSError, match='disk full'):
        save_session_file(destination, metadata('Second'), replace=True)
    assert path.read_bytes() == metadata() and list(tmp_path.iterdir()) == [path]
