"""Exercise ordinary pointer selection through the real VTE class handler."""

from __future__ import annotations

import os
import re

import gi
import pytest

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk

from display_marker import needs_display
from aterm.model import Project, Terminal
from aterm.terminal import TerminalTab, Vte
from aterm.ui_style import ChromeStyle
from tests.pointer_input import NativePointer
from tests.waiting import iterate_gtk, wait_until

pytestmark = [needs_display, pytest.mark.skipif(
    not os.environ.get("ATERM_TEST_CLIPBOARD_KEYS"),
    reason="requires the isolated CI clipboard and native input fixtures",
)]


def until(predicate):
    return wait_until(predicate, timeout=3, iterate=iterate_gtk)


@pytest.mark.parametrize("mouse", [False, True], ids=["plain", "child-mouse"])
def test_plain_drag_keeps_native_selection_and_right_click_menu(tmp_path, mouse):
    """Use native pointer events on the tested display, not GTK event synthesis."""
    window = Gtk.Window()
    window.set_decorated(False)
    if Gdk.Display.get_default().__gtype__.name == "GdkWaylandDisplay":
        window.fullscreen()
    window.set_default_size(600, 300)
    tab = TerminalTab(
        Project("p_mouse", "Mouse", str(tmp_path)),
        Terminal("t_mouse", "Mouse"), "/usr/bin/tmux",
    )
    tab._create_vte()
    vte = tab._vte
    window.add(tab.widget)
    window.show_all()
    tab.show_terminal()
    chrome = ChromeStyle(window)
    assert vte not in chrome._widgets, "terminal content entered chrome styling"
    pointer = None
    try:
        assert until(vte.get_mapped)
        if Gdk.Display.get_default().__gtype__.name == "GdkWaylandDisplay":
            assert until(lambda: window.get_window().get_state() & Gdk.WindowState.FULLSCREEN)
        vte.feed(b"abcdefghijklmnopqrstuvwxyz\r\nSECOND LINE\r\n")
        if mouse:
            vte.feed(b"\x1b[?1000h\x1b[?1002h\x1b[?1003h\x1b[?1006h")
        assert until(lambda: "abcdefghijklmnopqrstuvwxyz" in vte.get_text_format(Vte.Format.TEXT))
        width, height = vte.get_char_width(), vte.get_char_height()
        pointer = NativePointer(window, vte)
        events = []
        for name in ("button-press-event", "motion-notify-event", "button-release-event"):
            vte.connect(name, lambda _vte, e: events.append(e.type) or False)
        def event(kind, x, y, button=1):
            start = len(events)
            pointer.move(x, y)
            if kind != Gdk.EventType.MOTION_NOTIFY:
                pointer.button(button, kind == Gdk.EventType.BUTTON_PRESS)
            assert until(lambda: any(e == kind for e in events[start:])), (
                kind, events[start:], window.get_size(), window.get_position(),
            )
        def drag(start, end):
            event(Gdk.EventType.BUTTON_PRESS, start * width, height / 2)
            event(Gdk.EventType.MOTION_NOTIFY, end * width, height / 2)
            event(Gdk.EventType.BUTTON_RELEASE, end * width, height / 2)
            assert until(vte.get_has_selection), "plain drag did not select text"
        board = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        board.set_text("KEEP CLIPBOARD", -1)
        drag(2, 9)
        assert board.wait_for_text() == "KEEP CLIPBOARD", "selection auto-copied"
        assert tab.copy_selection()
        selected = board.wait_for_text()
        assert selected == "abcdefghijklmnopqrstuvwxyz"[2:9], repr(selected)
        # A second ordinary drag must replace, not Shift-extend, the selection.
        drag(12, 19)
        assert tab.copy_selection()
        assert board.wait_for_text() == "abcdefghijklmnopqrstuvwxyz"[12:19]
        # Word/line selection still uses VTE's native multi-click handling.
        for _ in range(2):
            event(Gdk.EventType.BUTTON_PRESS, 5 * width, height / 2)
            event(Gdk.EventType.BUTTON_RELEASE, 5 * width, height / 2)
        assert until(vte.get_has_selection)
        assert board.wait_for_text() == "abcdefghijklmnopqrstuvwxyz"[12:19]
        assert tab.copy_selection()
        assert board.wait_for_text() == "abcdefghijklmnopqrstuvwxyz"
        event(Gdk.EventType.BUTTON_PRESS, 5 * width, height / 2)
        event(Gdk.EventType.BUTTON_RELEASE, 5 * width, height / 2)
        assert tab.copy_selection()
        assert board.wait_for_text() == "abcdefghijklmnopqrstuvwxyz\n"
        commits = []
        vte.connect("commit", lambda _vte, data, _size: commits.append(data))
        event(Gdk.EventType.BUTTON_PRESS, 15 * width, height / 2, button=3)
        assert until(tab._clipboard.menu.get_mapped), "right-click did not open Copy/Paste"
        assert [i.get_label() for i in tab._clipboard.menu.get_children()] == ["Copy", "Paste"]
        # A menu can consume the original release or close before it reaches
        # VTE. Neither a late release nor later motion may report a right drag
        # to tmux and open its menu, which would consume the next Ctrl+C.
        tab._clipboard.menu.popdown()
        assert until(lambda: not tab._clipboard.menu.get_mapped())
        event(Gdk.EventType.BUTTON_RELEASE, 15 * width, height / 2, button=3)
        event(Gdk.EventType.MOTION_NOTIFY, 20 * width, height / 2)
        reports = [int(match[1]) for data in commits
                   if (match := re.match(r"\x1b\[<(\d+);", data))]
        assert all(button & 3 != 2 for button in reports), commits
        if mouse:
            assert 35 in reports, "ordinary all-motion hover stopped reaching the child"
    finally:
        if pointer is not None:
            pointer.button(1, False)
            pointer.button(3, False)
        tab.destroy()
        window.destroy()
