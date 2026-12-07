"""Pure guard-acceptance validation; never create a service or child process."""

import importlib.util
import json
import os
import socket
from types import SimpleNamespace
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / 'acceptance/test_guard_live.py'
UNIT = 'aterm-test-' + 'a' * 32 + '.service'
GROUP = '/user.slice/user-12345.slice/user@12345.service/aterm-tests.slice/' + UNIT
ORIGIN = '/system.slice/fixture-controller.service'


def forbidden(*args, **kwargs):
    pytest.fail('pure validation must never execute a process or manager')


@pytest.fixture
def module(monkeypatch):
    spec = importlib.util.spec_from_file_location('guard_live_validation', SOURCE)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    monkeypatch.setattr(value.subprocess, 'run', forbidden)
    monkeypatch.setattr(value.subprocess, 'Popen', forbidden)
    return value


def evidence():
    kernel = {'memory.max': 128 * 1024**2, 'pids.max': 32, 'memory.swap.max': 0, 'memory.oom.group': 1}
    proof = {'version': 1, 'unit': UNIT, 'cgroup': GROUP, 'invocation_id': 'b' * 32,
             'kernel_limits': {name: kernel[name] for name in ('memory.max', 'pids.max')}}
    properties = {'Id': UNIT, 'ControlGroup': GROUP, 'Slice': 'aterm-tests.slice', 'Transient': 'yes',
                  'InvocationID': 'b' * 32, 'Type': 'exec', 'Restart': 'no', 'RuntimeMaxUSec': '12s',
                  'TimeoutStopUSec': '3s', 'KillMode': 'control-group', 'OOMPolicy': 'kill', 'SendSIGKILL': 'yes'}
    return proof, properties, kernel


def test_exact_limits_and_independent_placement_are_admitted(module):
    proof, properties, kernel = evidence()
    module.verify_limits(proof, properties, kernel, origin=ORIGIN, seconds=12)


@pytest.mark.parametrize('actual,origin', [(ORIGIN, ORIGIN), (GROUP, '/'),
    (GROUP, GROUP.rsplit('/', 1)[0]), (GROUP, GROUP + '/child'),
    ('/system.slice/tmux-spawn-1.scope/aterm-tests.slice/' + UNIT, ORIGIN),
    ('/user.slice/aterm-tests.slice/../' + UNIT, ORIGIN),
    ('/user.slice/other.slice/' + UNIT, ORIGIN)])
def test_shared_nested_or_terminal_placement_is_refused(module, actual, origin):
    with pytest.raises(ValueError):
        module.verify_placement(actual, origin, UNIT)


@pytest.mark.parametrize('field,value', [('memory.max', 'max'), ('memory.max', 256 * 1024**2),
    ('pids.max', 64), ('memory.swap.max', 1), ('memory.oom.group', 0)])
def test_actual_kernel_limit_mismatch_refuses(module, field, value):
    proof, properties, kernel = evidence()
    kernel[field] = value
    with pytest.raises(ValueError):
        module.verify_limits(proof, properties, kernel, origin=ORIGIN, seconds=12)


@pytest.mark.parametrize('field,value', [('RuntimeMaxUSec', 'infinity'), ('RuntimeMaxUSec', '13s'),
    ('TimeoutStopUSec', '4s'), ('KillMode', 'process'), ('OOMPolicy', 'continue'),
    ('SendSIGKILL', 'no'), ('Restart', 'always'), ('Transient', 'no'), ('ControlGroup', ORIGIN),
    ('InvocationID', 'c' * 32), ('Id', 'unrelated.service')])
def test_manager_policy_or_identity_mismatch_refuses(module, field, value):
    proof, properties, kernel = evidence()
    properties[field] = value
    with pytest.raises(ValueError):
        module.verify_limits(proof, properties, kernel, origin=ORIGIN, seconds=12)


@pytest.mark.parametrize('value,expected', [('3000000', 3000000), ('3s', 3000000), ('1min 2.5s', 62500000)])
def test_finite_manager_timespans(module, value, expected):
    assert module.duration_usec(value) == expected


@pytest.mark.parametrize('value', ['infinity', '', '-1s', '3 seconds', '0.0000001s'])
def test_unknown_timespans_are_not_guessed(module, value):
    with pytest.raises(ValueError):
        module.duration_usec(value)


