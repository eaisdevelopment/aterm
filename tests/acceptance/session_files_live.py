"""Drive real session choosers/decisions with native input and unchanged private readers."""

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
from tests.acceptance.workspace_recovery_live import SESSIONS, identities, quiet, tmux


def main() -> None:
    require_isolated_environment(__file__)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='session-files-', dir=os.environ['XDG_CONFIG_HOME']) as directory:
        root = Path(directory)
        for variable, name in [('XDG_CONFIG_HOME', 'config'), ('TMUX_TMPDIR', 'tmux'),
                               ('ATERM_TELEMETRY_RUNTIME', 'runtime')]:
            (root / name).mkdir(mode=0o700)
            os.environ[variable] = str(root / name)
        os.environ['ATERM_DISABLE_UPDATE_CHECK'] = '1'
        os.environ['ATERM_NO_SCOPE'] = '1'
        os.environ.pop('TMUX', None)
        import gi
        gi.require_version('Gtk', '3.0')
        gi.require_version('Gdk', '3.0')
        from gi.repository import Gdk, GLib, Gtk
        from aterm.app import create_application
        from aterm.config import resolve_config_path, save_config
        from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal
        from aterm.workspace_backups import WorkspaceHistory
        from aterm.workspace_document import decode_workspace
        from tests.waiting import iterate_gtk, wait_until

        checks, commands, interactions = [], [], []
        def check(name, condition):
            assert condition, name
            checks.append(name)
        def until(predicate):
            return wait_until(predicate, timeout=8, iterate=iterate_gtk)
        actor = root / 'reader.py'
        actor.write_text("import os,select,sys,time,tty\nfrom pathlib import Path\n"
                         "tty.setraw(0)\nPath(sys.argv[2]).touch()\nend=time.monotonic()+240\n"
                         "while time.monotonic()<end:\n"
                         " if select.select([0],[],[],.1)[0]:\n"
                         "  with open(sys.argv[1],'ab') as f:f.write(os.read(0,4096))\n")
        app = None
        try:
            for name in SESSIONS:
                (root / (name + '.input')).touch()
                subprocess.run(['/usr/bin/tmux', '-L', 'aterm', 'new-session', '-d', '-s', name,
                                sys.executable, str(actor), str(root / (name + '.input')),
                                str(root / (name + '.ready'))], check=True, capture_output=True, timeout=4)
            note = root / 'note.txt'
            note.write_text('PRIVATE CONTENTS\n')
            config = resolve_config_path()
            save_config(config, AppState([Group('g_work', 'Work', [Project('p_one', 'First', str(root), [
                Terminal('t_one', 'Reader'), Terminal('t_ended', 'Ended'),
            ])])], outside_layout=[OutsideTerminal(Terminal('t_two', 'Hidden'), 'p_old', 'Previous')]))
            before = identities()
            app = create_application('/usr/bin/tmux')
            check('registered privately', app.register(None) and not app.get_is_remote())
            app.do_activate()
            check('readers ready and visible terminal attached', until(lambda: all(
                (root / (name + '.ready')).exists() for name in SESSIONS) and
                (tab := app.workspace.tab_for('p_one', 't_one')) is not None and tab.state() == 'terminal'))
            app.navigator.select_project('p_one')
            app.viewers.open_file(str(note))
            check('file viewer open', until(lambda: app.workspace.tab_for_viewer('p_one', str(note)) is not None))
            backend, pointer_env = os.environ['GDK_BACKEND'], os.environ.copy()
            if backend == 'x11':
                gi.require_version('GdkX11', '3.0')
                from gi.repository import GdkX11
            else:
                pointer_env['DISPLAY'] = os.environ['AD_TEST_OUTER_DISPLAY']

            def action_sequence(*steps):
                # xdotool type consumes the remaining argv, so execute each
                # native action as its own ordered invocation.
                script = ('import json,subprocess,sys\n'
                          'for step in json.loads(sys.argv[1]):\n'
                          ' subprocess.run(["xdotool",*step],check=True,timeout=3)\n')
                commands.append(subprocess.Popen([sys.executable, '-c', script, json.dumps(steps)], env=pointer_env))

            def action(*arguments):
                action_sequence(arguments)

            folder_hint = [str(Path.home())]
            def request(*, save, path, answers=(), cancel=False):
                pending, seen, focused, submitted, typed = list(answers), set(), set(), set(), set()
                failures, completed, opened, main_focus, menu_committed, menu_waiting = [], [], [], [], [], []
                file_item = app.menu_bar.get_children()[0]
                file_menu = file_item.get_submenu()
                target = next(item for item in file_menu.get_children() if item.get_label() == (
                    'Save Session As…' if save else 'Load Session…'))
                activated = target.connect_after('activate', lambda *_: completed.append(True))
                started = time.monotonic()
                def drive():
                    if commands and commands[-1].poll() is None:
                        return GLib.SOURCE_CONTINUE
                    if commands and commands[-1].returncode != 0:
                        raise RuntimeError('native input command failed')
                    dialog = next((w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.Dialog)
                                   and w.get_mapped()), None)
                    if time.monotonic() - started > 10:
                        failures.append('native chooser/decision deadline exceeded')
                        if dialog is not None:
                            control = dialog.get_focus()
                            print(json.dumps({'native_timeout': dialog.get_title(),
                                'has_focus': dialog.has_toplevel_focus(),
                                'control': control.__gtype__.name if control else None,
                                'control_text': control.get_text() if isinstance(control, Gtk.Entry) else None,
                                'selected_path': dialog.get_filename() if isinstance(dialog, Gtk.FileChooserDialog) else None,
                                'menu_committed': bool(menu_committed)}), flush=True)
                        if dialog is not None:
                            dialog.response(Gtk.ResponseType.CANCEL)  # failure cleanup only
                        return GLib.SOURCE_REMOVE
                    if dialog is None:
                        if completed:
                            return GLib.SOURCE_CONTINUE
                        if not main_focus:
                            Gdk.Display.get_default().sync()
                            xid = (str(GdkX11.X11Window.get_xid(app.window.get_window())) if backend == 'x11'
                                   else os.environ['AD_TEST_OUTER_WINDOW'])
                            action('windowfocus', xid)
                            main_focus.append(True)
                        elif not opened and app.window.has_toplevel_focus():
                            allocation = file_item.get_allocation()
                            x, y = file_item.translate_coordinates(app.window, allocation.width // 2,
                                                                  allocation.height // 2)
                            origin = app.window.get_window().get_origin()
                            action_sequence(['mousemove', str(origin[-2] + x), str(origin[-1] + y)],
                                            ['click', '1'])
                            opened.append(True)
                        elif file_menu.get_mapped() and not menu_committed:
                            if not target.get_mapped():
                                return GLib.SOURCE_CONTINUE
                            rows = [item for item in file_menu.get_children()
                                    if item.get_visible() and item.get_sensitive()
                                    and not isinstance(item, Gtk.SeparatorMenuItem)]
                            selected = file_menu.get_selected_item()
                            if menu_waiting:
                                if selected is not menu_waiting[0]:
                                    return GLib.SOURCE_CONTINUE
                                menu_waiting.clear()
                            if selected is not target:
                                expected = rows[(rows.index(selected) + 1) % len(rows)] if selected in rows else rows[0]
                                menu_waiting.append(expected)
                                action('key', 'Down')
                                return GLib.SOURCE_CONTINUE
                            interactions.append('File menu: ' + target.get_label())
                            print(json.dumps({'menu_native_target': target.get_label(),
                                'activation': 'selection-acknowledged Down, single Return'}), flush=True)
                            menu_committed.append(True)
                            # A command exiting does not mean GTK consumed its
                            # key. Wait for the selected row before the next key.
                            action('key', 'Return')
                        return GLib.SOURCE_CONTINUE
                    if dialog in seen:
                        if (isinstance(dialog, Gtk.FileChooserDialog) and not cancel
                                and dialog not in submitted and dialog.has_toplevel_focus()):
                            entry = dialog.get_focus()
                            if (not isinstance(entry, Gtk.Entry) or not entry.get_mapped()
                                    or entry.__gtype__.name != 'GtkFileChooserEntry'
                                    or not entry.has_focus()):
                                return GLib.SOURCE_CONTINUE
                            if dialog not in typed:
                                check('native location field focused before typing', entry.has_focus())
                                action_sequence(['key', '--clearmodifiers', 'ctrl+a'],
                                                ['type', '--clearmodifiers', '--delay', '1', str(path)])
                                typed.add(dialog)
                            elif entry.get_text() == str(path) and dialog.get_filename() == str(path):
                                check('native chosen path matches before single commit',
                                      entry.get_text() == dialog.get_filename() == str(path))
                                print(json.dumps({'native_path_ready': str(path), 'save': save,
                                    'entry_type': entry.__gtype__.name, 'commit': 'single location Return',
                                    'extra_accept_shortcut_sent': False}), flush=True)
                                action('key', 'Return')
                                submitted.add(dialog)
                        return GLib.SOURCE_CONTINUE
                    if dialog not in focused:
                        Gdk.Display.get_default().sync()
                        xid = (str(GdkX11.X11Window.get_xid(dialog.get_window())) if backend == 'x11'
                               else os.environ['AD_TEST_OUTER_WINDOW'])
                        print(json.dumps({'native_dialog': dialog.get_title(), 'xid': xid,
                                          'accept_focus': dialog.get_accept_focus()}), flush=True)
                        if isinstance(dialog, Gtk.FileChooserDialog):
                            dialog.connect('response', lambda chooser, response: print(json.dumps({
                                'chooser_selected': chooser.get_filename(), 'response': int(response)}), flush=True))
                        action('windowfocus', xid)
                        focused.add(dialog)
                        return GLib.SOURCE_CONTINUE
                    if not dialog.has_toplevel_focus():
                        return GLib.SOURCE_CONTINUE
                    if isinstance(dialog, Gtk.FileChooserDialog):
                        check('native chooser has expected purpose', dialog.get_title() == (
                            'Save Session As…' if save else 'Load Session…'))
                        if not dialog.get_current_folder():
                            return GLib.SOURCE_CONTINUE
                        check('chooser begins at Home or last chosen folder', dialog.get_current_folder() == (
                            folder_hint[0]))
                        interactions.append('chooser cancel' if cancel else 'chooser path')
                        if cancel:
                            action('key', 'Escape')
                        else:
                            # Open Location first; type only after GTK confirms
                            # that its actual location entry has keyboard focus.
                            action('key', '--clearmodifiers', 'ctrl+l')
                    else:
                        text, key = pending.pop(0)
                        check('expected native decision: ' + text, dialog.props.text.startswith(text))
                        interactions.append(text)
                        action('key', '--clearmodifiers', key)
                    seen.add(dialog)
                    return GLib.SOURCE_CONTINUE
                def guarded_drive():
                    try:
                        return drive()
                    except Exception as exc:
                        failures.append(str(exc))
                        for dialog in Gtk.Window.list_toplevels():
                            if isinstance(dialog, Gtk.Dialog) and dialog.get_mapped():
                                dialog.response(Gtk.ResponseType.CANCEL)  # failure cleanup only
                        return GLib.SOURCE_REMOVE
                source = GLib.timeout_add(40, guarded_drive)
                try:
                    check('File menu action completed', until(lambda: completed))
                finally:
                    if not failures:
                        GLib.source_remove(source)
                    target.disconnect(activated)
                assert not failures, failures
                if not cancel:
                    folder_hint[0] = str(path.parent)
                if app.info_bar is not None:
                    print(json.dumps({'notice': [label.get_text() for label in app.info_bar.get_content_area().get_children()
                                                 if isinstance(label, Gtk.Label)]}), flush=True)
                check('all expected decisions exercised', not pending)
                check('native input commands finished', until(lambda: all(p.poll() == 0 for p in commands)))
                check('panes preserved after action', identities() == before)
                check('zero terminal input after action', quiet(root))

            exported = root / 'chosen session.json'
            request(save=True, path=exported, cancel=True)
            check('cancel chooser writes nothing', not exported.exists())
            request(save=True, path=exported)
            check('save chosen file', exported.exists())
            original = exported.read_bytes()
            check('export excludes contents', b'PRIVATE CONTENTS' not in original)
            check('export contains file references', ('file', str(note)) in decode_workspace(original).tabs['p_one'])
            check('export private mode', exported.stat().st_mode & 0o777 == 0o600)
            check('accepted metadata edit', app.layout_editor.rename_group('g_work', 'New name'))
            request(save=True, path=exported, answers=[('Replace saved session?', 'Escape')])
            check('cancel replacement preserves previous file', exported.read_bytes() == original)
            request(save=True, path=exported, answers=[('Replace saved session?', 'alt+r')])
            check('replacement includes new metadata', decode_workspace(exported.read_bytes()).layout.groups[0].name == 'New name')
            check('new accepted group', app.layout_editor.add_group('Omitted on Load'))
            prior = config.read_bytes()
            request(save=False, path=exported, answers=[('Load saved session?', 'Escape')])
            check('cancel load leaves workspace', config.read_bytes() == prior)
            viewer = app.workspace.tab_for_viewer('p_one', str(note))
            viewer.text_view.get_buffer().insert_at_cursor('unsaved\n')
            request(save=False, path=exported, answers=[('Load saved session?', 'alt+l'), ('Save changes to', 'Escape')])
            check('dirty load Cancel retains buffer', viewer.is_dirty() and config.read_bytes() == prior)
            request(save=False, path=exported, answers=[('Load saved session?', 'alt+l'), ('Save changes to', 'alt+d')])
            check('selection and groups restored', app.state.selected_project_id == 'p_one'
                  and [group.name for group in app.state.groups] == ['New name'])
            check('file contents untouched and viewer restored', note.read_text() == 'PRIVATE CONTENTS\n' and until(lambda:
                  (tab := app.workspace.tab_for_viewer('p_one', str(note))) is not None and tab is not viewer
                  and tab.text() == 'PRIVATE CONTENTS\n'))
            check('omitted owned terminal retained', [entry.terminal.id for entry in app.state.outside_layout] == ['t_two'])
            check('unknown live session unowned', 'aterm_t_hidden' not in {terminal.session_name
                  for group in app.state.groups for project in group.projects for terminal in project.terminals}
                  | {entry.terminal.session_name for entry in app.state.outside_layout})
            check('ended session never recreated', tmux('has-session', '-t', '=aterm_t_ended', check=False).returncode != 0)
            restored = app.workspace.tab_for_viewer('p_one', str(note))
            restored.text_view.get_buffer().insert_at_cursor('explicitly saved\n')
            expected = restored.text()
            request(save=False, path=exported, answers=[('Load saved session?', 'alt+l'), ('Save changes to', 'alt+s')])
            check('dirty load Save writes only explicit edits', note.read_text() == expected)
            check('saved contents reloaded', until(lambda: (tab := app.workspace.tab_for_viewer('p_one', str(note)))
                  is not None and tab is not restored and tab.text() == expected))
            invalid = root / 'invalid.json'
            invalid.write_bytes(b'unsupported session metadata')
            prior = config.read_bytes()
            request(save=False, path=invalid, answers=[('Cannot load session', 'Escape')])
            check('invalid load preserves workspace and source', config.read_bytes() == prior
                  and invalid.read_bytes() == b'unsupported session metadata')
            history = WorkspaceHistory(config)
            check('automatic backups continue', until(lambda: history.inspect().latest is not None and
                  len(decode_workspace(history.inspect().latest).layout.groups) == 1))
            app.on_quit()
            check('normal quit completes', until(lambda: app.window is None))
            check('final identities unchanged', identities() == before and quiet(root))
            report = {'display': backend, 'mechanism': 'XTEST' if backend == 'x11' else 'XTEST into Weston native Wayland seat',
                      'checks': checks, 'interactions': interactions, 'same_panes': True, 'zero_input': True}
            (output / (backend + '.json')).write_text(json.dumps(report, indent=2))
            print(json.dumps(report), flush=True)
        finally:
            if app is not None and app.window is not None:
                app.window.destroy()
            tmux('kill-server', check=False)


if __name__ == '__main__':
    main()
