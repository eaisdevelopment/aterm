"""Exercise installed telemetry only inside the disposable systemd fixture.

Root verifies a genuinely foreign Unix peer; the ordinary fixture user owns
all service, GUI, tmux and raw PTY probes. No operator paths are admissible.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
from pathlib import Path
import select
import shlex
import shutil
import socket
import subprocess
import tempfile
import sys
import time

SOURCE = Path('/opt/aterm-desktop')
BASE = Path('/home/runtime/telemetry-acceptance')
SOAK_ENV = 'ATERM_TELEMETRY_SOAK_SECONDS'


def fixture_limits(value: str | None = None) -> dict[str, int]:
    """Bound both windows and every enclosing fixture lifetime before work starts."""
    value = os.environ.get(SOAK_ENV, '20') if value is None else value
    if (type(value) is not str or not 2 <= len(value) <= 3 or not value.isascii()
            or not value.isdecimal() or str(int(value)) != value or not 20 <= int(value) <= 300):
        raise ValueError(SOAK_ENV + ' must be an integer from 20 through 300')
    window = int(value)
    gtk = 2 * window + 90
    user = gtk + 130 + 30  # Wayland has no overhead windows; keep its 130s gate.
    root = user + 40  # Initial foreign-peer rendezvous and process cleanup.
    return {'window_seconds': window, 'gtk_seconds': gtk, 'wayland_seconds': 130,
            'user_seconds': user, 'root_seconds': root, 'ci_seconds': root + 30,
            'load_seconds': gtk + 60}


class ProcessWindow:
    """Retain only sampled RSS maximum/count while rejecting process replacement."""

    def __init__(self, reading: object) -> None:
        self.identity = (getattr(reading, 'pid', None), getattr(reading, 'start_ticks', None))
        assert all(type(value) is int and value > 0 for value in self.identity)
        self.peak_rss_bytes = 0
        self.samples = 0
        self.last_cpu_ticks = 0
        self.observe(reading)

    def observe(self, reading: object) -> None:
        assert (getattr(reading, 'pid', None), getattr(reading, 'start_ticks', None)) == self.identity, 'collector process identity changed'
        rss, cpu = getattr(reading, 'rss_bytes', None), getattr(reading, 'cpu_ticks', None)
        assert type(rss) is int and rss >= 0 and type(cpu) is int and cpu >= 0, 'collector metric unavailable'
        assert cpu >= self.last_cpu_ticks, 'collector CPU counter moved backwards'
        self.last_cpu_ticks = cpu
        self.peak_rss_bytes = max(self.peak_rss_bytes, rss)
        self.samples += 1


def load_sessions_present(names: str, primary: str) -> bool:
    """Require all 47 load sessions and the original PTY session at the end."""
    sessions = names.splitlines()
    expected = {primary, *('load-' + str(index) for index in range(47))}
    return len(expected) == 48 and len(sessions) == 48 and set(sessions) == expected


def manager(*args):
    return subprocess.check_output(['systemctl', '--user', *args], text=True, timeout=15).strip()


def publish_pty_count(path: Path, count: int) -> None:
    """Publish a complete private counter without truncating the current value."""
    if type(count) is not int or count < 0:
        raise ValueError('PTY byte count must be a nonnegative integer')
    descriptor, temporary = tempfile.mkstemp(prefix='.pty-counter-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as handle:
            handle.write(str(count).encode('ascii'))
            handle.flush()
            os.fchmod(handle.fileno(), 0o600)
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def assert_zero_pty_bytes(path: Path) -> None:
    """Keep the exact-zero gate, recording bounded actual bytes on any failure."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        raw = os.read(descriptor, 129)
    finally:
        os.close(descriptor)
    value = raw[:128].decode('ascii', errors='backslashreplace')
    suffix = ' [truncated after 128 bytes]' if len(raw) > 128 else ''
    assert raw == b'0', f'Foreground PTY byte counter must equal \'0\'; observed={value!r}{suffix}'


def pty_probe(path):
    import tty
    tty.setraw(0)
    count = 0
    publish_pty_count(path, count)
    while True:
        if select.select([0], [], [], .1)[0]:
            data = os.read(0, 4096)
            if not data:
                return
            count += len(data)
            publish_pty_count(path, count)


def fixture_guard(uid):
    assert os.getuid() == uid
    assert Path('/proc/1/comm').read_text().strip() == 'systemd'
    assert Path('/run/systemd/container').read_text().strip() == 'docker'


