"""Exercise installed GUI migration and source coexistence in a private container.

Normal entry-point mapping/forced exit and instrumented native GUI controls are
reported separately. Package operations require root; every GUI and tmux reader
runs as the disposable Ubuntu user, never against a host profile or display.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from tests.acceptance.isolation import require_isolated_environment


def command(argv, *, env=None, check=True, timeout=35):
    result = subprocess.run(argv, env=env, check=False, capture_output=True, text=True, timeout=timeout)
    if check and result.returncode:
        raise RuntimeError(f'{argv[0]} exited {result.returncode}:\n{result.stdout[-4096:]}\n{result.stderr[-4096:]}')
    return result


def process_start(pid: int) -> int:
    return int(Path('/proc', str(pid), 'stat').read_text().rsplit(')', 1)[1].split()[19])


def capture_display(output: Path, environment: dict[str, str]) -> None:
    """Capture only the fixture's private X display, including its native Weston output."""
    script = ('import gi,sys\ngi.require_version("Gdk","3.0")\nfrom gi.repository import Gdk\n'
              'Gdk.init([])\nw=Gdk.get_default_root_window()\n'
              'p=Gdk.pixbuf_get_from_window(w,0,0,w.get_width(),w.get_height())\n'
              'assert p is not None\np.savev(sys.argv[1],"png",[],[])\n')
    command(['/usr/bin/python3', '-IB', '-c', script, str(output)], env=environment, timeout=5)


