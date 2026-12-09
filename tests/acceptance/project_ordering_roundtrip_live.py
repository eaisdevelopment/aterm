"""Observe WM-06 order/mode restoration in fresh private GUI processes.

The caller supplies its independent fixture order and original raw-reader
identities. Startup recovery uses the disclosed component fixture API; the
named-layout load runs the production controller with a native confirmation.
This is neither normal-launch mapping nor human comprehension evidence.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from tests.acceptance.isolation import require_isolated_environment


def run_round_trips(root: Path, output: Path, expected: dict) -> None:
    """Run two actual GUI lifetimes without replacing the caller's server."""
    require_isolated_environment(__file__)
    document = root / 'ordering-roundtrip.json'
    document.write_text(json.dumps(expected))
    bus = Path(__file__).with_name('isolated-session.conf')
    gui_pids = []
    for phase in ('alphabetical', 'manual'):
        with (output / f'{os.environ["GDK_BACKEND"]}-ordering-{phase}.log').open('w') as log:
            subprocess.run(['dbus-run-session', f'--config-file={bus}', '--', sys.executable,
                            '-B', str(Path(__file__)), str(root), str(output), phase],
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=45)
        report = json.loads((output / f'{os.environ["GDK_BACKEND"]}-ordering-{phase}.json').read_text())
        gui_pids.append(report['gui_pid'])
    assert len(set(gui_pids)) == 2 and expected['parent_pid'] not in gui_pids


