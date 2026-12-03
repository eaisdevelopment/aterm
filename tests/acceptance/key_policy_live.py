"""Probe the focused VTE key route and D7 on the integrated application.

Run in the private D-Bus, display and tmux environment used by acceptance.
Use `--keys xdotool` for X11 or `--keys wtype` for native Wayland. The
output identifies the observed bytes and the GTK menu or input destination.
"""

from __future__ import annotations

import argparse
import os
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import tty
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def record_input(record: Path, ready: Path) -> None:
    tty.setraw(0)

    mouse_enabled = False

    def toggle_mouse(_signum, _frame):
        nonlocal mouse_enabled
        if mouse_enabled:
            os.write(1, b"\x1b[?1000l\x1b[?1002l\x1b[?1006l\x1b[?1049l"
                     b"\x1b[H\x1b[2KAfter copy is available")
        else:
            os.write(1, b"\x1b[?1049h\x1b[?1000h\x1b[?1002h\x1b[?1006h\x1b[HMouse ready")
        mouse_enabled = not mouse_enabled

    signal.signal(signal.SIGUSR1, toggle_mouse)
    signal.signal(signal.SIGUSR2, lambda *_: os.write(1, b"Fixture initialized\r\n"))
    with record.open("wb", buffering=0) as output:
        for line in range(1, 241):
            os.write(1, f"History line {line:03d}\r\n".encode())
        ready.touch()
        while data := os.read(0, 4096):
            output.write(data)