def worker(source, action, version, project, name, output):
    """Import only the selected installed code; native controls act on its widgets."""
    source, project, output = Path(source), Path(project), Path(output)
    require_isolated_environment(__file__)
    assert os.getuid() == 1000
    sys.path.insert(0, str(source))
    import aterm
    from aterm.config import ConfigError, load_config, resolve_config_path, save_config
    from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal
    from aterm.sets import save_set
    assert Path(aterm.__file__).resolve().parent.parent == source
    assert aterm.__version__ == version
    config = resolve_config_path()
    if action == 'seed':
        state = AppState([Group('g_fixture', 'Fixture', [Project('p_fixture', 'Project', str(project),
                         [Terminal('t_fixture', 'Reader')])])], outside_layout=[OutsideTerminal(
                         Terminal('t_hidden', 'Retained reader', marked=True), 'p_previous', 'Previous project')])
        save_config(config, state)
        saved = save_set(config, 'Preserved layout', state)
        print(json.dumps({'seeded_layout': saved.id}), flush=True)
        return
    if action == 'reject':
        previous = config.read_bytes()
        try:
            load_config(config)
        except ConfigError as error:
            assert 'version' in str(error).lower()
        else:
            raise AssertionError('Older installed loader accepted the newer schema')
        assert config.read_bytes() == previous
        print(json.dumps({'newer_schema_refused': True, 'bytes_preserved': True}), flush=True)
        return

    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gdk, GLib, Gtk
    from aterm.app import create_application
    from tests.acceptance.workspace_recovery_choice import respond_to_workspace_recovery
    from tests.waiting import iterate_gtk, wait_until
    backend = os.environ['GDK_BACKEND']
    environment = os.environ.copy()
    if backend == 'x11':
        gi.require_version('GdkX11', '3.0')
        from gi.repository import GdkX11
    else:
        environment['DISPLAY'] = os.environ['AD_TEST_OUTER_DISPLAY']
    app, inputs, dialogs = create_application('/usr/bin/tmux'), [], []
    def until(predicate, timeout=12):
        assert wait_until(predicate, timeout=timeout, iterate=iterate_gtk), 'Installed GUI condition deadline'
    def sequence(*steps):
        script = ('import json,subprocess,sys\nfor step in json.loads(sys.argv[1]):\n'
                  ' subprocess.run(["xdotool",*step],check=True,timeout=3)\n')
        inputs.append(subprocess.Popen([sys.executable, '-c', script, json.dumps(steps)], env=environment))
    def drained():
        assert all(child.poll() in (None, 0) for child in inputs), 'Native input process failed'
        return all(child.poll() == 0 for child in inputs)
    def focus(window):
        Gdk.Display.get_default().sync()
        xid = (str(GdkX11.X11Window.get_xid(window.get_window())) if backend == 'x11'
               else os.environ['AD_TEST_OUTER_WINDOW'])
        sequence(['windowfocus', xid])
        until(lambda: drained() and window.has_toplevel_focus())
    def point(widget, x=None, y=None, button=1):
        window = widget.get_toplevel()
        focus(window)
        x, y = widget.translate_coordinates(window, widget.get_allocated_width() // 2 if x is None else x,
                                             widget.get_allocated_height() // 2 if y is None else y)
        origin = window.get_window().get_origin()
        sequence(['mousemove', str(origin[-2] + x), str(origin[-1] + y)], ['click', str(button)])
        until(drained)
    def select_menu(menu, label):
        target = next(item for item in menu.get_children() if isinstance(item, Gtk.MenuItem)
                      and item.get_label() == label and item.get_sensitive())
        sequence(['key', '--clearmodifiers', 'Home'])
        until(drained)
        for _ in range(len(menu.get_children()) + 1):
            if menu.get_selected_item() is target:
                sequence(['key', '--clearmodifiers', 'Return'])
                return
            sequence(['key', '--clearmodifiers', 'Down'])
            until(drained)
        raise AssertionError('Installed native menu target unreachable')
    try:
        assert app.register(None) and not app.get_is_remote()
        # This shared fixture helper is an explicit component-level startup
        # choice, not native recovery-dialog evidence or a normal launch claim.
        with respond_to_workspace_recovery(Gtk.ResponseType.YES, prefer_current=True) as answers:
            app.do_activate()
        until(lambda: app.window is not None and app.window.get_mapped())
        actual_backend = Gdk.Display.get_default().__gtype__.name
        assert actual_backend == {'x11': 'GdkX11Display', 'wayland': 'GdkWaylandDisplay'}[backend]
        assert app.navigator.select_project('p_fixture')  # expose the installed fixture
        app.navigator.view.expand_all()
        until(lambda: (tab := app.workspace.tab_for('p_fixture', 't_fixture')) is not None and tab._attached)
        assert app.state.groups[0].projects[0].name == name
        retained, = app.state.outside_layout
        assert retained.terminal.id == 't_hidden' and retained.terminal.marked
        assert retained.project_id == 'p_previous' and retained.project_name == 'Previous project'
        if action == 'rename':
            view = app.navigator.view
            frames = []
            clock = view.get_frame_clock()
            handler = clock.connect('after-paint', lambda *_: frames.append(True))
            view.queue_draw()
            until(lambda: bool(frames))
            clock.disconnect(handler)
            row = app.navigator._find_project_iter('p_fixture')
            area = view.get_background_area(app.navigator.store.get_path(row), None)
            assert app.navigator.node_at(60, area.y + area.height // 2) == ('project', 'p_fixture')
            x, y = view.convert_bin_window_to_widget_coords(60, area.y + area.height // 2)
            point(view, x, y, 3)
            until(lambda: isinstance(Gtk.grab_get_current(), Gtk.Menu))
            failures, pending = [], [True]
            deadline = time.monotonic() + 15
            focused = set()
            def respond():
                try:
                    assert time.monotonic() < deadline, 'Native installed rename deadline'
                    if not drained():
                        return GLib.SOURCE_CONTINUE
                    dialog = next((w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.Dialog)
                                   and w.get_mapped() and w.get_title() == 'Rename Project'), None)
                    if dialog is None:
                        return GLib.SOURCE_CONTINUE
                    if dialog not in focused:
                        xid = (str(GdkX11.X11Window.get_xid(dialog.get_window())) if backend == 'x11'
                               else os.environ['AD_TEST_OUTER_WINDOW'])
                        sequence(['windowfocus', xid])
                        focused.add(dialog)
                        return GLib.SOURCE_CONTINUE
                    if not dialog.has_toplevel_focus():
                        return GLib.SOURCE_CONTINUE
                    assert isinstance(dialog.get_focus(), Gtk.Entry)
                    sequence(['key', '--clearmodifiers', 'ctrl+a'],
                             ['type', '--clearmodifiers', '--delay', '1', name + ' updated'],
                             ['key', '--clearmodifiers', 'Return'])
                    pending[0] = False
                    dialogs.append('Rename Project')
                    return GLib.SOURCE_REMOVE
                except Exception as error:
                    failures.append(str(error))
                    for w in Gtk.Window.list_toplevels():
                        if isinstance(w, Gtk.Dialog) and w.get_mapped():
                            w.response(Gtk.ResponseType.CANCEL)  # failure cleanup only
                    return GLib.SOURCE_REMOVE
            source_id = GLib.timeout_add(30, respond)
            select_menu(Gtk.grab_get_current(), 'Rename Project')
            until(lambda: failures or (not pending[0] and drained()
                  and app.state.groups[0].projects[0].name == name + ' updated'))
            if pending[0] and not failures:
                GLib.source_remove(source_id)
            assert not failures, failures
        # Capture the actual private display; no test-only Cairo bridge is a
        # dependency of the installed application or this screenshot path.
        capture_display(output, environment | {'GDK_BACKEND': 'x11'})
        file_item = next(item for item in app.menu_bar.get_children() if item.get_label() == 'File')
        point(file_item)
        until(lambda: Gtk.grab_get_current() is file_item.get_submenu())
        select_menu(file_item.get_submenu(), 'Quit (sessions keep running)')
        until(lambda: app.window is None)
        print(json.dumps({'installed_gui': action, 'source': str(source), 'version': version,
                          'display_type': actual_backend, 'native_quit': True, 'native_dialogs': dialogs,
                          'startup_choice_method': 'fixture API', 'startup_choices': len(answers),
                          'capture': 'private X11 display / native Weston compositor pixels'}), flush=True)
    finally:
        if app.window is not None:
            app.window.destroy()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--baseline-sha', required=True)
    parser.add_argument('--candidate-sha', required=True)
    parser.add_argument('--backend', choices=('x11', 'wayland'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert os.getuid() == 0 and Path('/.dockerenv').is_file() and os.environ.get('ATERM_DEBIAN_DISPOSABLE') == '1'
    assert {path.name for path in Path('/sys/class/net').iterdir()} == {'lo'}
    assert all(path.is_file() and path.parent == Path('/packages') for path in (args.baseline, args.candidate, args.archive))
    assert all(re.fullmatch('[0-9a-f]{40}', pin) for pin in (args.baseline_sha, args.candidate_sha))
    assert args.output.parent == Path('/evidence') and not args.output.exists()
    args.output.mkdir(mode=0o700)
    os.chown(args.output, 1000, 1000)
    versions = [command(['dpkg-deb', '-f', str(path), 'Version']).stdout.strip() for path in (args.baseline, args.candidate)]
    assert command(['dpkg', '--compare-versions', *[versions[0], 'lt', versions[1]]], check=False).returncode == 0
    assert command(['dpkg-query', '-W', '-f=${Status}', 'aterm'], check=False).stdout != 'install ok installed'
    records, compositor, outer_server = [], None, None
    with tempfile.TemporaryDirectory(prefix='aterm-debian-gui-') as directory:
        root = Path(directory)
        root.chmod(0o755)
        for name in ('home', 'data', 'config', 'runtime', 'tmux', 'project'):
            (root / name).mkdir(mode=0o700)
            os.chown(root / name, 1000, 1000)
        outer = os.environ['DISPLAY']
        private = {'HOME': str(root / 'home'), 'XDG_DATA_HOME': str(root / 'data'),
                   'XDG_CONFIG_HOME': str(root / 'config'), 'XDG_RUNTIME_DIR': str(root / 'runtime'),
                   'ATERM_TELEMETRY_RUNTIME': str(root / 'runtime'), 'TMUX_TMPDIR': str(root / 'tmux'),
                   'ATERM_NO_SCOPE': '1', 'ATERM_DISABLE_UPDATE_CHECK': '1', 'GDK_BACKEND': args.backend,
                   'NO_AT_BRIDGE': '1', 'GTK_A11Y': 'none', 'GTK_USE_PORTAL': '0',
                   'GIO_USE_VFS': 'local', 'GSETTINGS_BACKEND': 'memory'}
        if args.backend == 'x11':
            private['DISPLAY'] = outer
        def user(*argv, overrides=None):
            env = private | (overrides or {})
            return ['runuser', '-u', 'ubuntu', '--', 'env', '-u', 'XAUTHORITY', '-u', 'PYTHONPATH',
                    '-u', 'DISPLAY', '-u', 'TMUX', '-u', 'TMUX_PANE',
                    *[key + '=' + value for key, value in env.items()], *map(str, argv)]
        def apt(*arguments):
            result = command(['apt-get', '-o', 'Dpkg::Options::=--path-include=/usr/share/doc/aterm',
                              '-o', 'Dpkg::Options::=--path-include=/usr/share/doc/aterm/*',
                              '-y', '--no-install-recommends', '--allow-downgrades', *map(str, arguments)])
            print(json.dumps({'apt': list(map(str, arguments)), 'returncode': result.returncode}), flush=True)
            if arguments[0] == 'install':
                version, pin = ((versions[0], args.baseline_sha) if arguments[1] == args.baseline
                                else (versions[1], args.candidate_sha))
                assert Path('/usr/lib/aterm/_version.txt').read_text().splitlines() == [version, pin]
        tmux = lambda *argv: command(user('/usr/bin/tmux', '-N', '-L', 'aterm', *argv)).stdout.strip()
        config = root / 'config/aterm/config.json'
        def identities():
            found = {}
            for session in ('aterm_t_fixture', 'aterm_t_hidden'):
                values = tmux('display-message', '-p', '-t', '=' + session + ':',
                              '#{pid}:#{session_id}:#{session_created}:#{pane_id}:#{pane_pid}').split(':')
                found[session] = {'native': values, 'start_ticks': [process_start(int(values[i])) for i in (0, 4)]}
            return found
        def preserved(phase):
            assert identities() == original, phase + ': reader birth changed'
            assert all((root / 'project' / (name + '.input')).read_bytes() == b'' for name in ('fixture', 'hidden')), phase + ': input'
            deadline = time.monotonic() + 5
            while tmux('list-clients', '-t', '=aterm_t_fixture', '-F', '#{client_pid}'):
                assert time.monotonic() < deadline, phase + ': attachment left alive'
                time.sleep(.03)
            assert not tmux('list-clients', '-t', '=aterm_t_hidden', '-F', '#{client_pid}'), phase + ': retained reader attached'
        def desktop_choice():
            script = ('from gi.repository import Gio\n'
                      'entry=Gio.DesktopAppInfo.new("io.github.aterm.Aterm.desktop")\n'
                      'assert entry is not None\nprint(entry.get_filename())\n')
            return command(user('/usr/bin/python3', '-IB', '-c', script)).stdout.strip()
        def gui(phase, source, action, version, name):
            result = command(user('dbus-run-session', '--config-file=' + str(REPO / 'tests/acceptance/isolated-session.conf'),
                                   '--', '/usr/bin/python3', '-IB', str(Path(__file__).resolve()), '--worker',
                                   source, action, version, root / 'project', name, args.output / (phase + '.png')), timeout=45, check=False)
            (args.output / (phase + '.log')).write_text(result.stdout + result.stderr)
            assert result.returncode == 0, phase + ': ' + (result.stdout + result.stderr)[-4096:]
            preserved(phase)
            assert layout.read_bytes() == layout_bytes
            records.append({'phase': phase, 'source': str(source), 'version': version, 'native_controls': True,
                            'zero_input': True, 'same_process_births': True})
        def normal_launch(phase, launcher, *, fresh_profile=False):
            """Launch the unmodified entry point; observe native mapping, then end only that GUI."""
            overrides = {'WAYLAND_DEBUG': 'client'} if args.backend == 'wayland' else {}
            if fresh_profile:
                profile = root / ('config-' + phase)
                profile.mkdir(mode=0o700)
                (profile / 'aterm').mkdir(mode=0o700)
                for path in (profile, profile / 'aterm'):
                    os.chown(path, 1000, 1000)
                copied = profile / 'aterm/config.json'
                copied.write_bytes(config.read_bytes())
                os.chown(copied, 1000, 1000)
                copied.chmod(0o600)
                overrides['XDG_CONFIG_HOME'] = str(profile)
            pid_file = root / 'project' / (phase + '.pid')
            log_file = args.output / (phase + '-normal.log')
            with log_file.open('w') as stream:
                child = subprocess.Popen(user('dbus-run-session',
                    '--config-file=' + str(REPO / 'tests/acceptance/isolated-session.conf'), '--', '/bin/sh', '-c',
                    'printf "%s" "$$" > "$1"; shift; exec "$@"', 'desktop-probe', pid_file, launcher,
                    overrides=overrides), stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
                descriptor, mapped = None, False
                try:
                    deadline = time.monotonic() + 12
                    while time.monotonic() < deadline:
                        assert child.poll() is None, phase + ': normal entry point exited'
                        if pid_file.exists() and descriptor is None:
                            pid = int(pid_file.read_text())
                            descriptor = os.pidfd_open(pid)
                            birth = process_start(pid)
                            uid = Path('/proc', str(pid), 'status').read_text().split('Uid:')[1].splitlines()[0].split()
                            assert uid == ['1000'] * 4
                        clients = tmux('list-clients', '-t', '=aterm_t_fixture', '-F', '#{client_pid}')
                        if descriptor is not None and clients:
                            if args.backend == 'x11':
                                windows = command(['xdotool', 'search', '--all', '--onlyvisible', '--pid', str(pid),
                                                   '--name', '^ATerm'], check=False).stdout.strip()
                                mapped = bool(windows)
                            else:
                                text = log_file.read_text()
                                mapped = ('set_title("ATerm' in text and 'xdg_toplevel' in text
                                          and bool(re.search(r'wl_surface[^\n]*\.attach\(.*wl_buffer', text)))
                            if mapped:
                                break
                        time.sleep(.03)
                    assert mapped, phase + ': normal launcher did not map and attach'
                    capture_display(args.output / (phase + '-normal.png'),
                                    os.environ | private | {'DISPLAY': outer, 'GDK_BACKEND': 'x11'})
                    assert process_start(pid) == birth and identities() == original
                finally:
                    if descriptor is not None:
                        try:
                            signal.pidfd_send_signal(descriptor, signal.SIGTERM)
                        except ProcessLookupError:
                            pass  # Failure cleanup only; an exited child cannot become another target.
                        os.close(descriptor)
                    elif child.poll() is None:
                        os.killpg(child.pid, signal.SIGTERM)
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        os.killpg(child.pid, signal.SIGKILL)
                        child.wait(timeout=5)
            preserved(phase)
            assert layout.read_bytes() == layout_bytes
            records.append({'phase': phase, 'normal_entrypoint': str(launcher), 'uid': 1000,
                            'mapped_and_attached': True, 'same_process_births': True, 'zero_input': True,
                            'termination': 'forced GUI SIGTERM, not ordinary Quit', 'fresh_metadata_clone': fresh_profile})
        try:
            if args.backend == 'wayland':
                # Pixman's X11 output uses MIT-SHM. Its private X server must
                # share the GUI user's uid, rather than the root apt runner's.
                with (args.output / 'xvfb.log').open('w') as console:
                    outer_server = subprocess.Popen(user('Xvfb', '-displayfd', '1', '-screen', '0',
                        '1600x1000x24', '-ac'), stdout=subprocess.PIPE, stderr=console,
                        text=True, start_new_session=True)
                assert select.select([outer_server.stdout], [], [], 8)[0], 'Private Xvfb startup deadline'
                number = outer_server.stdout.readline().strip()
                assert number.isdecimal() and outer_server.poll() is None
                outer = ':' + number
                private['WAYLAND_DISPLAY'] = 'aterm-debian-gui'
                log = args.output / 'weston.log'
                with (args.output / 'weston-console.log').open('w') as console:
                    compositor = subprocess.Popen(user('weston', '--backend=x11', '--renderer=pixman', '--shell=kiosk',
                        '--no-config', '--idle-time=0', '--width=1600', '--height=1000', '--socket=aterm-debian-gui',
                        '--log=' + str(log), overrides={'DISPLAY': outer}), stdout=console, stderr=subprocess.STDOUT)
                deadline = time.monotonic() + 8
                while not (root / 'runtime/aterm-debian-gui').is_socket():
                    assert compositor.poll() is None and time.monotonic() < deadline, (
                        'Private compositor startup failed: ' +
                        (log.read_text() if log.exists() else '') +
                        (args.output / 'weston-console.log').read_text())
                    time.sleep(.03)
                match = re.search(r'window id ([0-9]+)', log.read_text())
                assert match
                private.update(AD_TEST_OUTER_DISPLAY=outer, AD_TEST_OUTER_WINDOW=match[1])
            actor = root / 'reader.py'
            actor.write_text('import os,select,sys,time,tty\nfrom pathlib import Path\ntty.setraw(0)\n'
                             'Path(sys.argv[1]).touch();Path(sys.argv[2]).touch()\nend=time.monotonic()+420\n'
                             'while time.monotonic()<end:\n'
                             ' if select.select([0],[],[],.05)[0]:\n'
                             '  with open(sys.argv[1],"ab") as out:out.write(os.read(0,4096))\n')
            for name in ('fixture', 'hidden'):
                command(user('/usr/bin/tmux', '-L', 'aterm', '-f', '/dev/null', 'new-session', '-d', '-s',
                             'aterm_t_' + name, '/usr/bin/python3', actor, root / 'project' / (name + '.input'),
                             root / 'project' / (name + '.ready')))
                deadline = time.monotonic() + 5
                while not (root / 'project' / (name + '.ready')).exists():
                    assert time.monotonic() < deadline
                    time.sleep(.02)
            original = identities()
            apt('install', args.baseline)
            command(user('/usr/bin/python3', '-IB', Path(__file__).resolve(), '--worker', '/usr/lib/aterm', 'seed',
                         versions[0], root / 'project', 'Project', args.output / 'seed.png'))
            original_config = config.read_bytes()
            layout, = (config.parent / 'sets').glob('*.json')
            layout_bytes = layout.read_bytes()
            gui('baseline', Path('/usr/lib/aterm'), 'read', versions[0], 'Project')
            assert config.read_bytes() == original_config
            apt('install', args.candidate)
            assert Path('/usr/lib/aterm/_version.txt').read_text().splitlines() == [versions[1], args.candidate_sha]
            normal_launch('package-entrypoint', Path('/usr/bin/aterm'))
            assert desktop_choice() == '/usr/share/applications/io.github.aterm.Aterm.desktop'
            gui('upgrade-save', Path('/usr/lib/aterm'), 'rename', versions[1], 'Project')
            upgraded = config.read_bytes()
            assert json.loads(upgraded)['version'] == 5
            backup = config.with_name('config.json.pre-v5')
            assert backup.read_bytes() == original_config
            gui('upgrade-restart', Path('/usr/lib/aterm'), 'read', versions[1], 'Project updated')
            assert config.read_bytes() == upgraded
            apt('install', args.baseline)
            refusal = command(user('/usr/bin/python3', '-IB', Path(__file__).resolve(), '--worker', '/usr/lib/aterm',
                                   'reject', versions[0], root / 'project', 'Project', args.output / 'reject.png'))
            (args.output / 'downgrade-refusal.log').write_text(refusal.stdout + refusal.stderr)
            assert config.read_bytes() == upgraded
            # Explicit documented rollback; retain the newer bytes separately.
            (root / 'project/newer-config.json').write_bytes(upgraded)
            command(user('/usr/bin/python3', '-IB', '-c',
                         'from pathlib import Path;import sys;Path(sys.argv[1]).write_bytes(Path(sys.argv[2]).read_bytes())', config, backup))
            gui('rollback-reopen', Path('/usr/lib/aterm'), 'read', versions[0], 'Project')
            assert config.read_bytes() == original_config
            apt('install', args.candidate)
            export = root / 'source'
            export.mkdir()
            with tarfile.open(args.archive) as archive:
                archive.extractall(export, filter='data')
            source = export / ('aterm-' + versions[1])
            assert (source / '_version.txt').read_text().splitlines() == [versions[1], args.candidate_sha]
            command(user('/usr/bin/python3', source / 'bin/install-desktop'))
            entry = root / 'data/applications/io.github.aterm.Aterm.desktop'
            assert 'Exec=' + str(source / 'bin/aterm') in entry.read_text()
            assert desktop_choice() == str(entry)
            data_files = {path: path.read_bytes() for path in (root / 'data').rglob('*') if path.is_file()}
            assert len(list((root / 'data/icons/hicolor').glob('*/apps/aterm.png'))) == 8
            gui('source-save', source, 'rename', versions[1], 'Project')
            gui('package-reads-source-save', Path('/usr/lib/aterm'), 'read', versions[1], 'Project updated')
            assert all(path.read_bytes() == data for path, data in data_files.items())
            parked = root / 'data/aterm/io.github.aterm.Aterm.desktop.pinned'
            move = ('from pathlib import Path;import sys;target=Path(sys.argv[2]);'
                    'target.parent.mkdir(parents=True,exist_ok=True);Path(sys.argv[1]).rename(target)')
            command(user('/usr/bin/python3', '-IB', '-c', move, entry, parked))
            assert desktop_choice() == '/usr/share/applications/io.github.aterm.Aterm.desktop'
            command(user('/usr/bin/python3', '-IB', '-c', move, parked, entry))
            assert desktop_choice() == str(entry)
            apt('remove', 'aterm')
            assert not Path('/usr/bin/aterm').exists() and not Path('/usr/lib/aterm').exists()
            gui('source-after-remove', source, 'read', versions[1], 'Project updated')
            apt('install', args.candidate)
            gui('reinstall-reopen', Path('/usr/lib/aterm'), 'read', versions[1], 'Project updated')
            assert desktop_choice() == str(entry)
            apt('purge', 'aterm')
            installed_paths = [Path('/usr/bin/aterm'), Path('/usr/lib/aterm'), Path('/usr/share/doc/aterm'),
                               Path('/usr/share/applications/io.github.aterm.Aterm.desktop')]
            installed_paths.extend(Path(f'/usr/share/icons/hicolor/{size}x{size}/apps/aterm.png')
                                   for size in (16, 24, 32, 48, 64, 128, 256, 512))
            assert all(not path.exists() for path in installed_paths)
            gui('source-after-purge', source, 'read', versions[1], 'Project updated')
            normal_launch('source-entrypoint', source / 'bin/aterm', fresh_profile=True)
            assert desktop_choice() == str(entry)
            assert all(path.read_bytes() == data for path, data in data_files.items())
            preserved('final')
            result = {'display': args.backend, 'phases': records, 'original_identities': original,
                      'baseline_sha': args.baseline_sha, 'candidate_sha': args.candidate_sha,
                      'original_config_sha256': hashlib.sha256(original_config).hexdigest(),
                      'original_layout_sha256': hashlib.sha256(layout_bytes).hexdigest(),
                      'zero_input': True, 'normal_entrypoint_covered': True,
                      'desktop_precedence': ['system', 'source', 'system', 'source']}
            (args.output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
            print(json.dumps(result), flush=True)
        finally:
            command(user('/usr/bin/tmux', '-N', '-L', 'aterm', 'kill-server'), check=False)
            if compositor is not None:
                compositor.terminate()
                try:
                    compositor.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    compositor.kill()
                    compositor.wait(timeout=3)
            if outer_server is not None:
                if outer_server.poll() is None:
                    os.killpg(outer_server.pid, signal.SIGTERM)
                try:
                    outer_server.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    os.killpg(outer_server.pid, signal.SIGKILL)
                    outer_server.wait(timeout=3)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--worker']:
        worker(*sys.argv[2:])
    else:
        main()
