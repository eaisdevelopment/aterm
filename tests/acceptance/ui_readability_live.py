"""Render the real app on a private display without changing terminal presentation.

This verifies mapped GTK rendering, model values and zero unintended input. It
does not substitute for native pointer/keyboard acceptance of new feature menus.
"""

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


def main() -> int:
    require_isolated_environment(__file__)
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--theme", choices=("light", "dark", "highcontrast"), default="light")
    parser.add_argument("--text-scale", type=int, choices=(100, 150, 200), default=100)
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--zoom", type=int, choices=(80, 100, 125, 150, 200), default=100)
    args = parser.parse_args()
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
        from aterm.tmux import create_session_argv
        from aterm.ui_style import palette

        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-theme-name", "HighContrast" if args.theme == "highcontrast" else "Adwaita")
        settings.set_property("gtk-application-prefer-dark-theme", args.theme == "dark")
        settings.set_property("gtk-xft-dpi", int(96 * 1024 * args.text_scale / 100))
        (root / "src").mkdir()
        note = root / "README.md"
        note.write_bytes(b"Content stays unchanged.\n")
        trace = root / "unexpected-input"
        trace.write_bytes(b"")
        actor = root / "reader.py"
        actor.write_text("import os,select,time,tty\ntty.setraw(0)\nprint('Readability acceptance reader',flush=True)\n"
                         "until=time.monotonic()+60\nwhile time.monotonic()<until:\n"
                         " if select.select([0],[],[],0.1)[0]:\n"
                         f"  with open({str(trace)!r},'ab') as f:f.write(os.read(0,4096))\n")
        terminal = Terminal("t_readability", "Build")
        project = Project("p_readability", "Website", str(root), [terminal])
        save_config(resolve_config_path(), AppState([Group("g_work", "Work", [project])]))
        def identity():
            return subprocess.check_output(
                ["/usr/bin/tmux", "-N", "-L", "aterm", "display-message", "-p",
                 "-t", "=" + terminal.session_name + ":", "#{session_id} #{session_created} #{pane_id} #{pane_pid}"],
                text=True, timeout=3).strip()
        subprocess.run(create_session_argv("/usr/bin/tmux", terminal.session_name, str(root))
                       + [sys.executable, str(actor)], check=True, capture_output=True, timeout=5)
        original = identity()
        app = create_application("/usr/bin/tmux")
        assert app.config_path.parent.parent == root / "config"
        deadline = time.monotonic() + 35
        baseline = None
        observed_at = None
        focused_at = None
        viewer_font = None
        def observe():
            nonlocal baseline, observed_at, focused_at, viewer_font
            try:
                if time.monotonic() > deadline:
                    raise AssertionError("UI rendering deadline")
                if app.window is None or not app.window.get_mapped():
                    return GLib.SOURCE_CONTINUE
                tab = app.workspace.tab_for(project.id, terminal.id)
                if tab is None or not tab._attached or app.resources._sample is None:
                    return GLib.SOURCE_CONTINUE
                if not app.interface_text._ready:
                    return GLib.SOURCE_CONTINUE
                if baseline is None:
                    app.navigator.select_project(project.id)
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
                    viewer_font = entries[0][2].text_view.get_style_context().get_font(
                        Gtk.StateFlags.NORMAL).to_string()
                    app.interface_text._items[args.zoom].activate()
                    app.navigator.view.grab_focus()
                    focused_at = time.monotonic()
                    return GLib.SOURCE_CONTINUE
                if time.monotonic() - focused_at < .3:
                    return GLib.SOURCE_CONTINUE
                if app.interface_text._busy:
                    return GLib.SOURCE_CONTINUE
                assert app.window._aterm_chrome_style.text_scale == args.zoom
                assert tab._vte.get_font().to_string() == baseline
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
                assert app.window.get_focus() is app.navigator.view
                width, height = app.window.get_allocated_width(), app.window.get_allocated_height()
                backend = os.environ.get("GDK_BACKEND")
                variant = f"{args.theme}-{args.text_scale}-{args.width}-zoom{args.zoom}"
                image_path = args.output / f"native-{variant}.png"
                if backend == "x11":
                    image = Gdk.pixbuf_get_from_window(app.window.get_window(), 0, 0, width, height)
                    assert image is not None
                    image.savev(str(image_path), "png", [], [])
                    capture = "X11 mapped window pixels"
                else:
                    gi.require_foreign("cairo")
                    import cairo
                    image = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
                    app.window.draw(cairo.Context(image))
                    image.write_to_png(str(image_path))
                    capture = "GTK widget draw on native Wayland, not compositor capture"
                report.update(theme=args.theme, display=backend, window_mapped=True,
                              size=[width, height], capture=capture, terminal_font=baseline,
                              same_pane=True, zero_input=True, viewer_bytes_unchanged=True,
                              field_color=colors.field if colors else "native HighContrast",
                              heading_color=colors.heading if colors else "native HighContrast",
                              text_scale=args.text_scale, requested_width=args.width,
                              scale_factor=app.window.get_scale_factor(),
                              interface_zoom=args.zoom, viewer_font_unchanged=True,
                              contrast=contrast_samples(app, colors),
                              add_terminal=app.add_terminal_button.get_label())
                app.on_quit()
                return GLib.SOURCE_REMOVE
            except Exception as error:
                import traceback
                traceback.print_exc()
                errors.append(repr(error))
                if app.window:
                    app.window.destroy()
                return GLib.SOURCE_REMOVE
        try:
            assert app.register(None) and not app.get_is_remote()
            app.activate()
            assert app.window is not None
            app.window.resize(args.width, args.height)
            app.window.connect("destroy", lambda *_: Gtk.main_quit())
            GLib.timeout_add(100, observe)
            Gtk.main()
            report["errors"] = errors
            variant = f"{args.theme}-{args.text_scale}-{args.width}-zoom{args.zoom}"
            (args.output / f"native-{variant}.json").write_text(json.dumps(report, indent=2))
            if errors:
                raise AssertionError(errors)
            print(json.dumps(report))
        finally:
            subprocess.run(["/usr/bin/tmux", "-L", "aterm", "kill-server"],
                           capture_output=True, check=False, timeout=5)
    return 0


def contrast_samples(app, colors) -> list[dict]:
    """Measure resolved GTK colors; this is not a glyph/physical-display audit."""
    from gi.repository import Gdk, Gtk
    def channels(color):
        return [color.red, color.green, color.blue]

    def background(widget):
        if widget is None:
            raise AssertionError("No opaque GTK background for contrast sample")
        color = widget.get_style_context().get_background_color(Gtk.StateFlags.NORMAL)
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
    normal = label.get_style_context().get_color(Gtk.StateFlags.NORMAL)
    samples = [sample("resource value", channels(normal), background(label))]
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
