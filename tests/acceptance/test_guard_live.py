"""Verify BACKSTAFF containment only in an ordinary-user disposable Docker fixture.

This is a manually invoked acceptance probe, not an owner-state test. It reads
only its own known processes and generated units. No process/unit discovery,
terminal/config/profile reads or allocating OOM reproduction is performed.
"""

from __future__ import annotations

import argparse
from decimal import Decimal
import json
import os
from pathlib import Path, PurePosixPath
import re
import select
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[2]
UID = 12345
FIXTURE_HOME = Path('/home/runtime/guard-live-home')
PROC = Path('/proc')
CGROUPS = Path('/sys/fs/cgroup')
DOCKER_MARKER = Path('/.dockerenv')
CONTAINER_MARKER = Path('/run/systemd/container')
RUN_USER = Path('/run/user')
UNIT = re.compile(r'aterm-test-[0-9a-f]{32}\.service\Z')
PROPERTIES = ('Id', 'ControlGroup', 'Slice', 'Transient', 'InvocationID', 'Type', 'Restart',
              'RuntimeMaxUSec', 'TimeoutStopUSec', 'KillMode', 'OOMPolicy', 'SendSIGKILL')


def _read(path: Path, maximum: int = 16384, *, owner: int | None = None,
          mode: int | None = None) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        details = os.fstat(descriptor)
        if (not stat.S_ISREG(details.st_mode) or (owner is not None and details.st_uid != owner)
                or (mode is not None and stat.S_IMODE(details.st_mode) != mode)):
            raise ValueError('unsafe fixture evidence')
        content = bytearray()
        while len(content) <= maximum:
            chunk = os.read(descriptor, min(4096, maximum + 1 - len(content)))
            if not chunk:
                break
            content.extend(chunk)
        if len(content) > maximum:
            raise ValueError('fixture evidence exceeded its bound')
        return bytes(content)
    finally:
        os.close(descriptor)


def _private(path: Path) -> None:
    details = path.lstat()
    if (not path.is_absolute() or path.resolve() != path or not stat.S_ISDIR(details.st_mode)
            or details.st_uid != UID or stat.S_IMODE(details.st_mode) != 0o700):
        raise ValueError('fixture requires canonical owned mode-0700 directories')


def fixture_guard(*, guarded: bool = False) -> Path:
    """Refuse host/root/default-HOME execution before any process or manager call."""
    if os.getuid() != UID or os.geteuid() != UID or UID == 0:
        raise ValueError('run only as the disposable UID12345 fixture user')
    _read(DOCKER_MARKER, 256, owner=0)
    if (_read(PROC / '1/comm', 64, owner=0).strip() != b'systemd'
            or _read(CONTAINER_MARKER, 64, owner=0).strip() != b'docker'):
        raise ValueError('a disposable Docker systemd fixture is required')
    home = Path(os.environ.get('HOME', ''))
    _private(home)
    if guarded:
        if (home.name != 'home' or home.parent.parent != Path('/tmp')
                or not home.parent.name.startswith('aterm-test-guard-')
                or os.environ.get('ATERM_NO_SCOPE') != '1'):
            raise ValueError('worker must use the bounded guard private home')
        _private(home.parent)
    elif (home != FIXTURE_HOME or os.environ.get('ATERM_GUARD_LIVE_FIXTURE') != '1'):
        raise ValueError('set the explicit private fixture HOME and marker')
    runtime = RUN_USER / str(UID)
    _private(runtime)
    endpoint = runtime / 'bus'
    details = endpoint.lstat()
    if endpoint.is_symlink() or not stat.S_ISSOCK(details.st_mode) or details.st_uid != UID:
        raise ValueError('the disposable user manager bus is unavailable')
    return home


def _group(value: str) -> PurePosixPath:
    if (not isinstance(value, str) or not value.startswith('/') or len(value) > 4096
            or any(ord(char) < 32 for char in value)):
        raise ValueError('invalid explicit cgroup')
    path = PurePosixPath(value)
    if str(path) != value or '..' in path.parts:
        raise ValueError('noncanonical explicit cgroup')
    return path