def installer_fault(source: Path, operation: str) -> int:
    """Interrupt real installer publication/removal in the owned fixture only."""
    import importlib.machinery
    import importlib.util
    fixture_guard(12345)
    assert os.environ.get('ATERM_SYSTEMD_FIXTURE') == '1'
    assert BASE in source.parents and source.name == 'retry-export' and source.is_dir()
    assert operation in ('write', 'remove')
    loader = importlib.machinery.SourceFileLoader('fixture_installer', str(SOURCE / 'bin/install-telemetry'))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    triggered = False
    if operation == 'write':
        original = module._atomic_write
        def interrupted(path, data, mode):
            nonlocal triggered
            original(path, data, mode)
            if path.name == module.NAMES[0]:
                triggered = True
                raise OSError('fixture interruption after first durable unit publication')
        module._atomic_write = interrupted
    else:
        original = module._remove_unit
        def interrupted(path):
            nonlocal triggered
            original(path)
            if path.name == module.NAMES[0]:
                triggered = True
                raise OSError('fixture interruption after first durable unit removal')
        module._remove_unit = interrupted
    arguments = ['--source-root', str(source), '--apply']
    if operation == 'remove':
        arguments.append('--uninstall')
    result = module.main(arguments)
    assert triggered and result == 1, 'Installer did not reach the intended interruption point'
    print(json.dumps({'case': 'installer-fault', 'operation': operation,
                      'source': str(source), 'failpoint_reached': triggered,
                      'installer_returncode': result}), flush=True)
    # A successful fault probe is distinct from the installer's expected error.
    # An assertion failure or other helper crash must never count as that error.
    return 0


def foreign_peer_check():
    fixture_guard(0)
    limits = fixture_limits()
    environment = dict(os.environ, HOME='/home/runtime', XDG_RUNTIME_DIR='/run/user/12345',
                       DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/12345/bus', ATERM_SYSTEMD_FIXTURE='1')
    process = subprocess.Popen(['setpriv', '--reuid=12345', '--regid=12345', '--init-groups',
                                '/usr/bin/python3', __file__, '--user'], env=environment)
    marker = BASE / 'foreign-ready'
    try:
        deadline = time.monotonic() + 30
        while not marker.exists():
            assert process.poll() is None, 'fixture exited before foreign peer gate'
            assert time.monotonic() < deadline, 'foreign peer gate did not become ready'
            time.sleep(.05)
        endpoint = marker.read_text()
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(.25)
            connection.connect(endpoint)
            # Send no request: rejection must happen before any bytes are read.
            started = time.monotonic()
            assert connection.recv(1) == b''
            assert time.monotonic() - started < .25
        with socket.socket(socket.AF_UNIX) as connection:
            connection.settimeout(.25)
            connection.connect(endpoint)
            try:
                connection.sendall(b'{"version":1,"operation":"snapshot"}\n')
            except BrokenPipeError:
                pass
            try:
                assert connection.recv(1) == b''
            except ConnectionResetError:
                pass
        (BASE / 'foreign-checked').write_text('PASS')
        print('Actual foreign UID PASS: root peer closed before request bytes', flush=True)
        assert process.wait(timeout=limits['user_seconds']) == 0
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)


