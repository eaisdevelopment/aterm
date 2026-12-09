"""Render the real app on a private display without changing terminal presentation.

The optional native-input mode drives the text-size menu with actual seat input
and verifies real inactive-window styling, rather than setting BACKDROP by hand.
"""

from __future__ import annotations

import argparse
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from tests.acceptance.isolation import require_isolated_environment


def main() -> int:
    require_isolated_environment(__file__)
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--theme", choices=("light", "dark", "highcontrast"), default="light")
    parser.add_argument("--desktop-font", help="Explicit desktop font baseline for a reproducible layout trial")
    parser.add_argument("--text-scale", type=int, choices=(100, 150, 200), default=100)
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--zoom", type=int, choices=(80, 100, 125, 150, 200), default=100)
    parser.add_argument("--native-input", action="store_true")
    parser.add_argument("--expected-scale", type=int, choices=(1, 2))
    parser.add_argument("--backdrop", action="store_true")
    parser.add_argument("--trace-events", action="store_true", help="Record bounded native menu/focus diagnostics")
    parser.add_argument("--resource-scroll", action="store_true",
                        help="Verify native vertical access to process rows and events at large text sizes")
    args = parser.parse_args()
    if args.resource_scroll and not args.native_input:
        parser.error("--resource-scroll requires --native-input")
    args.output.mkdir(parents=True, exist_ok=True)
    report, errors = {}, []
    with tempfile.TemporaryDirectory(prefix="aterm-ui-native-") as directory:
        root = Path(directory)
        for variable, name in (("XDG_CONFIG_HOME", "config"), ("TMUX_TMPDIR", "tmux"),
                               ("ATERM_TELEMETRY_RUNTIME", "runtime")):
            (root / name).mkdir(mode=0o700)
            os.environ[variable] = str(root / name)
        os.environ.pop("TMUX", None)
        os.environ["ATERM_NO_SCOPE"] = "1"
        os.environ["ATERM_DISABLE_UPDATE_CHECK"] = "1"
        import gi
        gi.require_version("Gtk", "3.0")
        gi.require_version("Gdk", "3.0")
        from gi.repository import Gdk, GLib, Gtk
        from aterm.app import create_application
        from aterm.config import resolve_config_path, save_config
        from aterm.model import AppState, Group, Project, Terminal
        from aterm.interface_preferences import load_preferences
        from aterm.tmux import create_session_argv
        from aterm.ui_style import palette

        settings = Gtk.Settings.get_default()
        if args.desktop_font:
            settings.set_property("gtk-font-name", args.desktop_font)
        settings.set_property("gtk-theme-name", "HighContrast" if args.theme == "highcontrast" else "Adwaita")
        settings.set_property("gtk-application-prefer-dark-theme", args.theme == "dark")
        settings.set_property("gtk-xft-dpi", int(96 * 1024 * args.text_scale / 100))
        (root / "src").mkdir()
        note = root / "README.md"
        note.write_bytes(b"Content stays unchanged.\n")
        trace = root / "unexpected-input"
        trace.write_bytes(b"")
        actor = root / "reader.py"
        actor.write_text("import os,select,time,tty\ntty.setraw(0)\nprint('\\rReadability reader\\r',flush=True)\n"
                         "for base in (30,40):\n"
                         " print('\\r'+''.join('\\033[%dm%s' % (base+i if i<8 else base+60+i-8,format(i,'X')) for i in range(16))+'\\033[0m\\r',flush=True)\n"
                         "until=time.monotonic()+60\nwhile time.monotonic()<until:\n"
                         " if select.select([0],[],[],0.1)[0]:\n"
                         f"  with open({str(trace)!r},'ab') as f:f.write(os.read(0,4096))\n")
        terminal = Terminal("t_readability", "Build")
        project = Project("p_readability", "Website", str(root), [terminal])
        save_config(resolve_config_path(), AppState([Group("g_work", "Work", [project])]))
        def identity():
            native = subprocess.check_output(
                ["/usr/bin/tmux", "-N", "-L", "aterm", "display-message", "-p",
                 "-t", "=" + terminal.session_name + ":", "#{pid}:#{start_time}:#{session_id}:#{session_created}:#{pane_id}:#{pane_pid}"],
                text=True, timeout=3).strip()
            parts = native.split(':')
            births = tuple(int(Path('/proc', parts[index], 'stat').read_text().rsplit(')', 1)[1].split()[19])
                           for index in (0, -1))
            return native, births
        subprocess.run(create_session_argv("/usr/bin/tmux", terminal.session_name, str(root))
                       + [sys.executable, str(actor)], check=True, capture_output=True, timeout=5)
        original = identity()
        app = create_application("/usr/bin/tmux")
        assert app.config_path.parent.parent == root / "config"
        deadline = time.monotonic() + 35
        baseline = None
        baseline_colors = None
        color_sample = {}
        observed_at = None
        focused_at = None
        viewer_font = None
        native_phase = 0
        held_menu_key = False
        native_target = 125 if args.zoom == 100 else args.zoom
        selection_steps = 0
        native_commands = []
        native_events = []
        trace_started = time.monotonic()
        paint_requests = {}
        inactive_window = None
        active_contrast = None
        resource_scroll_phase = 0
        resource_target = 0
        resource_steps = 0
        resource_access = []
        resource_scroller = None
        environment = os.environ.copy()
        backend = os.environ.get("GDK_BACKEND")
        if args.native_input and backend == "x11":
            gi.require_version("GdkX11", "3.0")
            from gi.repository import GdkX11
        elif args.native_input:
            environment["DISPLAY"] = os.environ["AD_TEST_OUTER_DISPLAY"]

        def trace_event(name, **fields):
            if args.trace_events and len(native_events) < 512:
                native_events.append({'at': round(time.monotonic() - trace_started, 3),
                                      'event': name, 'phase': native_phase, **fields})

        def native_sequence(*steps):
            trace_event('input', steps=steps)
            script = ('import json,subprocess,sys\nfor step in json.loads(sys.argv[1]):\n'
                      ' subprocess.run(["xdotool",*step],check=True,timeout=3)\n')
            native_commands.append(subprocess.Popen([sys.executable, '-c', script, json.dumps(steps)],
                                                    env=environment))

        def drained():
            for child in native_commands:
                assert child.poll() in (None, 0), "Native input command failed"
            return all(child.poll() == 0 for child in native_commands)

        def painted(widget):
            if widget not in paint_requests:
                seen = []
                frame_clock = widget.get_frame_clock()
                handler = frame_clock.connect('after-paint', lambda *_: seen.append(True))
                paint_requests[widget] = frame_clock, handler, seen
                widget.queue_draw()
                return False
            frame_clock, handler, seen = paint_requests[widget]
            if not seen:
                return False
            frame_clock.disconnect(handler)
            del paint_requests[widget]
            return True

        def compositor_picture(path):
            capture_env = environment.copy()
            capture_env['GDK_BACKEND'] = 'x11'
            capture_env.pop('GDK_SCALE', None)
            script = ('import gi,sys\ngi.require_version("Gdk","3.0")\n'
                      'from gi.repository import Gdk\nGdk.init([])\nw=Gdk.get_default_root_window()\n'
                      'p=Gdk.pixbuf_get_from_window(w,0,0,w.get_width(),w.get_height())\n'
                      'assert p is not None\np.savev(sys.argv[1],"png",[],[])\n')
            subprocess.run([sys.executable, '-c', script, str(path)], env=capture_env,
                           check=True, timeout=5, capture_output=True)

        def picture(path):
            width, height = app.window.get_allocated_width(), app.window.get_allocated_height()
            if backend == 'x11':
                image = Gdk.pixbuf_get_from_window(app.window.get_window(), 0, 0, width, height)
                assert image is not None
                image.savev(str(path), 'png', [], [])
                return 'X11 mapped window pixels'
            if args.native_input:
                compositor_picture(path)
                return 'Private Weston compositor output; native Wayland app, X11 backend capture'
            gi.require_foreign('cairo')
            import cairo
            image = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
            app.window.draw(cairo.Context(image))
            image.write_to_png(str(path))
            return 'GTK widget draw on native Wayland, not compositor capture'

        def focus_and_point(widget, at=None, *, focus=True, click=True):
            window = widget.get_toplevel()
            Gdk.Display.get_default().sync()
            x, y = at if at is not None else (widget.get_allocated_width() // 2,
                                              widget.get_allocated_height() // 2)
            x, y = widget.translate_coordinates(window, x, y)
            origin = window.get_window().get_origin()
            scale = window.get_scale_factor()
            steps = []
            if focus:
                xid = (str(GdkX11.X11Window.get_xid(window.get_window())) if backend == "x11"
                       else os.environ["AD_TEST_OUTER_WINDOW"])
                steps.append(['windowactivate', '--sync', xid] if backend == "x11" else ['windowfocus', xid])
            steps.append(['mousemove', str((origin[-2] + x) * scale), str((origin[-1] + y) * scale)])
            if click:
                steps.append(['click', '1'])
            native_sequence(*steps)

        def observe():
            nonlocal baseline, baseline_colors, observed_at, focused_at, viewer_font, native_phase, native_target, selection_steps, inactive_window, active_contrast, held_menu_key
            nonlocal resource_scroll_phase, resource_target, resource_steps, resource_scroller
            try:
                if time.monotonic() > deadline:
                    raise AssertionError("UI rendering deadline")
                if app.window is None or not app.window.get_mapped():
                    return GLib.SOURCE_CONTINUE
                actual_backend = Gdk.Display.get_default().__gtype__.name
                assert actual_backend == {'x11': 'GdkX11Display', 'wayland': 'GdkWaylandDisplay'}[backend]
                tab = app.workspace.tab_for(project.id, terminal.id)
                if tab is None or not tab._attached or app.resources._sample is None:
                    return GLib.SOURCE_CONTINUE
                if not app.interface_text._ready:
                    return GLib.SOURCE_CONTINUE
                if baseline is None:
                    if app.state.selected_project_id != project.id:
                        app.navigator.select_project(project.id)
                        return GLib.SOURCE_CONTINUE
                    if not tab._vte.get_mapped():
                        return GLib.SOURCE_CONTINUE
                    baseline_colors = terminal_colors(tab._vte, color_sample)
                    if baseline_colors is None:
                        return GLib.SOURCE_CONTINUE
                    app.viewers.open_file(str(note))
                    baseline = tab._vte.get_font().to_string()
                    observed_at = time.monotonic()
                    app.window._aterm_chrome_style.reload()
                    return GLib.SOURCE_CONTINUE
                if time.monotonic() - observed_at < .4:
                    return GLib.SOURCE_CONTINUE
                if focused_at is None:
                    entries = list(app.workspace.viewer_entries())
                    if len(entries) != 1:
                        return GLib.SOURCE_CONTINUE
                    if viewer_font is None:
                        viewer_font = entries[0][2].text_view.get_style_context().get_font(
                            Gtk.StateFlags.NORMAL).to_string()
                    if args.native_input:
                        if not drained():
                            return GLib.SOURCE_CONTINUE
                        view_menu = app.interface_text.menu_item.get_parent()
                        submenu = app.interface_text.menu_item.get_submenu()
                        if native_phase == 0:
                            if not painted(app.window):
                                return GLib.SOURCE_CONTINUE
                            focus_and_point(view_menu.get_attach_widget())
                            native_phase = 1
                            return GLib.SOURCE_CONTINUE
                        if native_phase == 1:
                            if Gtk.grab_get_current() is not view_menu:
                                return GLib.SOURCE_CONTINUE
                            if not painted(view_menu):
                                return GLib.SOURCE_CONTINUE
                            items = [item for item in view_menu.get_children() if item.get_visible()
                                     and item.get_sensitive() and not isinstance(item, Gtk.SeparatorMenuItem)]
                            assert app.interface_text.menu_item in items
                            selection_steps = 0
                            native_sequence(['key', '--clearmodifiers', 'Home'])
                            native_phase = 5
                            return GLib.SOURCE_CONTINUE
                        if native_phase == 5:
                            selected = view_menu.get_selected_item()
                            if selected is not app.interface_text.menu_item:
                                assert selection_steps < len(view_menu.get_children()), 'Native submenu unreachable'
                                selection_steps += 1
                                native_sequence(['key', '--clearmodifiers', 'Down'])
                                return GLib.SOURCE_CONTINUE
                            # Weston validates the popup's triggering key serial.
                            # Keep it held until GTK maps/paints the child popup;
                            # a default short synthetic tap can expire first.
                            native_sequence(['keydown', '--clearmodifiers', 'Right'])
                            held_menu_key = True
                            native_phase = 2
                            return GLib.SOURCE_CONTINUE
                        if native_phase == 2:
                            if not submenu.get_mapped():
                                return GLib.SOURCE_CONTINUE
                            if not painted(submenu):
                                return GLib.SOURCE_CONTINUE
                            selection_steps = 0
                            native_sequence(['keyup', 'Right'], ['key', '--clearmodifiers', 'Home'])
                            native_phase = 6
                            return GLib.SOURCE_CONTINUE
                        if native_phase == 6:
                            held_menu_key = False  # drained() confirmed the release above.
                            if submenu.get_selected_item() is not app.interface_text._items[native_target]:
                                assert selection_steps < len(app.interface_text._items), 'Native text size unreachable'
                                selection_steps += 1
                                native_sequence(['key', '--clearmodifiers', 'Down'])
                                return GLib.SOURCE_CONTINUE
                            native_sequence(['key', '--clearmodifiers', 'Return'])
                            native_phase = 3
                            return GLib.SOURCE_CONTINUE
                        if native_phase == 3:
                            if submenu.get_mapped() or app.interface_text._busy:
                                return GLib.SOURCE_CONTINUE
                            assert app.window._aterm_chrome_style.text_scale == native_target, (
                                'Native requested/actual zoom', native_target, app.window._aterm_chrome_style.text_scale)
                            if native_target != args.zoom:
                                native_target, native_phase = args.zoom, 0
                                return GLib.SOURCE_CONTINUE
                            # Blank tree space focuses navigation without typing into a terminal.
                            focus_and_point(app.navigator.view, (40, 200))
                            native_phase = 4
                            return GLib.SOURCE_CONTINUE
                    else:
                        app.interface_text._items[args.zoom].activate()
                        app.navigator.view.grab_focus()
                    focused_at = time.monotonic()
                    return GLib.SOURCE_CONTINUE
                if time.monotonic() - focused_at < .3:
                    return GLib.SOURCE_CONTINUE
                if app.interface_text._busy:
                    return GLib.SOURCE_CONTINUE
                if args.expected_scale is not None:
                    assert app.window.get_scale_factor() == args.expected_scale
                assert app.window._aterm_chrome_style.text_scale == args.zoom
                if args.native_input:
                    assert load_preferences(app.interface_text.path).preferences.text_scale == args.zoom
                    assert app.interface_text.path.stat().st_mode & 0o777 == 0o600
                assert tab._vte.get_font().to_string() == baseline
                assert terminal_colors(tab._vte, color_sample) == baseline_colors, 'VTE ANSI palette/background changed'
                assert identity() == original
                assert trace.read_bytes() == b""
                assert note.read_bytes() == b"Content stays unchanged.\n"
                assert len(list(app.workspace.viewer_entries())) == 1
                assert list(app.workspace.viewer_entries())[0][2].text_view.get_style_context().get_font(
                    Gtk.StateFlags.NORMAL).to_string() == viewer_font
                assert app.add_terminal_button.get_label() == "+ in Website"
                colors = palette(app.window)
                if colors is None:
                    assert args.theme == "highcontrast"
                    assert "foreground=" not in app.resources.host.get_label()
                else:
                    assert colors.field in app.resources.host.get_label()
                assert "<b>" in app.resources.host.get_label()
                assert app.add_terminal_button.get_allocation().width >= app.add_terminal_button.get_preferred_width()[0]
                # A toplevel allocation alone does not prove that GTK's child
                # minimum sizes fit the compositor viewport. Check fixed
                # controls, while allowing resource contents to scroll.
                chrome_bounds = {}
                for name, widget in (("right sidebar", app.right_panel),
                                     ("Start Supervisor", app.supervisor.button),
                                     ("Add Group", app.add_group_button),
                                     ("Add Project", app.add_project_button),
                                     ("Add terminal", app.add_terminal_button)):
                    x, y = widget.translate_coordinates(app.window, 0, 0)
                    width, height = widget.get_allocated_width(), widget.get_allocated_height()
                    chrome_bounds[name] = [x, y, width, height]
                    parent = widget.get_parent()
                    while parent is not None and parent is not app.window:
                        if isinstance(parent, Gtk.Paned):
                            px, py = widget.translate_coordinates(parent, 0, 0)
                            assert (0 <= px and 0 <= py
                                    and px + width <= parent.get_allocated_width()
                                    and py + height <= parent.get_allocated_height()), (
                                'Visible control clipped by a panel', name,
                                [px, py, width, height],
                                [parent.get_allocated_width(), parent.get_allocated_height()])
                        parent = parent.get_parent()
                report['chrome_bounds'] = chrome_bounds
                window_width, window_height = app.window.get_size()
                for name, (x, y, width, height) in chrome_bounds.items():
                    assert (0 <= x and 0 <= y and x + width <= window_width
                            and y + height <= window_height), (
                        'Visible chrome lies outside the window', name,
                        [x, y, width, height], [window_width, window_height])
                assert app.window.get_focus() is app.navigator.view
                if args.resource_scroll and resource_scroll_phase != 3:
                    if resource_scroll_phase == 0:
                        resource_scroller = app.resources.get_parent()
                        while resource_scroller is not None and not isinstance(resource_scroller, Gtk.ScrolledWindow):
                            resource_scroller = resource_scroller.get_parent()
                        assert resource_scroller is not None, 'Resources need an outer scrolling route'
                        adjustment = resource_scroller.get_vadjustment()
                        assert adjustment.get_value() <= 1, 'Resource trial starts at the top'
                        if adjustment.get_upper() > adjustment.get_page_size():
                            # Wheel the outer scrollbar itself so the nested
                            # process table cannot consume this gesture.
                            bar = resource_scroller.get_vscrollbar()
                            assert bar.get_mapped(), 'Overflow scrollbar must be mapped'
                            focus_and_point(bar, focus=False, click=False)
                        resource_scroll_phase = 1
                        return GLib.SOURCE_CONTINUE
                    if not drained() or not painted(resource_scroller):
                        return GLib.SOURCE_CONTINUE
                    viewport = resource_scroller.get_child()
                    adjustment = resource_scroller.get_vadjustment()
                    targets = (("process-table", app.resources._process_scroll),
                               ("events", app.resources.events))
                    if resource_scroll_phase == 1:
                        name, widget = targets[resource_target]
                        _x, y = widget.translate_coordinates(viewport, 0, 0)
                        height = widget.get_allocated_height()
                        page = viewport.get_allocated_height()
                        assert 0 < height <= page, ('Resource child cannot fit viewport', name, height, page)
                        if 0 <= y and y + height <= page:
                            resource_access.append({'target': name, 'y': y, 'height': height,
                                'viewport_height': page, 'adjustment': adjustment.get_value(),
                                'native_wheel_steps': resource_steps})
                            picture(args.output / f'native-resource-{args.theme}-{args.text_scale}-{name}.png')
                            resource_target += 1
                            resource_steps = 0
                            if resource_target == len(targets):
                                resource_scroll_phase = 2
                            return GLib.SOURCE_CONTINUE
                        assert resource_steps < 64, ('Resource child unreachable by native wheel', name)
                        resource_steps += 1
                        native_sequence(['click', '4' if y < 0 else '5'])
                        return GLib.SOURCE_CONTINUE
                    if adjustment.get_value() > 1:
                        assert resource_steps < 64, 'Resource top unreachable by native wheel'
                        resource_steps += 1
                        native_sequence(['click', '4'])
                        return GLib.SOURCE_CONTINUE
                    assert app.window.get_focus() is app.navigator.view, 'Resource wheel stole focus'
                    assert identity() == original and trace.read_bytes() == b'', 'Resource wheel changed pane/input'
                    report['resource_scroll_access'] = resource_access
                    resource_scroll_phase = 3
                if args.backdrop:
                    if inactive_window is None:
                        assert app.window.has_toplevel_focus(), "Active-window precondition"
                        active_contrast = contrast_samples(app, colors)
                        variant = (f"{args.theme}-{args.text_scale}-{args.width}-zoom{args.zoom}"
                                   f"-scale{app.window.get_scale_factor()}-active")
                        picture(args.output / f'native-{variant}.png')
                        inactive_window = Gtk.Window(title="Private inactive-window fixture")
                        inactive_window.set_transient_for(app.window)
                        inactive_window.set_default_size(300, 160)
                        inactive_window.add(Gtk.Label(label="Focus fixture"))
                        inactive_window.show_all()
                        inactive_window.present()
                        if args.native_input and backend == "x11":
                            native_sequence(['windowactivate', '--sync', str(GdkX11.X11Window.get_xid(inactive_window.get_window()))])
                        return GLib.SOURCE_CONTINUE
                    if (not drained() or app.window.has_toplevel_focus()
                            or not app.window.get_state_flags() & Gtk.StateFlags.BACKDROP):
                        return GLib.SOURCE_CONTINUE
                    assert inactive_window.has_toplevel_focus(), "Actual alternate-window focus"
                width, height = app.window.get_allocated_width(), app.window.get_allocated_height()
                assert width <= args.width, ('Constrained window width', width, args.width)
                variant = (f"{args.theme}-{args.text_scale}-{args.width}-zoom{args.zoom}"
                           f"-scale{app.window.get_scale_factor()}-backdrop{int(args.backdrop)}")
                image_path = args.output / f"native-{variant}.png"
                capture = picture(image_path)
                report.update(theme=args.theme, display=backend, window_mapped=True,
                              display_type=actual_backend,
                              size=[width, height], capture=capture, terminal_font=baseline,
                              same_pane=True, zero_input=True, viewer_bytes_unchanged=True,
                              field_color=colors.field if colors else "native HighContrast",
                              heading_color=colors.heading if colors else "native HighContrast",
                              text_scale=args.text_scale, requested_width=args.width,
                              desktop_font=settings.get_property("gtk-font-name"),
                              scale_factor=app.window.get_scale_factor(),
                              interface_zoom=args.zoom, viewer_font_unchanged=True,
                              native_menu_input=args.native_input,
                              ansi_palette_unchanged=True, terminal_color_cells=baseline_colors,
                              backdrop=bool(app.window.get_state_flags() & Gtk.StateFlags.BACKDROP),
                              active_contrast=active_contrast,
                              contrast=contrast_samples(app, colors, backdrop=args.backdrop),
                              add_terminal=app.add_terminal_button.get_label())
                app.on_quit()
                if inactive_window is not None:
                    inactive_window.destroy()
                return GLib.SOURCE_REMOVE
            except Exception as error:
                import traceback
                traceback.print_exc()
                print(json.dumps({"native_phase": native_phase,
                                  "actual_scale": app.window.get_scale_factor() if app.window else None,
                                  "backdrop_fixture": inactive_window is not None,
                                  "main_focus": app.window.has_toplevel_focus() if app.window else None,
                                  "main_active": app.window.is_active() if app.window else None,
                                  "main_flags": int(app.window.get_state_flags()) if app.window else None,
                                  "other_focus": inactive_window.has_toplevel_focus() if inactive_window else None,
                                  "focus": str(app.window.get_focus()) if app.window else None,
                                  "native_events": native_events,
                                  "terminal_color_sample": color_sample,
                                  "reader_input_hex": trace.read_bytes().hex()}), flush=True)
                if app.window and backend == "x11":
                    window = app.window.get_window()
                    failure_image = Gdk.pixbuf_get_from_window(window, 0, 0, window.get_width(), window.get_height())
                    if failure_image is not None:
                        failure_image.savev(str(args.output / 'native-input-failure.png'), 'png', [], [])
                elif app.window and args.native_input:
                    compositor_picture(args.output / 'native-input-failure.png')
                errors.append(repr(error))
                for menu in (app.interface_text.menu_item.get_submenu(), app.interface_text.menu_item.get_parent()):
                    menu.popdown()  # Failure cleanup only; never a successful interaction.
                if inactive_window is not None:
                    inactive_window.destroy()
                if app.window:
                    app.on_quit()  # Failed probes still shut down owned workers normally.
                else:
                    Gtk.main_quit()
                return GLib.SOURCE_REMOVE
        try:
            assert app.register(None) and not app.get_is_remote()
            app.activate()
            assert app.window is not None
            if args.trace_events:
                def menu_event(menu, name, *details):
                    selected = menu.get_selected_item()
                    trace_event(name, mapped=menu.get_mapped(),
                                selected=selected.get_label() if selected else None,
                                details=[str(value) for value in details])
                for name, menu in (('view', app.interface_text.menu_item.get_parent()),
                                   ('sizes', app.interface_text.menu_item.get_submenu())):
                    for signal_name in ('map', 'unmap', 'selection-done', 'cancel', 'move-current'):
                        menu.connect(signal_name, lambda widget, *values, n=name, s=signal_name:
                                     menu_event(widget, n + ':' + s, *values))
                app.window.connect('set-focus', lambda _window, widget:
                                   trace_event('focus', widget=type(widget).__name__))
            app.window.resize(args.width, args.height)
            app.window.connect("destroy", lambda *_: Gtk.main_quit())
            GLib.timeout_add(100, observe)
            Gtk.main()
            report["errors"] = errors
            if args.trace_events:
                report['native_events'] = native_events
            variant = (f"{args.theme}-{args.text_scale}-{args.width}-zoom{args.zoom}"
                       f"-scale{report.get('scale_factor', 'unknown')}-backdrop{int(args.backdrop)}")
            (args.output / f"native-{variant}.json").write_text(json.dumps(report, indent=2))
            if errors:
                raise AssertionError(errors)
            print(json.dumps(report))
        finally:
            if held_menu_key:
                subprocess.run(['xdotool', 'keyup', 'Right'], env=environment,
                               capture_output=True, check=False, timeout=3)  # Failure cleanup only.
            subprocess.run(["/usr/bin/tmux", "-L", "aterm", "kill-server"],
                           capture_output=True, check=False, timeout=5)
    return 0


def terminal_colors(vte, sample: dict | None = None) -> dict | None:
    """Read only the private reader's two fixed ANSI sample rows, never a live profile."""
    import gi
    gi.require_version('Vte', '2.91')
    from gi.repository import Vte

    class Cells(HTMLParser):
        def __init__(self):
            super().__init__()
            self.styles, self.cells = [{}], []

        def handle_starttag(self, tag, attrs):
            if tag in ('font', 'span'):
                self.styles.append(self.styles[-1] | dict(attrs))

        def handle_endtag(self, tag):
            if tag in ('font', 'span'):
                self.styles.pop()

        def handle_data(self, text):
            self.cells.extend((character, sorted(self.styles[-1].items()))
                              for character in text if not character.isspace())

    # VTE reports absolute buffer coordinates, including after tmux resizes
    # its alternate screen. The private reader prints exactly three lines
    # and then stays silent: the two palette lines precede its cursor row.
    column, row = vte.get_cursor_position()
    if row < 3 or column != 0:
        return None
    text, length = vte.get_text_range_format(Vte.Format.HTML, row - 2, 0, row - 1, 16)
    if text is None:
        return None
    assert length <= 16384, 'Private palette export exceeded its fixed sample bound'
    if sample is not None:
        sample.update(html=text, columns=vte.get_column_count(), rows=vte.get_row_count(),
                      viewport_top=vte.get_vadjustment().get_value(), cursor=[column, row])
    parsed = Cells()
    parsed.feed(text)
    if ''.join(character for character, _style in parsed.cells) != '0123456789ABCDEF' * 2:
        return None  # The fixed private sample is not rendered yet; never accept missing colors.
    assert all('color' in dict(style) for _character, style in parsed.cells[:16])
    assert all('background-color:' in dict(style).get('style', '') for _character, style in parsed.cells[16:])
    background = vte.get_color_background_for_draw()
    return {'cells': parsed.cells,
            'background': [background.red, background.green, background.blue, background.alpha]}


def contrast_samples(app, colors, *, backdrop=False) -> list[dict]:
    """Measure resolved GTK colors; this is not a glyph/physical-display audit."""
    from gi.repository import Gdk, Gtk
    def channels(color):
        return [color.red, color.green, color.blue]

    state = Gtk.StateFlags.BACKDROP if backdrop else Gtk.StateFlags.NORMAL
    def background(widget):
        if widget is None:
            raise AssertionError("No opaque GTK background for contrast sample")
        color = widget.get_style_context().get_background_color(state)
        if color.alpha >= .999:
            return channels(color)
        base = background(widget.get_parent())
        return [c * color.alpha + b * (1 - color.alpha) for c, b in zip(channels(color), base)]

    def luminance(rgb):
        linear = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in rgb]
        return sum(c * weight for c, weight in zip(linear, (.2126, .7152, .0722)))

    def sample(name, foreground, back):
        light, dark = sorted((luminance(foreground), luminance(back)), reverse=True)
        ratio = (light + .05) / (dark + .05)
        assert ratio >= 4.5, (name, ratio, foreground, back)
        return dict(role=name, foreground=foreground, background=back, ratio=round(ratio, 3))

    label = app.resources.host
    normal = label.get_style_context().get_color(state)
    samples = [sample("resource value", channels(normal), background(label))]
    selected_state = state | Gtk.StateFlags.SELECTED
    view = app.navigator.view
    context = view.get_style_context()
    selected_back = context.get_background_color(selected_state)
    assert selected_back.alpha >= .999, "Opaque selected project background"
    samples.append(sample("resolved selected project", channels(context.get_color(selected_state)),
                          channels(selected_back)))
    for name, column in app.resources._sort_columns.items():
        heading = column.get_widget()
        samples.append(sample("resolved " + name + " heading",
                              channels(heading.get_style_context().get_color(state)), background(heading)))
    if colors is not None:
        field = Gdk.RGBA()
        field.parse(colors.field)
        samples.append(sample("resource field", channels(field), background(label)))
        for role, text, surface in (("selected project", colors.selected_text, colors.selected),
                                    ("folder/group", colors.heading, colors.panel)):
            front, back = Gdk.RGBA(), Gdk.RGBA()
            front.parse(text)
            back.parse(surface)
            # These explicit list colors are read from the active provider's palette.
            samples.append(sample(role, channels(front), channels(back)))
    return samples


if __name__ == "__main__":
    raise SystemExit(main())
