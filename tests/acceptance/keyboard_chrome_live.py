"""Check native popup bindings and focused terminal input in the real app."""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

from activity_dashboard_live import check, key, until
from isolation import require_isolated_environment

from aterm.app import create_application
from aterm.config import resolve_config_path, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.tmux import create_session_argv, kill_session_argv, resolve_tmux_path
from gi.repository import Gtk


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", required=True)
    args = parser.parse_args()
    require_isolated_environment(__file__)
    backend = os.environ["GDK_BACKEND"]
    keyboard = shlex.split(args.keys)
    tmux = resolve_tmux_path()
    check("tmux.available", tmux is not None)

    with tempfile.TemporaryDirectory(prefix="aterm-ux14-") as directory:
        root = Path(directory)
        path = root / "notes.txt"
        path.write_text("Keyboard menu fixture\n", encoding="utf-8")
        terminal = Terminal("t_keys", "Terminal")
        project = Project("p_keys", "Project", directory, [terminal])
        group = Group("g_keys", "Group", [project])
        save_config(resolve_config_path(), AppState([group]))

        record = root / "input"
        ready = root / "ready"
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
            check("application.mapped", until(window.get_mapped))
            try:
                exercise(app, window, project, terminal, path, record, ready, backend, keyboard)
            finally:
                window.destroy()
        finally:
            subprocess.run(kill_session_argv(tmux, terminal.session_name),
                           capture_output=True, timeout=5)


def exercise(app, window, project, terminal, path, record, ready, backend, keyboard):
    view = app.navigator.view
    app.navigator.select_project(project.id)
    check("fixture.attached", until(lambda:
        ready.is_file()
        and (tab := app.workspace.tab_for(project.id, terminal.id)) is not None
        and tab._attached
    ))
    app.viewers.open_file(str(path))
    check("fixture.viewer", until(
        lambda: app.workspace.tab_for_viewer(project.id, str(path)) is not None
    ))

    def show_key_menu(widget, attach, chord):
        widget.grab_focus()
        check("menu.focus", until(lambda: window.get_focus() is widget))
        key(window, chord, backend, keyboard)

        def mapped_menu():
            return next((menu for menu in Gtk.Menu.get_for_attach_widget(attach) or ()
                         if menu.get_mapped()), None)

        check("menu.opens", until(mapped_menu), chord=chord)
        return mapped_menu()

    row_popups = []
    widget_popups = []
    popup_at_rect = Gtk.Menu.popup_at_rect
    popup_at_widget = Gtk.Menu.popup_at_widget

    def track_rect(menu, parent, rectangle, rect_anchor, menu_anchor, event):
        row_popups.append((parent, rectangle.y, rectangle.height))
        popup_at_rect(menu, parent, rectangle, rect_anchor, menu_anchor, event)

    def track_widget(menu, widget, widget_anchor, menu_anchor, event):
        widget_popups.append(widget)
        popup_at_widget(menu, widget, widget_anchor, menu_anchor, event)

    Gtk.Menu.popup_at_rect = track_rect
    Gtk.Menu.popup_at_widget = track_widget
    try:
        for row, chord, label, explanation in (
            ("0", "Shift+F10", "Delete Group", "Move or remove its projects first."),
            ("0:0", "Menu", "Remove Project", "Close its terminal tabs first."),
        ):
            tree_path = Gtk.TreePath.new_from_string(row)
            view.set_cursor(tree_path)
            rectangle = view.get_background_area(tree_path, None)
            menu = show_key_menu(view, view, chord)
            check("navigator.menu.row-anchor", row_popups[-1] == (
                view.get_bin_window(), rectangle.y, rectangle.height,
            ), row=row)
            item = next(child for child in menu.get_children()
                        if child.get_label() == f"{label} · {explanation}")
            check("navigator.menu.disabled-reason", not item.get_sensitive()
                  and item.get_tooltip_text() == explanation, action=label)
            menu.popdown()
        check("navigator.selection-preserved", app.state.selected_project_id == project.id)

        book = app.workspace.notebook_for(project.id)
        tab_label = book.get_tab_label(book.get_nth_page(book.get_current_page()))
        for chord in ("Shift+F10", "Menu"):
            menu = show_key_menu(book, window, chord)
            check("viewer.menu.tab-anchor", widget_popups[-1] is tab_label)
            check("viewer.menu.actions", any(
                item.get_label() == "Copy Absolute Path" for item in menu.get_children()
            ))
            menu.popdown()

        next_path = path.with_name("other.txt")
        next_path.write_text("Second file\n", encoding="utf-8")
        app.viewers.open_file(str(next_path))
        check("viewer.second-tab", until(
            lambda: app.workspace.tab_for_viewer(project.id, str(next_path)) is not None
        ))
        book.grab_focus()
        check("viewer.tab-focus", until(lambda: window.get_focus() is book))
        key(window, "Left", backend, keyboard)
        check("viewer.keyboard-tab-switch", until(
            lambda: book.get_tab_label(book.get_nth_page(book.get_current_page())) is tab_label
        ))
        menu = show_key_menu(book, window, "Shift+F10")
        check("viewer.menu.switched-tab-anchor", widget_popups[-1] is tab_label)
        menu.popdown()

        check("terminal.selected", app.workspace.show_terminal(project.id, terminal.id))
        tab = app.workspace.tab_for(project.id, terminal.id)
        tab.grab_focus()
        check("terminal.focus", until(lambda: window.get_focus() is tab._vte))
        offset = len(record.read_bytes())
        key(window, "Shift+F10", backend, keyboard)
        clipboard_menu = tab._clipboard.menu
        check("terminal.clipboard-popup", until(clipboard_menu.get_mapped))
        check("terminal.no-app-popup", len(row_popups) == 2 and len(widget_popups) == 3)
        check("terminal.clipboard-no-input", record.read_bytes()[offset:] == b"")
        clipboard_menu.popdown()
        key(window, "F10", backend, keyboard)
        expected = b"\x1b[21~"
        check("terminal.f10", until(lambda: len(record.read_bytes()) >= offset + len(expected))
              and record.read_bytes()[offset:] == expected, bytes=record.read_bytes()[offset:].hex())
    finally:
        Gtk.Menu.popup_at_rect = popup_at_rect
        Gtk.Menu.popup_at_widget = popup_at_widget


if __name__ == "__main__":
    main()
