"""Exercise the All Terminals overview on the private X11 or Wayland display."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

from activity_dashboard_live import check, key, until
from isolation import require_isolated_environment, require_process_scope


def _sway_client_origin() -> tuple[int, int]:
    """Include the compositor's server-side decoration in pointer coordinates."""
    prefix = Path(os.environ["ATERM_BACKLOG_SWAY_PREFIX"])
    ipc, = Path(os.environ["XDG_RUNTIME_DIR"]).glob("sway-ipc.*.sock")
    tree = json.loads(subprocess.check_output(
        [str(prefix / "bin/swaymsg"), "-s", str(ipc), "-t", "get_tree", "-r"],
        env=os.environ | {"LD_LIBRARY_PATH": str(prefix / "lib/x86_64-linux-gnu")},
        timeout=5,
    ))
    nodes = [tree]
    for node in nodes:
        nodes.extend(node["nodes"])
        if node.get("app_id") and node["focused"]:
            return tuple(node["rect"][axis] + node["window_rect"][axis] for axis in ("x", "y"))
    raise RuntimeError("No active native Wayland window")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    require_isolated_environment(__file__)
    require_process_scope()
    backend = os.environ["GDK_BACKEND"]

    from aterm.app import create_application
    from aterm.config import save_config
    from aterm.model import OutsideTerminal, Terminal, iter_projects
    from aterm.tmux import TMUX_SERVER, create_session_argv, kill_session_argv, resolve_tmux_path
    from terminal_switcher_live import _fixture, _focus_is
    from gi.repository import Gtk

    tmux = resolve_tmux_path()
    check("overview.tmux", tmux is not None)
    app = create_application(tmux)
    check("overview.private-app", app.register(None) and not app.get_is_remote())
    root = Path(os.environ["XDG_CONFIG_HOME"])
    state = _fixture(root)
    projects = list(iter_projects(state))
    for project in projects:
        project.terminals = project.terminals[:4]
        project.terminals[1].name = project.terminals[0].name
    first, second = projects[0].terminals[:2]
    other = projects[3].terminals[0]
    detached = projects[0].terminals[2]
    unknown = projects[3].terminals[1]
    ended = projects[-1].terminals[-1]
    outside = Terminal("t_outside", "Outside fixture")
    state.outside_layout.append(OutsideTerminal(outside, projects[0].id, projects[0].name))
    save_config(app.config_path, state)
    recorder = Path(__file__).with_name("key_policy_live.py")
    inputs = {}
    created = []

    def pane_identities():
        return sorted(subprocess.check_output(
            [tmux, "-L", TMUX_SERVER, "list-panes", "-a", "-F",
             "#{session_name} #{session_id} #{pane_id} #{pane_pid}"],
            text=True, timeout=5,
        ).splitlines())

    try:
        for terminal in [*(item for p in projects for item in p.terminals), outside]:
            if terminal is ended:
                continue
            record, ready = root / terminal.id, root / f"{terminal.id}.ready"
            subprocess.run(
                [*create_session_argv(tmux, terminal.session_name, str(root)),
                 sys.executable, str(recorder), "--record", str(record), str(ready)],
                check=True, capture_output=True, timeout=8,
            )
            inputs[terminal.id] = record
            created.append(terminal.session_name)
        initial_panes = pane_identities()
        app.do_activate()
        window = app.window
        check("overview.native-display", until(window.get_mapped) and
              window.get_display().__gtype__.name == {
                  "x11": "GdkX11Display", "wayland": "GdkWaylandDisplay",
              }[backend], display=backend)
        check("overview.initial-states", until(
            lambda: all((tab := app.workspace.tab_for(p.id, terminal.id)) is not None
                        and tab.state() == ("ended" if terminal is ended else "terminal")
                        for p in projects for terminal in p.terminals)
            and all(record.is_file() for record in inputs.values()), 15))
        app.navigator.select_project(projects[0].id)
        app.workspace.show_terminal(projects[0].id, first.id)
        first_tab = app.workspace.tab_for(projects[0].id, first.id)
        check("overview.initial-focus", until(lambda: _focus_is(window, first_tab.widget)))
        initial_focus = window.get_focus()
        view_menu = next(item.get_submenu() for item in window.get_child().get_children()[0]
                         if item.get_label() == "View")
        action = next(item for item in view_menu if item.get_label() == "All Terminals")
        overview = app.all_terminals
        action.activate()
        check("overview.menu-focus", until(
            lambda: overview.active and window.get_focus() is overview.view
            and overview._selection() == (projects[0].id, first.id)))
        rows = {row[1]: tuple(row) for row in overview.rows}
        check("overview.layout-only", len(rows) == 24 and outside.id not in rows
              and overview.recover.get_mapped(), rows=len(rows))
        check("overview.labels", first.id in rows[first.id][4]
              and second.id in rows[second.id][4] and rows[ended.id][5] == "Ended"
              and overview.view.get_accessible().get_name() == "All Terminals in the current layout")

        def press(name: str) -> None:
            key(window, name, backend, ["xdotool"])

        def click(widget: Gtk.Widget) -> None:
            env = os.environ.copy()
            if backend == "wayland":
                env["DISPLAY"] = os.environ["AD_TEST_OUTER_DISPLAY"]
                target_window = os.environ["AD_TEST_OUTER_WINDOW"]
            else:
                from gi.repository import GdkX11

                target_window = str(GdkX11.X11Window.get_xid(window.get_window()))
            x, y = widget.translate_coordinates(
                window, widget.get_allocated_width() // 2, widget.get_allocated_height() // 2,
            )
            if backend == "wayland":
                left, top = _sway_client_origin()
                x += left
                y += top
            subprocess.run(
                ["xdotool", "mousemove", "--window", target_window, str(x), str(y), "click", "1"],
                check=True, env=env, timeout=5,
            )

        press("Down")
        check("overview.second-target", until(
            lambda: overview._selection() == (projects[0].id, second.id)))
        app.workspace.tab_for(projects[3].id, unknown.id).show_unknown(lambda: None)
        app.workspace.tab_for(projects[0].id, detached.id).show_detached(lambda: None)
        check("overview.status-with-focus", window.get_focus() is overview.view
              and overview._selection() == (projects[0].id, second.id)
              and {row[1]: row[5] for row in overview.rows}[unknown.id] == "Unknown"
              and {row[1]: row[5] for row in overview.rows}[detached.id] == "Detached")
        if args.screenshot is not None:
            from navigator_search_live import screenshot
            screenshot(args.screenshot)
        press("Escape")
        check("overview.restore-focus", until(
            lambda: not overview.active and window.get_focus() is initial_focus))

        action.activate()
        press("Return")
        second_tab = app.workspace.tab_for(projects[0].id, second.id)
        check("overview.keyboard-jump", until(
            lambda: not overview.active and _focus_is(window, second_tab.widget)
            and app.workspace.current_terminal_id(projects[0].id) == second.id))
        check("overview.no-pty-input", all(record.read_bytes() == b"" for record in inputs.values()))
        press("j")
        check("overview.input-after-jump", until(lambda: inputs[second.id].read_bytes() == b"j"))

        action.activate()
        path = next(row.path for row in overview.rows if row[1] == other.id)
        overview.view.set_cursor(path)
        check("overview.cross-project-selection", overview._selection() == (projects[3].id, other.id))
        click(overview.open)
        other_tab = app.workspace.tab_for(projects[3].id, other.id)
        check("overview.open-button-cross-project", until(
            lambda: not overview.active and _focus_is(window, other_tab.widget)
            and app.workspace.current_terminal_id(projects[3].id) == other.id
            and app.navigator.selected_project_id() == projects[3].id))

        app.show_group_grid(state.groups[1].id)
        action.activate()
        press("Escape")
        check("overview.restore-grid", until(
            lambda: not overview.active and app.workspace.grid_active()))
        action.activate()
        click(overview.recover)
        check("overview.explicit-recovery", until(
            lambda: (dialog := app.recovery._dialog) is not None
            and outside.session_name in dialog._items))
        app.recovery.dismiss()
        check("overview.outside-stays-outside", overview.active
              and app.state.outside_layout[0].terminal.id == outside.id)

        app.workspace.remove_terminal(projects[-1].id, ended.id, reveal=False)
        overview.refresh()
        path = next(row.path for row in overview.rows if row[1] == ended.id)
        overview.view.set_cursor(path)
        overview.view.grab_focus()
        press("Return")
        check("overview.unavailable-stays-open", overview.active
              and not overview.open.get_sensitive() and window.get_focus() is overview.view)
        check("overview.same-panes", pane_identities() == initial_panes, count=len(initial_panes))
        check("overview.final-pty-bytes", all(
            record.read_bytes() == (b"j" if terminal_id == second.id else b"")
            for terminal_id, record in inputs.items()))
    finally:
        if app.window is not None:
            app.window.destroy()
        for name in created:
            subprocess.run(kill_session_argv(tmux, name), capture_output=True, timeout=5)


if __name__ == "__main__":
    main()