def worker(root: Path, output: Path, phase: str) -> None:
    """Check independent expected rows, real reload and original process births."""
    require_isolated_environment(__file__)
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    from gi.repository import Gdk, GLib, Gtk
    from aterm.app import create_application
    from aterm.config import load_config, resolve_config_path
    from aterm.navigator import COL_ID
    from tests.acceptance.workspace_startup_fixture import activate_saved_workspace_fixture
    from tests.waiting import iterate_gtk, wait_until

    expected = json.loads((root / 'ordering-roundtrip.json').read_text())
    backend = os.environ['GDK_BACKEND']
    pointer_env = os.environ.copy()
    if backend == 'x11':
        gi.require_version('GdkX11', '3.0')
        from gi.repository import GdkX11
    else:
        pointer_env['DISPLAY'] = os.environ['AD_TEST_OUTER_DISPLAY']
    checks, commands, failures = [], [], []
    app = create_application('/usr/bin/tmux')

    def check(name, condition):
        print(json.dumps({'ordering_roundtrip_check': name, 'passed': bool(condition),
                          'phase': phase, 'gui_pid': os.getpid()}), flush=True)
        assert condition, name
        checks.append(name)

    def until(predicate):
        return wait_until(predicate, timeout=8, iterate=iterate_gtk)

    def identities():
        result, ticks = {}, {}
        for key in expected['identities']:
            session = 'aterm_t_' + key.removeprefix('p_')
            value = subprocess.check_output(
                ['/usr/bin/tmux', '-N', '-L', 'aterm', 'display-message', '-p', '-t', '=' + session + ':',
                 '#{session_id}:#{session_created}:#{pane_id}:#{pane_pid}'], text=True, timeout=3).strip()
            result[key] = value
            ticks[key] = int(Path('/proc', value.split(':')[-1], 'stat').read_text()
                             .rsplit(')', 1)[1].split()[19])
        return result, ticks

    def preserved():
        return (identities() == (expected['identities'], expected['start_ticks'])
                and all(not (Path(path) / 'input').read_bytes() for path in expected['paths'].values()))

    def assert_order(mode):
        state = app.state
        check('restored mode ' + mode, state.project_order == mode)
        check('restored group order', [group.id for group in state.groups] == ['g_work', 'g_other'])
        check('stored manual order retained', [p.id for p in state.groups[0].projects] == expected['manual'])
        nav = app.navigator
        check('rendered order ' + mode, until(lambda: [row[COL_ID] for row in nav.store[0].iterchildren()]
                                               == expected[mode]))
        check('project identities and paths retained', all(
            any(p.id == key and p.path == path for g in state.groups for p in g.projects)
            for key, path in expected['paths'].items()))
        check('same raw readers and no input', preserved())

    def confirm_layout():
        dialog = next((w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.MessageDialog)
                       and w.get_mapped() and w.props.text == 'Load layout "Manual ordering roundtrip"?'), None)
        if dialog is None or any(p.poll() is None for p in commands):
            return GLib.SOURCE_CONTINUE
        if any(p.returncode for p in commands):
            raise AssertionError('Native layout confirmation command failed')
        xid = (str(GdkX11.X11Window.get_xid(dialog.get_window())) if backend == 'x11'
               else os.environ['AD_TEST_OUTER_WINDOW'])
        if not dialog.has_toplevel_focus():
            commands.append(subprocess.Popen(['xdotool', 'windowfocus', xid], env=pointer_env))
            return GLib.SOURCE_CONTINUE
        button = dialog.get_widget_for_response(Gtk.ResponseType.OK)
        check('mapped layout confirmation button', button is not None and button.get_mapped())
        x, y = button.translate_coordinates(dialog, button.get_allocated_width() // 2,
                                            button.get_allocated_height() // 2)
        origin = dialog.get_window().get_origin()
        print(json.dumps({'layout_confirmation_click': [origin[-2] + x, origin[-1] + y],
                          'dialog_origin': list(origin), 'dialog_size': list(dialog.get_size()),
                          'focus': dialog.get_focus().__gtype__.name if dialog.get_focus() else None}), flush=True)
        def pressed(_widget, event):
            print(json.dumps({'layout_confirmation_button_press': [event.x, event.y]}), flush=True)
            return False
        button.connect('button-press-event', pressed)
        button.connect('clicked', lambda *_: print(json.dumps({'layout_confirmation_button_clicked': True}), flush=True))
        commands.append(subprocess.Popen(['xdotool', 'mousemove', str(origin[-2] + x),
                                          str(origin[-1] + y), 'click', '1'], env=pointer_env))
        return GLib.SOURCE_REMOVE

    def guarded_confirmation():
        try:
            return confirm_layout()
        except Exception as error:
            failures.append(str(error))
            for window in Gtk.Window.list_toplevels():
                if isinstance(window, Gtk.MessageDialog) and window.get_mapped():
                    window.response(Gtk.ResponseType.CANCEL)  # failure cleanup, never acceptance
            return GLib.SOURCE_REMOVE

    timer = None
    try:
        check('fresh private application registration', app.register(None) and not app.get_is_remote())
        check('new GUI process', os.getpid() != expected['parent_pid'])
        activate_saved_workspace_fixture(app)
        check('actual native backend', Gdk.Display.get_default().__gtype__.name == {
            'x11': 'GdkX11Display', 'wayland': 'GdkWaylandDisplay'}[backend])
        check('fresh GUI mapped', until(lambda: app.window.get_mapped()))
        assert_order(phase)
        if phase == 'alphabetical':
            saved, = [entry for entry in app.layouts.list_saved() if entry.name == 'Manual ordering roundtrip']
            timer = GLib.timeout_add(30, guarded_confirmation)
            print(json.dumps({'layout_load_requested': saved.id}), flush=True)
            app.layouts.request_load(saved.id, saved.name)
            print(json.dumps({'layout_load_request_returned': True}), flush=True)
            check('native load confirmation completed', not failures and bool(commands)
                  and until(lambda: all(p.poll() == 0 for p in commands)))
            check('named layout restored manual mode', until(lambda: app.state.project_order == 'manual'))
            assert_order('manual')
            durable = load_config(resolve_config_path())
            check('loaded mode and order persisted', durable.project_order == 'manual'
                  and [p.id for p in durable.groups[0].projects] == expected['manual'])
        app.on_quit()
        check('normal quit completes', until(lambda: app.window is None))
        check('normal quit preserves raw readers', preserved())
        report = {'phase': phase, 'display': backend, 'gui_pid': os.getpid(), 'checks': checks, 'same_panes': True,
                  'same_process_births': True, 'zero_input': True,
                  'startup': 'explicit component fixture API; not normal launch/recovery acceptance',
                  'named_load': 'production controller plus native confirmation' if phase == 'alphabetical' else None}
        (output / f'{backend}-ordering-{phase}.json').write_text(json.dumps(report, indent=2) + '\n')
        print(json.dumps(report), flush=True)
    finally:
        if timer is not None and GLib.MainContext.default().find_source_by_id(timer) is not None:
            GLib.source_remove(timer)
        for process in commands:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=3)
        if app.window is not None:
            app.window.destroy()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('phase', choices=('alphabetical', 'manual'))
    arguments = parser.parse_args()
    worker(arguments.root, arguments.output, arguments.phase)
