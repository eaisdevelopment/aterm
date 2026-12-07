"""Verify source-export installation and same-pane app upgrade/rollback privately.

Runs only as the disposable Ubuntu fixture user. A live installation must keep
the current VTE client; quitting and reopening must attach a new client to the
same server, session, pane and foreground process. These are separate checks.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time

from telemetry_systemd_live import assert_zero_pty_bytes, fixture_guard, pty_probe

SOURCE = Path('/opt/aterm-desktop')
BASELINE_PINS = {
    '1.2.0': '0c25ee9b20a51b90a9846e04091edb89e7cfd514',
    '1.0.0': 'b6ab9d17711b4870f40b42bfc5917b231e114e01',
}
BASELINE_VERSION = os.environ.get('ATERM_CORE_BASELINE', '1.2.0')
if BASELINE_VERSION not in BASELINE_PINS:
    raise ValueError('Only pinned 1.2.0 and 1.0.0 baseline rehearsals are supported')
BASELINE = Path('/opt/aterm-v' + BASELINE_VERSION)
BASE = Path('/home/runtime/core-release-' + BASELINE_VERSION)
SCRIPT = Path(__file__).resolve()
PIN = BASELINE_PINS[BASELINE_VERSION]
SESSION = 'aterm_t_release'


def tmux(*arguments: str) -> str:
    return subprocess.check_output(['/usr/bin/tmux', '-L', 'aterm', *arguments],
                                   text=True, timeout=5).strip()


def process_start(pid: str) -> int:
    return int(Path('/proc', pid, 'stat').read_text().rsplit(')', 1)[1].split()[19])


def identity() -> dict:
    values = tmux('display-message', '-p', '-t', '=' + SESSION + ':',
                  '#{pid}|#{session_id}|#{session_created}|#{window_id}|#{pane_id}|#{pane_pid}').split('|')
    assert len(values) == 6
    return {'tmux': values, 'server_start_ticks': process_start(values[0]),
            'foreground_start_ticks': process_start(values[-1])}


def clients() -> str:
    return tmux('list-clients', '-t', '=' + SESSION, '-F', '#{client_pid}')


def installed_source() -> Path:
    entry = Path(os.environ['XDG_DATA_HOME']) / 'applications/io.github.aterm.Aterm.desktop'
    lines = entry.read_text().splitlines()
    execute, = [line[5:] for line in lines if line.startswith('Exec=')]
    arguments = shlex.split(execute)
    assert len(arguments) == 1, arguments
    launcher = Path(arguments[0])
    source = launcher.parent.parent
    assert source in (SOURCE, BASELINE) and launcher == source / 'bin/aterm'
    assert launcher.is_file() and os.access(launcher, os.X_OK)
    return source


def install(source: Path) -> None:
    assert source in (SOURCE, BASELINE)
    subprocess.run(['/usr/bin/python3', str(source / 'bin/install-desktop')],
                   check=True, timeout=20, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert installed_source() == source


def phase(source: Path, base: Path, name: str, replacement: Path | None) -> None:
    """Import the actual installed export in a new process and private bus."""
    fixture_guard(12345)
    assert source == installed_source()
    sys.path.insert(0, str(source))
    from isolation import require_isolated_environment
    require_isolated_environment(str(SCRIPT))
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gdk, GLib
    from aterm import __version__
    from aterm.app import create_application
    from aterm.config import load_config, resolve_config_path, save_config
    from aterm.model import AppState, Group, Project, Terminal

    assert Path(sys.modules['aterm'].__file__).resolve().parent.parent == source
    marker = (source / '_version.txt').read_text().splitlines()
    assert __version__ == marker[0], (__version__, marker)
    if source == BASELINE:
        assert marker == [BASELINE_VERSION, PIN]
    config = resolve_config_path()
    if name == 'baseline':
        terminal = Terminal('t_release', 'Preserved foreground process')
        project = Project('p_release', 'Baseline project', str(base / 'project'), [terminal])
        save_config(config, AppState([Group('g_release', 'Release fixture', [project])], project.id))
    previous = json.loads((base / 'identity.json').read_text())
    assert identity() == previous
    app = create_application('/usr/bin/tmux')
    assert app.register(None) and not app.get_is_remote()
    app.do_activate()
    context = GLib.MainContext.default()

    def until(predicate, seconds=12):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            while context.pending():
                context.iteration(False)
            if predicate():
                return
            time.sleep(.02)
        raise AssertionError('Timed out: ' + name)

    try:
        until(lambda: app.window.get_mapped())
        expected = {'x11': 'GdkX11Display', 'wayland': 'GdkWaylandDisplay'}[os.environ['GDK_BACKEND']]
        assert Gdk.Display.get_default().__gtype__.name == expected
        app.navigator.select_project('p_release')
        until(lambda: bool(clients()))
        attached = clients()
        assert identity() == previous
        assert_zero_pty_bytes(base / 'pty-bytes')
        state = load_config(config)
        project, = state.groups[0].projects
        assert project.id == 'p_release' and project.terminals[0].id == 't_release'
        if name == 'candidate':
            assert app.rename_project(project.id, 'Saved by candidate')
            until(lambda: load_config(config).groups[0].projects[0].name == 'Saved by candidate')
        elif name in ('restart', 'rollback'):
            assert project.name == 'Saved by candidate'
        if replacement is not None:
            # The GUI remains mapped while the real desktop installer runs.
            install(replacement)
            assert clients() == attached and identity() == previous
            assert app.window.get_mapped()
            assert_zero_pty_bytes(base / 'pty-bytes')
        print(json.dumps({'case': 'installed.' + name, 'display': os.environ['GDK_BACKEND'],
                          'version': __version__, 'revision': marker[1],
                          'source': str(source), 'mapped': True,
                          'baseline_version': BASELINE_VERSION, 'baseline_revision': PIN,
                          'pane_identity': previous, 'attached_client': attached,
                          'live_install_client_preserved': replacement is not None,
                          'foreground_input_bytes': 0}), flush=True)
    finally:
        app.on_quit()
        until(lambda: app.window is None)
    assert identity() == previous
    assert_zero_pty_bytes(base / 'pty-bytes')


def worker(base: Path) -> None:
    fixture_guard(12345)
    assert BASE in base.parents and base.is_dir()
    install(BASELINE)
    tmux('new-session', '-d', '-s', SESSION, '/usr/bin/python3', str(SCRIPT), '--pty', str(base / 'pty-bytes'))
    deadline = time.monotonic() + 8
    while not (base / 'pty-bytes').exists():
        assert time.monotonic() < deadline
        time.sleep(.03)
    (base / 'identity.json').write_text(json.dumps(identity()))
    try:
        for name, source, replacement in (
            ('baseline', BASELINE, SOURCE), ('candidate', SOURCE, None),
            ('restart', SOURCE, BASELINE), ('rollback', BASELINE, None),
        ):
            command = ['dbus-run-session', '--config-file=' + str(SOURCE / 'tests/acceptance/isolated-session.conf'),
                       '--', '/usr/bin/python3', str(SCRIPT), '--phase', str(source), str(base), name,
                       str(replacement) if replacement else '-']
            subprocess.run(command, check=True, timeout=45)
            assert not clients(), 'Closed GUI left an attached client'
            assert_zero_pty_bytes(base / 'pty-bytes')
        print('Whole application PASS (' + os.environ['GDK_BACKEND'] + '): baseline install, live upgrade, '
              'candidate save/restart, live rollback install, ' + BASELINE_VERSION +
              ' reload, same pane/foreground identity, '
              'zero input; a new VTE client reconnects after each GUI restart', flush=True)
    finally:
        subprocess.run(['/usr/bin/tmux', '-L', 'aterm', 'kill-server'],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)


def user() -> None:
    fixture_guard(12345)
    assert os.environ.get('ATERM_SYSTEMD_FIXTURE') == '1'
    BASE.mkdir(mode=0o700)
    for backend in ('x11', 'wayland'):
        base = BASE / backend
        base.mkdir(mode=0o700)
        for name in ('home', 'run', 'config', 'tmux', 'project', 'data'):
            (base / name).mkdir(mode=0o700)
        environment = {k: v for k, v in os.environ.items() if k not in (
            'TMUX', 'TMUX_PANE', 'DISPLAY', 'WAYLAND_DISPLAY', 'WAYLAND_SOCKET',
            'DBUS_SESSION_BUS_ADDRESS', 'PYTHONPATH', 'ATERM_TEST_ISOLATED')}
        environment.update(HOME=str(base / 'home'), XDG_RUNTIME_DIR=str(base / 'run'),
                           XDG_CONFIG_HOME=str(base / 'config'), XDG_DATA_HOME=str(base / 'data'),
                           TMUX_TMPDIR=str(base / 'tmux'), GDK_BACKEND=backend,
                           ATERM_TELEMETRY_RUNTIME=str(base / 'run'), GSETTINGS_BACKEND='memory',
                           GTK_USE_PORTAL='0', GTK_A11Y='none', NO_AT_BRIDGE='1',
                           G_DEBUG='fatal-criticals', PYTHONDONTWRITEBYTECODE='1')
        compositor = None
        if backend == 'wayland':
            environment['WAYLAND_DISPLAY'] = 'core-release-private'
            module = base / 'keyboard.so'
            flags = subprocess.check_output(['pkg-config', '--cflags', '--libs', 'libweston-13', 'wayland-server'], text=True)
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-fPIC', '-shared',
                            str(SOURCE / 'tests/acceptance/weston_keyboard.c'), '-o', str(module), *shlex.split(flags)],
                           check=True, timeout=20)
            fifo = base / 'run/keyboard'
            os.mkfifo(fifo, 0o600)
            environment['ATERM_WESTON_KEY_FIFO'] = str(fifo)
            compositor = subprocess.Popen(['weston', '--backend=headless', '--renderer=pixman', '--shell=kiosk',
                                           '--no-config', '--idle-time=0', '--socket=core-release-private',
                                           '--log=' + str(base / 'weston.log'), '--modules=' + str(module)],
                                          env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            deadline = time.monotonic() + 8
            while not (base / 'run/core-release-private').is_socket():
                assert compositor.poll() is None and time.monotonic() < deadline
                time.sleep(.05)
        command = ['/usr/bin/python3', str(SCRIPT), '--worker', str(base)]
        if backend == 'x11':
            command = ['xvfb-run', '-a', *command]
        try:
            subprocess.run(command, check=True, env=environment, timeout=190)
        finally:
            if compositor is not None:
                compositor.terminate()
                compositor.wait(timeout=8)


if __name__ == '__main__':
    mode, *arguments = sys.argv[1:]
    if mode == '--pty':
        pty_probe(Path(arguments[0]))
    elif mode == '--phase':
        phase(Path(arguments[0]), Path(arguments[1]), arguments[2],
              Path(arguments[3]) if arguments[3] != '-' else None)
    elif mode == '--worker':
        worker(Path(arguments[0]))
    elif mode == '--user':
        user()
    else:
        raise SystemExit('Only disposable fixture --user/--worker/--phase/--pty modes are supported')
