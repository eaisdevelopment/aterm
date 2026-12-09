"""Explicit diagnostic exports contain only the stated bounded metadata allowlist."""

from dataclasses import replace
import json

import pytest

from aterm import management_diagnostics
from aterm.management_diagnostics import diagnostic_bytes
from aterm.resource_monitor import LifecycleEvent
from test_management import inventory


def test_diagnostics_excludes_runtime_process_details_and_keeps_only_thirty_two_events():
    sample = inventory()
    sample = replace(sample, server=replace(sample.server, name='PRIVATE COMMAND', owner='PRIVATE PATH'))
    object.__setattr__(sample, 'runtime_only', 'PRIVATE TERMINAL CONTENTS')
    events = tuple(LifecycleEvent(str(index), 'Project / Build', 'detected', '%1', 'aterm_t_build')
                   for index in range(40))
    payload = diagnostic_bytes(sample, events)
    assert b'PRIVATE' not in payload
    data = json.loads(payload)
    assert data['version'] == 1 and data['complete'] and data['server']['pid'] == 12
    assert data['sessions'][0]['session_name'] == 'aterm_t_build'
    assert data['sessions'][0]['panes'][0]['history_limit'] == 10000
    assert len(data['events']) == 32 and data['events'][0]['timestamp'] == '8'


def test_unavailable_is_explicit_and_excess_export_is_refused(monkeypatch):
    data = json.loads(diagnostic_bytes(None, ()))
    assert data['server'] is None and data['present'] is None and not data['complete']
    assert data['sessions'] == []
    monkeypatch.setattr(management_diagnostics, 'MAX_DIAGNOSTIC_BYTES', 10)
    with pytest.raises(ValueError, match='export bound'):
        diagnostic_bytes(inventory(), ())