def run_user():
    fixture_guard(12345)
    limits = fixture_limits()
    assert os.environ.get('ATERM_SYSTEMD_FIXTURE') == '1'
    BASE.mkdir(mode=0o700)
    units = Path.home() / '.config/systemd/user'
    units.mkdir(parents=True, exist_ok=True)
    service = units / 'aterm-telemetry.service'
    slice_path = units / 'aterm-telemetry.slice'
    assert not service.exists() and not slice_path.exists()
    installer = ['/usr/bin/python3', str(SOURCE / 'bin/install-telemetry'), '--source-root', str(SOURCE)]
    subprocess.run(installer, check=True, timeout=15)
    assert not service.exists() and not slice_path.exists()
    marker = Path.home() / '.local/state/aterm-telemetry/install.json'
    assert not marker.exists()
    try:
        manager('daemon-reload')
        for backend in ('x11', 'wayland'):
            base = BASE / backend
            base.mkdir(mode=0o700)
            for name in ('run', 'config', 'tmux', 'project', 'data'):
                (base / name).mkdir(mode=0o700)
            manager('set-environment', 'ATERM_TELEMETRY_RUNTIME=' + str(base / 'run'),
                    'TMUX_TMPDIR=' + str(base / 'tmux'))
            subprocess.run([*installer, '--apply'], check=True, timeout=30)
            assert marker.is_file()
            canary = marker.parent / 'unrelated-canary'
            canary.write_text('preserve')
            assert '/aterm-telemetry.slice/aterm-telemetry.service' in manager(
                'show', 'aterm-telemetry.service', '-p', 'ControlGroup', '--value')
            if backend == 'x11':
                endpoint = base / 'run/aterm-telemetry/supervisor.sock'
                deadline = time.monotonic() + 8
                while not endpoint.is_socket():
                    assert time.monotonic() < deadline
                    time.sleep(.05)
                (BASE / 'foreign-ready').write_text(str(endpoint))
                while not (BASE / 'foreign-checked').exists():
                    assert time.monotonic() < deadline
                    time.sleep(.05)
            environment = dict(os.environ, GDK_BACKEND=backend, XDG_RUNTIME_DIR=str(base / 'run'),
                               ATERM_TELEMETRY_RUNTIME=str(base / 'run'), XDG_CONFIG_HOME=str(base / 'config'),
                               XDG_DATA_HOME=str(base / 'data'), TMUX_TMPDIR=str(base / 'tmux'),
                               ATERM_MANAGER_BUS=os.environ['DBUS_SESSION_BUS_ADDRESS'],
                               GSETTINGS_BACKEND='memory', GTK_USE_PORTAL='0', NO_AT_BRIDGE='1',
                               G_DEBUG='fatal-criticals', PYTHONDONTWRITEBYTECODE='1')
            for key in ('TMUX', 'DISPLAY', 'WAYLAND_DISPLAY', 'WAYLAND_SOCKET', 'DBUS_SESSION_BUS_ADDRESS', 'PYTHONPATH'):
                environment.pop(key, None)
            compositor = None
            if backend == 'wayland':
                environment['WAYLAND_DISPLAY'] = 'telemetry-private'
                environment['ATERM_WESTON_KEY_FIFO'] = str(base / 'run/keyboard')
                os.mkfifo(base / 'run/keyboard', 0o600)
                flags = subprocess.check_output(['pkg-config', '--cflags', '--libs', 'libweston-13', 'wayland-server'], text=True)
                module = base / 'keyboard.so'
                subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-fPIC', '-shared',
                                str(SOURCE / 'tests/acceptance/weston_keyboard.c'), '-o', str(module), *shlex.split(flags)],
                               check=True, timeout=20)
                compositor = subprocess.Popen(['weston', '--backend=headless', '--renderer=pixman', '--shell=kiosk',
                                               '--no-config', '--idle-time=0', '--socket=telemetry-private',
                                               '--log=' + str(base / 'weston.log'), '--modules=' + str(module)],
                                              env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                deadline = time.monotonic() + 8
                while not (base / 'run/telemetry-private').is_socket():
                    assert compositor.poll() is None and time.monotonic() < deadline
                    time.sleep(.05)
            try:
                command = ['dbus-run-session', '--config-file=' + str(SOURCE / 'tests/acceptance/isolated-session.conf'),
                           '--', '/usr/bin/python3', __file__, '--gtk', str(base)]
                if backend == 'x11':
                    command = ['xvfb-run', '-a', *command]
                subprocess.run(command, env=environment, check=True,
                               timeout=limits['gtk_seconds'] if backend == 'x11' else limits['wayland_seconds'])
            finally:
                if compositor is not None:
                    compositor.terminate()
                    compositor.wait(timeout=8)
                manager('stop', 'aterm-telemetry.service')
                subprocess.run(['/usr/bin/tmux', '-L', 'aterm', 'kill-server'],
                               env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            assert not (base / 'run/aterm-telemetry/supervisor.sock').exists()
        subprocess.run([*installer, '--uninstall', '--apply'], check=True, timeout=30)
        assert not service.exists() and not slice_path.exists() and not marker.exists()
        assert canary.read_text() == 'preserve'
        manager('unset-environment', 'ATERM_TELEMETRY_RUNTIME', 'TMUX_TMPDIR')
        manager('daemon-reload')
        assert manager('show', 'aterm-telemetry.service', '-p', 'LoadState', '--value') == 'not-found'
        print('Telemetry real systemd PASS: install/start/stop/restart/remove, independent slice, private state retained', flush=True)
    finally:
        if service.exists():
            manager('stop', 'aterm-telemetry.service')


async def gtk_probe(base):
    fixture_guard(12345)
    limits = fixture_limits()
    assert os.environ.get('ATERM_SYSTEMD_FIXTURE') == '1'
    sys.path.insert(0, str(SOURCE))
    sys.path.insert(0, str(SOURCE / 'tests/acceptance'))
    from isolation import require_isolated_environment
    require_isolated_environment(__file__)
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gtk, Gdk, GLib
    from aterm.app import create_application
    from aterm.config import save_config
    from aterm.model import AppState, Group, Project, Terminal
    from aterm.telemetry_protocol import read_projection, TelemetryError
    from aterm.telemetry_collector import read_process
    context = GLib.MainContext.default()
    expected = {'x11': 'GdkX11Display', 'wayland': 'GdkWaylandDisplay'}[os.environ['GDK_BACKEND']]
    assert Gdk.Display.get_default().__gtype__.name == expected
    def tmux(*args):
        return subprocess.check_output(['/usr/bin/tmux', '-L', 'aterm', *args], text=True, timeout=5).strip()
    async def until(check, seconds=13):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            while context.pending():
                context.iteration(False)
            try:
                value = check()
            except (TelemetryError, subprocess.CalledProcessError):
                value = None
            if value:
                return value
            await asyncio.sleep(.03)
        raise AssertionError('Telemetry GTK condition timed out')
    def snapshot():
        return read_projection(base / 'run', {'version': 1, 'operation': 'snapshot'})
    manager_env = dict(os.environ, XDG_RUNTIME_DIR='/run/user/12345', XDG_CONFIG_HOME='/home/runtime/.config',
                       DBUS_SESSION_BUS_ADDRESS=os.environ['ATERM_MANAGER_BUS'])
    async def control(*args):
        task = asyncio.create_task(asyncio.to_thread(subprocess.run, ['systemctl', '--user', *args],
                                                     env=manager_env, check=True, timeout=15))
        await until(task.done, 18)
        await task
    terminal = Terminal('t_telemetry', 'Read-only PTY fixture')
    count_path = base / 'pty-bytes'
    tmux('new-session', '-d', '-s', terminal.session_name, '/usr/bin/python3', __file__, '--pty', str(count_path))
    await until(lambda: count_path.exists())
    assert_zero_pty_bytes(count_path)
    project = Project('p_telemetry', 'Telemetry fixture', str(base / 'project'), [terminal])
    state = AppState([Group('g_telemetry', 'Fixture', [project])], project.id)
    config = base / 'config/aterm/config.json'
    config.parent.mkdir(mode=0o700)
    save_config(config, state)
    app = create_application('/usr/bin/tmux')
    assert app.register(None) and not app.get_is_remote()
    app.do_activate()
    try:
        await until(lambda: app.window.get_mapped())
        app.navigator.select_project(project.id)
        await until(lambda: tmux('list-clients', '-F', '#{client_pid}'))
        await until(lambda: count_path.exists())
        client_before = tmux('list-clients', '-F', '#{client_pid}')
        before = tmux('list-panes', '-a', '-F', '#{pid}|#{session_id}|#{pane_id}|#{pane_pid}')
        fresh = await until(lambda: (s if s_is_fresh(s, os.getpid()) else None) if (s := snapshot()) else None)
        roles = {r['role'] for r in fresh['resources']}
        assert {'app', 'pane', 'server'} <= roles, roles
        pane = fresh['tmux']['panes'][0]
        assert pane['terminal_id'] is None and pane['start_ticks'] > 0
        assert any(r['role'] == 'pane' and r['pid'] == pane['pid'] and r['start_ticks'] == pane['start_ticks'] for r in fresh['resources'])
        # Pause GTK dispatch only: OS sampling stays live and ages the heartbeat.
        await asyncio.sleep(16)
        stale = snapshot()
        assert stale['app']['observation']['state'] == 'stale', stale['app']
        assert next(r for r in stale['resources'] if r['role'] == 'app')['observation']['state'] == 'fresh'
        await until(lambda: s_is_fresh(snapshot(), os.getpid()))
        cursor = snapshot()['cursor']
        await control('restart', 'aterm-telemetry.service')
        restarted = await until(lambda: (s if s['instance_id'] != cursor['instance_id'] else None) if (s := snapshot()) else None)
        gap = read_projection(base / 'run', {'version': 1, 'operation': 'events', 'cursor': cursor})
        assert gap['gap'] and restarted['instance_id'] != cursor['instance_id']
        await control('stop', 'aterm-telemetry.service')
        try:
            snapshot()
        except TelemetryError:
            pass
        else:
            raise AssertionError('Stopped telemetry endpoint remained readable')
        assert before == tmux('list-panes', '-a', '-F', '#{pid}|#{session_id}|#{pane_id}|#{pane_pid}')
        assert client_before == tmux('list-clients', '-F', '#{client_pid}')
        assert_zero_pty_bytes(count_path)
        await control('start', 'aterm-telemetry.service')
        await until(lambda: s_is_fresh(snapshot(), os.getpid()))
        async def install_operation(*arguments, source=SOURCE, expected=0, fault=None):
            command = (['/usr/bin/python3', __file__, '--installer-fault', str(source), fault]
                       if fault else ['/usr/bin/python3', str(SOURCE / 'bin/install-telemetry'),
                                      '--source-root', str(source), '--apply', *arguments])
            task = asyncio.create_task(asyncio.to_thread(
                subprocess.run, command, env=manager_env, timeout=30))
            await until(task.done, 35)
            result = await task
            assert result.returncode == expected, (command, result.returncode, expected)

        def unchanged_foreground():
            assert before == tmux('list-panes', '-a', '-F', '#{pid}|#{session_id}|#{pane_id}|#{pane_pid}')
            assert client_before == tmux('list-clients', '-F', '#{client_pid}')
            assert_zero_pty_bytes(count_path)

        # Use a second exact source export so the upgrade changes ExecStart,
        # not just identical bytes. Interrupt actual durable writes with the
        # real disposable user manager; the GUI and foreground stay attached.
        retry_source = base / 'retry-export'
        await asyncio.to_thread(shutil.copytree, SOURCE, retry_source)
        marker = Path('/home/runtime/.local/state/aterm-telemetry/install.json')
        units = Path('/home/runtime/.config/systemd/user')
        config_before = config.read_bytes()
        await install_operation(source=retry_source, fault='write')
        pending = json.loads(marker.read_text())
        assert pending['source_root'] == str(retry_source)
        assert pending['units'][str(units / 'aterm-telemetry.service')]['previous_sha256']
        assert hashlib.sha256((units / 'aterm-telemetry.service').read_bytes()).hexdigest() == \
            pending['units'][str(units / 'aterm-telemetry.service')]['sha256']
        unchanged_foreground()
        assert config.read_bytes() == config_before
        await install_operation(source=retry_source)
        await until(lambda: s_is_fresh(snapshot(), os.getpid()))
        unchanged_foreground()
        await install_operation(source=retry_source, fault='remove')
        assert marker.is_file() and not (units / 'aterm-telemetry.service').exists()
        assert (units / 'aterm-telemetry.slice').is_file()
        unchanged_foreground()
        assert config.read_bytes() == config_before
        await install_operation('--uninstall', source=retry_source)
        assert not marker.exists() and not (units / 'aterm-telemetry.slice').exists()
        await install_operation()
        await until(lambda: s_is_fresh(snapshot(), os.getpid()))
        unchanged_foreground()
        assert config.read_bytes() == config_before
        print(expected + ' installer interruption PASS: real partial upgrade and removal '
              'retried, config and same pane/client preserved, zero foreground PTY bytes', flush=True)
        await install_operation('--uninstall')
        assert before == tmux('list-panes', '-a', '-F', '#{pid}|#{session_id}|#{pane_id}|#{pane_pid}')
        assert client_before == tmux('list-clients', '-F', '#{client_pid}')
        assert_zero_pty_bytes(count_path)
        await install_operation()
        await until(lambda: s_is_fresh(snapshot(), os.getpid()))
        # Lifecycle changes use fixture-owned sessions only, never terminal input.
        tmux('new-session', '-d', '-s', 'telemetry-extra', 'sleep', '120')
        await until(lambda: snapshot()['tmux']['session_count'] == 2)
        c = snapshot()['cursor']
        tmux('kill-session', '-t', '=telemetry-extra')
        await until(lambda: snapshot()['tmux']['session_count'] == 1)
        events = read_projection(base / 'run', {'version': 1, 'operation': 'events', 'cursor': c})
        assert {'session_missing', 'pane_missing'} <= {e['kind'] for e in events['events']}
        assert before == tmux('list-panes', '-a', '-F', '#{pid}|#{session_id}|#{pane_id}|#{pane_pid}')
        assert client_before == tmux('list-clients', '-F', '#{client_pid}')
        assert_zero_pty_bytes(count_path)
        print(expected + ' telemetry PASS: actual GTK heartbeat/stale/offline/reconnect, verified app/server/pane metrics, lifecycle events, restart gap, installer uninstall/reinstall same pane/client, zero foreground PTY bytes', flush=True)
        if os.environ['GDK_BACKEND'] == 'x11':
            service_pid = int(subprocess.check_output(['systemctl', '--user', 'show', 'aterm-telemetry.service', '-p', 'MainPID', '--value'],
                                                      env=manager_env, text=True, timeout=15))
            async def overhead(label, sessions):
                def metric(name):
                    return int(subprocess.check_output(['systemctl', '--user', 'show', 'aterm-telemetry.service',
                                                        '-p', name, '--value'], env=manager_env, text=True, timeout=15))
                cpu_start = metric('CPUUsageNSec')
                start, started = read_process(service_pid), time.monotonic()
                samples = ProcessWindow(start)
                next_sample = started + 1
                def measured():
                    nonlocal next_sample
                    now = time.monotonic()
                    if now >= next_sample:
                        samples.observe(read_process(service_pid))
                        assert s_is_fresh(snapshot(), os.getpid(), sessions)
                        assert_zero_pty_bytes(count_path)
                        next_sample = now + 1
                    return now - started >= limits['window_seconds']
                await until(measured, limits['window_seconds'] + 5)
                end, elapsed = read_process(service_pid), time.monotonic() - started
                samples.observe(end)
                assert s_is_fresh(snapshot(), os.getpid(), sessions)
                cpu = (end.cpu_ticks - start.cpu_ticks) / os.sysconf('SC_CLK_TCK') / elapsed * 100
                unit_cpu = (metric('CPUUsageNSec') - cpu_start) / 1e9 / elapsed * 100
                peak = metric('MemoryPeak')
                assert peak <= 64 * 1024**2 and samples.peak_rss_bytes <= 64 * 1024**2 and 0 <= unit_cpu < 1, (unit_cpu, peak, samples.peak_rss_bytes)
                print(f'Telemetry {label} overhead PASS: unit {unit_cpu:.4f}% one CPU including query children, main {cpu:.4f}%, main RSS end {end.rss_bytes} bytes, sampled main RSS max {samples.peak_rss_bytes} bytes ({samples.samples} samples, ~1s), stable PID/start_ticks {samples.identity}, unit memory peak {peak} bytes over {elapsed:.2f}s (requested {limits["window_seconds"]}s), defaults sample5s stale15s', flush=True)
            await overhead('idle', 1)
            for index in range(47):
                tmux('new-session', '-d', '-s', 'load-' + str(index), 'sleep', str(limits['load_seconds']))
            await until(lambda: snapshot()['tmux']['session_count'] == 48)
            assert load_sessions_present(tmux('list-sessions', '-F', '#{session_name}'), terminal.session_name)
            await overhead('48-session', 48)
            assert snapshot()['tmux']['session_count'] == 48
            assert load_sessions_present(tmux('list-sessions', '-F', '#{session_name}'), terminal.session_name), '48-session workload did not survive the entire window'
            assert_zero_pty_bytes(count_path)
    finally:
        app.on_quit()
        await until(lambda: app.window is None)


def s_is_fresh(snapshot, pid, sessions=1):
    return snapshot['app']['pid'] == pid and snapshot['app']['observation']['state'] == 'fresh' and snapshot['tmux']['session_count'] == sessions


if __name__ == '__main__':
    if sys.argv[1:] == ['--limits']:
        limits = fixture_limits()
        print(*(limits[key] for key in ('window_seconds', 'gtk_seconds', 'user_seconds',
                                       'root_seconds', 'ci_seconds', 'load_seconds')))
    elif len(sys.argv) == 3 and sys.argv[1] == '--pty':
        pty_probe(Path(sys.argv[2]))
    elif sys.argv[1:] == ['--user']:
        run_user()
    elif len(sys.argv) == 3 and sys.argv[1] == '--gtk':
        asyncio.run(gtk_probe(Path(sys.argv[2])))
    elif len(sys.argv) == 4 and sys.argv[1] == '--installer-fault':
        raise SystemExit(installer_fault(Path(sys.argv[2]), sys.argv[3]))
    else:
        foreign_peer_check()
