"""Drive real project heading/drag input against private raw-reader terminals."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from tests.acceptance.isolation import require_isolated_environment


def main() -> int:
    require_isolated_environment(__file__)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--round-trips', action='store_true',
                        help='Also verify GUI restarts and a named-layout load in fresh processes')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='aterm-project-order-') as directory:
        root = Path(directory)
        for variable, name in (('XDG_CONFIG_HOME', 'config'), ('TMUX_TMPDIR', 'tmux'),
                               ('ATERM_TELEMETRY_RUNTIME', 'runtime')):
            (root / name).mkdir(mode=0o700)
            os.environ[variable] = str(root / name)
        os.environ.pop('TMUX', None)
        os.environ['ATERM_NO_SCOPE'] = '1'
        import gi
        gi.require_version('Gtk', '3.0')
        gi.require_version('Gdk', '3.0')
        from gi.repository import Gdk, GLib, Gtk
        from aterm.app import create_application
        from aterm.config import ConfigError, load_config, resolve_config_path, save_config
        from aterm.model import AppState, Group, Project, Terminal
        from aterm.navigator import COL_ID
        from aterm.tmux import create_session_argv
        from tests.waiting import iterate_gtk, wait_until

        actor = root / 'reader.py'
        actor.write_text("import os,sys,select,time,tty\nfrom pathlib import Path\n"
                         "tty.setraw(0)\nPath(sys.argv[2]).touch()\n"
                         "end=time.monotonic()+120\nwhile time.monotonic()<end:\n"
                         " if select.select([0],[],[],.1)[0]:\n"
                         "  with open(sys.argv[1],'ab') as f:f.write(os.read(0,4096))\n")
        projects = []
        for value, name in (('z', 'Zulu'), ('a', 'Alpha'), ('b', 'Beta'), ('c', 'Other')):
            folder = root / value
            folder.mkdir()
            (folder / 'input').touch()
            terminal = Terminal('t_' + value, name + ' reader')
            project = Project('p_' + value, name, str(folder), [terminal])
            projects.append(project)
            subprocess.run(create_session_argv('/usr/bin/tmux', terminal.session_name, str(folder))
                           + [sys.executable, str(actor), str(folder / 'input'), str(folder / 'ready')],
                           capture_output=True, check=True, timeout=5)
        config = resolve_config_path()
        save_config(config, AppState([Group('g_work', 'Work', projects[:3]),
                                       Group('g_other', 'Other', projects[3:])], project_order='manual'))
        def identities():
            return {project.id: subprocess.check_output(
                ['/usr/bin/tmux', '-N', '-L', 'aterm', 'display-message', '-p',
                 '-t', '=' + project.terminals[0].session_name + ':',
                 '#{session_id}:#{session_created}:#{pane_id}:#{pane_pid}'],
                text=True, timeout=3).strip() for project in projects}
        original = identities()
        original_ticks = {key: int(Path('/proc', value.split(':')[-1], 'stat').read_text()
                                  .rsplit(')', 1)[1].split()[19])
                          for key, value in original.items()}
        app = create_application('/usr/bin/tmux')
        checks = []
        def check(name, condition):
            assert condition, name
            checks.append(name)
        def until(predicate, timeout=8):
            return wait_until(predicate, timeout=timeout, iterate=iterate_gtk)
        def quiet():
            received = {project.id: (Path(project.path) / 'input').read_bytes().hex()
                        for project in projects if (Path(project.path) / 'input').stat().st_size}
            if received:
                print(json.dumps({'unexpected_input': received, 'after': checks[-1:]}), flush=True)
            return not received
        try:
            check('private registration', app.register(None) and not app.get_is_remote())
            app.activate()
            window, nav, view = app.window, app.navigator, app.navigator.view
            check('mapped and attached', until(lambda: window.get_mapped() and all(
                (tab := app.workspace.tab_for(project.id, project.terminals[0].id)) is not None
                and tab._attached and (Path(project.path) / 'ready').exists() for project in projects)))
            events = []
            def input_event(_view, event):
                if event.type in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.BUTTON_RELEASE, Gdk.EventType.MOTION_NOTIFY):
                    hit = view.get_path_at_pos(int(event.x), int(event.y))
                    hit_details = ([nav.node_at_path(hit[0]), hit[1].get_title(), hit[1] == nav.ordering.column]
                                   if hit else None)
                    events.append([int(event.type), int(event.x), int(event.y), int(event.state), nav.ordering._pressed, nav.ordering._source, hit_details])
            view.connect('event-after', input_event)
            view.connect('drag-begin', lambda *_: events.append(['drag-begin', nav.ordering._source]))
            view.connect('drag-end', lambda *_: events.append(['drag-end']))
            original_ours, original_destination = nav.ordering._ours, nav.ordering._destination
            original_place = nav.ordering._place
            def traced_ours(context):
                answer = original_ours(context)
                events.append(['drag-owner', answer, nav.ordering._source, nav.ordering._pending_drop,
                               int(context.get_selected_action())])
                return answer
            def traced_destination(x, y):
                answer = original_destination(x, y)
                events.append(['drag-destination', int(x), int(y),
                               [str(answer[0]), answer[1], answer[2]] if answer else None])
                return answer
            def traced_place(*arguments, **keywords):
                answer = original_place(*arguments, **keywords)
                events.append(['drag-persist', arguments, keywords, answer])
                return answer
            def drag_failed(_view, _context, result):
                events.append(['drag-failed', int(result)])
                return False  # Preserve GTK's existing failure handling.
            nav.ordering._ours, nav.ordering._destination = traced_ours, traced_destination
            nav.ordering._place = traced_place
            view.connect('drag-failed', drag_failed)
            nav.select_project('p_a')
            view.expand_all()
            frames = []
            clock = view.get_frame_clock()
            frame_handler = clock.connect('after-paint', lambda *_: frames.append(True))
            view.queue_draw()
            check('rows painted before pointer coordinates', until(lambda: bool(frames)))
            clock.disconnect(frame_handler)
            backend = os.environ['GDK_BACKEND']
            pointer_env = os.environ.copy()
            if backend == 'x11':
                gi.require_version('GdkX11', '3.0')
                from gi.repository import GdkX11
                xid = str(GdkX11.X11Window.get_xid(window.get_window()))
            else:
                xid = os.environ['AD_TEST_OUTER_WINDOW']
                pointer_env['DISPLAY'] = os.environ['AD_TEST_OUTER_DISPLAY']
            def pointer(arguments):
                with subprocess.Popen(['xdotool', 'windowfocus', xid, *arguments], env=pointer_env) as process:
                    check('native pointer command', until(lambda: process.poll() is not None) and process.returncode == 0)
            def point(project_id, column, fraction=.5):
                row = nav._find_project_iter(project_id)
                path = nav.store.get_path(row)
                area = view.get_cell_area(path, column)
                x, y = view.convert_bin_window_to_widget_coords(area.x + area.width // 2,
                                                                area.y + int(area.height * fraction))
                visible_x, visible_y = view.translate_coordinates(nav, x, y)
                check('pointer target inside visible navigator',
                      0 <= visible_x < nav.get_allocated_width()
                      and 0 <= visible_y < nav.get_allocated_height())
                return view.translate_coordinates(window, x, y)
            def order():
                return [row[COL_ID] for row in nav.store[0].iterchildren()]
            def drag(source, target, before, expected):
                # A committed reorder rebuilds the tree. Resolve pointer positions
                # only after its next painted row allocations, not the old estimates.
                painted = []
                frame = view.get_frame_clock().connect('after-paint', lambda *_: painted.append(True))
                view.queue_draw()
                check('painted rows before drag', until(lambda: bool(painted)))
                view.get_frame_clock().disconnect(frame)
                start = point(source, nav.ordering.column)
                end = point(target, nav.ordering.column, .15 if before else .85)
                arguments = ['mousemove', '--window', xid, str(start[0]), str(start[1]),
                             'mousedown', '1', 'sleep', '.15']
                for step in range(1, 11):
                    x, y = (int(a + (b-a) * step / 10) for a, b in zip(start, end))
                    arguments.extend(['mousemove', '--window', xid, str(x), str(y), 'sleep', '.05'])
                arguments.extend(['sleep', '.1', 'mouseup', '1'])
                pointer(arguments)
                changed = until(lambda: order() == expected)
                if not changed:
                    print(json.dumps({'drag_failed': {'start': start, 'end': end, 'actual_order': order(), 'events': events}}), flush=True)
                    if backend == 'x11':
                        image = Gdk.pixbuf_get_from_window(window.get_window(), 0, 0, window.get_allocated_width(), window.get_allocated_height())
                        if image is not None:
                            image.savev(str(args.output / 'failed-drag.png'), 'png', [], [])
                check('drag order ' + source + ' to ' + target, changed)
                check('inactive drag preserves selection', app.state.selected_project_id == 'p_a')
                check('durable drag order', [p.id for p in load_config(config).groups[0].projects] == expected)
                check('drag sends no input', quiet())
            drag('p_b', 'p_a', True, ['p_z', 'p_b', 'p_a'])
            drag('p_z', 'p_a', False, ['p_b', 'p_a', 'p_z'])
            drag('p_z', 'p_c', False, ['p_b', 'p_a', 'p_z'])
            def choose(mode):
                button = nav.ordering.heading
                x, y = button.translate_coordinates(window, button.get_allocated_width() // 2,
                                                      button.get_allocated_height() // 2)
                pointer(['mousemove', '--window', xid, str(x), str(y), 'click', '1'])
                check('heading opens mode menu', until(nav.ordering.menu.get_mapped))
                pointer(['key', 'Home' if mode == 'alphabetical' else 'End', 'Return'])
            choose('alphabetical')
            check('alphabetical display', until(lambda: order() == ['p_a', 'p_b', 'p_z']))
            check('manual order retained behind sorting', [p.id for p in app.state.groups[0].projects] == ['p_b', 'p_a', 'p_z'])
            choose('manual')
            check('manual display restored', until(lambda: order() == ['p_b', 'p_a', 'p_z']))
            previous = config.read_bytes()
            persist = app.layout_editor._persist
            def fail(_state):
                raise ConfigError(config, 'Injected ordering write failure')
            app.layout_editor._persist = fail
            failures, dismissers, focusers = [], [], []
            def dismiss_failure():
                dialog = next((w for w in Gtk.Window.list_toplevels() if isinstance(w, Gtk.MessageDialog) and w.get_visible()), None)
                # Showing a modal does not prove its seat focus has arrived.
                # Do not send Return while the previous terminal still owns it.
                if dialog is None or not dialog.get_mapped():
                    return GLib.SOURCE_CONTINUE
                if backend == 'x11' and not focusers:
                    dialog_xid = str(GdkX11.X11Window.get_xid(dialog.get_window()))
                    focusers.append(subprocess.Popen(['xdotool', 'windowfocus', dialog_xid], env=pointer_env))
                    return GLib.SOURCE_CONTINUE
                if not dialog.has_toplevel_focus():
                    return GLib.SOURCE_CONTINUE
                failures.append(dialog.props.secondary_text)
                dismissers.append(subprocess.Popen(['xdotool', 'key', 'Return'], env=pointer_env))
                return GLib.SOURCE_REMOVE
            GLib.timeout_add(50, dismiss_failure)
            choose('alphabetical')
            check('write failure is visible', until(lambda: bool(failures)))
            check('failure dismissed with native input', until(lambda: all(p.poll() is not None and p.returncode == 0 for p in dismissers)))
            check('failed mode write preserves state', app.state.project_order == 'manual'
                  and config.read_bytes() == previous and order() == ['p_b', 'p_a', 'p_z'])
            check('mode failure sends no input', quiet())
            app.layout_editor._persist = persist
            def context_move(node_id, label, expected):
                # Real right click targets the row without selecting its terminal.
                row = nav._find_project_iter(node_id) if node_id.startswith('p_') else nav._find_group_iter(node_id)
                area = view.get_cell_area(nav.store.get_path(row), view.get_column(0))
                x, y = view.convert_bin_window_to_widget_coords(area.x + area.width // 2, area.y + area.height // 2)
                x, y = view.translate_coordinates(window, x, y)
                pointer(['mousemove', '--window', xid, str(x), str(y), 'click', '3'])
                def shown_menu():
                    return next((m for m in (Gtk.Menu.get_for_attach_widget(view) or ()) if m.get_mapped()), None)
                check('right click opens context menu', until(shown_menu))
                menu = shown_menu()
                available = [entry for entry in menu.get_children()
                             if entry.get_sensitive() and isinstance(entry, Gtk.MenuItem)]
                target = next(entry for entry in available if entry.get_label() == label)
                pointer(['key', 'Home', *(['Down'] * available.index(target)), 'Return'])
                check('context move ' + node_id + ' ' + label, until(lambda: expected()))
                check('context move preserves selection', app.state.selected_project_id == 'p_a')
                check('context move sends no input', quiet())
                painted = []
                frame = view.get_frame_clock().connect('after-paint', lambda *_: painted.append(True))
                view.queue_draw()
                check('context move painted', until(lambda: bool(painted)))
                view.get_frame_clock().disconnect(frame)
            context_move('p_b', 'Move Down', lambda: order() == ['p_a', 'p_b', 'p_z'])
            context_move('p_b', 'Move Up', lambda: order() == ['p_b', 'p_a', 'p_z'])
            context_move('g_work', 'Move Group Down', lambda: app.state.groups[-1].id == 'g_work')
            context_move('g_work', 'Move Group Up', lambda: app.state.groups[0].id == 'g_work')
            check('context order durable', [g.id for g in load_config(config).groups] == ['g_work', 'g_other']
                  and [p.id for p in load_config(config).groups[0].projects] == ['p_b', 'p_a', 'p_z'])
            extra = []
            for index in range(20):
                folder = root / f'more{index}'
                folder.mkdir()
                extra.append(Project(f'p_more_{index}', f'Extra {index}', str(folder)))
            check('long-list fixture persisted', app.layout_editor.mutate_and_save(
                app.state.groups[0].projects.extend, 'p_a', extra))
            painted = []
            clock = view.get_frame_clock()
            frame = clock.connect('after-paint', lambda *_: painted.append(True))
            view.queue_draw()
            check('long list painted', until(lambda: bool(painted)))
            clock.disconnect(frame)
            adjustment = view.get_vadjustment()
            check('long list requires scrolling', adjustment.get_upper() > adjustment.get_page_size())
            check('long-list setup sends no input', quiet())
            start = point('p_b', nav.ordering.column)
            edge = view.translate_coordinates(window, view.get_allocated_width() - 12,
                                               view.get_allocated_height() - 8)
            pointer(['mousemove', '--window', xid, str(start[0]), str(start[1]), 'mousedown', '1',
                     'sleep', '.15', 'mousemove', '--window', xid, str(start[0]), str(start[1] + 16)])
            check('long-list native drag begins', until(lambda: nav.ordering._source == 'p_b'))
            movement = []
            # Keep moving as the compositor establishes the DND seat grab;
            # a single warp can arrive before Wayland's drag-enter handshake.
            for step in range(1, 11):
                x, y = (int(a + (b-a) * step / 10) for a, b in zip((start[0], start[1]+16), edge))
                movement.extend(['mousemove', '--window', xid, str(x), str(y), 'sleep', '.05'])
            pointer(movement)
            last_path = nav.store.get_path(nav._find_project_iter('p_more_19'))
            def last_visible():
                visible = view.get_visible_range()
                if visible is None or visible[0].compare(last_path) > 0 or visible[1].compare(last_path) < 0:
                    return False
                area = view.get_cell_area(last_path, nav.ordering.column)
                _x, y = view.convert_bin_window_to_widget_coords(area.x, area.y)
                return y >= 0 and y + area.height < view.get_allocated_height() - 24
            scrolled = until(last_visible)
            if not scrolled:
                area = view.get_cell_area(last_path, nav.ordering.column)
                print(json.dumps({'scroll_failure': {'value': adjustment.get_value(),
                    'upper': adjustment.get_upper(), 'page': adjustment.get_page_size(),
                    'height': view.get_allocated_height(), 'target_cell': [area.x, area.y, area.width, area.height],
                    'edge': edge, 'events': events[-18:], 'source': nav.ordering._source,
                    'timer': nav.ordering._scroll_timer, 'point': nav.ordering._scroll_point}}), flush=True)
            check('held drag autoscrolls to offscreen target', scrolled)
            target = point('p_more_19', nav.ordering.column, .65)
            pointer(['mousemove', '--window', xid, str(target[0]), str(target[1]),
                     'sleep', '.1', 'mouseup', '1'])
            committed = until(lambda: app.state.groups[0].projects[-1].id == 'p_b')
            if not committed:
                print(json.dumps({'long_drag_failure': {'target': target,
                    'tail': [p.id for p in app.state.groups[0].projects[-4:]],
                    'scroll': adjustment.get_value(), 'height': view.get_allocated_height(), 'events': events[-18:]}}), flush=True)
            check('long-list native drop committed', committed)
            check('long-list drag preserves selection', app.state.selected_project_id == 'p_a')
            check('long-list order durable', load_config(config).groups[0].projects[-1].id == 'p_b')
            check('all identities unchanged', identities() == original)
            check('zero unintended input', quiet())
            if args.round_trips:
                # The named layout is fixture setup; the child observes the real
                # load controller and confirms its dialog with native input.
                check('manual roundtrip fixture saved', app.layouts.save('Manual ordering roundtrip'))
                choose('alphabetical')
                check('alphabetical restart choice persisted', until(
                    lambda: app.state.project_order == 'alphabetical'
                    and load_config(config).project_order == 'alphabetical'))
            app.on_quit()
            check('normal quit completes', until(lambda: app.window is None))
            check('normal quit preserves panes', identities() == original and quiet())
            if args.round_trips:
                from tests.acceptance.project_ordering_roundtrip_live import run_round_trips
                expected = {
                    'manual': ['p_a', 'p_z', *[f'p_more_{index}' for index in range(20)], 'p_b'],
                    'alphabetical': ['p_a', 'p_b', *[f'p_more_{index}' for index in
                                                sorted(range(20), key=lambda value: str(value))], 'p_z'],
                    'identities': original, 'start_ticks': original_ticks,
                    'paths': {project.id: project.path for project in projects},
                    'parent_pid': os.getpid(),
                }
                run_round_trips(root, args.output, expected)
                check('roundtrip children preserve original panes', identities() == original and quiet())
            report = {'display': backend, 'checks': checks, 'same_panes': True, 'zero_input': True,
                      'ordering_drag_events': events}
            (args.output / (backend + '-ordering.json')).write_text(json.dumps(report, indent=2))
            print(json.dumps(report))
        finally:
            if app.window is not None:
                app.window.destroy()
            subprocess.run(['/usr/bin/tmux', '-L', 'aterm', 'kill-server'],
                           capture_output=True, timeout=5, check=False)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
