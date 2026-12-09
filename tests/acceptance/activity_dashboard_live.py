"""Trace spec 015 against the application, a native display and private tmux."""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

from isolation import require_isolated_environment

require_isolated_environment(__file__)

from aterm import activity_controller, activity_observer, app as app_module  # noqa: E402
from aterm.activity_dashboard import ActivityDashboard  # noqa: E402
from tests.waiting import visible_dialog  # noqa: E402
from aterm.config import load_config, resolve_config_path, save_config  # noqa: E402
from aterm.model import AppState, Group, Project, Terminal  # noqa: E402
from aterm.navigator import COL_ACTIVITY_LABEL, COL_STATUS_SUMMARY  # noqa: E402
from aterm.terminal import Gtk, Vte  # noqa: E402
from gi.repository import GLib  # noqa: E402
from aterm.tmux import resolve_tmux_path  # noqa: E402
from tests.waiting import iterate_gtk, wait_until  # noqa: E402

REAL_TIME = time.monotonic

PRODUCER = """
import os, select, sys, tty
from pathlib import Path
tty.setraw(0)
fifo = os.open(sys.argv[1], os.O_RDWR)
Path(sys.argv[3]).touch()
os.write(1, b"Ready")
with open(sys.argv[2], "ab", buffering=0) as keys:
    while True:
        readable, _, _ = select.select([0, fifo], [], [])
        if fifo in readable:
            os.write(1, os.read(fifo, 4096))
        if 0 in readable:
            keys.write(os.read(0, 4096))
"""


class Clock:
    time: float | None = None

    def monotonic(self) -> float:
        return REAL_TIME() if self.time is None else self.time


def until(predicate, duration: float = 4.0) -> bool:
    return wait_until(predicate, timeout=duration, iterate=iterate_gtk)


def check(name: str, test: bool, **detail) -> None:
    print(json.dumps({"check": name, "pass": bool(test), **detail}), flush=True)
    if not test:
        raise AssertionError(name)