def verify_placement(actual: str, origin: str, unit: str) -> None:
    """Reject shared/ancestor placement, including any terminal-spawn scope."""
    group, parent = _group(actual), _group(origin)
    if (not UNIT.fullmatch(unit) or group.name != unit or group.parent.name != 'aterm-tests.slice'
            or group.is_relative_to(parent) or parent.is_relative_to(group)
            or any(re.fullmatch(r'(?:tmux|vte)-spawn-.*\.scope', part) for part in group.parts)):
        raise ValueError('workload shares the invocation or terminal cgroup')


def _identity(pid: int) -> tuple[int, str]:
    """Read only one explicitly known fixture PID's identity and cgroup."""
    if type(pid) is not int or not 0 < pid < 2**31:
        raise ValueError('invalid explicit fixture PID')
    directory = PROC / str(pid)
    if directory.lstat().st_uid != UID:
        raise ValueError('fixture PID belongs to another user')
    def ticks():
        raw = _read(directory / 'stat').decode()
        head, separator, tail = raw.rpartition(') ')
        fields = tail.split()
        if not separator or not head.startswith(f'{pid} (') or len(fields) < 20:
            raise ValueError('unverified fixture process identity')
        value = int(fields[19])
        if value <= 0:
            raise ValueError('unverified fixture process start time')
        return value
    first = ticks()
    rows = _read(directory / 'cgroup').decode().splitlines()
    if len(rows) != 1 or not rows[0].startswith('0::') or ticks() != first:
        raise ValueError('fixture requires stable process identity and cgroup v2')
    return first, str(_group(rows[0][3:]))


def _write(path: Path, value: dict) -> None:
    _private(path.parent)
    descriptor, temporary = tempfile.mkstemp(prefix='.guard-live-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(json.dumps(value, sort_keys=True).encode() + b'\n')
            stream.flush()
            os.fchmod(stream.fileno(), 0o600)
            os.fsync(stream.fileno())
        os.link(temporary, path, follow_symlinks=False)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _json(path: Path) -> dict:
    value = json.loads(_read(path, 32768, owner=UID, mode=0o600))
    if not isinstance(value, dict):
        raise ValueError('invalid fixture evidence object')
    return value


def _wait_file(path: Path, seconds: float, process=None) -> dict:
    deadline = time.monotonic() + seconds
    while not path.exists():
        if (process is not None and process.poll() is not None) or time.monotonic() >= deadline:
            raise RuntimeError('bounded fixture readiness failed')
        time.sleep(.02)
    return _json(path)


def _manager_environment() -> dict[str, str]:
    runtime = str(RUN_USER / str(UID))
    return {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'HOME': str(FIXTURE_HOME),
            'XDG_RUNTIME_DIR': runtime, 'DBUS_SESSION_BUS_ADDRESS': 'unix:path=' + runtime + '/bus',
            'PYTHONDONTWRITEBYTECODE': '1', 'ATERM_GUARD_LIVE_FIXTURE': '1'}


def _properties(unit: str) -> dict[str, str]:
    if not UNIT.fullmatch(unit):
        raise ValueError('only this generated fixture unit may be queried')
    result = subprocess.run(['/usr/bin/systemctl', '--user', 'show', '--no-pager',
                             '--property=' + ','.join(PROPERTIES), '--', unit],
                            env=_manager_environment(), capture_output=True, timeout=4)
    if result.returncode or len(result.stdout) > 16384:
        raise ValueError('exact fixture unit query failed')
    values = {}
    for line in result.stdout.decode().splitlines():
        key, separator, value = line.partition('=')
        if not separator or key not in PROPERTIES or key in values:
            raise ValueError('malformed fixture unit properties')
        values[key] = value
    return values


def duration_usec(value: str) -> int:
    """Interpret only finite manager timespans, never infinity or guesses."""
    if value.isdigit():
        return int(value)
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]{1,6})?(?:us|ms|s|min)(?: [0-9]+(?:\.[0-9]{1,6})?(?:us|ms|s|min))*', value):
        raise ValueError('unverified fixture runtime limit')
    units = {'us': 1, 'ms': 1000, 's': 1000000, 'min': 60000000}
    total = sum(Decimal(number) * units[suffix] for number, suffix in re.findall(r'([0-9]+(?:\.[0-9]{1,6})?)(us|ms|s|min)', value))
    if total != int(total):
        raise ValueError('inexact fixture runtime limit')
    return int(total)


