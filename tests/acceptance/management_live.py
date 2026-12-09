"""Native management actions against isolated raw readers; destructive scopes are explicit."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from tests.acceptance.isolation import require_isolated_environment
from tests.acceptance.workspace_recovery_live import SESSIONS, identities, tmux


def main() -> None:
    require_isolated_environment(__file__)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--refresh-history-race', action='store_true',
                        help='Force an inventory read between native History focus and activation')
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='management-', dir=os.environ['XDG_CONFIG_HOME']) as directory:
        root = Path(directory)
        for variable, name in [('XDG_CONFIG_HOME', 'config'), ('TMUX_TMPDIR', 'tmux'),
                               ('ATERM_TELEMETRY_RUNTIME', 'runtime')]:
            (root / name).mkdir(mode=0o700)
            os.environ[variable] = str(root / name)
        os.environ.pop('TMUX', None)
        os.environ['ATERM_NO_SCOPE'] = '1'
        os.environ['ATERM_DISABLE_UPDATE_CHECK'] = '1'
        import gi
        gi.require_version('Gtk', '3.0')
        gi.require_version('Gdk', '3.0')
        from gi.repository import Gdk, GLib, Gtk
        from aterm.app import create_application
        from aterm.config import resolve_config_path, save_config
        from aterm.management import read_inventory
        from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal, iter_projects
        from aterm.supervisor_state import SUPERVISOR_PROJECT
        from aterm.tmux_preferences import load_tmux_preferences
        from tests.waiting import iterate_gtk, wait_until

        checks, interactions, commands = [], [], []
        trace, connected_vtes = [], set()
        last_heartbeat = time.monotonic()
        maximum_heartbeat_gap = 0.0

        def record(kind, **detail):
            trace.append({'kind': kind, 'time': time.monotonic(), **detail})
            assert len(trace) <= 4096, 'Bounded fixture input trace exceeded'

        def heartbeat():
            nonlocal last_heartbeat, maximum_heartbeat_gap
            now = time.monotonic()
            gap = now - last_heartbeat
            maximum_heartbeat_gap = max(maximum_heartbeat_gap, gap)
            if gap > .2:
                record('main-context-gap', seconds=gap)
            last_heartbeat = now
            return GLib.SOURCE_CONTINUE

        heartbeat_source = GLib.timeout_add(50, heartbeat)

        def observe_vtes():
            if app is None:
                return
            for project in iter_projects(app.state):
                for terminal in project.terminals:
                    tab = app.workspace.tab_for(project.id, terminal.id)
                    vte = getattr(tab, '_vte', None)
                    if vte is None or vte in connected_vtes:
                        continue
                    connected_vtes.add(vte)
                    name = terminal.session_name
                    record('observe-vte', session=name, mapped=vte.get_mapped(),
                           attached=tab._attached)
                    vte.connect('commit', lambda _vte, text, _size, name=name:
                                record('vte-commit', session=name,
                                       data=text.encode('utf-8').hex()))
                    def key_event(_vte, event, name=name):
                        record('vte-key-event', session=name, event=int(event.type),
                               key=Gdk.keyval_name(event.keyval), modifiers=int(event.state))
                        return False
                    vte.connect('key-press-event', key_event)
                    vte.connect('key-release-event', key_event)

        def check(name, condition):
            observe_vtes()
            record('check', name=name, passed=bool(condition))
            assert condition, name
            checks.append(name)
        def until(predicate, timeout=8):
            return wait_until(predicate, timeout=timeout, iterate=iterate_gtk)
        def quiet():
            received = {path.name: path.read_bytes()[:128].hex() for path in root.glob('*.input') if path.stat().st_size}
            if received:
                print(json.dumps({'unexpected_fixture_input': received, 'after': checks[-1:],
                                  'trace': trace, 'maximum_main_context_gap': maximum_heartbeat_gap,
                                  'reader_trace': {path.name: path.read_text()
                                                   for path in root.glob('*.input.trace')}}), flush=True)
            return not received
        def descendants(widget):
            yield widget
            if isinstance(widget, Gtk.Container):
                for child in widget.get_children():
                    yield from descendants(child)
        backend, environment = os.environ['GDK_BACKEND'], os.environ.copy()
        if backend == 'x11':
            gi.require_version('GdkX11', '3.0')
            from gi.repository import GdkX11
        else:
            environment['DISPLAY'] = os.environ['AD_TEST_OUTER_DISPLAY']
        def sequence(*steps):
            script = ('import json,subprocess,sys\nfor step in json.loads(sys.argv[1]):\n'
                      ' subprocess.run(["xdotool",*step],check=True,timeout=3)\n')
            commands.append(subprocess.Popen([sys.executable, '-c', script, json.dumps(steps)], env=environment))
        def key(value):
            sequence(['key', '--clearmodifiers', value])
        def drained():
            return not commands or commands[-1].poll() is not None
        def focus(window):
            Gdk.Display.get_default().sync()
            xid = (str(GdkX11.X11Window.get_xid(window.get_window())) if backend == 'x11'
                   else os.environ['AD_TEST_OUTER_WINDOW'])
            sequence(['windowfocus', xid])
        def main_click(widget):
            focus(app.window)
            check('main window focused', until(lambda: drained() and app.window.has_toplevel_focus()))
            allocation = widget.get_allocation()
            x, y = widget.translate_coordinates(app.window, allocation.width // 2, allocation.height // 2)
            origin = app.window.get_window().get_origin()
            sequence(['mousemove', str(origin[-2] + x), str(origin[-1] + y)], ['click', '1'])
            check('native pointer command finished', until(drained))
        def tab_to(widget):
            window = widget.get_toplevel()
            focus(window)
            check('control window focused', until(lambda: drained() and window.has_toplevel_focus()))
            # These windows contain GTK controls only, never a VTE. Sending Tab
            # into the main terminal workspace would violate the reader oracle.
            for _ in range(50):
                if widget.has_focus():
                    return
                key('Tab')
                check('focus traversal command finished', until(drained))
                iterate_gtk()
            raise AssertionError('native control could not be reached by Tab')

        def invoke(widget, answers=()):
            pending, seen, focused, completed, failures = list(answers), set(), set(), [], []
            destroyed = []
            handler = widget.connect_after('clicked', lambda *_: completed.append(True))
            destroy_handler = widget.connect('destroy', lambda *_: destroyed.append(True))
            started = time.monotonic()
            def drive():
                if not drained():
                    return GLib.SOURCE_CONTINUE
                if commands and commands[-1].returncode != 0:
                    raise AssertionError('native input command failed')
                dialog = next((window for window in Gtk.Window.list_toplevels()
                               if isinstance(window, Gtk.Dialog) and window.get_mapped()), None)
                if time.monotonic() - started > 15:
                    raise AssertionError('native dialog deadline exceeded')
                if dialog is None or dialog in seen:
                    return GLib.SOURCE_CONTINUE
                if dialog not in focused:
                    focus(dialog)
                    focused.add(dialog)
                    return GLib.SOURCE_CONTINUE
                if not dialog.has_toplevel_focus():
                    return GLib.SOURCE_CONTINUE
                expected, mode = pending[0]
                title = dialog.props.text if isinstance(dialog, Gtk.MessageDialog) else dialog.get_title()
                check('expected native dialog: ' + expected, title.startswith(expected))
                if isinstance(dialog, Gtk.FileChooserDialog):
                    if not dialog.get_current_folder():
                        return GLib.SOURCE_CONTINUE
                    check('diagnostics chooser starts at Home', dialog.get_current_folder() == str(Path.home()))
                    sequence(['key', 'ctrl+l'], ['key', 'ctrl+a'],
                             ['type', '--clearmodifiers', '--delay', '1', str(root / 'diagnostics.json')],
                             ['key', 'Return'], ['key', 'alt+e'])
                elif mode == 'history':
                    spin = next(child for child in descendants(dialog) if isinstance(child, Gtk.SpinButton))
                    if not spin.has_focus():
                        key('Tab')
                        return GLib.SOURCE_CONTINUE
                    sequence(['key', 'ctrl+a'], ['type', '--clearmodifiers', '321'], ['key', 'alt+s'])
                else:
                    key({'cancel': 'Escape', 'accept': 'alt+e', 'stop': 'alt+s',
                         'restart': 'alt+r', 'close-terminal': 'alt+t', 'info': 'Escape'}[mode])
                interactions.append(title)
                pending.pop(0)
                seen.add(dialog)
                return GLib.SOURCE_CONTINUE
            def guarded():
                try:
                    return drive()
                except Exception as exc:
                    failures.append(str(exc))
                    diagnostic = []
                    for window in Gtk.Window.list_toplevels():
                        if isinstance(window, Gtk.Dialog) and window.get_mapped():
                            control = window.get_focus()
                            diagnostic.append({
                                'title': window.get_title(), 'focused': window.has_toplevel_focus(),
                                'control': type(control).__name__,
                                'text': control.get_text() if isinstance(control, Gtk.Entry) else None,
                                'answered': window in seen, 'focus_requested': window in focused,
                            })
                    print(json.dumps({'native_failure': str(exc), 'pending': pending,
                                      'completed': completed, 'dialogs': diagnostic,
                                      'recent_checks': checks[-12:], 'interactions': interactions}), flush=True)
                    for window in Gtk.Window.list_toplevels():
                        if isinstance(window, Gtk.Dialog) and window.get_mapped():
                            window.response(Gtk.ResponseType.CANCEL)  # failure cleanup only
                    return GLib.SOURCE_REMOVE
            source = GLib.timeout_add(30, guarded)
            try:
                tab_to(widget)
                target = widget.get_toplevel()
                if args.refresh_history_race and widget is getattr(target, 'history_button', None):
                    # Exercise the production refresh at this exact input
                    # interleaving; subsequent activation is still native.
                    record('history-refresh-before-key', focused=widget.has_focus(),
                           sensitive=widget.get_sensitive())
                    target.refresh()
                    record('history-refresh-after-read-start', focused=widget.has_focus(),
                           sensitive=widget.get_sensitive(), busy=target._busy)
                    check('history focus survives in-flight inventory read',
                          widget.has_focus() and widget.get_sensitive())
                key('space')
                check('native action completed', until(lambda: ((completed or destroyed) and not pending
                                                       and app.management_actions.available
                                                       and (app.management_window is None or not app.management_window._busy))
                                                       or failures, timeout=18))
                assert not failures, failures
                check('no missing native decisions', not pending)
                check('native commands exited', until(lambda: all(p.poll() == 0 for p in commands)))
                check('zero reader input after native action', quiet())
            finally:
                if not destroyed:
                    widget.disconnect(handler)
                    widget.disconnect(destroy_handler)
                if not failures:
                    GLib.source_remove(source)

        actor = root / 'reader.py'
        actor.write_text("import json,os,select,sys,time,tty\nfrom pathlib import Path\n"
                         "tty.setraw(0)\nPath(sys.argv[2]).touch()\nend=time.monotonic()+240\n"
                         "while time.monotonic()<end:\n"
                         " if select.select([0],[],[],.1)[0]:\n"
                         "  data=os.read(0,4096)\n"
                         "  with open(sys.argv[1],'ab') as f:f.write(data)\n"
                         "  with open(sys.argv[1]+'.trace','a') as f:\n"
                         "   f.write(json.dumps({'time':time.monotonic(),'data':data.hex()})+'\\n')\n")
        app = None
        try:
            for name in (*SESSIONS, 'aterm_t_closeme', 'aterm_t_unowned'):
                (root / (name + '.input')).touch()
                subprocess.run(['/usr/bin/tmux', '-L', 'aterm', 'new-session', '-d', '-s', name,
                                sys.executable, str(actor), str(root / (name + '.input')),
                                str(root / (name + '.ready'))], capture_output=True, check=True, timeout=4)
            config = resolve_config_path()
            state = AppState([Group('g_work', 'Work', [
                Project('p_one', 'First', str(root), [Terminal('t_one', 'Reader One'), Terminal('t_closeme', 'Close Me')]),
                Project('p_two', 'Second', str(root), [Terminal('t_two', 'Reader Two')]),
            ])], outside_layout=[OutsideTerminal(Terminal('t_hidden', 'Supervisor'), SUPERVISOR_PROJECT, 'Supervisor panel')])
            save_config(config, state)
            before = identities()
            app = create_application('/usr/bin/tmux')
            check('registered privately', app.register(None) and not app.get_is_remote())
            app.do_activate()
            check('all fixture readers ready', until(lambda: len(list(root.glob('*.ready'))) == 5))
            check('visible reader attached', until(lambda: (tab := app.workspace.tab_for('p_one', 't_one')) is not None
                                                 and tab.state() == 'terminal' and tab._attached))

            def open_management():
                root_item = next(item for item in app.menu_bar.get_children() if item.get_label() == 'Management')
                main_click(root_item)
                menu = root_item.get_submenu()
                check('native management menu opened', until(menu.get_mapped))
                if menu.get_selected_item() is None:
                    key('Down')
                    check('management menu item selected', until(lambda: drained() and menu.get_selected_item() is not None))
                key('Return')
                check('management mapped with complete inventory', until(lambda: app.management_window is not None
                    and app.management_window.get_mapped() and app.management_window._current()))
                return app.management_window
            def select(window, name):
                check('inventory refresh completes', until(lambda: window._current() and not window._busy))
                index = next(index for index, row in enumerate(window.model) if row[0] == name)
                tab_to(window.table)
                sequence(['key', 'Home'], *[['key', 'Down'] for _ in range(index)])
                check('native session row selected', until(lambda: drained() and window._selected_name() == name))

            window = open_management()
            select(window, 'aterm_t_unowned')
            check('unknown session inspect only', not window.open_button.get_sensitive()
                  and not window.detach_button.get_sensitive() and not window.close_button.get_sensitive())
            advanced = next(child for child in descendants(window) if isinstance(child, Gtk.Expander)
                            and child.get_label().startswith('Advanced'))
            tab_to(advanced)
            key('space')
            check('advanced section opened natively', until(advanced.get_expanded))
            check('unknown session prevents server stop', not window.stop_button.get_sensitive() and not window.restart_button.get_sensitive())
            select(window, 'aterm_t_one')
            invoke(window.detach_button)
            check('detached tab retained', app.workspace.tab_for('p_one', 't_one').state() == 'detached')
            check('detach preserves original processes and zero bytes', identities() == before and quiet())
            invoke(window.open_button)
            check('Open selects existing owned terminal', app.state.selected_project_id == 'p_one')
            invoke(window.close_window_button)
            check('closing management keeps sessions', app.management_window is None and identities() == before)
            tab = app.workspace.tab_for('p_one', 't_one')
            reattach = next(child for child in descendants(tab.widget) if isinstance(child, Gtk.Button) and child.get_label() == 'Reattach')
            main_click(reattach)
            check('native reattach uses same pane', until(lambda: tab.state() == 'terminal' and tab._attached) and identities() == before)

            window = open_management()
            select(window, 'aterm_t_closeme')
            invoke(window.close_button, [('Close', 'cancel')])
            check('cancel close preserves selected session', tmux('has-session', '-t', '=aterm_t_closeme', check=False).returncode == 0)
            invoke(window.close_button, [('Close', 'close-terminal')])
            check('confirmed close removes only selected session', tmux('has-session', '-t', '=aterm_t_closeme', check=False).returncode != 0
                  and identities() == before and tmux('has-session', '-t', '=aterm_t_unowned', check=False).returncode == 0)
            invoke(window.history_button, [('History for New Terminals', 'cancel')])
            check('cancel history saves nothing', load_tmux_preferences(config).original is None)
            invoke(window.history_button, [('History for New Terminals', 'history')])
            check('history choice saved privately', load_tmux_preferences(config).history_limit == 321 and (config.parent / 'tmux.json').stat().st_mode & 0o777 == 0o600)
            for name in SESSIONS:
                check('current pane history unchanged: ' + name,
                      tmux('display-message', '-p', '-t', '=' + name + ':', '#{history_limit}').stdout.strip() == '2000')
            invoke(window.export_button, [('Export management diagnostics?', 'accept'),
                                         ('Export Management Diagnostics', 'file'), ('Diagnostics exported', 'info')])
            export = json.loads((root / 'diagnostics.json').read_text())
            check('diagnostics actual scope and private file', len(export['sessions']) == 4
                  and export['server']['pid'] > 0 and (root / 'diagnostics.json').stat().st_mode & 0o777 == 0o600)
            invoke(window.close_window_button)
            old_ids = {terminal.id for project in app.state.groups[0].projects for terminal in project.terminals}
            main_click(app.add_terminal_button)
            check('explicit new terminal created', until(lambda: any(terminal.id not in old_ids
                for project in app.state.groups[0].projects for terminal in project.terminals) and app.management_actions.available))
            new = next(terminal for project in app.state.groups[0].projects for terminal in project.terminals if terminal.id not in old_ids)
            check('new terminal receives saved capacity', tmux('display-message', '-p', '-t', '=' + new.session_name + ':', '#{history_limit}').stdout.strip() == '321')
            after_creation = identities()
            if after_creation != before:
                print(json.dumps({'before_creation': before, 'after_creation': after_creation}), flush=True)
            check('existing identities preserved after creation', after_creation == before)
            check('reader input preserved after creation', quiet())
            # Remove only the explicitly seeded unknown fixture, so advanced
            # actions can now enumerate a wholly owned server.
            tmux('kill-session', '-t', '=aterm_t_unowned')
            window = open_management()
            advanced = next(child for child in descendants(window) if isinstance(child, Gtk.Expander)
                            and child.get_label().startswith('Advanced'))
            tab_to(advanced)
            key('space')
            check('advanced owned scope enabled', until(lambda: advanced.get_expanded() and window.restart_button.get_sensitive()))
            invoke(window.restart_button, [('Restart ATerm tmux Server?', 'cancel')])
            check('cancel restart preserves original server and readers', identities() == before and quiet())
            invoke(window.restart_button, [('Restart ATerm tmux Server?', 'restart'), ('Server restarted empty', 'info')])
            sample = read_inventory('/usr/bin/tmux', {})
            check('restart makes an empty server', sample.complete and sample.present and not sample.sessions)
            check('old sessions never recreated', all(tmux('has-session', '-t', '=' + name, check=False).returncode != 0 for name in SESSIONS))
            check('restart sent no unintended reader input', quiet())
            check('ended visible tabs truthful', until(lambda: all(app.workspace.tab_for(project.id, terminal.id).state() == 'ended'
                  for project in app.state.groups[0].projects for terminal in project.terminals)))
            check('empty server stop available', until(lambda: window._current() and window.stop_button.get_sensitive()))
            invoke(window.stop_button, [('Stop ATerm tmux Server?', 'stop'), ('Server stopped', 'info')])
            check('explicit stop removes only dedicated fixture server', read_inventory('/usr/bin/tmux', {}).present is False)
            invoke(window.close_window_button)
            app.on_quit()
            check('ordinary quit completes', until(lambda: app.window is None))
            report = {'display': backend, 'mechanism': 'XTEST' if backend == 'x11' else 'XTEST into Weston native Wayland seat',
                      'forced_history_refresh_interleaving': args.refresh_history_race,
                      'checks': checks, 'interactions': interactions, 'zero_input': quiet(),
                      'preserved_until_explicit_server_restart': True, 'intentional_close': 'aterm_t_closeme',
                      'intentional_server_scope': [*SESSIONS, new.session_name]}
            (output / (backend + '.json')).write_text(json.dumps(report, indent=2))
            print(json.dumps({'display': backend, 'checks': len(checks), 'interactions': len(interactions), 'zero_input': quiet()}), flush=True)
        finally:
            GLib.source_remove(heartbeat_source)
            (output / 'input-trace.json').write_text(json.dumps({
                'events': trace, 'maximum_main_context_gap': maximum_heartbeat_gap,
                'reader_trace': {path.name: path.read_text()
                                 for path in root.glob('*.input.trace')},
            }, indent=2))
            if app is not None and app.window is not None:
                app.window.destroy()
            tmux('kill-server', check=False)


if __name__ == '__main__':
    main()