def main() -> None:
    from activity_dashboard_live import check, key, until
    from tests.waiting import wait_until
    from isolation import require_isolated_environment

    from aterm.app import create_application
    from aterm.config import load_config, resolve_config_path, save_config
    from aterm.model import AppState, Group, Project, Terminal
    from aterm.terminal import TerminalTab
    from aterm.tmux import create_session_argv, kill_session_argv, resolve_tmux_path
    from gi.repository import GLib, Gtk, Vte

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", required=True)
    parser.add_argument("--wheel", action="store_true")
    parser.add_argument("--wheel-programs", action="store_true")
    args = parser.parse_args()
    require_isolated_environment(__file__)
    keyboard = shlex.split(args.keys)
    backend = os.environ["GDK_BACKEND"]
    if backend not in {"x11", "wayland"} or not keyboard:
        parser.error("set GDK_BACKEND to x11 or wayland and supply an input tool")
    tmux = resolve_tmux_path()
    check("tmux.available", tmux is not None)
    scroll_events = []
    if args.wheel or args.wheel_programs:
        route_scroll = TerminalTab._on_scroll

        def trace_scroll(tab, widget, event):
            scroll_events.append((event.direction.value_nick, event.delta_y))
            return route_scroll(tab, widget, event)

        TerminalTab._on_scroll = trace_scroll

    with tempfile.TemporaryDirectory(prefix="aterm-d8-") as path:
        root = Path(path)
        terminal = Terminal("t_keys", "Key probe", monitor_activity=args.wheel or args.wheel_programs)
        program_fixtures = []
        if args.wheel_programs:
            vim = shutil.which("vim") or shutil.which("vim.tiny")
            htop = shutil.which("htop")
            script = shutil.which("script")
            check("wheel.programs-available", bool(vim and htop and script))
            sample = root / "vim-sample.txt"
            sample.write_text("".join(f"Wheel sample {line}\n" for line in range(150)))
            for name, command, marker in (
                ("vim", [vim, "-u", "NONE", "-N", "-n", "-c", "set mouse=a", str(sample)], "Wheel sample"),
                ("htop", [htop, "-C"], "PID"),
            ):
                fixture = Terminal(f"t_{name}", name)
                trace = root / f"{name}.input"
                subprocess.run(
                    [*create_session_argv(tmux, fixture.session_name, str(root)),
                     script, "-qef", "-I", str(trace), "-c", shlex.join(command)],
                    timeout=5, check=True,
                )
                program_fixtures.append((fixture, trace, marker))
        project = Project(
            "p_keys", "Key project", str(root),
            [terminal, *(fixture for fixture, _, _ in program_fixtures)],
        )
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
                until(lambda: all(
                    app.workspace.tab_for(project.id, fixture.id) is not None
                    for fixture in project.terminals
                )),
            )
            check("attach.selected", app.workspace.show_terminal(project.id, terminal.id))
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

            def pane_value(fmt: str, target: Terminal = terminal) -> str:
                return subprocess.check_output(
                    [tmux, "-L", "aterm", "display-message", "-p", "-t",
                     f"={target.session_name}:", fmt],
                    text=True, timeout=3,
                ).strip()

            def scrolled_back() -> bool:
                mode, _, position = pane_value("#{pane_in_mode}:#{scroll_position}").partition(":")
                return mode == "1" and int(position or "0") > 0

            observe_activity = args.wheel or args.wheel_programs
            if observe_activity:
                observation = app._observations[terminal.id]
                check("activity.baseline", until(
                    lambda: observation.baseline is not None
                    and "History line 240" in (tab._vte.get_text_format(Vte.Format.TEXT) or "")
                    and not tab._activity_observer.has_pending_sample()
                ))
                until(lambda: False, duration=0.25)
                previous = observation.last_text
                os.kill(int(pane_value("#{pane_pid}")), signal.SIGUSR2)
                observed = until(
                    lambda: observation.last_text is not None
                    and observation.last_text != previous
                    and "Fixture initialized" in (tab._vte.get_text_format(Vte.Format.TEXT) or "")
                    and not tab._activity_observer.has_pending_sample()
                )
                check("activity.fixture-observed", observed, before=previous,
                      after=observation.last_text,
                      marker="Fixture initialized" in (tab._vte.get_text_format(Vte.Format.TEXT) or ""))
                last_text = observation.last_text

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

            if observe_activity:
                check("history.activity-kept", not until(
                    lambda: observation.last_text != last_text, duration=0.3
                ))
                history_commands = []
                submit = tab.history_submit

                def trace_history(argv):
                    if argv[3] == "if-shell":
                        history_commands.append(argv[-1])
                    return submit(argv)

                tab.history_submit = trace_history
                pointer_env = os.environ.copy()
                if backend == "wayland":
                    pointer_env["DISPLAY"] = os.environ["AD_TEST_OUTER_DISPLAY"]
                    pointer_window = os.environ["AD_TEST_OUTER_WINDOW"]
                else:
                    from gi.repository import GdkX11
                    pointer_window = str(GdkX11.X11Window.get_xid(window.get_window()))

                def pointer(*commands: str) -> None:
                    subprocess.run(["xdotool", *commands], env=pointer_env, check=True, timeout=5)

                def move(x: int, y: int) -> tuple[str, ...]:
                    return ("mousemove", "--window", pointer_window, str(x), str(y))

                def wheel(button: str, repeat: str = "1") -> None:
                    pointer(*move(window.get_allocated_width() * 2 // 3,
                                  window.get_allocated_height() // 2),
                            "click", "--repeat", repeat, "--delay", "1", button)

                def wait_for_wheel_position(predicate):
                    # Let GTK dispatch the real wheel events while the test polls tmux.
                    loop = GLib.MainLoop()
                    with ThreadPoolExecutor(max_workers=1) as executor:
                        status = executor.submit(wait_until, predicate, interval=0.05)
                        status.add_done_callback(lambda _result: GLib.idle_add(loop.quit))
                        loop.run()
                        return status.result()

                mouse = subprocess.check_output(
                    [tmux, "-L", "aterm", "show-options", "-gv", "mouse"],
                    text=True, timeout=3,
                ).strip()
                check("wheel.server-mouse-off", mouse == "off")
                wheel("4", "3")
                scrolled = wait_for_wheel_position(scrolled_back)
                check("wheel.coalesced-up", scrolled and len(history_commands) == 1,
                      position=pane_value("#{scroll_position}"), events=scroll_events)
                check("wheel.activity-while-browsing", not until(
                    lambda: observation.last_text != last_text, duration=0.3
                ))
                wheel("5", "4")
                bottom = wait_for_wheel_position(lambda: pane_value("#{pane_in_mode}") == "0")
                check("wheel.live-bottom", bottom,
                      position=pane_value("#{scroll_position}"), events=scroll_events)
                check("wheel.no-program-input", not until(
                    lambda: len(record.read_bytes()) != offset, duration=0.25
                ))
                check("wheel.activity-after-return", observation.last_text == last_text)
                os.kill(int(pane_value("#{pane_pid}")), signal.SIGUSR2)
                check("wheel.activity-after-output", until(lambda: observation.last_text != last_text))
                os.kill(int(pane_value("#{pane_pid}")), signal.SIGUSR1)
                check("wheel.program-mouse-mode", until(
                    lambda: pane_value("#{alternate_on}:#{mouse_any_flag}") == "1:1"
                ))
                check("wheel.program-rendered", until(
                    lambda: "Mouse ready" in (tab._vte.get_text_format(Vte.Format.TEXT) or "")
                ))
                wheel("4")
                check("wheel.program-receives-report", until(
                    lambda: b"\x1b[<64;" in record.read_bytes()[offset:]
                    and b"\x1b[A" not in record.read_bytes()[offset:]
                ), bytes=list(record.read_bytes()[offset:]))
                check("wheel.program-stays-live", pane_value("#{pane_in_mode}") == "0")
                check("wheel.same-pane", pane_value("#{pane_id}:#{pane_pid}") == pane)

                x, y = tab._vte.translate_coordinates(window, 0, 0)
                cell = tab._vte.get_char_width()
                row = tab._vte.get_char_height()

                def drag(*, shift: bool = False) -> None:
                    modifiers_down = ("keydown", "Shift") if shift else ()
                    modifiers_up = ("keyup", "Shift") if shift else ()
                    pointer(*move(x + cell, y + row // 2), *modifiers_down, "mousedown", "1")
                    try:
                        for column in range(3, 12, 2):
                            pointer(*move(x + cell * column, y + row // 2))
                            until(lambda: False, duration=0.04)
                    finally:
                        pointer("mouseup", "1", *modifiers_up)

                def press_control_c() -> None:
                    for action, button in (
                        ("keydown", "Control_L"), ("keydown", "c"),
                        ("keyup", "c"), ("keyup", "Control_L"),
                    ):
                        pointer(action, button)
                        until(lambda: False, duration=0.08)

                clipboard_command = (
                    ["wl-paste", "--no-newline"] if backend == "wayland"
                    else ["xclip", "-selection", "clipboard", "-out"]
                )

                def clipboard_text() -> str:
                    with subprocess.Popen(
                        clipboard_command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
                    ) as clipboard:
                        if not until(lambda: clipboard.poll() is not None):
                            clipboard.kill()
                        content, error = clipboard.communicate()
                    check("wheel.clipboard-readable", clipboard.returncode == 0, error=error)
                    return content

                offset = len(record.read_bytes())
                drag(shift=True)
                check("wheel.clipboard-selected", until(tab._vte.get_has_selection))
                copied = []
                copy_selection = tab._clipboard.copy_selection

                def trace_copy() -> bool:
                    accepted = copy_selection()
                    copied.append(accepted)
                    return accepted

                tab._clipboard.copy_selection = trace_copy
                press_control_c()
                check("wheel.clipboard-dispatched", until(lambda: copied == [True]),
                      attempts=copied, input=list(record.read_bytes()[offset:]))
                copied_text = clipboard_text()
                check("wheel.clipboard-copied", "ready" in copied_text, clipboard=copied_text)
                check("wheel.clipboard-no-program-input", not until(
                    lambda: len(record.read_bytes()) != offset, duration=0.25
                ))

                tab._vte.unselect_all()
                drag()
                check("wheel.plain-drag-reaches-program", until(
                    lambda: b"\x1b[<" in record.read_bytes()[offset:]
                ))
                check("wheel.plain-drag-no-selection", not tab._vte.get_has_selection())
                press_control_c()
                check("wheel.plain-drag-control-c-reaches-program", until(
                    lambda: b"\x03" in record.read_bytes()[offset:]
                ))
                check("wheel.plain-drag-clipboard-preserved", clipboard_text() == copied_text)

                os.kill(int(pane_value("#{pane_pid}")), signal.SIGUSR1)
                check("wheel.program-mouse-mode-off", until(
                    lambda: pane_value(
                        "#{alternate_on}:#{mouse_any_flag}:#{mouse_button_flag}:#{mouse_sgr_flag}"
                    ) == "0:0:0:0"
                    and "After copy is available" in (tab._vte.get_text_format(Vte.Format.TEXT) or "")
                ))
                offset = len(record.read_bytes())
                drag()
                check("wheel.plain-drag-selects-after-mode-off", until(tab._vte.get_has_selection))
                selection = tab._vte.get_text_selected(Vte.Format.TEXT)
                check("wheel.plain-drag-selected-expected-text", "copy" in selection and selection != copied_text,
                      selected=selection)
                press_control_c()
                check("wheel.plain-drag-copies-after-mode-off", clipboard_text() == selection)
                check("wheel.plain-drag-no-program-input-after-mode-off", not until(
                    lambda: len(record.read_bytes()) != offset, duration=0.25
                ))
                check("wheel.selection-same-pane", pane_value("#{pane_id}:#{pane_pid}") == pane)

                for fixture, trace, marker in program_fixtures:
                    name = fixture.name
                    check(f"wheel.{name}-selected", app.workspace.show_terminal(project.id, fixture.id))
                    program_tab = app.workspace.tab_for(project.id, fixture.id)
                    check(f"wheel.{name}-attached", until(lambda: program_tab._attached))
                    program_tab.grab_focus()

                    def program_value(fmt: str) -> str:
                        return pane_value(fmt, fixture)

                    # htop can enable mouse reporting before its first process table
                    # is drawn. Native Wayland observed the first frame at 21.5 seconds
                    # in both tmux and VTE, so keep the visible marker as the readiness check.
                    rendered = until(lambda: (
                        trace.is_file() and program_value("#{mouse_any_flag}") == "1"
                        and marker in (program_tab._vte.get_text_format(Vte.Format.TEXT) or "")
                    ), duration=30.0)
                    check(f"wheel.{name}-ready", rendered,
                          mouse=program_value("#{mouse_any_flag}"),
                          screen=(program_tab._vte.get_text_format(Vte.Format.TEXT) or "")[-250:]
                          if not rendered else "")
                    before = len(trace.read_bytes())
                    active_pane = program_value("#{pane_id}:#{pane_pid}")
                    wheel("5")

                    def program_has_wheel() -> bool:
                        received = trace.read_bytes()[before:]
                        return b"\x1b[<65;" in received or b"\x1b[Ma" in received

                    check(f"wheel.{name}-report", until(program_has_wheel),
                          bytes=list(trace.read_bytes()[before:][-20:]))
                    check(f"wheel.{name}-live", program_value("#{pane_in_mode}") == "0"
                          and program_value("#{pane_id}:#{pane_pid}") == active_pane)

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
            for session in project.terminals:
                subprocess.run(
                    kill_session_argv(tmux, session.session_name),
                    timeout=5, capture_output=True,
                )


if __name__ == "__main__":
    if sys.argv[1:2] == ["--record"]:
        record_input(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        main()