def verify_limits(proof: dict, properties: dict, kernel: dict, *, origin: str, seconds: int) -> None:
    """Compare guard evidence independently with actual manager/kernel readings."""
    unit, group = proof['unit'], proof['cgroup']
    verify_placement(group, origin, unit)
    if (proof.get('version') != 1 or properties.get('Id') != unit
            or properties.get('ControlGroup') != group or properties.get('Slice') != 'aterm-tests.slice'
            or properties.get('Transient') != 'yes' or properties.get('Type') != 'exec'
            or properties.get('Restart') != 'no' or properties.get('KillMode') != 'control-group'
            or properties.get('OOMPolicy') != 'kill' or properties.get('SendSIGKILL') != 'yes'
            or not re.fullmatch(r'[0-9a-f]{32}', proof.get('invocation_id', ''))
            or properties.get('InvocationID') != proof['invocation_id']
            or duration_usec(properties.get('RuntimeMaxUSec', '')) != seconds * 1000000
            or duration_usec(properties.get('TimeoutStopUSec', '')) != 3 * 1000000
            or kernel != {'memory.max': 128 * 1024**2, 'pids.max': 32,
                          'memory.swap.max': 0, 'memory.oom.group': 1}
            or proof.get('kernel_limits') != {name: kernel[name] for name in ('memory.max', 'pids.max')}):
        raise ValueError('actual guard limits or stop policies do not match')


def _artifacts(path: Path) -> None:
    if path.parent != FIXTURE_HOME / 'evidence' or path.name not in ('success', 'failure', 'deadline'):
        raise ValueError('invalid fixture artifact directory')
    _private(path)


def descendant(path: Path) -> int:
    fixture_guard(guarded=True)
    _artifacts(path)
    if path.name == 'deadline':
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    start, group = _identity(os.getpid())
    _write(path / 'descendant.json', {'pid': os.getpid(), 'start_ticks': start, 'cgroup': group})
    time.sleep(60)  # The verified 8/12s service deadline is always shorter.
    return 97


