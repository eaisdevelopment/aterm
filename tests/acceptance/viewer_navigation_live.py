"""Exercise viewer navigation and wrapping with real display keyboard input."""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from activity_dashboard_live import check, key, until
from isolation import require_isolated_environment, require_process_scope

from aterm.app import create_application
from aterm.config import resolve_config_path, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.tmux import create_session_argv, kill_session_argv, resolve_tmux_path
from gi.repository import Gdk, Gtk


def capture(directory: Path, name: str) -> None:
    deadline = time.monotonic() + .18
    check("viewer.screenshot-settled", until(lambda: time.monotonic() >= deadline))
    display = os.environ.get("AD_TEST_OUTER_DISPLAY", os.environ.get("DISPLAY"))
    filename = directory / f'{os.environ["GDK_BACKEND"]}-{name}.png'
    subprocess.run(["scrot", "--overwrite", str(filename)], check=True,
                   env=os.environ | {"DISPLAY": display}, timeout=5)


def exercise(app, project, terminal, files, record, ready, send, with_wrap, evidence):
    window = app.window
    path, readonly = files
    original = path.read_bytes()
    app.navigator.select_project(project.id)

    def panel():
        return app.workspace.tab_for_viewer(project.id, str(path))

    check("terminal.ready", until(lambda: ready.is_file()
          and (tab := app.workspace.tab_for(project.id, terminal.id)) is not None and tab._attached))
    terminal_tab = app.workspace.tab_for(project.id, terminal.id)
    app.viewers.open_file(str(path))
    check("viewer.open", until(lambda: panel() is not None))
    viewer = panel()
    view = viewer.text_view
    nav = viewer.navigation
    buffer = view.get_buffer()
    view.grab_focus()
    check("viewer.focus", until(lambda: window.get_focus() is view))

    prefix = "unsaved " + "word " * 180
    edit = prefix + "needle\n"
    buffer.insert(buffer.get_end_iter(), edit)
    buffer.place_cursor(buffer.get_start_iter())
    check("viewer.dirty", viewer.is_dirty())
    send("Ctrl+f")
    check("viewer.find-focus", until(lambda: nav.find_open() and window.get_focus() is nav.find_entry))
    for letter in "needle":
        send(letter)
    check("viewer.find-first", until(lambda: buffer.get_has_selection() and nav.position() == (1, 1)))
    send("Return")
    check("viewer.find-next", until(lambda: nav.position() == (3, len(prefix) + 1)))
    send("Shift+Ctrl+g")
    check("viewer.find-previous", until(lambda: nav.position() == (1, 1)))
    def visible_match():
        bounds = buffer.get_selection_bounds()
        if not bounds:
            return False
        match = view.get_iter_location(bounds[0])
        visible = view.get_visible_rect()
        return (visible.x <= match.x < visible.x + visible.width
                and visible.y <= match.y < visible.y + visible.height)

    # A previous scroll animation can finish after the caret has already moved.
    deadline = time.monotonic() + .35
    check("viewer.find-match-on-screen", until(lambda: time.monotonic() >= deadline and visible_match()))
    if evidence is not None:
        capture(evidence, "viewer-find")
    send("Escape")
    check("viewer.find-dismiss", until(lambda: not nav.find_open() and window.get_focus() is view))
    send("Ctrl+g")
    check("viewer.line-focus", until(lambda: nav.line_open() and window.get_focus() is nav.line_entry))
    send("9")
    send("Return")
    check("viewer.line-invalid", until(lambda: "outside" in nav.line_status.get_text()
          and nav.position() == (1, 1) and nav.line_open()))
    send("Ctrl+a")
    send("2")
    send("Return")
    check("viewer.line-jump", until(lambda: nav.position() == (2, 1) and window.get_focus() is view)
          and nav.position_label.get_text() == "Ln 2, Col 1")
    expected = original + edit.encode()
    check("viewer.navigation-keeps-edits", viewer.text().encode() == expected and viewer.is_dirty()
          and path.read_bytes() == original)

    if with_wrap:
        check("viewer.wrap-default", not viewer.wraps_lines())
        book = app.workspace.notebook_for(project.id)
        book.grab_focus()
        send("Shift+F10")

        def wrap_menu():
            return next((menu for menu in Gtk.Menu.get_for_attach_widget(window) or ()
                         if menu.get_mapped()), None)

        check("viewer.tab-menu", until(wrap_menu))
        menu = wrap_menu()
        wrap = next(item for item in menu.get_children() if item.get_label() == "Wrap Lines")
        check("viewer.wrap-option", isinstance(wrap, Gtk.CheckMenuItem) and not wrap.get_active())
        wrap.activate()
        menu.popdown()
        check("viewer.wrap-enabled", until(viewer.wraps_lines))

        def display_rows():
            cursor = buffer.get_start_iter()
            rows = 1
            while view.forward_display_line(cursor) and cursor.get_line() == 0:
                rows += 1
            return rows

        center = app.workspace_pane.get_parent()
        split = center.get_parent()
        # The right panel is capped at15% of the window. Widen the navigator
        # instead: this consumes viewer width without asking the sidebar to
        # violate that owner rule or sampling its transient pre-clamp width.
        check("viewer.wrap-split-target", isinstance(split, Gtk.Paned)
              and split.get_child2() is center)
        wide = view.get_allocated_width()
        check("viewer.wrap-first-line", until(lambda: display_rows() > 1))
        wide_rows = display_rows()
        split.set_position(split.get_position() + 210)
        check("viewer.wrap-reflow", until(lambda: view.get_allocated_width() < wide
              and display_rows() > wide_rows), wide=wide, wide_rows=wide_rows,
              narrow=view.get_allocated_width(), narrow_rows=display_rows())
        check("viewer.wrap-sidebar-cap", until(lambda: app.right_panel.get_mapped()
              and 0 < app.right_panel.get_allocated_width() <= window.get_allocated_width() * 15 // 100),
              sidebar=app.right_panel.get_allocated_width(), cap=window.get_allocated_width() * 15 // 100)
        check("viewer.wrap-logical-position", nav.position() == (2, 1)
              and buffer.get_line_count() == 4)
        viewer.set_show_line_numbers(True)
        check("viewer.wrap-logical-gutter", until(lambda: [row.widget.get_text() for row in viewer.gutter._labels[:3]]
              == ["1", "2", "3"]))
        if evidence is not None:
            capture(evidence, "viewer-wrap")
        view.grab_focus()
        send("Ctrl+a")
        check("viewer.wrap-select", until(lambda: buffer.get_has_selection()))
        send("Ctrl+c")
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        check("viewer.wrap-copy", until(lambda: clipboard.wait_for_text() == expected.decode()))

    view.grab_focus()
    send("Ctrl+s")
    check("viewer.save-original-bytes", until(lambda: path.read_bytes() == expected and not viewer.is_dirty()))
    appended = "line from disk é\n".encode()
    with path.open("ab") as stream:
        stream.write(appended)
    check("viewer.append-reload", until(lambda: viewer.text().encode() == expected + appended))
    if with_wrap:
        check("viewer.wrap-after-reload", viewer.wraps_lines())
        check("viewer.close-wrapped-file", app.viewers.close(project, str(path)))
        app.viewers.open_file(str(path))
        check("viewer.wrap-reset-on-reopen", until(lambda: panel() is not None and not panel().wraps_lines()))

    app.viewers.open_file(str(readonly))
    check("viewer.readonly-open", until(lambda: app.workspace.tab_for_viewer(project.id, str(readonly)) is not None))
    other = app.workspace.tab_for_viewer(project.id, str(readonly))
    check("viewer.readonly", not other.text_view.get_editable())
    other.text_view.grab_focus()
    send("Ctrl+f")
    check("viewer.readonly-find", until(lambda: other.navigation.find_open()
          and window.get_focus() is other.navigation.find_entry))
    for letter in "fixture":
        send(letter)
    check("viewer.readonly-match", until(lambda: other.navigation.position() == (1, 11)))
    send("Escape")
    check("viewer.readonly-dismiss", until(lambda: not other.navigation.find_open()
          and window.get_focus() is other.text_view))
    check("terminal.no-viewer-bytes", record.read_bytes() == b"")
    check("terminal.show", app.workspace.show_terminal(project.id, terminal.id))
    check("terminal.focus", until(lambda: window.get_focus() is terminal_tab._vte))
    send("Ctrl+f")
    send("Ctrl+g")
    check("terminal.ctrl-f-g", until(lambda: record.read_bytes() == b"\x06\x07"),
          bytes=record.read_bytes().hex())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", required=True)
    parser.add_argument("--with-wrap", action="store_true", help="Include the BL-D12 checks")
    parser.add_argument("--evidence", type=Path, help="Save screenshots from the private display")
    args = parser.parse_args()
    require_isolated_environment(__file__)
    require_process_scope()
    backend = os.environ["GDK_BACKEND"]
    keyboard = shlex.split(args.keys)
    if backend not in {"x11", "wayland"} or not keyboard:
        parser.error("set GDK_BACKEND to x11 or wayland and supply an input tool")
    tmux = resolve_tmux_path()
    check("tmux.available", tmux is not None)
    with tempfile.TemporaryDirectory(prefix="aterm-viewer-navigation-") as directory:
        root = Path(directory)
        path, readonly = root / "notes.txt", root / "read-only.txt"
        path.write_text("Needle élève " + "word " * 190 + "\nlast line\n", encoding="utf-8")
        readonly.write_text("read-only fixture\n" * 65_536, encoding="utf-8")
        terminal = Terminal("t_find", "Input recorder")
        project = Project("p_find", "Viewer probe", directory, [terminal])
        save_config(resolve_config_path(), AppState([Group("g_find", "Acceptance", [project])]))

        record, ready = root / "keys", root / "ready"
        recorder = Path(__file__).with_name("key_policy_live.py")
        subprocess.run(
            [*create_session_argv(tmux, terminal.session_name, directory),
             sys.executable, str(recorder), "--record", str(record), str(ready)],
            check=True, timeout=5,
        )
        try:
            app = create_application(tmux)
            check("application.private", app.register(None) and not app.get_is_remote())
            app.do_activate()
            window = app.window
            try:
                check("application.mapped", until(window.get_mapped))
                exercise(app, project, terminal, (path, readonly), record, ready,
                         lambda chord: key(window, chord, backend, keyboard), args.with_wrap,
                         args.evidence)
            finally:
                window.destroy()
        finally:
            subprocess.run(kill_session_argv(tmux, terminal.session_name), capture_output=True, timeout=5)


if __name__ == "__main__":
    main()
