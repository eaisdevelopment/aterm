"""Exercise actual Debian package operations only inside an opted-in disposable container.

This backend gate does not claim installed-GUI or source-install coexistence
acceptance. Keep the original pane/process births, config bytes and raw input
through install, upgrade, installed downgrade, remove, reinstall and purge.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from tests.acceptance.isolation import require_isolated_environment


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('baseline', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--baseline-sha', required=True)
    parser.add_argument('--candidate-sha', required=True)
    args = parser.parse_args()
    if (os.getuid() != 0 or not Path('/.dockerenv').is_file()
            or os.environ.get('ATERM_DEBIAN_DISPOSABLE') != '1'):
        raise SystemExit('Requires root in an explicitly opted-in disposable Docker container')
    if {path.name for path in Path('/sys/class/net').iterdir()} != {'lo'}:
        raise SystemExit('Run the disposable container with --network none')
    if any(not path.is_file() or path.parent != Path('/packages') for path in (args.baseline, args.candidate)):
        raise SystemExit('Packages must be explicit regular files mounted under /packages')
    if any(re.fullmatch(r'[0-9a-f]{40}', pin) is None for pin in (args.baseline_sha, args.candidate_sha)):
        raise SystemExit('Supply both full source pins from the package build receipts')

    def command(argv, *, check=True):
        result = subprocess.run(argv, capture_output=True, text=True, timeout=30)
        if check and result.returncode:
            raise RuntimeError(f'{argv[0]} exited {result.returncode}:\n'
                               f'{result.stdout[-4096:]}\n{result.stderr[-4096:]}')
        return result

    versions = [command(['dpkg-deb', '-f', str(path), 'Version']).stdout.strip()
                for path in (args.baseline, args.candidate)]
    assert command(['dpkg', '--compare-versions', versions[0], 'lt', versions[1]], check=False).returncode == 0
    pins = dict(zip(versions, (args.baseline_sha, args.candidate_sha)))
    assert command(['dpkg-query', '-W', '-f=${Status}', 'aterm'], check=False).stdout != 'install ok installed'
    records = []
    with tempfile.TemporaryDirectory(prefix='aterm-debian-') as directory:
        root = Path(directory)
        root.chmod(0o755)
        for name in ('home', 'config', 'tmux', 'runtime', 'project'):
            path = root / name
            path.mkdir(mode=0o700)
            os.chown(path, 1000, 1000)
        private = {'HOME': str(root / 'home'), 'XDG_CONFIG_HOME': str(root / 'config'),
                   'TMUX_TMPDIR': str(root / 'tmux'), 'XDG_RUNTIME_DIR': str(root / 'runtime'),
                   'ATERM_TELEMETRY_RUNTIME': str(root / 'runtime'), 'ATERM_NO_SCOPE': '1',
                   'ATERM_DISABLE_UPDATE_CHECK': '1'}
        os.environ.update(private)
        os.environ.pop('TMUX', None)
        os.environ.pop('TMUX_PANE', None)
        require_isolated_environment(__file__)
        user = ['runuser', '-u', 'ubuntu', '--', 'env', *[f'{key}={value}' for key, value in private.items()]]
        tmux = [*user, '/usr/bin/tmux', '-N', '-L', 'aterm']
        received, ready = root / 'project/input', root / 'project/ready'
        reader = root / 'reader.py'
        reader.write_text('import os,select,sys,time,tty\nfrom pathlib import Path\n'
                          'tty.setraw(0)\nPath(sys.argv[1]).touch()\nPath(sys.argv[2]).touch()\n'
                          'end=time.monotonic()+180\nwhile time.monotonic()<end:\n'
                          ' if select.select([0],[],[],.1)[0]:\n'
                          '  with open(sys.argv[1],"ab") as out:out.write(os.read(0,4096))\n')
        reader.chmod(0o644)

        def identity():
            values = command([*tmux, 'display-message', '-p', '-t', '=aterm_t_fixture:',
                              '#{pid}:#{session_id}:#{session_created}:#{pane_id}:#{pane_pid}']).stdout.strip().split(':')
            assert len(values) == 5
            ticks = [int(Path('/proc', values[index], 'stat').read_text().rsplit(')', 1)[1].split()[19])
                     for index in (0, 4)]
            return {'native': values, 'process_start_ticks': ticks}

        def apt(*arguments):
            # The container has --network none. --no-download also prevents
            # apt's local-file acquisition, so it is not a local .deb gate.
            # Slim Ubuntu images exclude documentation. Explicitly include
            # this package's docs so their install/removal stays in the oracle.
            result = command(['apt-get', '-o', 'Dpkg::Options::=--path-include=/usr/share/doc/aterm',
                              '-o', 'Dpkg::Options::=--path-include=/usr/share/doc/aterm/*',
                              '--no-install-recommends', '-y',
                              '--allow-downgrades', *map(str, arguments)])
            print(json.dumps({'apt': list(map(str, arguments)), 'returncode': result.returncode}), flush=True)

        config = root / 'config/aterm/config.json'
        try:
            # -N is intentionally omitted only for this explicit fixture creation.
            command([*user, '/usr/bin/tmux', '-L', 'aterm', '-f', '/dev/null', 'new-session', '-d',
                     '-s', 'aterm_t_fixture', '/usr/bin/python3', str(reader), str(received), str(ready)])
            deadline = time.monotonic() + 5
            while not ready.exists():
                assert time.monotonic() < deadline, 'Fixture reader did not start'
                time.sleep(.02)
            original = identity()
            apt('install', args.baseline)
            command([*user, '/usr/bin/python3', '-IB', '-c',
                     'import sys;sys.path.insert(0,"/usr/lib/aterm");'
                     'from aterm.config import resolve_config_path,save_config;'
                     'from aterm.model import AppState,Group,Project,Terminal;'
                     'from aterm.sets import save_set;'
                     'state=AppState([Group("g_fixture","Fixture",'
                     '[Project("p_fixture","Project",sys.argv[1],[Terminal("t_fixture","Reader")])])]);'
                     'save_config(resolve_config_path(),state);save_set(resolve_config_path(),"Preserved layout",state)',
                     str(root / 'project')])
            previous = {path: path.read_bytes() for path in config.parent.rglob('*') if path.is_file()}
            assert config in previous and len(previous) >= 2, 'Valid config and named layout were not saved'
            paths = [Path('/usr/bin/aterm'), Path('/usr/lib/aterm'), Path('/usr/share/doc/aterm'),
                     Path('/usr/share/applications/io.github.aterm.Aterm.desktop')]
            paths.extend(Path(f'/usr/share/icons/hicolor/{size}x{size}/apps/aterm.png')
                         for size in (16, 24, 32, 48, 64, 128, 256, 512))

            def record(phase, version):
                assert identity() == original, phase + ': process identity changed'
                assert received.read_bytes() == b'', phase + ': unexpected terminal input'
                assert all(path.read_bytes() == payload for path, payload in previous.items()), phase + ': metadata changed'
                if version is None:
                    assert all(not path.exists() for path in paths), phase + ': installed files remain'
                else:
                    assert command([*user, '/usr/bin/aterm', '--version']).stdout.strip() == 'ATerm ' + version
                    assert command(['dpkg-query', '-W', '-f=${Version}', 'aterm']).stdout == version
                    assert Path('/usr/lib/aterm/_version.txt').read_text().splitlines() == [version, pins[version]]
                    assert Path('/usr/share/doc/aterm/source-revision').read_text().strip() == f'v{version} {pins[version]}'
                result = {'phase': phase, 'version': version, 'identity': original, 'zero_input': True,
                          'source_revision': pins[version] if version is not None else None,
                          'preserved_metadata_files': len(previous),
                          'config_sha256': hashlib.sha256(previous[config]).hexdigest()}
                records.append(result)
                print(json.dumps(result), flush=True)

            record('clean-install', versions[0])
            apt('install', args.candidate)
            record('upgrade', versions[1])
            apt('install', args.baseline)
            record('installed-downgrade', versions[0])
            apt('remove', 'aterm')
            record('remove', None)
            apt('install', args.candidate)
            record('reinstall', versions[1])
            apt('purge', 'aterm')
            record('purge', None)
        finally:
            command([*tmux, 'kill-server'], check=False)
    print(json.dumps({'package_lifecycle': 'pass', 'phases': len(records),
                      'gui_exercised': False, 'coexistence_exercised': False}), flush=True)


if __name__ == '__main__':
    main()
