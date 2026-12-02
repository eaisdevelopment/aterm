"""Probe the focused VTE key route and D7 on the integrated application.

Run in the private D-Bus, display and tmux environment used by acceptance.
Use `--keys xdotool` for X11 or `--keys wtype` for native Wayland. The
output identifies the observed bytes and the GTK menu or input destination.
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import tempfile
import tty
from pathlib import Path


def record_input(record: Path, ready: Path) -> None:
    tty.setraw(0)
    with record.open("wb", buffering=0) as output:
        for line in range(1, 241):
            os.write(1, f"History line {line:03d}\r\n".encode())
        ready.touch()
        while data := os.read(0, 4096):
            output.write(data)


def main() -> None:
    from activity_dashboard_live import check, key, until
    from isolation import require_isolated_environment

    from aterm.app import create_application
    from aterm.config import load_config, resolve_config_path, save_config
    from aterm.model import AppState, Group, Project, Terminal
    from aterm.tmux import create_session_argv, kill_session_argv, resolve_tmux_path
    from gi.repository import GLib, Gtk

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", required=True)
    args = parser.parse_args()
    require_isolated_environment(__file__)
    keyboard = shlex.split(args.keys)
    backend = os.environ["GDK_BACKEND"]
    if backend not in {"x11", "wayland"} or not keyboard:
        parser.error("set GDK_BACKEND to x11 or wayland and supply an input tool")
    tmux = resolve_tmux_path()
    check("tmux.available", tmux is not None)

    with tempfile.TemporaryDirectory(prefix="aterm-d8-") as path:
        root = Path(path)
        terminal = Terminal("t_keys", "Key probe")
        project = Project("p_keys", "Key project", str(root), [terminal])
        config = resolve_config_path()
        save_config(config, AppState([Group("g_keys", "Acceptance", [project])]))
        record = root / "keys"
        ready = root / "ready"
        child = [
            sys.executable, str(Path(__file__).resolve()), "--record",
            str(record), str(ready),
        ]
        subprocess.run(
            [*create_session_argv(tmux, terminal.session_name, str(root)), *child],
            check=True, timeout=5,
        )
        check("fixture.ready", until(ready.is_file))
        app = create_application(tmux)
        check("application.register", app.register(None))
        app.do_activate()
        window = app.window
        check("application.visible", window is not None and window.get_mapped())
        try:
            app.navigator.view.grab_focus()
            key(window, "F10", backend, keyboard)
            check("navigator.f10-menu", until(lambda: app.menu_bar.get_selected_item() is not None))
            app.menu_bar.cancel()
            app.navigator.select_project(project.id)
            check(
                "attach.tab",
                until(lambda: app.workspace.tab_for(project.id, terminal.id) is not None),
            )
            tab = app.workspace.tab_for(project.id, terminal.id)
            check("attach.client", until(lambda: tab._attached))
            tab.grab_focus()
            check("attach.focus", until(lambda: window.get_focus() is tab._vte))

            for name, chords, expected in (
                ("F10", ("F10",), b"\x1b[21~"),
                ("ctrl-c", ("ctrl+c",), b"\x03"),
                ("ctrl-r", ("ctrl+r",), b"\x12"),
                ("alt-f", ("alt+f",), b"\x1bf"),
                ("tmux-literal-prefix", ("ctrl+b", "ctrl+b"), b"\x02"),
                ("escape", ("Escape",), b"\x1b"),
            ):
                offset = len(record.read_bytes())
                for chord in chords:
                    key(window, chord, backend, keyboard)
                received = until(lambda: len(record.read_bytes()) >= offset + len(expected))
                payload = record.read_bytes()[offset:]
                check("terminal." + name, received and payload == expected, bytes=list(payload))

            def pane_value(fmt: str) -> str:
                return subprocess.check_output(
                    [tmux, "-L", "aterm", "display-message", "-p", "-t",
                     f"={terminal.session_name}:", fmt],
                    text=True, timeout=3,
                ).strip()

            def scrolled_back() -> bool:
                mode, _, position = pane_value("#{pane_in_mode}:#{scroll_position}").partition(":")
                return mode == "1" and int(position or "0") > 0

            offset = len(record.read_bytes())
            pane = pane_value("#{pane_id}:#{pane_pid}")
            key(window, "shift+Page_Up", backend, keyboard)
            check("history.page-up", until(scrolled_back))
            key(window, "shift+Page_Down", backend, keyboard)
            check("history.live-bottom", until(lambda: pane_value("#{pane_in_mode}") == "0"))
            check("history.same-pane", pane_value("#{pane_id}:#{pane_pid}") == pane)
            check("history.no-program-input", not until(
                lambda: len(record.read_bytes()) != offset, duration=0.25
            ))

            copied = "PastedGroupé✓"
            failures = []

            def entry_input() -> bool:
                dialog = next(
                    (
                        widget for widget in Gtk.Window.list_toplevels()
                        if widget.get_mapped() and widget.get_title() == "Add Group"
                    ),
                    None,
                )
                if dialog is None:
                    return GLib.SOURCE_CONTINUE
                try:
                    entry = dialog.get_focus()
                    check("d7.entry-focus", isinstance(entry, Gtk.Entry))
                    entry.set_text(copied)
                    entry.select_region(0, -1)
                    key(dialog, "ctrl+c", backend, keyboard)
                    key(dialog, "BackSpace", backend, keyboard)
                    check("d7.entry-cleared", until(lambda: not entry.get_text()))
                    key(dialog, "ctrl+v", backend, keyboard)
                    check("d7.entry-pasted", until(lambda: entry.get_text() == copied))
                    key(dialog, "Return", backend, keyboard)
                except Exception as exc:
                    failures.append(exc)
                    dialog.response(Gtk.ResponseType.CANCEL)
                return GLib.SOURCE_REMOVE

            source = GLib.timeout_add(30, entry_input)
            app.on_add_group()
            context = GLib.MainContext.default()
            if context.find_source_by_id(source) is not None:
                GLib.source_remove(source)
            if failures:
                raise failures[0]
            check(
                "d7.persisted",
                copied in [group.name for group in load_config(config).groups],
            )
        finally:
            window.destroy()
            subprocess.run(
                kill_session_argv(tmux, terminal.session_name),
                timeout=5, capture_output=True,
            )


if __name__ == "__main__":
    if sys.argv[1:2] == ["--record"]:
        record_input(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        main()
