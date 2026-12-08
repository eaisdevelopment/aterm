"""Record evidence for the proposed D-08 daily-loop rows.

Run under the private display, D-Bus, config, runtime and tmux environment
described in tests/acceptance/README.md. Use a fresh private root for each
run. Layout actions activate real GTK menu items and submit real dialogs.
The keyboard probe uses the display's keyboard injector. A failed proposed
row appears in the JSON log and does not stop the rest of the probe.
"""

from __future__ import annotations

import argparse
import json
import os
import select
import shlex
import subprocess
import sys
import tty
from pathlib import Path


def record_terminal(trace: Path, label: str) -> None:
    """Produce periodic output and record any keys delivered to this pane."""
    tty.setraw(0)
    tick = 0
    with trace.open("wb", buffering=0) as output:
        while True:
            os.write(1, f"{label} heartbeat {tick:03d}\r\n".encode())
            tick += 1
            if select.select([0], [], [], .3)[0]:
                data = os.read(0, 4096)
                if not data:
                    return
                output.write(data)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--keys", required=True)
    parser.add_argument("--without-saving", action="store_true")
    parser.add_argument("--recover-omitted", action="store_true",
                        help="recover each retained pane through spec 010 after plain load")
    args = parser.parse_args()
    if args.recover_omitted and not args.without_saving:
        parser.error("--recover-omitted requires --without-saving")

    from isolation import require_isolated_environment

    require_isolated_environment(__file__)

    from activity_dashboard_live import check, key, until

    from aterm.app import create_application
    from aterm.config import load_config, resolve_config_path, save_config
    from aterm.model import AppState, Group, Project, Terminal
    from aterm.sets import list_sets, save_set
    from aterm.tmux import create_session_argv, resolve_tmux_path
    from gi.repository import GLib, Gtk, Vte

    root = args.root.resolve()
    for name in ("XDG_CONFIG_HOME", "TMUX_TMPDIR", "XDG_RUNTIME_DIR"):
        if root not in Path(os.environ[name]).resolve().parents:
            parser.error(f"{name} must be inside the private run directory")
    backend = os.environ["GDK_BACKEND"]
    if backend not in {"x11", "wayland"}:
        parser.error("GDK_BACKEND must explicitly name x11 or wayland")
    if backend == "wayland":
        runtime = Path(os.environ["XDG_RUNTIME_DIR"]).resolve()
        socket = (runtime / os.environ["WAYLAND_DISPLAY"]).resolve()
        if runtime not in socket.parents or not socket.is_socket():
            parser.error("the compositor socket must be inside the private runtime")
        ipc = os.environ.get("SWAYSOCK")
        if ipc and runtime not in Path(ipc).resolve().parents:
            parser.error("the compositor IPC socket must be inside the private runtime")
    keyboard = shlex.split(args.keys)
    if not keyboard:
        parser.error("supply an input tool")
    tmux = resolve_tmux_path()
    if not tmux:
        parser.error("tmux must be available")

    config = resolve_config_path()
    projects = []
    traces = {}
    for number in range(1, 5):
        directory = root / f"project-{number}"
        directory.mkdir()
        terminals = [Terminal(f"t_daily_{number}_{index}", f"Pane {index}") for index in range(1, 4)]
        projects.append(Project(f"p_daily_{number}", f"Project {number}", str(directory), terminals))
        for terminal in terminals:
            trace = traces[terminal.id] = root / (terminal.id + ".input")
            label = f"Project {number} {terminal.name}"
            subprocess.run(
                [*create_session_argv(tmux, terminal.session_name, str(directory)),
                 sys.executable, __file__, "--record", str(trace), label],
                check=True, timeout=7,
            )

    def identities() -> dict[str, str]:
        output = subprocess.check_output([
            tmux, "-L", "aterm", "list-panes", "-a", "-F",
            "#{session_name} #{session_created}:#{pane_id}:#{pane_pid}",
        ], text=True, timeout=5)
        return dict(line.split(maxsplit=1) for line in output.splitlines())

    def state(projects: list[Project]) -> AppState:
        return AppState([Group("g_daily", "Daily work", projects)])

    save_config(config, state(projects))
    save_set(config, "Reduced", state(projects[:2]))
    before = identities()
    print(json.dumps({"commit": subprocess.check_output(
        ["git", "rev-parse", "HEAD"], text=True).strip(), "display": backend,
        "projects": len(projects), "panes": before,
        "layout_choice": "load-without-saving" if args.without_saving else "save-first"}), flush=True)
    check("fixture.identities", set(before) == {
        term.session_name for project in projects for term in project.terminals
    })

    app = create_application(tmux)
    check("application.private", app.register(None) and not app.get_is_remote())
    app.do_activate()
    window = app.window

    def tab(project, term):
        return app.workspace.tab_for(project.id, term.id)

    def all_attached():
        return all(
            tab(project, term) is not None and tab(project, term).state() == "terminal"
            for project in projects for term in project.terminals
        )

    def active_tab(project):
        terminal_id = app.workspace.current_terminal_id(project.id)
        return app.workspace.tab_for(project.id, terminal_id)

    def current_text(project):
        current = active_tab(project)
        if current is None or current._vte is None:
            return ""
        return current._vte.get_text_format(Vte.Format.TEXT) or ""

    def focus_is_terminal(project):
        current = active_tab(project)
        return current is not None and current._vte is not None and window.get_focus() is current._vte

    def press(name):
        key(window, name, backend, keyboard)

    def has_marker(path: Path, marker: bytes) -> bool:
        return path.exists() and marker in path.read_bytes()

    def report(name, passed, **details):
        print(json.dumps({"check": name, "pass": passed, **details}), flush=True)

    def recover_omitted(menu_item):
        omitted = [(project, terminal) for project in projects[2:] for terminal in project.terminals]
        retained = {item.terminal.id for item in load_config(config).outside_layout}
        check("layout.omitted-records-retained", retained == {terminal.id for _, terminal in omitted})
        for index, (project, terminal) in enumerate(omitted, start=1):
            menu_item.activate()
            dialog = app._recovery_dialog
            check("recovery.dialog-ready", dialog is not None and until(
                lambda: dialog.get_mapped() and not dialog._busy))
            dialog._pages.set_current_page(0)
            view = dialog._views[0]
            rows = [row.path for row in view.get_model() if row[0] == terminal.session_name]
            check("recovery.retained-row", len(rows) == 1, terminal=terminal.id)
            view.get_selection().select_path(rows[0])
            destination = projects[0] if project is projects[2] else projects[1]
            check("recovery.destination-needed", not dialog._action.get_sensitive())
            dialog._destination.set_active_id(destination.id)
            check("recovery.show-here-ready", dialog._action.get_sensitive()
                  and dialog._action.get_child().get_text() == "Show here")
            dialog._action.grab_focus()
            key(dialog, "Return", backend, keyboard)
            attached = until(lambda: tab(destination, terminal) is not None
                             and tab(destination, terminal).state() == "terminal", 15)
            check("recovery.attached", attached, terminal=terminal.id, destination=destination.id,
                  dialog_mapped=dialog.get_mapped())
            auto_focus = focus_is_terminal(destination) and active_tab(destination) is tab(destination, terminal)
            if not auto_focus:
                app.navigator.select_project(destination.id)
                app.workspace.show_terminal(destination.id, terminal.id)
            check("recovery.live-and-focused", until(
                lambda: focus_is_terminal(destination)
                and active_tab(destination) is tab(destination, terminal)
                and f"{project.name} {terminal.name} heartbeat" in current_text(destination), 12),
                terminal=terminal.id, destination=destination.id, auto_focus=auto_focus)
            marker = str(index)
            offsets = {term_id: path.stat().st_size for term_id, path in traces.items()}
            press(marker)
            arrived = until(lambda: traces[terminal.id].stat().st_size > offsets[terminal.id])
            received = {term_id: path.read_bytes()[offsets[term_id]:].hex()
                        for term_id, path in traces.items() if path.stat().st_size > offsets[term_id]}
            check("recovery.key-routed", arrived and received == {terminal.id: marker.encode().hex()},
                  terminal=terminal.id, marker=marker, received=received)
            check("recovery.same-pane", identities() == before, terminal=terminal.id)
        persisted = load_config(config)
        check("layout.omissions-resolved", not persisted.outside_layout and
              {terminal.id for group in persisted.groups for project in group.projects
               for terminal in project.terminals} == set(traces))
        check("layout.every-pane-reachable-in-aterm", identities() == before)

    def load(name: str, save_first: bool) -> None:
        file_item = app.menu_bar.get_children()[0]
        file_item.activate()
        item = next(item for item in file_item.get_submenu().get_children() if item.get_label() == "Load Layout")
        saved = next(item for item in item.get_submenu().get_children() if item.get_label() == name)
        responses = []
        complete = False

        def respond_to_dialogs():
            nonlocal complete
            dialogs = [widget for widget in Gtk.Window.list_toplevels()
                       if isinstance(widget, Gtk.Dialog) and widget.get_mapped()]
            if not dialogs:
                return GLib.SOURCE_CONTINUE
            dialog = dialogs[-1]
            if isinstance(dialog, Gtk.MessageDialog):
                text = dialog.get_property("text")
                detail = dialog.get_property("secondary-text")
                prompt = dialog.get_widget_for_response(Gtk.ResponseType.APPLY)
                responses.append((text, detail, prompt.get_child().get_text() if prompt else None))
                dialog.response(Gtk.ResponseType.APPLY if save_first and prompt else Gtk.ResponseType.OK)
                complete = not (save_first and prompt)
                return not complete
            entry = next((child for child in dialog.get_content_area().get_children() if isinstance(child, Gtk.Entry)), None)
            if entry is not None:
                entry.set_text("Complete")
                dialog.response(Gtk.ResponseType.OK)
            else:
                dialog.response(Gtk.ResponseType.CANCEL)
            complete = True
            return GLib.SOURCE_REMOVE

        GLib.timeout_add(50, respond_to_dialogs)
        saved.activate()
        check(f"layout.{name}.prompt", until(lambda: complete, 12) and len(responses) == 1, responses=responses)
        if name == "Reduced":
            check("layout.save-first-offered", responses[0][2] == "Save Current Layout and Load"
                  and "6 live terminals" in responses[0][1])
            check("layout.save-first-inventory", all(
                f"Daily work > {project.name} > {term.name}" in responses[0][1]
                for project in projects[2:] for term in project.terminals
            ))

    try:
        check("application.mapped-and-attached", until(lambda: window.get_mapped() and all_attached(), 15))
        for order, first_key in ((projects, "a"), (reversed(projects), "m")):
            number = ord(first_key)
            for project in order:
                app.navigator.select_project(project.id)
                for term in project.terminals:
                    app.workspace.show_terminal(project.id, term.id)
                    check("daily.output", until(lambda: focus_is_terminal(project)
                          and f"{project.name} {term.name} heartbeat" in current_text(project)), terminal=term.id)
                    start = current_text(project)
                    check("daily.streaming", until(lambda: current_text(project) != start), terminal=term.id)
                    marker = chr(number)
                    number += 1
                    encoded = marker.encode()
                    press(marker)
                    check("daily.key-received", until(lambda: has_marker(traces[term.id], encoded)),
                          terminal=term.id, marker=marker)
                    check("daily.key-routed", {
                        terminal_id for terminal_id, path in traces.items() if has_marker(path, encoded)
                    } == {term.id}, terminal=term.id, marker=marker)
        check("daily.same-panes", identities() == before)

        first, second = projects[:2]
        app.navigator.select_project(first.id)
        check("keyboard.start-in-terminal", until(lambda: focus_is_terminal(first)))
        attempts = []
        for chord in ("ctrl+Tab", "ctrl+shift+Tab"):
            press(chord)
            until(lambda: not focus_is_terminal(first), .25)
            focus = window.get_focus()
            attempts.append((chord, type(focus).__name__))
            if focus is app.navigator.view:
                break
        for _ in range(10):
            if window.get_focus() is app.navigator.view:
                break
            press("Tab")
            until(lambda: window.get_focus() is app.navigator.view, .14)
            focus = window.get_focus()
            attempts.append(("Tab", type(focus).__name__))
        keyboard_only = window.get_focus() is app.navigator.view
        report("keyboard.reach-navigator", keyboard_only, attempts=attempts)
        if not keyboard_only:
            app.navigator.view.grab_focus()
        press("Down")
        check("keyboard.highlight-keeps-focus", until(
            lambda: window.get_focus() is app.navigator.view
            and app.workspace.visible_project_id() == second.id))
        press("Return")
        check("keyboard.confirm-focuses-target", until(lambda: focus_is_terminal(second)))
        press("z")
        destination = app.workspace.current_terminal_id(second.id)
        check("keyboard.only-target-receives-input", until(lambda: has_marker(traces[destination], b"z"))
              and not any(has_marker(path, b"z") for terminal_id, path in traces.items() if terminal_id != destination),
              destination=destination)
        check("keyboard.same-panes", identities() == before)

        load("Reduced", save_first=not args.without_saving)
        check("layout.reduced-on-disk", until(lambda: [p.id for p in load_config(config).groups[0].projects]
              == [p.id for p in projects[:2]]))
        layout_names = {entry.name for entry in list_sets(config)}
        check("layout.hidden-panes-survive", identities() == before)
        if args.without_saving:
            check("layout.only-reduced-saved", layout_names == {"Reduced"})
            check("layout.omitted-tabs-absent", all(
                tab(project, term) is None for project in projects[2:] for term in project.terminals
            ))
            view_menu = next(item for item in app.menu_bar.get_children() if item.get_label() == "View")
            recovery = next((item for item in view_menu.get_submenu().get_children()
                             if item.get_label() == "Recover Terminals"), None)
            if args.recover_omitted:
                check("recovery.menu-present", recovery is not None)
                recover_omitted(recovery)
            elif recovery is not None:
                print(json.dumps({"check": "layout.every-pane-reachable-in-aterm",
                                  "result": "not-run", "reason": "exercise spec 010 recovery"}), flush=True)
            else:
                report("layout.every-pane-reachable-in-aterm", False,
                       reason="the omitted associations are absent from the current and only saved layout")
            return
        check("layout.complement-saved", layout_names == {"Complete", "Reduced"})
        load("Complete", save_first=False)
        check("layout.every-tab-restored", until(all_attached, 15))
        check("layout.every-pane-original", identities() == before)
    finally:
        print(json.dumps({"check": "external-agents", "result": "not-run",
                          "reason": "local interactive terminal fixtures"}), flush=True)
        window.destroy()


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--record":
        record_terminal(Path(sys.argv[2]), sys.argv[3])
    else:
        main()
