"""Drive native Files menus across private projects without sending terminal input."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from tests.acceptance.isolation import require_isolated_environment


def main() -> None:
    require_isolated_environment(__file__)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='aterm-files-live-', dir=os.environ['XDG_CONFIG_HOME']) as directory:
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
        from aterm.files import COL_PATH, KIND_LOADING, COL_KIND
        from aterm.model import AppState, Group, Project, Terminal
        from tests.waiting import iterate_gtk, wait_until

        backend, environment = os.environ['GDK_BACKEND'], os.environ.copy()
        if backend == 'x11':
            gi.require_version('GdkX11', '3.0')
            from gi.repository import GdkX11
        else:
            environment['DISPLAY'] = os.environ['AD_TEST_OUTER_DISPLAY']
        first, second = root / 'first', root / 'second'
        first.mkdir()
        second.mkdir()
        (first / 'keep.txt').write_bytes(b'source bytes\x00\xff')
        (first / 'source tree/nested').mkdir(parents=True)
        (first / 'source tree/nested/binary').write_bytes(bytes(range(256)))
        (first / 'source tree/empty').touch()
        (second / 'target folder').mkdir()
        (second / 'keep.txt').write_bytes(b'preserve destination')
        outside = root / 'outside'
        outside.write_bytes(b'untouched external target')
        (first / 'linked file').symlink_to(outside)
        actor = root / 'reader.py'
        actor.write_text('import os,select,sys,time,tty\nfrom pathlib import Path\n'
                         'tty.setraw(0)\nPath(sys.argv[2]).touch()\nend=time.monotonic()+180\n'
                         'while time.monotonic()<end:\n'
                         ' if select.select([0],[],[],.1)[0]:\n'
                         '  with open(sys.argv[1],"ab") as out:out.write(os.read(0,4096))\n')
        projects = []
        for name, folder in [('one', first), ('two', second)]:
            terminal = Terminal('t_' + name, 'Reader ' + name)
            projects.append(Project('p_' + name, name.title(), str(folder), [terminal]))
            (root / (name + '.input')).touch()
            subprocess.run(['/usr/bin/tmux', '-L', 'aterm', '-f', '/dev/null', 'new-session', '-d',
                            '-s', terminal.session_name, sys.executable, str(actor),
                            str(root / (name + '.input')), str(root / (name + '.ready'))],
                           check=True, capture_output=True, timeout=5)
        save_config(resolve_config_path(), AppState([Group('g_work', 'Work', projects)]))
        app, checks, commands, decisions = None, [], [], []
        def check(name, condition):
            assert condition, name
            checks.append(name)
        def until(predicate, timeout=8):
            return wait_until(predicate, timeout=timeout, iterate=iterate_gtk)
        def quiet():
            received = {path.name: path.read_bytes()[:128].hex() for path in root.glob('*.input') if path.stat().st_size}
            if received:
                print(json.dumps({'unexpected_fixture_input': received, 'after': checks[-1:]}), flush=True)
            return not received
        def identity():
            result = {}
            for project in projects:
                native = subprocess.check_output(['/usr/bin/tmux', '-N', '-L', 'aterm',
                         'display-message', '-p', '-t', '=' + project.terminals[0].session_name + ':',
                         '#{pid}:#{start_time}:#{session_id}:#{session_created}:#{pane_id}:#{pane_pid}'],
                         text=True, timeout=3).strip()
                values = native.split(':')
                ticks = [int(Path('/proc', values[index], 'stat').read_text().rsplit(')', 1)[1].split()[19])
                         for index in (0, -1)]
                result[project.id] = {'native': native, 'server_and_reader_start_ticks': ticks}
            return result
        original = identity()
        def sequence(*steps):
            code = ('import json,subprocess,sys\nfor step in json.loads(sys.argv[1]):\n'
                    ' subprocess.run(["xdotool",*step],check=True,timeout=3)\n')
            commands.append(subprocess.Popen([sys.executable, '-c', code, json.dumps(steps)], env=environment))
        def drained():
            return all(process.poll() == 0 for process in commands)
        def focus(window):
            Gdk.Display.get_default().sync()
            xid = (str(GdkX11.X11Window.get_xid(window.get_window())) if backend == 'x11'
                   else os.environ['AD_TEST_OUTER_WINDOW'])
            sequence(['windowfocus', xid])
            check('native toplevel focus', until(lambda: drained() and window.has_toplevel_focus()))
        def point(widget, x, y, button=1):
            focus(app.window)
            x, y = widget.translate_coordinates(app.window, int(x), int(y))
            origin = app.window.get_window().get_origin()
            sequence(['mousemove', str(origin[-2] + x), str(origin[-1] + y)], ['click', str(button)])
            check('native pointer finished', until(drained))
        def painted(view):
            frames = []
            clock = view.get_frame_clock()
            handler = clock.connect('after-paint', lambda *_: frames.append(True))
            view.queue_draw()
            check('rows painted', until(lambda: bool(frames)))
            clock.disconnect(handler)
        def switch(project):
            nav = app.navigator
            painted(nav.view)
            row = nav._find_project_iter(project.id)
            area = nav.view.get_background_area(nav.store.get_path(row), None)
            check('project row is visible', area.height > 0)
            x, y = nav.view.convert_bin_window_to_widget_coords(60, area.y + area.height // 2)
            point(nav.view, x, y)
            check('native project selection ' + project.name, until(lambda: app.state.selected_project_id == project.id
                  and app.file_tree._root == (project.id, project.path)
                  and all(row[COL_KIND] != KIND_LOADING for row in app.file_tree.store)))
            painted(app.file_tree.view)
        def context(path):
            tree, view = app.file_tree, app.file_tree.view
            check('file scan published the requested row', until(lambda: bool(len(tree.store))
                  and all(row[COL_KIND] != KIND_LOADING for row in tree.store)
                  and (path is None or any(row[COL_PATH] == str(path) for row in tree.store))))
            painted(view)
            if path is None:
                x, y = 20, view.get_allocated_height() - 10
                check('root menu click is outside rows', view.get_path_at_pos(x, y) is None)
            else:
                row = next(row for row in tree.store if row[COL_PATH] == str(path))
                area = view.get_cell_area(row.path, view.get_column(0))
                x, y = view.convert_bin_window_to_widget_coords(area.x + min(60, area.width // 2),
                                                               area.y + area.height // 2)
            point(view, x, y, 3)
            check('native Files context menu', until(lambda: isinstance(Gtk.grab_get_current(), Gtk.Menu)))
            return Gtk.grab_get_current()
        def choose(path, label, answers=()):
            menu = context(path)
            items = [item for item in menu.get_children() if not isinstance(item, Gtk.SeparatorMenuItem)
                     and item.get_visible() and item.get_sensitive()]
            index = next(index for index, item in enumerate(items) if item.get_label() == label)
            pending, focused, handled, failures = list(answers), set(), set(), []
            began = time.monotonic()
            def drive():
                if not drained():
                    return GLib.SOURCE_CONTINUE
                assert time.monotonic() - began < 15, 'Native Files decision deadline'
                dialog = next((window for window in Gtk.Window.list_toplevels()
                               if isinstance(window, Gtk.Dialog) and window.get_mapped() and window not in handled), None)
                if dialog is None:
                    return GLib.SOURCE_CONTINUE
                assert pending, 'Unexpected file-operation dialog'
                if dialog not in focused:
                    Gdk.Display.get_default().sync()
                    xid = (str(GdkX11.X11Window.get_xid(dialog.get_window())) if backend == 'x11'
                           else os.environ['AD_TEST_OUTER_WINDOW'])
                    sequence(['windowfocus', xid])
                    focused.add(dialog)
                    return GLib.SOURCE_CONTINUE
                if not dialog.has_toplevel_focus():
                    return GLib.SOURCE_CONTINUE
                expected, name = pending[0]
                title = dialog.props.text if isinstance(dialog, Gtk.MessageDialog) else dialog.get_title()
                check('expected Files dialog ' + expected, title == expected)
                if name is None:
                    sequence(['key', '--clearmodifiers', 'Escape'])
                else:
                    if not isinstance(dialog.get_focus(), Gtk.Entry):
                        sequence(['key', '--clearmodifiers', 'Tab'])
                        return GLib.SOURCE_CONTINUE
                    sequence(['type', '--clearmodifiers', '--delay', '1', name],
                             ['key', '--clearmodifiers', 'Return'])
                handled.add(dialog)
                pending.pop(0)
                decisions.append(title)
                return GLib.SOURCE_CONTINUE
            def guarded():
                try:
                    return drive()
                except Exception as exc:
                    failures.append(str(exc))
                    for window in Gtk.Window.list_toplevels():
                        if isinstance(window, Gtk.Dialog) and window.get_mapped():
                            window.response(Gtk.ResponseType.CANCEL)  # failure cleanup only
                    return GLib.SOURCE_REMOVE
            source = GLib.timeout_add(30, guarded)
            try:
                sequence(['key', '--clearmodifiers', 'Home'],
                         *[['key', '--clearmodifiers', 'Down'] for _ in range(index)],
                         ['key', '--clearmodifiers', 'Return'])
                check('native file action complete', until(lambda: failures or (not pending and drained()
                    and Gtk.grab_get_current() is None and not app.file_tree._write_pending), timeout=18))
                assert not failures, failures
                check('no missing native decision', not pending)
                check('preserved reader identities', identity() == original)
                check('zero input after file action', quiet())
            finally:
                if not failures:
                    GLib.source_remove(source)
        try:
            app = create_application('/usr/bin/tmux')
            check('private application', app.register(None) and not app.get_is_remote())
            app.do_activate()
            check('mapped readers', until(lambda: app.window.get_mapped() and all(
                (tab := app.workspace.tab_for(project.id, project.terminals[0].id)) is not None and tab._attached
                for project in projects) and all((root / (name + '.ready')).exists() for name in ('one', 'two'))))
            display_type = Gdk.Display.get_default().__gtype__.name
            check('actual native display backend', display_type == {
                'x11': 'GdkX11Display', 'wayland': 'GdkWaylandDisplay'}[backend])
            # Fixture setup exposes both existing project rows. All subsequent
            # project selection and Files actions use native pointer/key input.
            app.navigator.view.expand_all()
            clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
            clipboard.set_text('Terminal clipboard must stay unchanged', -1)
            switch(projects[0])
            choose(None, 'Add new folder', [('Add new folder', None)])
            check('cancel creates nothing', sorted(path.name for path in first.iterdir()) == ['keep.txt', 'linked file', 'source tree'])
            choose(None, 'Add new file', [('Add new file', None)])
            check('file cancellation preserves the directory', sorted(path.name for path in first.iterdir()) == ['keep.txt', 'linked file', 'source tree'])
            choose(None, 'Add new folder', [('Add new folder', 'created folder')])
            check('root folder created', (first / 'created folder').is_dir())
            choose(first / 'created folder', 'Add new file', [('Add new file', ' note .txt ')])
            check('clicked-folder file is empty with literal spaces', (first / 'created folder/ note .txt ').read_bytes() == b'')
            choose(None, 'Add new file', [('Add new file', 'keep.txt'), ('File operation failed', None)])
            check('collision preserves file bytes', (first / 'keep.txt').read_bytes() == b'source bytes\x00\xff')
            choose(None, 'Add new file', [('Add new file', '../escape'), ('File operation failed', None)])
            check('invalid name cannot escape root', not (root / 'escape').exists())
            choose(first / 'keep.txt', 'Copy')
            switch(projects[1])
            choose(None, 'Paste', [('File operation failed', None)])
            check('paste collision preserves destination', (second / 'keep.txt').read_bytes() == b'preserve destination')
            choose(second / 'target folder', 'Paste')
            check('cross-project file copied to clicked folder', (second / 'target folder/keep.txt').read_bytes() == b'source bytes\x00\xff')
            switch(projects[0])
            choose(first / 'source tree', 'Copy')
            switch(projects[1])
            choose(second / 'target folder', 'Paste')
            copied = second / 'target folder/source tree'
            check('recursive copy preserves all bytes', (copied / 'nested/binary').read_bytes() == bytes(range(256))
                  and (copied / 'empty').read_bytes() == b'')
            choose(second / 'target folder', 'Paste', [('File operation failed', None)])
            check('recursive collision does not merge or replace', (copied / 'nested/binary').read_bytes() == bytes(range(256)))
            mode = (second / 'target folder').stat().st_mode & 0o777
            (second / 'target folder').chmod(0)
            try:
                choose(second / 'target folder', 'Paste', [('File operation failed', None)])
            finally:
                (second / 'target folder').chmod(mode)
            check('inaccessible target preserves copied bytes', (copied / 'nested/binary').read_bytes() == bytes(range(256)))
            switch(projects[0])
            choose(first / 'linked file', 'Copy')
            switch(projects[1])
            choose(second / 'target folder', 'Paste', [('File operation failed', None)])
            check('symlink copy refused without touching target', not (second / 'target folder/linked file').exists()
                  and outside.read_bytes() == b'untouched external target')
            check('file-operation selection preserves clipboard', clipboard.wait_for_text() == 'Terminal clipboard must stay unchanged')
            check('no private staging remains', not list(second.rglob('.aterm-copy-*')))
            check('source tree unchanged', (first / 'source tree/nested/binary').read_bytes() == bytes(range(256)))
            app.on_quit()
            check('application closes without killing sessions', until(lambda: app.window is None)
                  and identity() == original and quiet())
            report = {'display': backend, 'display_type': display_type,
                      'checks': checks, 'decisions': decisions, 'zero_input': quiet(),
                      'same_readers': True, 'clipboard_unchanged': True,
                      'identity': original, 'binary_sha256': hashlib.sha256(bytes(range(256))).hexdigest()}
            (output / (backend + '.json')).write_text(json.dumps(report, indent=2) + '\n')
            print(json.dumps({'display': backend, 'checks': len(checks), 'decisions': len(decisions), 'zero_input': quiet()}), flush=True)
        finally:
            if app is not None and app.window is not None:
                app.window.destroy()
            subprocess.run(['/usr/bin/tmux', '-N', '-L', 'aterm', 'kill-server'], capture_output=True, timeout=4)


if __name__ == '__main__':
    main()
