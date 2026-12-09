"""Exercise live viewer saving and reload on an isolated ATerm display.

Run under the private display, D-Bus, XDG and tmux environment from the
acceptance README. Pass `--keys xdotool` for X11 or `--keys wtype`
for native Wayland, with the same focus and injection rules as the
activity dashboard fixture.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import tempfile
import tty


APPENDED_LINE = "appended from terminal é\n"


def write_from_terminal(target: Path) -> None:
    tty.setraw(0)
    def read_fixture_byte() -> bytes:
        data = os.read(0, 1)
        with target.with_suffix(".pty-input").open("ab") as trace:
            trace.write(data)
        return data

    os.write(1, b"Press w to write the test file\r\n")
    for mode, text in (
        ("w", "from terminal\n"),
        ("w", "after replacement\n"),
        ("a", APPENDED_LINE),
    ):
        while (data := read_fixture_byte()) != b"w":
            if not data:
                return
        with target.open(mode, encoding="utf-8") as stream:
            stream.write(text)
    while read_fixture_byte():
        pass


def main() -> None:
    from activity_dashboard_live import check, key, until
    from isolation import require_isolated_environment

    from aterm.app import create_application
    from aterm.config import resolve_config_path, save_config
    from aterm.model import AppState, Group, Project, Terminal
    from aterm.tmux import create_session_argv, kill_session_argv, resolve_tmux_path
    from aterm.watchcap import can_watch
    from gi.repository import Gdk, GLib, Gtk, Vte

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", required=True)
    options = parser.parse_args()
    require_isolated_environment(__file__)
    backend = os.environ["GDK_BACKEND"]
    keyboard = shlex.split(options.keys)
    tmux = resolve_tmux_path()
    check("fixture.tmux", tmux is not None)

    with tempfile.TemporaryDirectory(prefix="aterm-viewer-reload-") as temporary:
        root = Path(temporary)
        target = root / "notes.txt"
        target.write_text("original\n", encoding="utf-8")
        target.chmod(0o640)
        path = str(target)
        available, reason = can_watch(str(root))
        check("QLT-53", available, reason=reason)

        terminal = Terminal("t_reload", "File writer")
        project = Project("p_reload", "Viewer acceptance", str(root), [terminal])
        save_config(resolve_config_path(), AppState([Group("g_reload", "Acceptance", [project])]))
        subprocess.run(
            [*create_session_argv(tmux, terminal.session_name, str(root)),
             sys.executable, str(Path(__file__).resolve()), "--producer", path],
            check=True, timeout=5,
        )
        try:
            app = create_application(tmux)
            check("application.private", app.register(None) and not app.get_is_remote())
            app.do_activate()
            window = app.window
            check("application.mapped", window is not None and window.get_mapped())
            try:
                app.navigator.select_project(project.id)

                def tab():
                    return app.workspace.tab_for(project.id, terminal.id)

                check("fixture.terminal", until(
                    lambda: tab() is not None and tab()._attached and
                    "Press w" in (tab()._vte.get_text_format(Vte.Format.TEXT) or "")
                ))

                def pane_identity() -> str:
                    return subprocess.check_output(
                        [tmux, "-L", "aterm", "display-message", "-p", "-t",
                         f"={terminal.session_name}:", "#{pane_id}:#{pane_pid}"],
                        text=True, timeout=5,
                    ).strip()

                original_pane = pane_identity()
                terminal_commits = []
                input_trace = []
                write_number = 0

                def input_state(kind: str, **details) -> None:
                    focus = window.get_focus()
                    input_trace.append({
                        "kind": kind, "write": write_number,
                        "focus": type(focus).__name__ if focus is not None else None,
                        "terminal_focused": focus is tab()._vte,
                        "terminal_has_focus": tab()._vte.has_focus(),
                        "terminal_mapped": tab()._vte.get_mapped(),
                        "window_active": window.is_active(), **details,
                    })

                def input_event(_widget, event) -> bool:
                    input_state(str(event.type), key=Gdk.keyval_name(event.keyval),
                                modifiers=int(event.state))
                    return False

                window.connect("set-focus", lambda *_args: input_state("set-focus"))
                window.connect("key-press-event", input_event)
                window.connect("key-release-event", input_event)
                tab()._vte.connect("key-press-event", input_event)
                tab()._vte.connect("key-release-event", input_event)
                tab()._vte.connect("commit", lambda _widget, text, _size:
                                   terminal_commits.append(list(text.encode("utf-8"))))
                app.viewers.open_file(path)
                check("viewer.opened", until(lambda: app.workspace.tab_for_viewer(project.id, path) is not None))
                viewer = app.workspace.tab_for_viewer(project.id, path)
                check("viewer.initial", viewer.text() == "original\n"
                      and not viewer.watch_warning.get_text(),
                      warning=viewer.watch_warning.get_text())

                buffer = viewer.text_view.get_buffer()
                buffer.place_cursor(buffer.get_end_iter())
                viewer.text_view.grab_focus()
                check("viewer.focus", until(lambda: window.get_focus() is viewer.text_view))
                key(window, "s", backend, keyboard)
                check("E8.edited", until(lambda: viewer.text() == "original\ns" and viewer.is_dirty()))
                key(window, "ctrl+s", backend, keyboard)
                check("E8.saved", until(lambda: target.read_text() == "original\ns" and not viewer.is_dirty()))
                check("E8.mode-preserved", stat.S_IMODE(target.stat().st_mode) == 0o640)
                check("undo.before-reload", viewer.undo() and viewer.text() == "original\n"
                      and viewer.redo() and viewer.text() == "original\ns" and not viewer.is_dirty())

                def write_in_pane() -> None:
                    nonlocal write_number
                    write_number += 1
                    input_state("before-show-terminal")
                    check("fixture.show-terminal", app.workspace.show_terminal(project.id, terminal.id))
                    tab().grab_focus()
                    check("fixture.terminal-focused", until(lambda: window.get_focus() is tab()._vte))
                    input_state("before-native-key")
                    key(window, "w", backend, keyboard)
                    input_state("after-native-injector")

                write_in_pane()
                check("E3", until(lambda: viewer.text() == "from terminal\n" and not viewer.is_dirty()))
                check("Undo after reload", not viewer.undo() and not viewer.redo()
                      and viewer.text() == "from terminal\n")
                replacement = root / "replacement.txt"
                replacement.write_text("atomic replacement\n", encoding="utf-8")
                os.replace(replacement, target)
                check("E4.replacement", until(lambda: viewer.text() == "atomic replacement\n"))
                write_in_pane()
                check("E4.subsequent-change", until(lambda: viewer.text() == "after replacement\n"))

                app.workspace.show_viewer(project.id, path)
                viewer.text_view.grab_focus()
                check("save-safety.focus", until(lambda: window.get_focus() is viewer.text_view))
                buffer.place_cursor(buffer.get_end_iter())
                key(window, "s", backend, keyboard)
                check("save-safety.dirty-buffer", until(
                    lambda: viewer.text() == "after replacement\ns" and viewer.is_dirty()
                ))

                def check_save_refusal(name: str, expected: str) -> None:
                    messages = []

                    def dismiss():
                        for candidate in Gtk.Window.list_toplevels():
                            if isinstance(candidate, Gtk.MessageDialog) and candidate.get_mapped():
                                messages.append(candidate.props.secondary_text)
                                candidate.response(Gtk.ResponseType.CLOSE)
                                return GLib.SOURCE_REMOVE
                        return GLib.SOURCE_CONTINUE

                    watch = GLib.timeout_add(15, dismiss)
                    try:
                        key(window, "ctrl+s", backend, keyboard)
                        check(name, until(lambda: bool(messages)) and expected in messages[0],
                              messages=messages)
                        check(name + ".preserved", viewer.is_dirty()
                              and viewer.text() == "after replacement\ns"
                              and target.read_text() == "after replacement\n")
                    finally:
                        if not messages:
                            GLib.source_remove(watch)

                linked = root / "linked.txt"
                os.link(target, linked)
                try:
                    check_save_refusal("save-safety.hard-link", "2 hard links")
                    check("save-safety.link-data", linked.read_bytes() == target.read_bytes()
                          and target.stat().st_ino == linked.stat().st_ino)
                finally:
                    linked.unlink()

                original_mode = stat.S_IMODE(root.stat().st_mode)
                root.chmod(0o500)
                try:
                    check_save_refusal("save-safety.directory-permissions", f"{root} is not writable")
                finally:
                    root.chmod(original_mode)
                check("save-safety.undo-edit", viewer.undo() and not viewer.is_dirty())

                changes = []
                buffer.connect(
                    "insert-text", lambda _buffer, _where, text, _size: changes.append(text)
                )
                buffer.connect("delete-range", lambda *_args: changes.append("deleted text"))
                write_in_pane()
                appended = until(
                    lambda: viewer.text() == "after replacement\n" + APPENDED_LINE
                )
                # Distinguish a missing foreground key/write from a monitor
                # failure. These are fixed synthetic fixture contents only.
                check("append.producer-wrote", target.read_text() == "after replacement\n" + APPENDED_LINE,
                      disk_text=target.read_text(), buffer_text=viewer.text(),
                      dirty=viewer.is_dirty(), reload_count=viewer.reload_count,
                      read_pending=viewer._read_future is not None,
                      conflict_pending=viewer.conflict_pending,
                      terminal_focused=window.get_focus() is tab()._vte,
                      window_active=window.is_active(), terminal_commits=terminal_commits,
                      input_trace=input_trace,
                      producer_input=list(target.with_suffix(".pty-input").read_bytes()))
                check("append.live-monitor", appended)
                check("append.tail-only", changes == [APPENDED_LINE] and not viewer.is_dirty())
                check("append.history-cleared", not viewer.undo() and not viewer.redo())

                monitor = viewer._monitor
                reloads = viewer.reload_count
                check("E5.closed", app.viewers.close(project, path))
                target.write_text("viewer closed\n", encoding="utf-8")
                check("E5.watch-released", monitor is not None and monitor.is_cancelled()
                      and not until(lambda: viewer.reload_count != reloads, duration=0.3)
                      and app.workspace.tab_for_viewer(project.id, path) is None)
                check("fixture.same-pane", pane_identity() == original_pane)
            finally:
                window.destroy()
        finally:
            subprocess.run(kill_session_argv(tmux, terminal.session_name), capture_output=True, timeout=5)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--producer":
        write_from_terminal(Path(sys.argv[2]))
    else:
        main()
