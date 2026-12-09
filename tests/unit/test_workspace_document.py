"""WM-07/08 metadata snapshots are immutable, bounded and inert until installed."""

import json
import os

import pytest

from aterm import workspace_document as documents
from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal
from aterm.workspace_document import (
    WorkspaceDocumentError, decode_workspace, read_workspace_file, snapshot_workspace,
)


def workspace():
    terminal = Terminal('t_one', 'First', monitor_activity=True, marked=True)
    project = Project('p_one', 'Ω project', '/project', [terminal])
    hidden = OutsideTerminal(Terminal('t_hidden', 'Hidden'), 'p_old', 'Previous')
    state = AppState([Group('g_one', 'Work', [project])], outside_layout=[hidden],
                     selected_project_id='p_one', project_order='manual')
    tabs = {'p_one': [('terminal', 't_one'), ('file', '/project/readme.txt')]}
    return state, tabs


def test_snapshot_freezes_order_selection_and_metadata_without_reading_file_contents(tmp_path):
    state, tabs = workspace()
    secret = tmp_path / 'unsaved-source.txt'
    secret.write_bytes(b'private file contents must not be copied')
    tabs['p_one'].append(('file', str(secret)))
    state.runtime_only = 'runtime data must not be copied'
    payload = snapshot_workspace(state, tabs)
    assert b'private file contents' not in payload and b'runtime data' not in payload
    assert payload == snapshot_workspace(state, tabs)
    state.groups[0].projects[0].rename('Changed later')
    tabs['p_one'].clear()
    loaded = decode_workspace(payload)
    assert loaded.layout.groups[0].projects[0].name == 'Ω project'
    assert loaded.layout.selected_project_id == 'p_one'
    assert loaded.layout.project_order == 'manual'
    assert loaded.layout.outside_layout[0].terminal.id == 't_hidden'
    assert loaded.layout.groups[0].projects[0].terminals[0].marked
    assert loaded.tabs['p_one'] == [('terminal', 't_one'), ('file', '/project/readme.txt'), ('file', str(secret))]
    loaded.layout.groups.clear()
    assert decode_workspace(payload).layout.groups  # Each decode is independent.


@pytest.mark.parametrize('change', [
    lambda d: d.update(version=True),
    lambda d: d.update(version=2),
    lambda d: d.update(credentials='unsupported'),
    lambda d: d.update(selected_project_id='p_missing'),
    lambda d: d['configuration'].update(version=999),
    lambda d: d['configuration'].update(unrecognized='preserve by refusal'),
    lambda d: d.update(workspace={'p_missing': []}),
    lambda d: d.update(workspace={'p_one': [['terminal', 't_hidden']]}),
    lambda d: d.update(workspace={'p_one': [['file', 'relative/path']]}),
    lambda d: d.update(workspace={'p_one': [['command', 'sleep 5']]}),
    lambda d: d.update(workspace={'p_one': [['file', '/bad\x00path']]}),
    lambda d: d.update(workspace={'p_one': [['terminal', 't_one'], ['terminal', 't_one']]}),
])
def test_invalid_or_future_metadata_is_refused_without_changing_original_bytes(tmp_path, change):
    state, tabs = workspace()
    data = json.loads(snapshot_workspace(state, tabs))
    change(data)
    payload = json.dumps(data).encode()
    path = tmp_path / 'session.json'
    path.write_bytes(payload)
    with pytest.raises(WorkspaceDocumentError):
        read_workspace_file(path)
    assert path.read_bytes() == payload
    assert state.groups[0].projects[0].name == 'Ω project'


@pytest.mark.parametrize('payload', [b'\xff', b'not json', b'[]', b'{"version":1,"version":1}', b'['*1200])
def test_malformed_and_duplicate_fields_are_refused(payload):
    with pytest.raises(WorkspaceDocumentError):
        decode_workspace(payload)


def test_reads_are_bounded_and_reject_links_and_special_files(tmp_path, monkeypatch):
    state, tabs = workspace()
    path = tmp_path / 'session.json'
    payload = snapshot_workspace(state, tabs)
    path.write_bytes(payload)
    assert read_workspace_file(path) == payload
    link = tmp_path / 'link'
    link.symlink_to(path)
    with pytest.raises(OSError):
        read_workspace_file(link)
    fifo = tmp_path / 'fifo'
    os.mkfifo(fifo)
    with pytest.raises(WorkspaceDocumentError):
        read_workspace_file(fifo)
    monkeypatch.setattr(documents, 'MAX_DOCUMENT_BYTES', len(payload)-1)
    with pytest.raises(WorkspaceDocumentError):
        read_workspace_file(path)
    with pytest.raises(WorkspaceDocumentError):
        decode_workspace(payload)


def test_regular_file_short_reads_are_assembled(tmp_path, monkeypatch):
    state, tabs = workspace()
    payload = snapshot_workspace(state, tabs)
    path = tmp_path / 'session.json'
    path.write_bytes(payload)
    read = os.read
    monkeypatch.setattr(documents.os, 'read', lambda fd, size: read(fd, min(size, 17)))
    assert read_workspace_file(path) == payload


def test_file_changed_during_read_is_refused(tmp_path, monkeypatch):
    state, tabs = workspace()
    path = tmp_path / 'session.json'
    path.write_bytes(snapshot_workspace(state, tabs))
    read = os.read
    def change_during_read(fd, size):
        chunk = read(fd, size)
        info = path.stat()
        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns + 1000000))
        return chunk
    monkeypatch.setattr(documents.os, 'read', change_during_read)
    with pytest.raises(WorkspaceDocumentError, match='changed while reading'):
        read_workspace_file(path)
