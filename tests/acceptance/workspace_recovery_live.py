"""Exercise automatic capture and native startup choices against private readers."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from tests.acceptance.isolation import require_isolated_environment

SESSIONS = ('aterm_t_one', 'aterm_t_two', 'aterm_t_hidden')


def tmux(*arguments, check=True):
    return subprocess.run(['/usr/bin/tmux', '-N', '-L', 'aterm', *arguments],
                          capture_output=True, text=True, timeout=4, check=check)


def identities():
    return {name: tmux('display-message', '-p', '-t', '=' + name + ':',
                      '#{session_id}:#{session_created}:#{pane_id}:#{pane_pid}').stdout.strip()
            for name in SESSIONS}


def quiet(root):
    return all((root / (name + '.input')).read_bytes() == b'' for name in SESSIONS)


def worker(phase: str, root: Path, output: Path) -> None:
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import GLib, Gtk
    from aterm.app import create_application
    from aterm.config import load_config, resolve_config_path
    from aterm.workspace_backups import WorkspaceHistory
    from aterm.workspace_document import decode_workspace
    from tests.waiting import iterate_gtk, wait_until

    checks, commands, choices = [], [], []
    def check(name, result):
        assert result, name
        checks.append(name)
    def until(predicate):
        return wait_until(predicate, timeout=8, iterate=iterate_gtk)
    config = resolve_config_path()
    before, config_bytes = identities(), config.read_bytes()
    history = WorkspaceHistory(config)
    old_backup = history.inspect().latest
    app = create_application('/usr/bin/tmux')
    check('private application instance', app.register(None) and not app.get_is_remote())
    pointer_env = os.environ.copy()
    backend = os.environ['GDK_BACKEND']
    if backend == 'x11':
        gi.require_version('GdkX11', '3.0')
        from gi.repository import GdkX11
    else:
        pointer_env['DISPLAY'] = os.environ['AD_TEST_OUTER_DISPLAY']
    focused, source = [], None
    if phase != 'capture':
        def choose():
            dialog = next((w for w in Gtk.Window.list_toplevels()
                           if isinstance(w, Gtk.MessageDialog) and w.get_mapped()
                           and w.get_title() == 'Recover last workspace?'), None)
            if dialog is None:
                return GLib.SOURCE_CONTINUE
            if not focused:
                xid = (str(GdkX11.X11Window.get_xid(dialog.get_window())) if backend == 'x11'
                       else os.environ['AD_TEST_OUTER_WINDOW'])
                focused.append(subprocess.Popen(['xdotool', 'windowfocus', xid], env=pointer_env))
                return GLib.SOURCE_CONTINUE
            if not dialog.has_toplevel_focus():
                return GLib.SOURCE_CONTINUE
            check('no attachment clients before startup choice', tmux('list-clients', '-F', '#{client_pid}').stdout == '')
            check('no input before startup choice', quiet(root))
            key = {'fresh': 'alt+f', 'cancel': 'alt+c', 'current': 'alt+k'}.get(phase, 'alt+r')
            choices.append(phase)
            commands.append(subprocess.Popen(['xdotool', 'key', key], env=pointer_env))
            return GLib.SOURCE_REMOVE
        source = GLib.timeout_add(30, choose)
    try:
        app.do_activate()
        if phase == 'cancel':
            check('cancel closes without replacing config', app.window is None and config.read_bytes() == config_bytes)
            check('cancel preserves backup', history.inspect().latest == old_backup)
        else:
            check('application mapped', app.window is not None and app.window.get_mapped())
            def latest():
                raw = history.inspect().latest
                return decode_workspace(raw) if raw is not None else None
            if phase == 'capture':
                app.navigator.select_project('p_one')
                app.viewers.open_file(str(root / 'one' / 'note.txt'))
                check('structural change accepted', app.layout_editor.add_group('Without manual Save'))
                check('metadata and file list backed up automatically', until(lambda: (
                    (doc := latest()) is not None and len(doc.layout.groups) == 2
                    and ('file', str(root / 'one' / 'note.txt')) in doc.tabs.get('p_one', ()))))
                check('viewer contents excluded', b'PRIVATE READER NOTE' not in history.inspect().latest)
                app.window.destroy()  # Abrupt GUI teardown, deliberately no Save/Quit.
                check('abrupt window teardown completes', app.window is None)
            elif phase == 'restore':
                check('saved groups restored', [g.name for g in app.state.groups] == ['Work', 'Without manual Save'])
                check('selected project restored', app.state.selected_project_id == 'p_one')
                check('open file restored', until(lambda: app.workspace.tab_for_viewer(
                    'p_one', str(root / 'one' / 'note.txt')) is not None))
                check('existing terminals attached', until(lambda: all(
                    (tab := app.workspace.tab_for(pid, tid)) is not None and tab.state() == 'terminal'
                    for pid, tid in [('p_one', 't_one'), ('p_two', 't_two')])))
                check('missing terminal stays ended', until(lambda: (
                    (tab := app.workspace.tab_for('p_one', 't_ended')) is not None and tab.state() == 'ended')))
                check('missing terminal never recreated', tmux('has-session', '-t', '=aterm_t_ended', check=False).returncode != 0)
                app.on_quit()
                check('normal Quit flushes backups', until(lambda: app.window is None))
            elif phase == 'current':
                check('newer saved configuration retained', [g.name for g in app.state.groups]
                      == ['Newer saved configuration', 'Without manual Save'])
                check('matching saved file references restored', until(lambda: app.workspace.tab_for_viewer(
                    'p_one', str(root / 'one' / 'note.txt')) is not None))
                app.on_quit()
                check('keep current Quit completes', until(lambda: app.window is None))
            elif phase == 'fresh':
                check('fresh workspace is empty', not app.state.groups and app.state.selected_project_id is None)
                check('live omitted ownership retained', {e.terminal.session_name for e in app.state.outside_layout} == set(SESSIONS))
                check('fresh state durable', not load_config(config).groups)
                check('tracking continues after fresh', app.layout_editor.add_group('Fresh tracking'))
                check('new workspace backed up', until(lambda: (
                    (doc := latest()) is not None and [g.name for g in doc.layout.groups] == ['Fresh tracking'])))
                check('earlier history remains', len(history.inspect().points) > 1)
                app.on_quit()
                check('fresh Quit completes', until(lambda: app.window is None))
        if phase != 'capture':
            check('one actual native startup choice', choices == [phase])
            check('native input commands exited', until(lambda: all(p.poll() is not None and p.returncode == 0
                                                                    for p in commands + focused)))
        check('all original panes survive', identities() == before)
        check('zero unintended terminal input', quiet(root))
        report = {'phase': phase, 'display': backend, 'checks': checks, 'same_panes': True, 'zero_input': True}
        output.mkdir(parents=True, exist_ok=True)
        (output / f'{backend}-{phase}.json').write_text(json.dumps(report, indent=2))
        print(json.dumps(report), flush=True)
    finally:
        if source is not None and not choices:
            GLib.source_remove(source)
        if app.window is not None:
            app.window.destroy()


def main() -> None:
    require_isolated_environment(__file__)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--phase', choices=['capture', 'restore', 'current', 'fresh', 'cancel'])
    parser.add_argument('--root', type=Path)
    args = parser.parse_args()
    if args.phase:
        worker(args.phase, args.root, args.output)
        return
    from aterm.config import load_config, save_config
    from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal
    with tempfile.TemporaryDirectory(prefix='workspace-recovery-', dir=os.environ['XDG_CONFIG_HOME']) as directory:
        root = Path(directory)
        for variable, name in [('XDG_CONFIG_HOME', 'config'), ('TMUX_TMPDIR', 'tmux'),
                               ('ATERM_TELEMETRY_RUNTIME', 'runtime')]:
            (root / name).mkdir(mode=0o700)
            os.environ[variable] = str(root / name)
        os.environ['ATERM_DISABLE_UPDATE_CHECK'] = '1'
        os.environ['ATERM_NO_SCOPE'] = '1'
        os.environ.pop('TMUX', None)
        actor = root / 'reader.py'
        actor.write_text("import os,select,sys,time,tty\nfrom pathlib import Path\n"
                         "tty.setraw(0)\nPath(sys.argv[2]).touch()\nend=time.monotonic()+300\n"
                         "while time.monotonic()<end:\n"
                         " if select.select([0],[],[],.1)[0]:\n"
                         "  with open(sys.argv[1],'ab') as f:f.write(os.read(0,4096))\n")
        try:
            for name in SESSIONS:
                (root / (name + '.input')).touch()
                subprocess.run(['/usr/bin/tmux', '-L', 'aterm', 'new-session', '-d', '-s', name,
                                sys.executable, str(actor), str(root / (name + '.input')),
                                str(root / (name + '.ready'))], check=True, capture_output=True, timeout=4)
            for name in ('one', 'two'):
                (root / name).mkdir()
            (root / 'one' / 'note.txt').write_text('PRIVATE READER NOTE\n')
            state = AppState([Group('g_work', 'Work', [
                Project('p_one', 'First', str(root / 'one'), [Terminal('t_one', 'First'), Terminal('t_ended', 'Ended')]),
                Project('p_two', 'Second', str(root / 'two'), [Terminal('t_two', 'Second')]),
            ])], outside_layout=[OutsideTerminal(Terminal('t_hidden', 'Hidden'), 'p_old', 'Previous')])
            config = root / 'config' / 'aterm' / 'config.json'
            save_config(config, state)
            bus = Path(__file__).with_name('isolated-session.conf')
            for phase in ('capture', 'restore', 'current', 'fresh', 'cancel'):
                if phase == 'current':
                    # Simulate the canonical write succeeding just before a
                    # crash, while its automatic backup is still pending.
                    newer = load_config(config)
                    newer.groups[0].rename('Newer saved configuration')
                    save_config(config, newer)
                subprocess.run(['dbus-run-session', f'--config-file={bus}', '--', sys.executable,
                                '-m', 'tests.acceptance.workspace_recovery_live', str(args.output),
                                '--phase', phase, '--root', str(root)], check=True, timeout=45)
            assert quiet(root)
        finally:
            tmux('kill-server', check=False)


if __name__ == '__main__':
    main()
