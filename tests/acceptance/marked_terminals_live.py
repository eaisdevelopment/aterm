"""Exercise persistent terminal marks with real input on a private display.

Run both phases using the same private D-Bus, configuration and tmux server.
Use an isolated X11 display or a native Wayland compositor inside Xvfb.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tty
from pathlib import Path

if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] == "--record":
    tty.setraw(0)
    with open(sys.argv[2], "ab", buffering=0) as trace:
        while data := os.read(0, 4096):
            trace.write(data)
    raise SystemExit

from activity_dashboard_live import check, key, until
from isolation import require_isolated_environment

from aterm import app as app_module, dialogs
from aterm.app import create_application
from aterm.config import ConfigError, load_config, resolve_config_path, save_config
from aterm.model import AppState, Group, Project, Terminal, find_terminal
from aterm.marked import MarkedTerminals
from aterm.navigator import COL_STATUS_SUMMARY
from aterm.sets import save_set
from aterm.tmux import create_session_argv, resolve_tmux_path

from gi.repository import Gtk


# Tmux can query VTE's device attributes and version when a client first renders.
VTE_REPLIES = re.compile(rb"\x1b\[[?>][0-9;]+c|\x1bP>\|VTE\([0-9]+\)\x1b\\")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("exercise", "restart"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--keys", required=True)
    args = parser.parse_args()
    require_isolated_environment(__file__)
    root = args.directory.resolve()
    root.mkdir(exist_ok=True)
    backend = os.environ["GDK_BACKEND"]
    keyboard = shlex.split(args.keys)

    config = resolve_config_path()
    tmux = resolve_tmux_path()
    names = {"t_first": "p_first", "t_middle": "p_middle",
             "t_unmarked": "p_middle", "t_last": "p_last"}
    fixture = root / "marks.json"

    def identity(terminal_id: str) -> str:
        return subprocess.check_output(
            [tmux, "-L", "aterm", "display-message", "-p", "-t", f"=aterm_{terminal_id}:",
             "#{session_created}:#{pane_id}:#{pane_pid}"],
            text=True, timeout=5,
        ).strip()

    def ready(terminal_id: str) -> bool:
        tab = app.workspace.tab_for(names[terminal_id], terminal_id)
        return tab is not None and tab._attached

    if args.phase == "exercise":
        first, middle, unmarked, last = [
            Terminal(terminal_id, terminal_id.removeprefix("t_").title())
            for terminal_id in names
        ]
        projects = [
            Project("p_first", "First", str(root / "first"), [first]),
            Project("p_middle", "Middle", str(root / "middle"), [unmarked, middle]),
            Project("p_last", "Last", str(root / "last"), [last]),
        ]
        state = AppState([Group("g_work", "Work", projects[:2]), Group("g_ops", "Ops", projects[2:])])
        save_config(config, state)
        reduced = save_set(config, "Reduced", AppState([
            Group("g_work", "Work", [projects[0]]), Group("g_ops", "Ops", [projects[2]]),
        ]))
        for project in projects:
            Path(project.path).mkdir()
            for term in project.terminals:
                subprocess.run(
                    [*create_session_argv(tmux, term.session_name, project.path),
                     sys.executable, __file__, "--record", str(root / term.id)],
                    check=True, timeout=8,
                )
        observed = {terminal_id: identity(terminal_id) for terminal_id in names}
        check("fixtures.identities", all(value.count(":") == 2 and all(value.split(":"))
                                         for value in observed.values()))
        fixture.write_text(json.dumps({"identities": observed, "reduced": reduced.id}))
    expected = json.loads(fixture.read_text())
    print(json.dumps({"candidate": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                      "phase": args.phase, "display": backend}), flush=True)

    app = create_application(tmux)
    check("application.private", app.register(None) and not app.get_is_remote())
    app.do_activate()
    window = app.window
    check("application.visible", until(window.get_mapped))
    check("fixture.attached", until(lambda: all(ready(terminal_id) for terminal_id in names), 20))
    check("fixture.recording", until(lambda: all((root / terminal_id).is_file() for terminal_id in names)))
    pointer_env = dict(os.environ)
    if backend == "wayland":
        pointer_env["DISPLAY"] = os.environ["AD_TEST_OUTER_DISPLAY"]
        pointer_window = os.environ["AD_TEST_OUTER_WINDOW"]
    else:
        import gi

        gi.require_version("GdkX11", "3.0")
        from gi.repository import GdkX11

        pointer_window = str(GdkX11.X11Window.get_xid(window.get_window()))

    popups = []
    popup_at_pointer = Gtk.Menu.popup_at_pointer

    def tracked_popup(menu, event):
        popups.append(menu)
        return popup_at_pointer(menu, event)

    Gtk.Menu.popup_at_pointer = tracked_popup

    def pointer(*commands: str) -> None:
        subprocess.run(["xdotool", *commands], env=pointer_env, check=True, timeout=5)

    pointer("windowfocus", pointer_window)
    check("application.active", until(window.is_active, 8))

    def click(widget: Gtk.Widget, button: str = "1") -> None:
        x, y = widget.translate_coordinates(
            window, widget.get_allocated_width() // 2, widget.get_allocated_height() // 2,
        )
        pointer("mousemove", "--window", pointer_window, str(x), str(y), "click", button)

    def press(name: str) -> None:
        pointer("key", name)

    def select_menu_entry(menu: Gtk.Menu, label: str) -> bool:
        for _ in range(len(menu.get_children()) + 1):
            selected = menu.get_selected_item()
            if selected is not None and selected.get_label() == label:
                return True
            press("Down")
            if not until(lambda: menu.get_selected_item() is not selected, 3):
                return False
        return False

    def focused(project_id: str, terminal_id: str) -> bool:
        tab = app.workspace.tab_for(project_id, terminal_id)
        return (
            tab is not None and app.workspace.visible_project_id() == project_id
            and app.workspace.current_terminal_id(project_id) == terminal_id
            and window.get_focus() is tab._vte
        )

    def open_existing(terminal_id: str) -> None:
        project_id = names[terminal_id]
        app.navigator.select_project(project_id)
        app.workspace.show_terminal(project_id, terminal_id)
        tab = app.workspace.tab_for(project_id, terminal_id)
        check("fixture.terminal-mapped", until(tab.widget.get_mapped), terminal=terminal_id)
        tab.grab_focus()
        check("fixture.focus", until(lambda: focused(project_id, terminal_id)), terminal=terminal_id)

    def tab_action(project_id: str, terminal_id: str, label: str) -> None:
        entry = app.workspace._projects[project_id].tabs[terminal_id]
        target = entry.label.get_parent()
        check("mark.tab-label-mapped", until(lambda: target.get_mapped()
                                            and target.get_allocated_width() > 1
                                            and target.get_allocated_height() > 1))
        count = len(popups)
        click(target, "3")
        check("mark.tab-menu", until(lambda: len(popups) > count and popups[-1].get_mapped()))
        menu = popups[-1]
        check("mark.tab-menu-selected", select_menu_entry(menu, label))
        press("Return")
        check("mark.tab-menu-closed", until(lambda: not menu.get_mapped()))

    view_item = next(item for item in app.menu_bar.get_children() if item.get_label() == "View")
    jump_label = "Jump to Next Marked Terminal"
    jump_item = next(
        child for child in view_item.get_submenu().get_children() if child.get_label() == jump_label
    )
    view_events = []
    for item in view_item.get_submenu().get_children():
        item.connect("activate", lambda menu_item: view_events.append(menu_item.get_label()))

    def view_action(label: str, *, keyboard_only: bool = False) -> None:
        menu = view_item.get_submenu()
        if keyboard_only:
            app.navigator.view.grab_focus()
            key(window, "F10", backend, keyboard)
            for _ in range(3):
                if until(lambda: app.menu_bar.get_selected_item() is view_item, 0.2):
                    break
                press("Right")
            check("mark.keyboard-view-menu", app.menu_bar.get_selected_item() is view_item)
            if not menu.get_mapped():
                press("Down")
        else:
            click(view_item)
        check("mark.view-menu", until(menu.get_mapped))
        check("mark.view-menu-selected", select_menu_entry(menu, label))
        count = len(view_events)
        press("Return")
        check("mark.view-menu-activated", until(lambda: len(view_events) == count + 1)
              and view_events[-1] == label, actual=view_events[count:])

    def durable_mark(terminal_id: str) -> bool:
        return find_terminal(load_config(config), terminal_id)[1].marked

    def status(group_path: str) -> str:
        return app.navigator.store[group_path][COL_STATUS_SUMMARY] or ""

    def marked_dialog() -> MarkedTerminals | None:
        return next(
            (dialog for dialog in Gtk.Window.list_toplevels()
             if isinstance(dialog, MarkedTerminals)
             and dialog.get_transient_for() is window and dialog.get_visible()),
            None,
        )

    try:
        if args.phase == "exercise":
            operations = []

            def unexpected(*_args, **_kwargs):
                operations.append("tmux")
                raise AssertionError("A mark operation attempted to use tmux")

            app._run_background = unexpected
            app._attach_terminal = unexpected
            app_module.run_metadata = unexpected

            check("mark.empty-jump-disabled", not jump_item.get_sensitive())
            for terminal_id in ("t_first", "t_middle", "t_last"):
                open_existing(terminal_id)
                tab_action(names[terminal_id], terminal_id, "Mark terminal")
                entry = app.workspace._projects[names[terminal_id]].tabs[terminal_id]
                check("mark.saved-label", durable_mark(terminal_id) and entry.mark_label.get_visible()
                      and entry.mark_label.get_text() == "Marked")
            check("mark.group-counts", "2 Marked" in status("0") and "1 Marked" in status("1"))

            open_existing("t_first")
            received_errors = []

            def refuse(path, _state):
                raise ConfigError(path, "Injected write failure")

            app_module.save_config = refuse
            dialogs.show_error = lambda _parent, _title, detail: received_errors.append(detail)
            try:
                tab_action("p_first", "t_first", "Clear mark")
            finally:
                app_module.save_config = save_config
            entry = app.workspace._projects["p_first"].tabs["t_first"]
            check("mark.write-rollback", bool(received_errors) and durable_mark("t_first")
                  and entry.mark_label.get_visible() and "2 Marked" in status("0"))

            open_existing("t_unmarked")
            for terminal_id in ("t_middle", "t_last", "t_first"):
                view_action(jump_label)
                landed = until(lambda: focused(names[terminal_id], terminal_id))
                check("mark.jump-focus", landed, terminal=terminal_id,
                      current=app.workspace.current_workspace_terminal(window.get_focus()),
                      focus_type=type(window.get_focus()).__name__)
            view_action("Marked Terminals", keyboard_only=True)
            listing = marked_dialog()
            check("mark.list-visible", listing is not None and until(listing.get_mapped))
            check("mark.list-order", [(row[1], row[4]) for row in listing._store] ==
                  [(terminal_id, "Marked") for terminal_id in ("t_first", "t_middle", "t_last")])
            key(listing, "Down", backend, keyboard)
            key(listing, "Return", backend, keyboard)
            check("mark.list-focus", until(lambda: not listing.get_visible() and focused("p_middle", "t_middle")))
            check("mark.view-keeps-marks", all(durable_mark(term) for term in ("t_first", "t_middle", "t_last")))
            app.show_group_grid("g_work")
            middle = app.workspace.tab_for("p_middle", "t_middle")
            check("mark.grid-mapped", until(middle.widget.get_mapped))
            middle.grab_focus()
            check("mark.grid-focus", until(lambda: window.get_focus() is middle._vte))
            view_action(jump_label)
            check("mark.jump-from-grid", until(lambda: focused("p_last", "t_last")))
            check("mark.no-tmux-operations", operations == [])
        else:
            check("mark.restart", all(durable_mark(term) for term in ("t_first", "t_middle", "t_last")))
            view_action("Marked Terminals", keyboard_only=True)
            listing = marked_dialog()
            check("mark.list-before-load", listing is not None and until(listing.get_mapped))
            dialogs.ask_load_layout = lambda *_args: "load"
            app.on_load_set(expected["reduced"], "Reduced")
            check("mark.layout-dismisses-list", until(lambda: not listing.get_mapped()))
            check("mark.retained", until(lambda: any(
                item.terminal.id == "t_middle" and item.terminal.marked
                for item in load_config(config).outside_layout
            )))
            check("mark.hidden-excluded", until(lambda: "1 Marked" in status("0")))
            app.show_terminal_recovery()
            recovery = app._recovery_dialog
            check("mark.recovery-loaded", recovery is not None and until(lambda: not recovery._busy))
            view = recovery._views[0]
            row = next(row for row in view.get_model() if row[0] == "aterm_t_middle")
            view.get_selection().select_path(row.path)
            recovery._destination.set_active_id("p_first")
            check("mark.recovery-ready", recovery._action.get_sensitive())
            recovery._action.grab_focus()
            key(recovery, "Return", backend, keyboard)
            check("mark.recovered", until(lambda: focused("p_first", "t_middle"), 8))
            entry = app.workspace._projects["p_first"].tabs["t_middle"]
            check("mark.recovered-label", durable_mark("t_middle") and entry.mark_label.get_visible()
                  and "2 Marked" in status("0"))
            tab_action("p_first", "t_middle", "Clear mark")
            check("mark.explicit-clear", not durable_mark("t_middle") and not entry.mark_label.get_visible()
                  and "1 Marked" in status("0"))

        observed = {terminal_id: (root / terminal_id).read_bytes() for terminal_id in names}
        unexpected_input = {
            terminal_id: VTE_REPLIES.sub(b"", data).hex()
            for terminal_id, data in observed.items()
        }
        check("mark.no-pty-input", not any(unexpected_input.values()), unexpected=unexpected_input,
              terminal_replies={terminal_id: data.hex() for terminal_id, data in observed.items() if data})
        check("mark.same-panes", {terminal_id: identity(terminal_id) for terminal_id in names} ==
              expected["identities"], identities=expected["identities"])
    finally:
        Gtk.Menu.popup_at_pointer = popup_at_pointer
        app.menu_bar.cancel()
        window.destroy()


if __name__ == "__main__":
    main()