def test_failure_preservation_and_deadline_evidence_remain_strict(module):
    base = {'version': 1, 'unit': UNIT, 'cleanup_verified': True, 'interrupted': None,
            'workload_returncode': 7, 'deadline_exceeded': False, 'unit_evidence': {'Result': 'exit-code'}}
    module.verify_result('failure', 7, base)
    with pytest.raises(ValueError):
        module.verify_result('failure', 1, base)
    deadline = {**base, 'workload_returncode': None, 'unit_evidence': {'Result': 'timeout'}}
    module.verify_result('deadline', 1, deadline)
    with pytest.raises(ValueError):
        module.verify_result('deadline', 0, deadline)
    with pytest.raises(ValueError):
        module.verify_result('deadline', 1, {**deadline, 'cleanup_verified': False})
    with pytest.raises(ValueError):
        module.verify_result('deadline', 1, {**deadline, 'unit_evidence': None})


def test_summary_requires_one_exact_generated_unit(module):
    record = {'version': 1, 'unit': UNIT, 'cleanup_verified': True}
    raw = json.dumps(record).encode() + b'\n'
    assert module.parse_summary(b'Running fixture unit\n' + raw) == record
    for invalid in (b'', raw + raw, b'x' * 65537,
                    json.dumps({**record, 'unit': '*.service'}).encode()):
        with pytest.raises(ValueError):
            module.parse_summary(invalid)


def test_container_guard_refuses_wrong_uid_before_metadata_or_processes(module, monkeypatch):
    monkeypatch.setattr(module.os, 'getuid', lambda: 1000)
    monkeypatch.setattr(module, '_read', forbidden)
    with pytest.raises(ValueError):
        module.fixture_guard()


def test_container_guard_requires_all_private_fixture_proofs(module, monkeypatch, tmp_path):
    uid = os.getuid()
    if uid == 0:
        pytest.skip('positive ordinary-user private fixture')
    monkeypatch.setattr(module, 'UID', uid)
    home, runtime = tmp_path / 'home', tmp_path / 'run' / str(uid)
    home.mkdir(mode=0o700)
    runtime.mkdir(parents=True, mode=0o700)
    monkeypatch.setattr(module, 'FIXTURE_HOME', home)
    monkeypatch.setattr(module, 'RUN_USER', runtime.parent)
    monkeypatch.setenv('HOME', str(home))
    monkeypatch.setenv('ATERM_GUARD_LIVE_FIXTURE', '1')
    def proof(path, *args, **kwargs):
        return b'systemd\n' if path.name == 'comm' else b'docker\n' if path.name == 'container' else b''
    monkeypatch.setattr(module, '_read', proof)
    with socket.socket(socket.AF_UNIX) as bus:
        bus.bind(str(runtime / 'bus'))
        assert module.fixture_guard() == home
        home.chmod(0o755)
        with pytest.raises(ValueError):
            module.fixture_guard()
        home.chmod(0o700)
        monkeypatch.setenv('ATERM_GUARD_LIVE_FIXTURE', '0')
        with pytest.raises(ValueError):
            module.fixture_guard()


def test_incident_invocation_is_explicit_and_evidence_paths_do_not_clobber(module, monkeypatch, tmp_path):
    monkeypatch.setattr(module, 'UID', os.getuid())
    root = tmp_path / 'evidence'
    root.mkdir(mode=0o700)
    path = root / 'known.json'
    module._write(path, {'pid': 123, 'unit': UNIT})
    before = path.read_bytes()
    with pytest.raises(FileExistsError):
        module._write(path, {'replacement': True})
    assert path.read_bytes() == before
    assert path.stat().st_mode & 0o777 == 0o600
    assert list(root.glob('.guard-live-*')) == []
    text = SOURCE.read_text()
    assert "'--pid', str(info['pid']), '--unit', unit" in text
    assert '/cmdline' not in text and '/environ' not in text
    assert 'journalctl' not in text and 'list-units' not in text


@pytest.mark.parametrize('correlation', ['same current unit cgroup; historical linkage unknown', 'unknown'])
def test_incident_result_requires_exact_current_fixture_correlation(module, monkeypatch, tmp_path, correlation):
    info = {'pid': 123, 'start_ticks': 456, 'cgroup': GROUP, 'proof': {'unit': UNIT}}
    value = {'pane_attribution': 'unknown', 'historical_oom_victim': 'unknown',
             'pid_unit_relation': correlation,
             'process': {'pid': 123, 'start_ticks': 456, 'cgroup': GROUP},
             'unit': {'unit': UNIT, 'state': 'observed', 'properties': {'ControlGroup': GROUP}}}
    calls = []
    def query(arguments, **options):
        calls.append(arguments)
        return SimpleNamespace(returncode=0, stdout=json.dumps(value).encode())
    monkeypatch.setattr(module.subprocess, 'run', query)
    monkeypatch.setattr(module, '_write', lambda path, record: None)
    if correlation == 'unknown':
        with pytest.raises(ValueError):
            module._incident(tmp_path, info)
    else:
        module._incident(tmp_path, info)
    assert calls[0][-4:] == ['--pid', '123', '--unit', UNIT]
