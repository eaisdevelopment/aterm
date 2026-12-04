"""Drive navigator type-ahead and Enter with native display input."""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from activity_dashboard_live import check, key, until
from isolation import require_isolated_environment, require_process_scope

from aterm.app import create_application
from aterm.config import resolve_config_path, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.tmux import create_session_argv, kill_session_argv, resolve_tmux_path
from gi.repository import GLib, Gtk


def screenshot(path: Path) -> None:
    """Let GTK and the display present the selected row before capturing it."""
    presented = False

    def after_frames():
        nonlocal presented
        presented = True
        return GLib.SOURCE_REMOVE

    GLib.timeout_add(180, after_frames)
    check("navigator.screenshot-settled", until(lambda: presented))
    display = os.environ.get("AD_TEST_OUTER_DISPLAY", os.environ.get("DISPLAY"))
    subprocess.run(["scrot", "--overwrite", str(path)], check=True,
                   env=os.environ | {"DISPLAY": display}, timeout=5)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", required=True, help="Display's keyboard injector argv")
    parser.add_argument("--screenshot", type=Path, help="Capture the private X11 or nested display")
    args = parser.parse_args()
    require_isolated_environment(__file__)
    require_process_scope()
    backend = os.environ["GDK_BACKEND"]
    keyboard = shlex.split(args.keys)
    if backend not in {"x11", "wayland"} or not keyboard:
        parser.error("set GDK_BACKEND to x11 or wayland and supply an input tool")

    tmux = resolve_tmux_path()
    check("tmux.available", tmux is not None)
    with tempfile.TemporaryDirectory(prefix="aterm-nav-search-") as directory:
        root = Path(directory)
        first, second = root / "first", root / "second"
        first.mkdir()
        second.mkdir()
        terminal = Terminal("t_search", "Raw input")
        billing = Project("p_billing", "Billing API", directory)
        bench = Project("p_bench", "Workbench", str(first))
        other = Project("p_other", "Workbench", str(second), [terminal])
        state = AppState([
            Group("g_first", "World tasks", [billing, bench]),
            Group("g_second", "Other group", [other]),
        ], selected_project_id=billing.id)
        save_config(resolve_config_path(), state)
        record, ready = root / "keys", root / "ready"
        recorder = Path(__file__).with_name("key_policy_live.py")
        subprocess.run(
            [*create_session_argv(tmux, terminal.session_name, str(second)),
             sys.executable, str(recorder), "--record", str(record), str(ready)],
            check=True, timeout=5,
        )
        try:
            app = create_application(tmux)
            check("application.private", app.register(None) and not app.get_is_remote())
            app.do_activate()
            window = app.window
            check("application.mapped", until(window.get_mapped))
            try:
                view = app.navigator.view
                view.expand_all()
                view.set_cursor(Gtk.TreePath.new_from_string("0:0"))
                view.grab_focus()

                def send(name):
                    key(window, name, backend, keyboard)

                def selected(project):
                    return (app.navigator.selected_project_id() == project.id
                            and app.state.selected_project_id == project.id
                            and app.workspace.visible_project_id() == project.id)

                def terminal_focused():
                    tab = app.workspace.tab_for(other.id, terminal.id)
                    return tab is not None and tab._attached and window.get_focus() is tab._vte

                check("navigator.baseline", until(lambda: selected(billing)
                      and window.get_focus() is view and ready.is_file()))
                for letter in ("W", "o", "R"):
                    send(letter)
                check("navigator.prefix", until(lambda: selected(bench)),
                      selected=app.navigator.selected_project_id())
                check("navigator.prefix-focus", window.get_focus() is view)
                send("Down")
                check("navigator.duplicate-next", until(lambda: selected(other)))
                send("Up")
                check("navigator.duplicate-previous", until(lambda: selected(bench)))
                send("Down")
                check("navigator.duplicate-reselect", until(lambda: selected(other)))
                check("navigator.duplicate-focus", window.get_focus() is view)
                check("terminal.no-prefix-bytes", record.read_bytes() == b"")
                if args.screenshot:
                    screenshot(args.screenshot)
                send("Return")
                check("terminal.enter-focus", until(terminal_focused),
                      cursor=str(view.get_cursor()[0]), focus=type(window.get_focus()).__name__)
                send("z")
                check("terminal.input-after-activation", until(lambda: record.read_bytes() == b"z"),
                      bytes=record.read_bytes().hex())
            finally:
                window.destroy()
        finally:
            subprocess.run(kill_session_argv(tmux, terminal.session_name),
                           capture_output=True, timeout=5)


if __name__ == "__main__":
    main()
