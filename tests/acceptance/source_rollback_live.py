"""Install pinned source releases and roll back beside the same private readers.

This supplies source-installer rollback evidence only. It does not automatically
promote spec016/SC-006's separate installed new-row or human requirements.
Run only in the independently capped, offline systemd Docker package fixture.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
import time

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from tests.acceptance.debian_gui_lifecycle import command, process_start  # noqa: E402

BASELINE = 'b6ab9d17711b4870f40b42bfc5917b231e114e01'
ENTRY = 'io.github.aterm.Aterm.desktop'


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--candidate-sha', required=True)
    parser.add_argument('--backend', choices=('x11', 'wayland'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--historical-rows', action='store_true',
                        help='Also run installed continuity, labels/rename and Files rows on this server')
    args = parser.parse_args()
    if (os.getuid() != 0 or not Path('/.dockerenv').is_file()
            or Path('/proc/1/comm').read_text().strip() != 'systemd'
            or os.environ.get('ATERM_SOURCE_ROLLBACK_DISPOSABLE') != '1'
            or {path.name for path in Path('/sys/class/net').iterdir()} != {'lo'}):
        parser.error('Requires the opted-in offline systemd Docker fixture')
    group = Path('/sys/fs/cgroup') / Path('/proc/self/cgroup').read_text().strip().split('::', 1)[1].lstrip('/')
    if (not 0 < int((group / 'memory.max').read_text()) <= 1792 * 1024**2
            or not 0 < int((group / 'pids.max').read_text()) <= 448
            or (group / 'memory.swap.max').read_text().strip() != '0'
            or (group / 'memory.oom.group').read_text().strip() != '1'):
        parser.error('Requires independently bounded service memory/tasks/no swap/OOM group')
    if not re.fullmatch('[0-9a-f]{40}', args.candidate_sha):
        parser.error('Full candidate source pin required')
    sources = {'1.0.0': (args.baseline, BASELINE)}
    marker = (args.candidate / '_version.txt').read_text().splitlines()
    if len(marker) != 2 or marker[1] != args.candidate_sha or marker[0] == '1.0.0':
        parser.error('Candidate source marker differs')
    candidate_version = marker[0]
    sources[candidate_version] = (args.candidate, args.candidate_sha)
    for version, (source, pin) in sources.items():
        if (source.resolve() != source or not source.is_dir()
                or (source / '_version.txt').read_text().splitlines() != [version, pin]
                or not (source / 'bin/install-desktop').is_file()):
            parser.error('Explicit pinned exported source tree required')
    if args.output.parent != Path('/evidence') or args.output.exists():
        parser.error('New /evidence child output required')
    args.output.mkdir(mode=0o700)
    os.chown(args.output, 1000, 1000)
    records, compositor, xserver = [], None, None
    historical_original = None
    with tempfile.TemporaryDirectory(prefix='aterm-source-rollback-') as temporary:
        root = Path(temporary)
        os.chown(root, 1000, 1000)
        root.chmod(0o700)
        for name in ('home', 'data', 'config', 'runtime', 'tmux', 'project'):
            path = root / name
            path.mkdir(mode=0o700)
            os.chown(path, 1000, 1000)
        private = {'HOME': str(root / 'home'), 'XDG_DATA_HOME': str(root / 'data'),
                   'XDG_CONFIG_HOME': str(root / 'config'), 'XDG_RUNTIME_DIR': str(root / 'runtime'),
                   'TMUX_TMPDIR': str(root / 'tmux'), 'ATERM_TELEMETRY_RUNTIME': str(root / 'runtime'),
                   'ATERM_NO_SCOPE': '1', 'ATERM_DISABLE_UPDATE_CHECK': '1', 'GDK_BACKEND': args.backend,
                   'GTK_USE_PORTAL': '0', 'GIO_USE_VFS': 'local', 'GSETTINGS_BACKEND': 'memory',
                   'NO_AT_BRIDGE': '1', 'GTK_A11Y': 'none'}

        def user(*argv, overrides=None):
            environment = private | (overrides or {})
            return ['/usr/sbin/runuser', '-u', 'ubuntu', '--', '/usr/bin/env',
                    '-u', 'XAUTHORITY', '-u', 'PYTHONPATH', '-u', 'DISPLAY', '-u', 'TMUX', '-u', 'TMUX_PANE',
                    *[key + '=' + value for key, value in environment.items()], *map(str, argv)]

        def tmux(*argv):
            return command(user('/usr/bin/tmux', '-N', '-L', 'aterm', *argv)).stdout.strip()

        def identities(names=('fixture', 'hidden')):
            answer = {}
            for name in names:
                values = tmux('display-message', '-p', '-t', '=aterm_t_' + name + ':',
                              '#{pid}:#{session_id}:#{session_created}:#{pane_id}:#{pane_pid}').split(':')
                assert len(values) == 5
                answer[name] = {'native': values,
                                'births': [process_start(int(values[index])) for index in (0, 4)]}
            return answer

        def preserved(phase):
            assert identities() == original, phase + ': process identity changed'
            if historical_original is not None:
                assert identities(historical_original) == historical_original, phase + ': historical actor panes changed'
            assert all((root / 'project' / (name + '.input')).read_bytes() == b''
                       for name in ('fixture', 'hidden')), phase + ': unexpected input'
            deadline = time.monotonic() + 5
            while tmux('list-clients', '-F', '#{client_pid}'):
                assert time.monotonic() < deadline, phase + ': attachment remained alive'
                time.sleep(.03)

        def installed(source):
            result = command(user('/usr/bin/python3', '-IB', source / 'bin/install-desktop'))
            entry = root / 'data/applications' / ENTRY
            assert 'Exec=' + str(source / 'bin/aterm') in entry.read_text()
            chosen = command(user('/usr/bin/python3', '-IB', '-c',
                'from gi.repository import Gio;entry=Gio.DesktopAppInfo.new("' + ENTRY + '");'
                'assert entry is not None;print(entry.get_filename())')).stdout.strip()
            assert chosen == str(entry)
            (args.output / (source.name + '-install.log')).write_text(result.stdout + result.stderr)
            return hashlib.sha256(entry.read_bytes()).hexdigest()

        worker = REPO / 'tests/acceptance/debian_gui_lifecycle.py'
        config = root / 'config/aterm/config.json'

        def gui(phase, source, action, version, name):
            result = command(user('dbus-run-session',
                '--config-file=' + str(REPO / 'tests/acceptance/isolated-session.conf'), '--',
                '/usr/bin/python3', '-IB', worker, '--worker', source, action, version,
                root / 'project', name, args.output / (phase + '.png')), timeout=45, check=False)
            (args.output / (phase + '.log')).write_text(result.stdout + result.stderr)
            assert result.returncode == 0, phase + ': actual source GUI failed'
            preserved(phase)
            records.append({'phase': phase, 'source': str(source), 'version': version,
                            'native_controls': action == 'rename', 'api_activation': True,
                            'same_process_births': True, 'zero_input': True})

        try:
            console = (args.output / 'display.log').open('w')
            try:
                xserver = subprocess.Popen(user('Xvfb', '-displayfd', '1', '-screen', '0',
                    '1600x1000x24', '-ac'), stdout=subprocess.PIPE, stderr=console)
                assert select.select([xserver.stdout], [], [], 5)[0], 'Private X server deadline'
                number = xserver.stdout.readline().decode().strip()
                assert number.isdigit() and xserver.poll() is None
                outer = ':' + number
                if args.backend == 'x11':
                    private['DISPLAY'] = outer
                else:
                    private['WAYLAND_DISPLAY'] = 'aterm-source-rollback'
                    log = args.output / 'weston.log'
                    compositor = subprocess.Popen(user('weston', '--backend=x11', '--renderer=pixman',
                        '--shell=kiosk', '--no-config', '--idle-time=0', '--width=1600', '--height=1000',
                        '--socket=' + private['WAYLAND_DISPLAY'], '--log=' + str(log),
                        overrides={'DISPLAY': outer}), stdout=console, stderr=console)
                    deadline = time.monotonic() + 8
                    while True:
                        assert compositor.poll() is None and time.monotonic() < deadline
                        text = log.read_text() if log.exists() else ''
                        found = re.search(r'window id (\d+)', text)
                        if found and (root / 'runtime' / private['WAYLAND_DISPLAY']).is_socket():
                            private.update(AD_TEST_OUTER_WINDOW=found[1], AD_TEST_OUTER_DISPLAY=outer)
                            break
                        time.sleep(.03)
                actor = root / 'reader.py'
                actor.write_text('import os,select,sys,time,tty\nfrom pathlib import Path\n'
                    'tty.setraw(0)\nPath(sys.argv[1]).touch()\nPath(sys.argv[2]).touch()\n'
                    'end=time.monotonic()+300\nwhile time.monotonic()<end:\n'
                    ' if select.select([0],[],[],.1)[0]:\n'
                    '  with open(sys.argv[1],"ab") as out:out.write(os.read(0,4096))\n')
                actor.chmod(0o644)
                for name in ('fixture', 'hidden'):
                    command(user('/usr/bin/tmux', '-L', 'aterm', '-f', '/dev/null', 'new-session', '-d',
                        '-s', 'aterm_t_' + name, '/usr/bin/python3', actor,
                        root / 'project' / (name + '.input'), root / 'project' / (name + '.ready')))
                deadline = time.monotonic() + 5
                while not all((root / 'project' / (name + '.ready')).exists() for name in ('fixture', 'hidden')):
                    assert time.monotonic() < deadline
                    time.sleep(.02)
                original = identities()
                baseline_entry = installed(args.baseline)
                command(user('/usr/bin/python3', '-IB', worker, '--worker', args.baseline, 'seed',
                    '1.0.0', root / 'project', 'Project', args.output / 'seed.png'))
                original_config = config.read_bytes()
                layout, = (config.parent / 'sets').glob('*.json')
                original_layout = layout.read_bytes()
                gui('baseline-reopen', args.baseline, 'read', '1.0.0', 'Project')
                candidate_entry = installed(args.candidate)
                assert candidate_entry != baseline_entry
                gui('candidate-save', args.candidate, 'rename', candidate_version, 'Project')
                upgraded = config.read_bytes()
                assert json.loads(upgraded)['version'] == 5
                backup = config.with_name('config.json.pre-v5')
                assert backup.read_bytes() == original_config and layout.read_bytes() == original_layout
                gui('candidate-restart', args.candidate, 'read', candidate_version, 'Project updated')
                assert config.read_bytes() == upgraded
                historical = None
                if args.historical_rows:
                    from tests.acceptance.installed_historical_rows import prepare
                    directory = args.output / 'historical'
                    actors = prepare(args.candidate, directory)
                    os.chown(directory, 1000, 1000)
                    historical = []
                    for name in ('continuity', 'terminal', 'files'):
                        profile = root / (name + '-config')
                        profile.mkdir(mode=0o700)
                        os.chown(profile, 1000, 1000)
                        geometry = profile / 'aterm'
                        geometry.mkdir(mode=0o700)
                        os.chown(geometry, 1000, 1000)
                        window = geometry / 'window.json'
                        window.write_text(json.dumps({'width': 1500, 'height': 950, 'x': 0, 'y': 0}))
                        os.chown(window, 1000, 1000)
                        overrides = {'XDG_CONFIG_HOME': str(profile),
                            'PYTHONPATH': str(args.candidate) + ':' + str(args.candidate / 'tests/acceptance'),
                            'ATERM_INSTALLED_SOURCE': str(args.candidate), 'ATERM_INSTALLED_SHA': args.candidate_sha}
                        if args.backend == 'wayland':
                            command(user('xdotool', 'windowsize', private['AD_TEST_OUTER_WINDOW'], '1600', '1000',
                                         overrides={'DISPLAY': outer}))
                        phases = ('initial', 'restart') if name == 'continuity' else (name,)
                        for phase in phases:
                            argv = ([phase, str(root), '--pointer-evidence', str(directory),
                                     *(['--saved-workspace-fixture'] if phase == 'restart' else [])]
                                    if name == 'continuity' else [str(root)])
                            result = command(user('dbus-run-session',
                                '--config-file=' + str(REPO / 'tests/acceptance/isolated-session.conf'), '--',
                                '/usr/bin/python3', '-B', actors[name]['path'], *argv,
                                overrides=overrides), timeout=120, check=False)
                            (directory / (name + '-' + phase + '.log')).write_text(result.stdout + result.stderr)
                            assert result.returncode == 0, 'Installed historical row failed: ' + name + '/' + phase
                            preserved('historical-' + name + '-' + phase)
                            historical.append({'actor': name, 'phase': phase, 'exit': result.returncode,
                                               'same_original_births': True, 'zero_input': True})
                    assert config.read_bytes() == upgraded and layout.read_bytes() == original_layout
                    historical_original = identities(('workspace', 'workspace_other', 'active', 'inactive'))
                    preserved('historical-rows-complete')
                    if args.backend == 'wayland':
                        command(user('xdotool', 'windowsize', private['AD_TEST_OUTER_WINDOW'], '1600', '1000',
                                     overrides={'DISPLAY': outer}))
                assert installed(args.baseline) == baseline_entry
                result = command(user('/usr/bin/python3', '-IB', worker, '--worker', args.baseline,
                    'reject', '1.0.0', root / 'project', 'Project', args.output / 'refusal.png'))
                (args.output / 'older-loader-refusal.log').write_text(result.stdout + result.stderr)
                assert config.read_bytes() == upgraded
                preserved('older-loader-refusal')
                records.append({'phase': 'older-loader-refusal', 'newer_bytes_preserved': True,
                                'same_process_births': True, 'zero_input': True})
                (args.output / 'newer-config.json').write_bytes(upgraded)
                command(user('/usr/bin/python3', '-IB', '-c',
                    'import os,sys;from pathlib import Path;target=Path(sys.argv[1]);'
                    'pending=target.with_name("rollback-restore.tmp");'
                    'pending.write_bytes(Path(sys.argv[2]).read_bytes());pending.chmod(0o600);'
                    'os.replace(pending,target)', config, backup))
                gui('rollback-reopen', args.baseline, 'read', '1.0.0', 'Project')
                assert config.read_bytes() == original_config and layout.read_bytes() == original_layout
                report = {'backend': args.backend, 'baseline': BASELINE, 'candidate': args.candidate_sha,
                    'phases': records, 'original_identities': original,
                    'config_sha256': hashlib.sha256(original_config).hexdigest(),
                    'layout_sha256': hashlib.sha256(original_layout).hexdigest(),
                    'actual_source_installers': True, 'zero_input': True,
                    'same_private_server': True, 'native_candidate_rename': True,
                    'normal_entrypoint_mapping': 'not covered by this supporting fixture',
                    'installed_new_row_coverage': historical or 'separate and not established here',
                    'historical_actor_identities_through_rollback': historical_original,
                    'release_row_promoted': False}
                (args.output / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
                print(json.dumps({'backend': args.backend, 'source_rollback': 'pass', 'phases': len(records)}), flush=True)
            finally:
                console.close()
        finally:
            command(user('/usr/bin/tmux', '-L', 'aterm', 'kill-server'), check=False)
            for child in (compositor, xserver):
                if child is not None and child.poll() is None:
                    child.terminate()
                    try:
                        child.wait(timeout=4)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=4)


if __name__ == '__main__':
    main()