def worker(path: Path, origin: str) -> int:
    home = fixture_guard(guarded=True)
    _artifacts(path)
    seconds = 8 if path.name == 'deadline' else 12
    proof = _json(home.parent / 'verified.json')
    start, group = _identity(os.getpid())
    if proof.get('cgroup') != group:
        raise ValueError('guard proof describes another cgroup')
    kernel = {name: int(_read(CGROUPS / group.removeprefix('/') / name, 64).strip())
              for name in ('memory.max', 'pids.max', 'memory.swap.max', 'memory.oom.group')}
    properties = _properties(proof['unit'])
    verify_limits(proof, properties, kernel, origin=origin, seconds=seconds)
    if path.name == 'deadline':
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    child = subprocess.Popen(['/usr/bin/python3', '-I', __file__, '--descendant', str(path)],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    child_info = _wait_file(path / 'descendant.json', 3, child)
    if _identity(child.pid) != (child_info['start_ticks'], group):
        raise ValueError('owned descendant escaped the verified service')
    _write(path / 'worker.json', {'pid': os.getpid(), 'start_ticks': start, 'cgroup': group,
                                 'child': child_info, 'proof': proof, 'kernel': kernel, 'properties': properties})
    if path.name == 'deadline':
        time.sleep(60)
        return 98
    deadline = time.monotonic() + 15
    while not (path / 'finish').exists():
        if time.monotonic() >= deadline:
            raise RuntimeError('fixture controller did not release its workload')
        time.sleep(.02)
    # Leave the cooperative descendant for the service's control-group cleanup.
    return 0 if path.name == 'success' else 7


def sentinel(path: Path) -> int:
    fixture_guard()
    if path != FIXTURE_HOME / 'evidence/sentinel.json':
        raise ValueError('invalid sentinel artifact')
    start, group = _identity(os.getpid())
    _write(path, {'pid': os.getpid(), 'start_ticks': start, 'cgroup': group})
    time.sleep(180)
    return 99


def parse_summary(stderr: bytes) -> dict:
    if len(stderr) > 65536:
        raise ValueError('guard output exceeded its fixture bound')
    matches = []
    for line in stderr.decode().splitlines():
        if line.startswith('{'):
            value = json.loads(line)
            if isinstance(value, dict) and value.get('version') == 1 and 'cleanup_verified' in value:
                matches.append(value)
    if (len(matches) != 1 or not isinstance(matches[0].get('unit'), str)
            or not UNIT.fullmatch(matches[0]['unit'])):
        raise ValueError('guard did not report one exact generated unit')
    return matches[0]


def verify_result(mode: str, code: int, summary: dict) -> None:
    if summary.get('cleanup_verified') is not True or summary.get('interrupted') is not None:
        raise ValueError('guard cleanup or controller outcome is unverified')
    if mode in ('success', 'failure'):
        expected = 0 if mode == 'success' else 7
        if code != expected or summary.get('workload_returncode') != expected or summary.get('deadline_exceeded'):
            raise ValueError('guard did not preserve the child result')
    elif mode == 'deadline':
        if (code not in (1, 124, 137, 143)
                or not (summary.get('deadline_exceeded') is True
                        or (isinstance(summary.get('unit_evidence'), dict)
                            and summary['unit_evidence'].get('Result') == 'timeout'))):
            raise ValueError('the bounded service deadline was not evidenced')
    else:
        raise ValueError('invalid fixture result case')


def _gone(descriptors: list[int]) -> None:
    deadline = time.monotonic() + 4
    while any(not select.select([descriptor], [], [], 0)[0] for descriptor in descriptors):
        if time.monotonic() >= deadline:
            raise RuntimeError('a fixture-owned guarded subprocess survived cleanup')
        time.sleep(.02)


def _incident(path: Path, info: dict) -> None:
    unit = info['proof']['unit']
    result = subprocess.run(['/usr/bin/python3', '-I', str(SOURCE / 'scripts/ops/incident_evidence.py'),
                             '--pid', str(info['pid']), '--unit', unit],
                            env=_manager_environment(), capture_output=True, timeout=6)
    if result.returncode or len(result.stdout) > 32768:
        raise ValueError('explicit fixture incident evidence failed')
    value = json.loads(result.stdout)
    if (value.get('pane_attribution') != 'unknown' or value.get('historical_oom_victim') != 'unknown'
            or value.get('process', {}).get('pid') != info['pid']
            or value.get('process', {}).get('start_ticks') != info['start_ticks']
            or value.get('process', {}).get('cgroup') != info['cgroup']
            or value.get('unit', {}).get('unit') != unit
            or value.get('unit', {}).get('state') != 'observed'
            or value.get('unit', {}).get('properties', {}).get('ControlGroup') != info['cgroup']
            or value.get('pid_unit_relation') != 'same current unit cgroup; historical linkage unknown'):
        raise ValueError('incident evidence is not bound to the known fixture process/unit')
    _write(path / 'incident.json', value)


def _exercise(path: Path, origin: str) -> dict:
    _artifacts(path)
    mode = path.name
    seconds = 8 if mode == 'deadline' else 12
    command = ['/usr/bin/python3', '-I', str(SOURCE / 'scripts/ops/test_guard.py'),
               '--memory-mib', '128', '--tasks', '32', '--seconds', str(seconds), '--',
               '/usr/bin/python3', '-I', __file__, '--worker', str(path), origin]
    stdout = os.open(path / 'guard.stdout', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    stderr = os.open(path / 'guard.stderr', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    process, descriptors = None, []
    started = time.monotonic()
    try:
        process = subprocess.Popen(command, env=_manager_environment(), cwd=SOURCE,
                                   stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr)
        info = _wait_file(path / 'worker.json', 20, process)
        verify_limits(info['proof'], info['properties'], info['kernel'], origin=origin, seconds=seconds)
        if _identity(info['pid']) != (info['start_ticks'], info['cgroup']):
            raise ValueError('workload identity changed before cleanup verification')
        for record in (info, info['child']):
            descriptor = os.pidfd_open(record['pid'])
            descriptors.append(descriptor)
            if _identity(record['pid']) != (record['start_ticks'], info['cgroup']):
                raise ValueError('known workload identity changed while acquiring pidfd')
        if mode == 'success':
            _incident(path, info)
        if mode != 'deadline':
            (path / 'finish').touch(mode=0o600)
        code = process.wait(timeout=45)
        summary = parse_summary(_read(path / 'guard.stderr', 65536, owner=UID, mode=0o600))
        if summary['unit'] != info['proof']['unit']:
            raise ValueError('guard summary is for another service')
        verify_result(mode, code, summary)
        _gone(descriptors)
        events = CGROUPS / info['cgroup'].removeprefix('/') / 'cgroup.events'
        if events.exists() and 'populated 1' in _read(events, 256).decode().splitlines():
            raise RuntimeError('guarded cgroup remains populated')
        return {'case': mode, 'returncode': code, 'unit': summary['unit'], 'origin_cgroup': origin,
                'workload_cgroup': info['cgroup'], 'kernel_limits': info['kernel'],
                'runtime_usec': duration_usec(info['properties']['RuntimeMaxUSec']),
                'cleanup_verified': True, 'owned_descendants_dead': True,
                'elapsed_seconds': round(time.monotonic() - started, 3),
                'unit_result': summary.get('unit_evidence', {}).get('Result')}
    finally:
        if process is not None and process.poll() is None:
            process.terminate()  # Only the guard controller this fixture created.
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
        for descriptor in descriptors:
            os.close(descriptor)
        os.close(stdout)
        os.close(stderr)


def _invalid_limits(root: Path) -> None:
    marker = root / 'invalid-child-started'
    payload = 'from pathlib import Path; import sys; Path(sys.argv[1]).write_text("started")'
    for option, value in (('--memory-mib', '63'), ('--tasks', '7'), ('--seconds', '0')):
        result = subprocess.run(['/usr/bin/python3', '-I', str(SOURCE / 'scripts/ops/test_guard.py'),
                                 option, value, '--', '/usr/bin/python3', '-I', '-c', payload, str(marker)],
                                env=_manager_environment(), cwd=SOURCE, capture_output=True, timeout=5)
        if result.returncode != 125 or marker.exists():
            raise ValueError('invalid guard limits started a child or failed open')


def exercise() -> dict:
    home = fixture_guard()
    root = home / 'evidence'
    if os.path.lexists(root):
        raise ValueError('use a fresh private fixture HOME; never resume evidence')
    for script in ('test_guard.py', '_test_safety.py', 'incident_evidence.py'):
        path = SOURCE / 'scripts/ops' / script
        if path.resolve() != path or not path.is_file():
            raise ValueError('integrate the reviewed guard scripts before this acceptance')
    start, origin = _identity(os.getpid())
    root.mkdir(mode=0o700)
    sentinel_process = subprocess.Popen(['/usr/bin/python3', '-I', __file__, '--sentinel', str(root / 'sentinel.json')],
                                        env=_manager_environment(), stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    cases = []
    try:
        outside = _wait_file(root / 'sentinel.json', 3, sentinel_process)
        if _identity(sentinel_process.pid) != (outside['start_ticks'], origin):
            raise ValueError('parent sentinel did not inherit the invocation cgroup')
        _invalid_limits(root)
        for mode in ('success', 'failure', 'deadline'):
            path = root / mode
            path.mkdir(mode=0o700)
            cases.append(_exercise(path, origin))
            if (sentinel_process.poll() is not None
                    or _identity(sentinel_process.pid) != (outside['start_ticks'], origin)
                    or _identity(os.getpid()) != (start, origin)):
                raise RuntimeError('parent invocation/sentinel did not survive the guarded workload')
        result = {'version': 1, 'state': 'passed', 'uid': UID, 'cases': cases,
                  'invalid_limits_refused_before_child': True, 'parent_sentinel_survived': True,
                  'incident_targets': 'explicit fixture PID and generated unit only',
                  'oom_allocation_probe': 'not run; finite kernel memory/swap limits verified'}
        _write(root / 'result.json', result)
        return result
    finally:
        if sentinel_process.poll() is None:
            sentinel_process.terminate()
            sentinel_process.wait(timeout=3)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    roles = parser.add_mutually_exclusive_group()
    roles.add_argument('--worker', nargs=2, metavar=('PRIVATE_CASE', 'ORIGIN_CGROUP'))
    roles.add_argument('--descendant', type=Path)
    roles.add_argument('--sentinel', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.worker:
            return worker(Path(args.worker[0]), args.worker[1])
        if args.descendant:
            return descendant(args.descendant)
        if args.sentinel:
            return sentinel(args.sentinel)
        print(json.dumps(exercise(), sort_keys=True))
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError):
        print('Disposable guard acceptance failed; no owner-state fallback.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
