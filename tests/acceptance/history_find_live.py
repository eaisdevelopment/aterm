"""Use native pointer and keyboard events to find output in private tmux history."""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path


LITERAL = r"""#[bold] $HOME #(false) "semi;colon" [.*]"""


def seed(record: Path) -> None:
    import tty

    tty.setraw(0)
    sequence = 0
    def emit(*_args):
        nonlocal sequence
        sequence += 1
        emitted = time.monotonic()
        os.write(1, f"Live output {sequence}\r\n".encode())
        record.with_suffix(".emitted").write_text(json.dumps({"sequence": sequence, "time": emitted}))
    signal.signal(signal.SIGUSR1, emit)
    for line in range(220):
        text = f"History line {line}"
        if line in {35, 130}:
            text = f"detachedneedle {line}"
        elif line == 90:
            text = LITERAL
        os.write(1, (text + "\r\n").encode())
    record.touch()
    with record.open("ab", buffering=0) as keys:
        while True:
            keys.write(os.read(0, 4096))


def exercise(root: Path, screenshot: Path | None, *, preexisting_activity_fixture: bool = False) -> None:
    from activity_dashboard_live import check, until
    from isolation import require_isolated_environment, require_process_scope

    from aterm.app import create_application
    from aterm.config import resolve_config_path, save_config
    from aterm.model import AppState, Group, Project, Terminal
    from aterm.tmux import create_session_argv, kill_session_argv, resolve_tmux_path
    from gi.repository import Gdk, GLib, Gtk, Vte

    require_isolated_environment(__file__)
    require_process_scope()
    backend = os.environ["GDK_BACKEND"]
    check("find.display", backend in {"x11", "wayland"} and
          backend in type(Gdk.Display.get_default()).__name__.lower(), backend=backend)
    tmux = resolve_tmux_path()
    check("find.tmux", tmux is not None)
    first, second = Terminal("t_first", "Agent", monitor_activity=True), Terminal("t_second", "Agent")
    projects = (
        Project("p_first", "Workbench", str(root), [first]),
        Project("p_second", "Workbench", str(root), [second]),
    )
    records = {terminal.id: root / terminal.id for terminal in (first, second)}
    save_config(resolve_config_path(), AppState(
        [Group("g_first", "First", [projects[0]]), Group("g_second", "Second", [projects[1]])],
        selected_project_id=projects[0].id,
    ))

    def run(*args: str) -> str:
        return subprocess.check_output([tmux, "-L", "aterm", *args], text=True, timeout=5).strip()

    def pane(terminal, fmt):
        return run("display-message", "-p", "-t", f"={terminal.session_name}:", fmt)

    window = None
    try:
        for terminal in (first, second):
            subprocess.run(
                [*create_session_argv(tmux, terminal.session_name, str(root)),
                 sys.executable, str(Path(__file__).resolve()), "--seed", str(records[terminal.id])],
                check=True, timeout=5,
            )
        check("find.output-before-attachment", until(lambda: all(path.is_file() for path in records.values())))
        app = create_application(tmux)
        check("find.private-application", app.register(None) and not app.get_is_remote())
        app.do_activate()
        window = app.window
        check("find.window", until(window.get_mapped))
        if backend == "wayland":
            window.fullscreen()
            check("find.wayland-fullscreen", until(lambda: bool(
                window.get_window().get_state() & Gdk.WindowState.FULLSCREEN,
            )))
        check("find.attached", until(lambda: all(
            (tab := app.workspace.tab_for(project.id, project.terminals[0].id)) is not None
            and tab.can_find_history() for project in projects
        )))
        first_tab, second_tab = [app.workspace.tab_for(p.id, p.terminals[0].id) for p in projects]

        env = os.environ.copy()
        if backend == "wayland":
            env["DISPLAY"] = os.environ["AD_TEST_OUTER_DISPLAY"]
            xid = os.environ["AD_TEST_OUTER_WINDOW"]
        else:
            import gi

            gi.require_version("GdkX11", "3.0")
            from gi.repository import GdkX11

            xid = str(GdkX11.X11Window.get_xid(window.get_window()))

        def pointer(*args: str) -> None:
            subprocess.run(["xdotool", *args], env=env, check=True, timeout=5)

        def press(name: str) -> None:
            pointer("key", name)

        def click(widget, button: str = "1") -> None:
            x, y = widget.translate_coordinates(
                window, widget.get_allocated_width() // 2, widget.get_allocated_height() // 2,
            )
            pointer("mousemove", "--window", xid, str(x), str(y), "click", button)

        popups = []
        popup_at_pointer = Gtk.Menu.popup_at_pointer

        def capture(menu, event):
            popups.append(menu)
            return popup_at_pointer(menu, event)

        def show(project, terminal, tab) -> None:
            app.navigator.select_project(project.id)
            app.workspace.show_terminal(project.id, terminal.id)
            check("find.selection", until(lambda: tab.widget.get_mapped()
                  and app.workspace.visible_project_id() == project.id))

        panel = first_tab._history_find

        def open_find() -> None:
            label = app.workspace._projects[projects[0].id].tabs[first.id].label.get_parent()
            count = len(popups)
            click(label, "3")
            check("find.menu", until(lambda: len(popups) > count and popups[-1].get_mapped()))
            menu = popups[-1]
            for _ in range(len(menu.get_children())):
                selected = menu.get_selected_item()
                if selected is not None and selected.get_label() == "Find in Terminal History…":
                    break
                press("Down")
                check("find.menu-selection-moves", until(lambda: menu.get_selected_item() is not selected))
            check("find.menu-item", menu.get_selected_item().get_label() == "Find in Terminal History…")
            press("Return")
            check("find.entry-focused", until(lambda: panel.visible
                  and window.get_focus() is panel.entry and panel._target is not None))

        def search(text: str, expected: str = "Match marked") -> None:
            press("ctrl+a")
            pointer("type", "--", text)
            check("find.literal-field", until(lambda: panel.entry.get_text() == text))
            press("Return")
            check("find.result", until(lambda: panel._status.get_text() == expected),
                  expected=expected, actual=panel._status.get_text())

        def position() -> str:
            return pane(first, "#{scroll_position}:#{copy_cursor_y}")

        def no_bytes() -> bool:
            return all(path.read_bytes() == b"" for path in records.values())

        Gtk.Menu.popup_at_pointer = capture
        try:
            show(projects[0], first, first_tab)
            pointer("windowfocus", xid)
            check("find.application-active", until(window.is_active))
            check("find.activity-initial", until(
                lambda: app.activity._observations.get(first.id) is not None
                and app.activity._observations[first.id].baseline is not None,
            ))
            observation = app.activity._observations[first.id]
            producer_pid = int(pane(first, "#{pane_pid}"))
            def pulse_observed(sequence):
                try:
                    emitted = json.loads(records[first.id].with_suffix(".emitted").read_text())
                except (FileNotFoundError, json.JSONDecodeError):
                    return False
                return (emitted["sequence"] == sequence and observation.last_text is not None
                        and observation.last_text >= emitted["time"]
                        and f"Live output {sequence}" in (first_tab._vte.get_text_format(Vte.Format.TEXT) or "")
                        and not first_tab._activity_observer.has_pending_sample())
            if preexisting_activity_fixture:
                os.kill(producer_pid, signal.SIGUSR1)
                check("find.preexisting-real-output", until(lambda: pulse_observed(1)))
            # Earlier paints may advance the clock before this pulse arrives.
            # Verify its actual rendered text and a settled observation before
            # comparing navigation with a quiet pane, not just any new clock.
            if preexisting_activity_fixture:
                def delayed_pulse():
                    os.kill(producer_pid, signal.SIGUSR1)
                    return GLib.SOURCE_REMOVE
                GLib.timeout_add(350, delayed_pulse)
            else:
                os.kill(producer_pid, signal.SIGUSR1)
            check("find.activity-live-output", until(lambda: pulse_observed(2 if preexisting_activity_fixture else 1)))
            last_text = observation.last_text
            initial_size = first_tab._vte.get_column_count(), first_tab._vte.get_row_count()
            identity = pane(first, "#{pane_id}:#{pane_pid}")
            open_find()
            search("detachedneedle")
            newest = position()
            click(panel._next)
            check("find.next", until(lambda: panel._request is None and position() != newest))
            click(panel._previous)
            check("find.previous", until(lambda: panel._request is None and position() == newest))
            check("find.other-pane-live", pane(second, "#{pane_in_mode}") == "0")
            if screenshot:
                from navigator_search_live import screenshot as capture_screen

                pointer("mousemove", "--window", xid, "5", "5")
                capture_screen(screenshot)
            search(LITERAL)
            search("no such history result", "No matches")
            show(projects[1], second, second_tab)
            check("find.focus-other", until(lambda: window.get_focus() is second_tab._vte))
            show(projects[0], first, first_tab)
            check("find.focus-restored", until(lambda: window.get_focus() is panel.entry))
            check("find.no-program-input", no_bytes())
            press("Escape")
            check("find.escape-to-live", until(lambda: not panel.visible
                  and window.get_focus() is first_tab._vte and pane(first, "#{pane_in_mode}") == "0"))
            check("find.same-geometry", initial_size == (
                first_tab._vte.get_column_count(), first_tab._vte.get_row_count(),
            ))
            check("find.same-pane", pane(first, "#{pane_id}:#{pane_pid}") == identity)
            check("find.activity-unchanged", not until(
                lambda: observation.last_text != last_text, 0.3,
            ))

            target = f"={first.session_name}:"
            run("copy-mode", "-t", target)
            run("send-keys", "-t", target, "-X", "begin-selection")
            open_find()
            search("detachedneedle", "Clear the tmux selection or close its active mode to continue.")
            press("Escape")
            check("find.keeps-existing-selection", until(lambda: not panel.visible)
                  and pane(first, "#{pane_in_mode}:#{selection_present}") == "1:1")
            run("send-keys", "-t", target, "-X", "clear-selection")
            open_find()
            search("detachedneedle")
            press("Escape")
            check("find.keeps-existing-mode", until(lambda: not panel.visible)
                  and pane(first, "#{pane_in_mode}") == "1")
            open_find()
            click(panel._live)
            check("find.return-to-live", until(lambda: not panel.visible
                  and window.get_focus() is first_tab._vte and pane(first, "#{pane_in_mode}") == "0"),
                  visible=panel.visible, focus=type(window.get_focus()).__name__,
                  mode=pane(first, "#{pane_in_mode}"), status=panel._status.get_text())
            check("find.still-no-program-input", no_bytes())
            press("ctrl+f")
            press("ctrl+g")
            press("z")
            check("find.foreground-input-restored", until(lambda: records[first.id].read_bytes() == b"\x06\x07z")
                  and records[second.id].read_bytes() == b"")

            open_find()
            replacement = run("split-window", "-dP", "-F", "#{pane_id}", "-t", target, "sleep", "30")
            run("select-pane", "-t", replacement)
            search("detachedneedle", "This terminal is no longer available for Find.")
            check("find.replacement-unmodified", pane(first, "#{pane_id}:#{pane_in_mode}") == f"{replacement}:0")
            press("Escape")
            check("find.escape-after-replacement", until(lambda: not panel.visible))
        finally:
            Gtk.Menu.popup_at_pointer = popup_at_pointer
    finally:
        if window is not None:
            window.destroy()
        for terminal in (first, second):
            subprocess.run(kill_session_argv(tmux, terminal.session_name), capture_output=True, timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=Path)
    parser.add_argument("--screenshot", type=Path)
    parser.add_argument("--preexisting-activity-fixture", action="store_true",
                        help="Use genuine earlier output and a delayed pulse to check the activity barrier")
    args = parser.parse_args()
    if args.seed:
        seed(args.seed)
    else:
        with tempfile.TemporaryDirectory(prefix="aterm-history-find-") as directory:
            exercise(Path(directory), args.screenshot,
                     preexisting_activity_fixture=args.preexisting_activity_fixture)
