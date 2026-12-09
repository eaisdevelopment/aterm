"""Native monitoring controls with actual output/processes and the spec-015 clock seam."""

from __future__ import annotations

import argparse
from functools import cmp_to_key
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

from tests.acceptance.isolation import require_isolated_environment


def main() -> None:
    require_isolated_environment(__file__)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    output = parser.parse_args().output
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='aterm-monitoring-live-', dir=os.environ['XDG_CONFIG_HOME']) as directory:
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
        from aterm import activity_controller, activity_observer
        from aterm.activity import ActivityStatus
        from aterm.app import create_application
        from aterm.config import resolve_config_path, save_config
        from aterm.model import AppState, Group, Project, Terminal
        from aterm.navigator import COL_ACTIVITY
        from tests.waiting import iterate_gtk, wait_until

        original_clocks = activity_controller.time, activity_observer.time
        offset = [0.0]
        clock = SimpleNamespace(monotonic=lambda: time.monotonic() + offset[0])
        # Only the activity consumers use this clock. Resource samples, process
        # lifetimes, native input and test deadlines continue using real time.
        activity_controller.time = activity_observer.time = clock
        checks, commands, decisions, workers = [], [], [], []
        app = None
        backend, environment = os.environ['GDK_BACKEND'], os.environ.copy()
        if backend == 'x11':
            gi.require_version('GdkX11', '3.0')
            from gi.repository import GdkX11
        else:
            environment['DISPLAY'] = os.environ['AD_TEST_OUTER_DISPLAY']

        def check(name, condition):
            assert condition, name
            checks.append(name)
        def until(predicate, timeout=10):
            return wait_until(predicate, timeout=timeout, iterate=iterate_gtk)
        def sequence(*steps):
            script = ('import json,subprocess,sys\nfor step in json.loads(sys.argv[1]):\n'
                      ' subprocess.run(["xdotool",*step],check=True,timeout=3)\n')
            commands.append(subprocess.Popen([sys.executable, '-c', script, json.dumps(steps)], env=environment))
        def drained():
            return all(child.poll() == 0 for child in commands)
        def painted(widget):
            frames = []
            frame_clock = widget.get_frame_clock()
            handler = frame_clock.connect('after-paint', lambda *_: frames.append(True))
            widget.queue_draw()
            check('native widget painted', until(lambda: bool(frames)))
            frame_clock.disconnect(handler)
        def focus(window):
            Gdk.Display.get_default().sync()
            xid = (str(GdkX11.X11Window.get_xid(window.get_window())) if backend == 'x11'
                   else os.environ['AD_TEST_OUTER_WINDOW'])
            sequence(['windowfocus', xid])
            check('native window focus', until(lambda: drained() and window.has_toplevel_focus()))
        def point(widget, button=1, at=None):
            window = widget.get_toplevel()
            focus(window)
            allocation = widget.get_allocation()
            local = at if at is not None else (allocation.width // 2, allocation.height // 2)
            x, y = widget.translate_coordinates(window, *local)
            origin = window.get_window().get_origin()
            sequence(['mousemove', str(origin[-2] + x), str(origin[-1] + y)], ['click', str(button)])
            check('native pointer complete', until(drained))
        def decide(start, answers=()):
            pending, focused, seen, failures = list(answers), set(), set(), []
            began = time.monotonic()
            def drive():
                if not drained():
                    return GLib.SOURCE_CONTINUE
                assert time.monotonic() - began < 15, 'Native monitoring dialog deadline'
                dialog = next((window for window in Gtk.Window.list_toplevels()
                               if isinstance(window, Gtk.Dialog) and window.get_mapped() and window not in seen), None)
                if dialog is None:
                    return GLib.SOURCE_CONTINUE
                assert pending, 'Unexpected monitoring dialog'
                if dialog not in focused:
                    Gdk.Display.get_default().sync()
                    xid = (str(GdkX11.X11Window.get_xid(dialog.get_window())) if backend == 'x11'
                           else os.environ['AD_TEST_OUTER_WINDOW'])
                    sequence(['windowfocus', xid])
                    focused.add(dialog)
                    return GLib.SOURCE_CONTINUE
                if not dialog.has_toplevel_focus():
                    return GLib.SOURCE_CONTINUE
                expected, value = pending[0]
                title = dialog.props.text if isinstance(dialog, Gtk.MessageDialog) else dialog.get_title()
                check('expected monitoring dialog ' + expected, title == expected)
                if value is None:
                    sequence(['key', '--clearmodifiers', 'Escape'])
                elif not isinstance(dialog.get_focus(), Gtk.Entry):
                    sequence(['key', '--clearmodifiers', 'Tab'])
                    return GLib.SOURCE_CONTINUE
                else:
                    sequence(['key', '--clearmodifiers', 'ctrl+a'],
                             ['type', '--clearmodifiers', '--delay', '1', value],
                             ['key', '--clearmodifiers', 'Return'])
                seen.add(dialog)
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
                start()
                check('native decision complete', until(lambda: failures or (not pending and drained()
                      and Gtk.grab_get_current() is None), timeout=18))
                assert not failures, failures
                check('no missing decision', not pending)
            finally:
                if not failures:
                    GLib.source_remove(source)
        def menu_choice(menu, label, answers=()):
            items = [item for item in menu.get_children() if item.get_visible() and item.get_sensitive()
                     and not isinstance(item, Gtk.SeparatorMenuItem)]
            index = next(index for index, item in enumerate(items) if item.get_label() == label)
            decide(lambda: sequence(['key', '--clearmodifiers', 'Home'],
                   *[['key', '--clearmodifiers', 'Down'] for _ in range(index)],
                   ['key', '--clearmodifiers', 'Return']), answers)
        def quiet():
            received = {path.name: path.read_bytes()[:128].hex() for path in root.glob('*.input') if path.stat().st_size}
            if received:
                print(json.dumps({'unexpected_fixture_input': received, 'after': checks[-1:]}), flush=True)
            return not received

        reader = root / 'reader.py'
        reader.write_text('import os,select,sys,time,tty\nfrom pathlib import Path\n'
                          'tty.setraw(0)\nPath(sys.argv[2]).touch()\nend=time.monotonic()+240\nprinted=False\n'
                          'while time.monotonic()<end and not Path(sys.argv[4]).exists():\n'
                          ' if not printed and Path(sys.argv[3]).exists():\n'
                          '  print("Real fixture output update",flush=True);printed=True\n'
                          ' if select.select([0],[],[],.05)[0]:\n'
                          '  with open(sys.argv[1],"ab") as out:out.write(os.read(0,4096))\n')
        load = root / 'load.py'
        load.write_text('import ctypes,sys,time\nfrom pathlib import Path\n'
                        'i=int(sys.argv[1]);ctypes.CDLL(None).prctl(15,(("SortA" if i%2 else "sortB")+str(i)).encode(),0,0,0)\n'
                        'data=bytearray((i+1)*65536)\n'
                        'for p in range(0,len(data),4096):data[p]=1\n'
                        'Path(sys.argv[2]).touch()\nend=time.monotonic()+180\n'
                        'while time.monotonic()<end:\n'
                        ' if i==0:sum(range(10000))\n'
                        ' time.sleep(.03)\n')
        terminals = [Terminal('t_alpha', 'Alpha', monitor_activity=True),
                     Terminal('t_beta', 'Beta', monitor_activity=True), Terminal('t_off', 'Off')]
        project = Project('p_work', 'Project', str(root), terminals)
        save_config(resolve_config_path(), AppState([Group('g_work', 'Work', [project])]))
        def tmux(*args, check_result=True):
            return subprocess.run(['/usr/bin/tmux', '-N', '-L', 'aterm', *args], check=check_result,
                                  capture_output=True, text=True, timeout=4)
        def identity(terminal):
            native = tmux('display-message', '-p', '-t', '=' + terminal.session_name + ':',
                          '#{pid}:#{start_time}:#{session_id}:#{session_created}:#{pane_id}:#{pane_pid}').stdout.strip()
            values = native.split(':')
            ticks = [int(Path('/proc', values[index], 'stat').read_text().rsplit(')', 1)[1].split()[19])
                     for index in (0, -1)]
            return native, ticks
        try:
            for terminal in terminals:
                (root / (terminal.id + '.input')).touch()
                subprocess.run(['/usr/bin/tmux', '-L', 'aterm', '-f', '/dev/null', 'new-session', '-d',
                    '-s', terminal.session_name, sys.executable, str(reader), str(root / (terminal.id + '.input')),
                    str(root / (terminal.id + '.ready')), str(root / (terminal.id + '.print')),
                    str(root / (terminal.id + '.end'))], capture_output=True, check=True, timeout=5)
            original = {terminal.id: identity(terminal) for terminal in terminals}
            for index in range(24):
                workers.append(subprocess.Popen([sys.executable, str(load), str(index), str(root / f'worker-{index}.ready')]))
            app = create_application('/usr/bin/tmux')
            check('private registration', app.register(None) and not app.get_is_remote())
            app.do_activate()
            project = app.state.groups[0].projects[0]
            terminals = project.terminals
            app.window.resize(1800, 1000)
            app.navigator.select_project(project.id)  # fixture setup
            entries = app.workspace._projects[project.id].tabs
            check('mapped attached readers and baseline', until(lambda: app.window.get_mapped()
                and all(t.id in entries for t in terminals)
                and all(entries[t.id].tab._attached and (root / (t.id + '.ready')).exists() for t in terminals)
                and all((observation := app.activity._observations.get(t.id)) is not None
                        and observation.baseline is not None for t in terminals[:2])))
            actual_backend = Gdk.Display.get_default().__gtype__.name
            check('actual native backend', actual_backend == {'x11': 'GdkX11Display', 'wayland': 'GdkWaylandDisplay'}[backend])
            check('initial watching glyphs are neutral', all('foreground=' not in entries[t.id].status_label.get_label() for t in terminals))

            paned = app.right_panel.get_parent()
            handle = paned.get_handle_window()
            x, y = paned.translate_coordinates(app.window, paned.get_position() + handle.get_width() // 2,
                                               paned.get_allocated_height() // 2)
            origin = app.window.get_window().get_origin()
            focus(app.window)
            sequence(['mousemove', str(origin[-2] + x), str(origin[-1] + y)], ['mousedown', '1'],
                     ['mousemove', str(origin[-2] + x - 480), str(origin[-1] + y)], ['mouseup', '1'])
            check('native sidebar resize obeys fifteen percent cap', until(lambda: drained()
                  and app.right_panel.get_allocated_width() <= app.window.get_allocated_width() * 15 // 100))
            check('compact process controls are visible', app.resources._process_stack.get_visible_child_name() == 'compact'
                  and all(button.get_mapped() for button in app.resources._compact_sort.values()))
            check('complete process sample exceeds display limit', until(lambda: app.resources._sample is not None
                  and len(app.resources._sample.processes) > 20 and any(p.cpu is not None for p in app.resources._sample.processes)))
            late = subprocess.Popen([sys.executable, str(load), '24', str(root / 'worker-24.ready')])
            workers.append(late)
            check('real mixed known/unknown CPU sample', until(lambda: any(p.pid == late.pid and p.cpu is None
                  for p in app.resources._sample.processes) and any(p.cpu is not None for p in app.resources._sample.processes), timeout=12))
            def sorted_as_expected(column, reverse):
                rows = app.resources._sample.processes
                def compare(a, b):
                    left, right = getattr(a, column), getattr(b, column)
                    if (left is None) != (right is None):
                        return 1 if left is None else -1
                    if left is not None:
                        if column == 'name':
                            left, right = left.casefold(), right.casefold()
                        if left != right:
                            result = -1 if left < right else 1
                            return -result if reverse else result
                    return (a.pid > b.pid) - (a.pid < b.pid) or (a.start_ticks > b.start_ticks) - (a.start_ticks < b.start_ticks)
                expected = [p.pid for p in sorted(rows, key=cmp_to_key(compare))[:20]]
                return [int(row[0]) for row in app.resources.model] == expected
            for column in ('name', 'cpu', 'rss'):
                heading = app.resources._sort_columns[column]
                for reverse in (False, True):
                    point(app.resources._compact_sort[column])
                    check('native sort ' + column + (' descending' if reverse else ' ascending'), until(
                        lambda: app.resources._sort_column == column and app.resources._sort_descending == reverse
                        and sorted_as_expected(column, reverse)))
                    check('visible sort arrow ' + column, heading.get_sort_indicator() and heading.get_sort_order() ==
                          (Gtk.SortType.DESCENDING if reverse else Gtk.SortType.ASCENDING)
                          and ('↓' if reverse else '↑') in app.resources._compact_sort[column].get_label())
                    check('sort sends no input', quiet())
            captured = app.resources._sample.captured
            check('sort survives a real refresh', until(lambda: app.resources._sample.captured > captured, timeout=12)
                  and app.resources._sort_column == 'rss' and app.resources._sort_descending and sorted_as_expected('rss', True))

            point(app.resources.compact_table, at=(30, 40))
            held_focus = app.window.get_focus()
            for seconds, status in [(61, ActivityStatus.QUIET), (301, ActivityStatus.QUIET_5M), (601, ActivityStatus.QUIET_10M)]:
                offset[0] = seconds
                check('native glyph threshold ' + status.label, until(lambda: all(
                    entries[t.id].activity_colour == status.colour for t in terminals[:2])))
                check('rendered glyph foreground ' + status.label, all(status.colour in entries[t.id].status_label.get_label() for t in terminals[:2]))
                check('off terminal stays neutral', 'foreground=' not in entries['t_off'].status_label.get_label())
                check('timer retains focus and enter clocks', app.window.get_focus() is held_focus and all(
                    app.activity._observations[t.id].last_enter is None for t in terminals[:2]))
                check('clock advance sends no input', quiet())
            (root / 't_alpha.print').touch()
            check('real output resets Alpha to blue', until(lambda: entries['t_alpha'].activity_colour == ActivityStatus.RECENT.colour))
            check('Beta remains red while Alpha is blue', entries['t_beta'].activity_colour == ActivityStatus.QUIET_10M.colour
                  and ActivityStatus.RECENT.colour in entries['t_alpha'].status_label.get_label())
            row = app.navigator._find_project_iter(project.id)
            check('project aggregate does not recolor Alpha', ActivityStatus.QUIET_10M.colour in app.navigator.store.get_value(row, COL_ACTIVITY))

            # Exercise the existing grid glyphs in the integrated application,
            # with two different observations and one unmonitored terminal.
            view = app.navigator.view
            painted(view)
            group = app.navigator._find_group_iter('g_work')
            area = view.get_cell_area(app.navigator.store.get_path(group), app.navigator._grid_column)
            point(view, at=view.convert_bin_window_to_widget_coords(
                area.x + area.width // 2, area.y + area.height // 2))
            check('native group grid opens', until(lambda: app.workspace.grid_active()
                  and len(app.workspace._grid.cells) == len(terminals)))

            def grid_labels():
                return {terminal.id: app.workspace._grid._cell_labels[
                    entries[terminal.id].tab.widget.get_parent()].status for terminal in terminals}

            expected_colours = {'t_alpha': ActivityStatus.RECENT.colour,
                                't_beta': ActivityStatus.QUIET_10M.colour}

            def own_grid_colours():
                labels = grid_labels()
                return (all(labels[key].get_mapped() and colour in labels[key].get_label()
                            for key, colour in expected_colours.items())
                        and 'foreground=' not in labels['t_off'].get_label())

            check('mapped grid uses each terminal activity', until(own_grid_colours))
            check('grid retains state and activity text', all(
                label.get_accessible().get_name() == 'Attached' for label in grid_labels().values())
                and ActivityStatus.RECENT.label in grid_labels()['t_alpha'].get_tooltip_text()
                and ActivityStatus.QUIET_10M.label in grid_labels()['t_beta'].get_tooltip_text())
            point(app.resources.compact_table, at=(30, 40))
            grid_focus = app.window.get_focus()
            # This is the production observation callback, deliberately invoked
            # as a component seam; it is not a simulated detach/reattach.
            for terminal in terminals:
                app.workspace.set_terminal_state(project.id, terminal.id, entries[terminal.id].state)
            check('state refresh retains tab and grid activity', own_grid_colours() and all(
                colour in entries[key].status_label.get_label() for key, colour in expected_colours.items()))
            check('state refresh preserves focus and input', app.window.get_focus() is grid_focus and quiet())
            settings = Gtk.Settings.get_default()
            original_theme = settings.get_property('gtk-theme-name')
            try:
                settings.set_property('gtk-theme-name', 'HighContrast')
                check('mapped grid respects HighContrast', until(lambda: all(
                    label.get_mapped() and 'foreground=' not in label.get_label()
                    for label in grid_labels().values())))
                settings.set_property('gtk-theme-name', original_theme)
                check('mapped grid restores unchanged activity colours', until(own_grid_colours))
            finally:
                settings.set_property('gtk-theme-name', original_theme)
            check('grid theme refresh preserves focus and input', app.window.get_focus() is grid_focus and quiet())
            point(app.workspace._grid.close_button)
            check('native Back to tabs leaves grid', until(lambda: not app.workspace.grid_active()))
            check('grid roundtrip preserves original readers', all(
                identity(terminal) == original[terminal.id] for terminal in terminals) and quiet())

            point(entries['t_alpha'].label, 3)
            check('native terminal menu', until(lambda: isinstance(Gtk.grab_get_current(), Gtk.Menu)))
            menu_choice(Gtk.grab_get_current(), 'Monitor activity')
            check('monitoring off resets glyph', until(lambda: not terminals[0].monitor_activity and entries['t_alpha'].activity_colour == '')
                  and 'foreground=' not in entries['t_alpha'].status_label.get_label())

            initial_events = tuple(app.resources._sampler.events)
            check('named detection events exist', any(e.label == 'Project / Beta' and e.message == 'terminal detected' for e in initial_events))
            view = app.navigator.view
            painted(view)
            row = app.navigator._find_project_iter(project.id)
            area = view.get_background_area(app.navigator.store.get_path(row), None)
            check('project context row visible', area.height > 0)
            check('project context hit matches identity', app.navigator.node_at(60, area.y + area.height // 2)
                  == ('project', project.id))
            local = view.convert_bin_window_to_widget_coords(60, area.y + area.height // 2)
            point(view, 3, local)
            check('native project context menu', until(lambda: isinstance(Gtk.grab_get_current(), Gtk.Menu)))
            menu_choice(Gtk.grab_get_current(), 'Rename Project', [('Rename Project', 'Renamed')])
            check('native project rename committed', until(lambda: project.name == 'Renamed'))
            beta_pane = original['t_beta'][0].split(':')[-2]
            check('renamed association freshly observed', until(lambda: app.resources._sampler.pane_labels.get(beta_pane)
                  == (terminals[1].session_name, 'Renamed / Beta'), timeout=12))
            check('earlier event labels remain frozen', any(e.label == 'Project / Beta' and e.message == 'terminal detected'
                  for e in app.resources._sampler.events))
            (root / 't_beta.end').touch()  # explicitly finish only this private fixture reader
            check('ended glyph is neutral', until(lambda: entries['t_beta'].tab.state() == 'ended', timeout=12)
                  and 'foreground=' not in entries['t_beta'].status_label.get_label())
            check('named disappearance is observed', until(lambda: any(e.label == 'Renamed / Beta'
                  and e.message == 'terminal no longer detected' for e in app.resources._sample.events), timeout=12))
            visible = app.resources.events.get_text()
            check('footer uses names and detection wording', 'Renamed / Beta' in visible and 'terminal no longer detected' in visible
                  and beta_pane not in visible and terminals[1].session_name not in visible)
            check('raw IDs require explicit diagnostics', any(beta_pane in e.text(diagnostic=True)
                  and terminals[1].session_name in e.text(diagnostic=True) for e in app.resources._sample.events
                  if e.message == 'terminal no longer detected'))
            check('event ring and count remain bounded', len(app.resources._sampler.events) <= 32
                  and app.resources._sampler.event_count >= len(app.resources._sampler.events))
            check('surviving readers preserve births and input', all(identity(t) == original[t.id] for t in (terminals[0], terminals[2])) and quiet())
            app.on_quit()
            check('ordinary quit preserves surviving readers', until(lambda: app.window is None)
                  and all(identity(t) == original[t.id] for t in (terminals[0], terminals[2])) and quiet())
            report = {'display': backend, 'display_type': actual_backend, 'checks': checks,
                      'decisions': decisions, 'clock': 'controlled monotonic offsets for spec-015 thresholds; real PTY output',
                      'zero_input': quiet(), 'intentional_ended_fixture': 't_beta',
                      'process_rows_exceed_twenty': True, 'source_sample_sort_oracle': 'independent comparator before limit'}
            (output / (backend + '.json')).write_text(json.dumps(report, indent=2) + '\n')
            print(json.dumps({'display': backend, 'checks': len(checks), 'decisions': len(decisions), 'zero_input': quiet()}), flush=True)
        except Exception:
            print(json.dumps({'display': backend, 'completed_checks': checks, 'decisions': decisions}), flush=True)
            if app is not None and app.window is not None and backend == 'x11':
                window = app.window.get_window()
                if window is not None:
                    image = Gdk.pixbuf_get_from_window(window, 0, 0, window.get_width(), window.get_height())
                    if image is not None:
                        image.savev(str(output / (backend + '-failure.png')), 'png', [], [])
            raise
        finally:
            if app is not None and app.window is not None:
                app.window.destroy()
            activity_controller.time, activity_observer.time = original_clocks
            tmux('kill-server', check_result=False)
            for child in workers:
                if child.poll() is None:
                    child.terminate()
                try:
                    child.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=3)


if __name__ == '__main__':
    main()