def key(window, name: str, backend: str, keyboard: list[str]) -> None:
    if backend == "wayland":
        outer_window = os.environ.get("AD_TEST_OUTER_WINDOW")
        if outer_window:
            outer = os.environ | {"DISPLAY": os.environ["AD_TEST_OUTER_DISPLAY"]}
            subprocess.run(
                ["xdotool", "windowfocus", outer_window], env=outer, check=True, timeout=5,
            )
            check("wayland.window-active", until(window.is_active), title=window.get_title())
            subprocess.run(
                ["xdotool", "key", name],
                env=outer, check=True, timeout=5,
            )
            return
        focus = os.environ.get("AD_TEST_FOCUS")
        if focus and not until(window.is_active, 1.0):
            subprocess.run(
                [*shlex.split(focus), f'[title="^{window.get_title()}$"] focus'],
                check=True, timeout=5, capture_output=True,
            )
            check("wayland.focus", until(window.is_active), title=window.get_title())
        *modifiers, key_name = name.split("+")
        chord = []
        for modifier in modifiers:
            chord.extend(["-M", modifier.lower()])
        chord.extend(["-k", key_name])
        for modifier in reversed(modifiers):
            chord.extend(["-m", modifier.lower()])
        subprocess.run([*keyboard, *chord], check=True, timeout=5)
        return
    import gi
    gi.require_version("GdkX11", "3.0")
    from gi.repository import GdkX11

    xid = GdkX11.X11Window.get_xid(window.get_window())
    subprocess.run([*keyboard, "windowfocus", str(xid), "key", name], check=True, timeout=5)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["exercise", "restart"])
    parser.add_argument("root", type=Path)
    parser.add_argument("--keys", required=True, help="Display's keyboard injector argv")
    parser.add_argument("--agent", help="Optional live agent probe command argv")
    parser.add_argument("--agent-expect", default="ATerm activity probe ok")
    parser.add_argument("--restore-workspace-fixture", action="store_true",
                        help="Explicit restart component setup via dialog API, not native D30 acceptance")
    args = parser.parse_args()
    if args.restore_workspace_fixture and args.phase != "restart":
        parser.error("--restore-workspace-fixture requires the restart phase")
    backend = os.environ["GDK_BACKEND"]
    if backend == "wayland":
        runtime = Path(os.environ["XDG_RUNTIME_DIR"]).resolve()
        socket = runtime / os.environ["WAYLAND_DISPLAY"]
        if args.root.resolve() not in socket.resolve().parents:
            raise SystemExit("The Wayland socket must be inside the private acceptance root.")
        ipc = os.environ.get("SWAYSOCK")
        if ipc and runtime not in Path(ipc).resolve().parents:
            raise SystemExit("SWAYSOCK points outside the private runtime directory.")
    keyboard = shlex.split(args.keys)
    tmux_path = resolve_tmux_path()
    if not tmux_path:
        raise RuntimeError("tmux is required")
    config = resolve_config_path()
    clock = Clock()
    activity_controller.time = activity_observer.time = clock

    def tmux(*argv: str, check: bool = True) -> str:
        return subprocess.run(
            [tmux_path, "-L", "aterm", *argv], check=check, timeout=5,
            capture_output=True, text=True,
        ).stdout.strip()

    def pane(who: str) -> str:
        return tmux("list-panes", "-t", f"=aterm_t_{who}:", "-F", "#{pane_id}:#{pane_pid}")

    script = args.root / "producer.py"
    fifo_path = {}
    if args.phase == "exercise":
        script.write_text(PRODUCER)
        projects = []
        for suffix, group_name in (("a", "First"), ("b", "Second")):
            path = args.root / suffix
            path.mkdir()
            terminal = Terminal(id=f"t_{suffix}", name="Agent")
            terminals = [terminal]
            if suffix == "a":
                terminals.append(Terminal(id="t_shell", name="Shell"))
            projects.append(Group(
                id=f"g_{suffix}", name=group_name,
                projects=[Project(id=f"p_{suffix}", name="Agents", path=str(path), terminals=terminals)],
            ))
            for entry in terminals:
                name = entry.id.removeprefix("t_")
                fifo = fifo_path[name] = args.root / (name + ".fifo")
                os.mkfifo(fifo)
                tmux("new-session", "-d", "-c", str(path), "-s", entry.session_name,
                     sys.executable, str(script), str(fifo), str(args.root / (name + ".keys")),
                     str(args.root / (name + ".ready")))
                check("fixture." + name, until((args.root / (name + ".ready")).is_file))
        tmux("set-option", "-g", "status", "off")
        save_config(config, AppState(groups=projects))
        (args.root / "original-pane").write_text(pane("a"))

    app = app_module.create_application(tmux_path)
    check("application.register", app.register(None))
    startup_choice = []
    if args.restore_workspace_fixture:
        def keep_saved_workspace_fixture():
            for dialog in Gtk.Window.list_toplevels():
                if (isinstance(dialog, Gtk.MessageDialog) and dialog.get_mapped()
                        and dialog.get_title() == "Recover last workspace?"
                        and dialog.props.text == "Recover last workspace?"):
                    response = (Gtk.ResponseType.APPLY
                                if dialog.get_widget_for_response(Gtk.ResponseType.APPLY) is not None
                                else Gtk.ResponseType.YES)
                    startup_choice.append(int(response))
                    dialog.response(response)
                    return GLib.SOURCE_REMOVE
            return GLib.SOURCE_CONTINUE
        GLib.timeout_add(20, keep_saved_workspace_fixture)
    app.do_activate()
    if args.restore_workspace_fixture:
        check("fixture.keep-saved-workspace.api", len(startup_choice) == 1,
              response=startup_choice,
              mechanism="Gtk.Dialog.response; component setup, not native recovery acceptance")
    check("application.visible", app.window is not None and app.window.get_mapped())

    def row(who: str):
        return next((r for r in app.activity.rows(clock.monotonic()) if r.terminal_id == f"t_{who}"), None)

    def tab(who: str):
        return app.workspace.tab_for("p_b" if who == "b" else "p_a", f"t_{who}")

    def observe(who: str):
        return app.activity._observations[f"t_{who}"]

    def emit(who: str, data: bytes) -> None:
        fd = os.open(fifo_path[who], os.O_WRONLY | os.O_NONBLOCK)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)

    def text_update(who: str, data: bytes, check_name: str) -> None:
        old = observe(who).last_text
        sent_at = clock.monotonic()
        emit(who, data)
        if until(lambda: (
            observe(who).last_text is not None and observe(who).last_text != old
            and observe(who).last_text >= sent_at
        )):
            check(check_name, True)
            return
        widget = tab(who)._vte
        cursor = widget.get_cursor_position().row
        expected = data.decode(errors="ignore").strip()
        local_text = widget.get_text_format(Vte.Format.TEXT) or ""
        tail, _length = widget.get_text_range_format(
            Vte.Format.TEXT, max(0, cursor - widget.get_row_count()), 0,
            cursor + widget.get_row_count() - 1, widget.get_column_count() - 1,
        )
        check(check_name, False,
              mapped=widget.get_mapped(), realized=widget.get_realized(),
              rows=widget.get_row_count(), cols=widget.get_column_count(),
              fixture_text_present=expected in local_text,
              tail_text_present=expected in (tail or ""), cursor=cursor,
              tmux_text_present=expected in tmux("capture-pane", "-p", "-t", f"=aterm_t_{who}:", check=False),
              clients=tmux("list-clients", "-t", f"=aterm_t_{who}", "-F", "#{client_width}x#{client_height}", check=False))

    try:
        check("application.reconciled", until(lambda: all(tab(who) is not None for who in ("a", "b", "shell"))))
        if args.phase == "restart":
            check("restart.baseline", until(lambda: row("a") is not None and row("a").activity_age is not None))
            check("restart.preference", [r.terminal_id for r in app.activity.rows(REAL_TIME())] == ["t_a"])
            check("restart.timing", row("a").status.label == "Watching" and row("a").enter_age is None)
            check("restart.same-pane", pane("a") == (args.root / "original-pane").read_text())
            return

        app.navigator.select_project("p_a")
        app.workspace.show_terminal("p_a", "t_a")
        check("opt-in.enable", app.activity.set_terminal_monitor("t_a", True) and app.activity.set_terminal_monitor("t_b", True))
        check("opt-in.baselines", until(lambda: all(observe(who).baseline is not None for who in ("a", "b"))))
        until(lambda: False, duration=0.25)
        check("opt-in.shell-off", row("shell") is None)
        text_update("a", b"\rRunning", "text.new")
        text_update("b", b"\rHidden", "text.hidden-project")

        anchor = observe("a").last_text
        for seconds, label in [
            (59.9, "Recent activity"), (60, "Quiet"), (299.9, "Quiet"),
            (300, "Quiet 5m+"), (599.9, "Quiet 5m+"), (600, "Quiet 10m+"),
        ]:
            clock.time = anchor + seconds
            app.activity.refresh()
            badge = app.navigator.store.get_value(app.navigator._find_project_iter("p_a"), COL_ACTIVITY_LABEL)
            check("bands." + str(seconds), row("a").status.label == badge == label, label=label)
        text_update("a", b"\rResumed", "text.resets-red")
        check("bands.reset-blue", row("a").status.label == "Recent activity")

        old = observe("a").last_text
        app.navigator.select_project("p_b")
        app.navigator.select_project("p_a")
        app.window.resize(980, 660)
        emit("a", b"\r\x1b[32mResumed\x1b[0m\r\x1b[?25l")
        check("text.ignore-gui-style-cursor", not until(lambda: observe("a").last_text != old, duration=0.5))
        clock.time = anchor + 601
        text_update("a", b"\x1b[?1049h\x1b[Htop\x1b[5;1Hwaiting\x1b[H", "text.alternate-screen")
        clock.time = anchor + 602
        text_update("a", b"\x1b[5;1Hworking\x1b[H", "text.in-place-below-cursor")

        app.workspace.show_terminal("p_a", "t_a")
        key_path = args.root / "a.keys"
        check("enter.focus", until(lambda: app.window.get_focus() is tab("a")._vte))
        commits = []

        def trace_enter(_vte, data, _length):
            event = Gtk.get_current_event()
            commits.append((data == "\r", event.get_event_type().value_nick if event else None))

        probe = tab("a")._vte.connect("commit", trace_enter)
        key(app.window, "Return", backend, keyboard)
        received = until(lambda: (
            row("a").enter_age is not None and key_path.exists() and key_path.read_bytes() == b"\r"
        ))
        tab("a")._vte.disconnect(probe)
        check("enter.timestamp-and-pty", received,
              window_active=app.window.is_active(), commits=commits,
              pty_input=list(key_path.read_bytes()) if key_path.exists() else [])
        check("enter.other-dash", row("b").enter_age is None)

        last_enter = observe("a").last_enter
        clock.time += 1
        key(app.window, "shift+Return", backend, keyboard)
        check("enter.modified-not-recorded", until(lambda: key_path.read_bytes() == b"\r\r")
              and observe("a").last_enter == last_enter)
        vte = tab("a")._vte
        vte.set_input_enabled(False)
        key(app.window, "Return", backend, keyboard)
        check("enter.disabled-not-recorded", not until(
            lambda: key_path.read_bytes() != b"\r\r" or observe("a").last_enter != last_enter,
            duration=0.35,
        ))
        vte.set_input_enabled(True)
        vte.paste_text("a\nb")
        check("enter.paste-not-recorded", until(lambda: key_path.read_bytes() == b"\r\ra\rb")
              and observe("a").last_enter == last_enter)
        input_before_dashboard = key_path.read_bytes()

        clock.time += 1
        text_update("a", b"\x1b[?1049l" + b"History line\r\n" * 70, "text.history-fixture")
        clock.time = observe("a").last_text + 600
        text_update("b", b"\rRecent again", "dashboard.mixed-states")
        old = observe("a").last_text
        key(app.window, "ctrl+b", backend, keyboard)
        key(app.window, "bracketleft", backend, keyboard)
        check("text.history-enter", until(lambda: tmux(
            "display-message", "-p", "-t", "=aterm_t_a:", "#{pane_in_mode}"
        ) == "1"))
        key(app.window, "Page_Up", backend, keyboard)
        check("text.history-keeps-clock", not until(lambda: observe("a").last_text != old, duration=0.5))
        key(app.window, "q", backend, keyboard)
        check("text.history-quit", until(lambda: tmux(
            "display-message", "-p", "-t", "=aterm_t_a:", "#{pane_in_mode}"
        ) == "0"))
        check("text.history-return-keeps-clock", not until(lambda: observe("a").last_text != old, duration=0.5))

        menu_bar = app.window.get_child().get_children()[0]
        view = next(item for item in menu_bar.get_children() if item.get_label() == "View")
        menu_item = next(
            item for item in view.get_submenu().get_children()
            if item.get_label() == "Activity Dashboard"
        )
        menu_item.activate()
        dashboard = visible_dialog(app.window, ActivityDashboard)
        check("dashboard.labels-and-order", dashboard is not None and dashboard._store[0][1] == "t_a"
              and "Quiet 10m+" in dashboard._store[0][4] and "First" in dashboard._store[0][2])
        key(dashboard, "Home", backend, keyboard)
        check("dashboard.row-selected", until(
            lambda: dashboard._view.get_selection().get_selected()[1] is not None
        ))
        key(dashboard, "Return", backend, keyboard)
        jumped = until(lambda: not dashboard.get_visible() and app.window.get_focus() is tab("a")._vte)
        check("dashboard.jump", jumped
              and app.workspace.current_terminal_id("p_a") == "t_a"
              and key_path.read_bytes() == input_before_dashboard,
              dashboard_closed=not dashboard.get_visible(),
              terminal_focused=app.window.get_focus() is tab("a")._vte,
              pty_input=list(key_path.read_bytes()))

        original = pane("a")
        tmux("detach-client", "-s", "=aterm_t_a")
        check("lifecycle.detach", until(lambda: tab("a").state() == "detached")
              and row("a").status.label == "Activity unavailable")
        status_label = app.workspace._projects["p_a"].tabs["t_a"].status_label
        project_row = app.navigator._find_project_iter("p_a")
        group_row = app.navigator._find_group_iter("g_a")
        check("terminal-status.detached", status_label.get_text() == "○ Detached"
              and app.navigator.store[project_row][COL_STATUS_SUMMARY] == "1 Detached"
              and app.navigator.store[group_row][COL_STATUS_SUMMARY] == "1 Detached"
              and app.window.get_title() == "Agents - ATerm · 1 Detached")
        app.show_group_grid("g_a")
        grid_parent = tab("a").widget.get_parent()
        grid_status = app.workspace._grid._cell_labels[grid_parent].status
        check("terminal-status.grid-detached", grid_status.get_text() == "○ Detached")
        emit("a", b"\r\nStreaming through detach\r\n")
        check("terminal-status.streaming", until(lambda: "Streaming through detach" in tmux(
            "capture-pane", "-p", "-t", "=aterm_t_a:"
        )))
        tab("a").click_reattach()
        check("lifecycle.reattach", until(lambda: row("a").status.label == "Watching") and pane("a") == original)
        check("terminal-status.reattached", status_label.get_text() == "● Attached"
              and grid_status.get_text() == "● Attached"
              and tab("a").widget.get_parent() is grid_parent
              and app.navigator.store[project_row][COL_STATUS_SUMMARY] is None
              and app.window.get_title() == "Agents - ATerm")
        app.workspace.exit_grid()
        tmux("kill-session", "-t", "=aterm_t_b")
        check("lifecycle.ended", until(lambda: row("b").status.label == "Ended"))
        check("terminal-status.ended", app.workspace._projects["p_b"].tabs["t_b"].status_label.get_text() == "× Ended"
              and app.navigator.store[app.navigator._find_project_iter("p_b")][COL_STATUS_SUMMARY] == "1 Ended")
        check("opt-in.disable", app.activity.set_terminal_monitor("t_b", False) and row("b") is None)
        check("opt-in.saved", load_config(config).groups[0].projects[0].terminals[0].monitor_activity)

        check("slave-driver.requires-monitor", not app.activity.set_terminal_slave_driver("t_shell", True))
        check("slave-driver.monitor", app.activity.set_terminal_monitor("t_shell", True))
        check("slave-driver.baseline", until(lambda: observe("shell").baseline is not None))
        text_update("shell", b"\rAgent waiting", "slave-driver.waiting")
        shell_keys = args.root / "shell.keys"
        original_focus = app.window.get_focus()
        original_input = key_path.read_bytes()
        prompt = (
            b"Did you finish your job? Why are you idle? "
            b"Sync with peers and colleagues in Slack. Check your pipeline.\r"
        )
        idle_since = observe("shell").last_text
        clock.time = idle_since + 600
        app.activity._activity_tick()
        check("slave-driver.default-off", not until(shell_keys.read_bytes, duration=0.25))
        clock.time = idle_since + 599.9
        check("slave-driver.enable", app.activity.set_terminal_slave_driver("t_shell", True))
        app.activity._activity_tick()
        check("slave-driver.before-ten-minutes", not until(shell_keys.read_bytes, duration=0.25))
        tmux("copy-mode", "-t", "=aterm_t_shell:")
        clock.time = idle_since + 600
        app.activity._activity_tick()
        check("slave-driver.keeps-history-input", not until(shell_keys.read_bytes, duration=0.4))
        tmux("send-keys", "-t", "=aterm_t_shell:", "-X", "cancel")
        check("slave-driver.prompt-and-enter", until(lambda: shell_keys.read_bytes() == prompt))
        check("slave-driver.background-target", app.window.get_focus() is original_focus
              and key_path.read_bytes() == original_input and observe("shell").last_enter is None)
        clock.time += 610
        app.activity._activity_tick()
        check("slave-driver.once-per-quiet-period", not until(
            lambda: shell_keys.read_bytes() != prompt, duration=0.4,
        ))

        text_update("shell", b"\x1b[?2004h\rAgent resumed", "slave-driver.rearmed")
        clock.time = observe("shell").last_text + 600
        app.activity._activity_tick()
        bracketed_prompt = b"\x1b[200~" + prompt[:-1] + b"\x1b[201~\r"
        check("slave-driver.next-quiet-period", until(
            lambda: shell_keys.read_bytes() == prompt + bracketed_prompt,
        ))
        check("slave-driver.monitor-off", app.activity.set_terminal_monitor("t_shell", False))
        saved_tab = load_config(config).groups[0].projects[0].terminals[1]
        check("slave-driver.disabled-with-monitor", not saved_tab.slave_driver)

        if args.agent:
            clock.time = None
            app.workspace.show_terminal("p_a", "t_shell")
            app.activity.set_terminal_monitor("t_shell", True)
            check("agent.baseline", until(lambda: observe("shell").baseline is not None))
            tmux("respawn-pane", "-k", "-t", "=aterm_t_shell:", *shlex.split(args.agent))
            check("agent.output", until(lambda: (
                observe("shell").last_text is not None
                and args.agent_expect in (tab("shell")._vte.get_text_format(Vte.Format.TEXT) or "")
            ), duration=30))
            app.activity.set_terminal_monitor("t_shell", False)
    finally:
        app.window.destroy()


if __name__ == "__main__":
    main()
