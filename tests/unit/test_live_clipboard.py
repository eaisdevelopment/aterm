"""Supplement the clipboard acceptance rows with a real VTE and tmux pane."""

from __future__ import annotations

import os
import struct
import subprocess
import sys
from pathlib import Path

import gi
import pytest

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk

from display_marker import needs_display

from aterm.clipboard import clipboard
from aterm.model import Project, Terminal
from aterm.terminal import TerminalTab, Vte
from tests.waiting import iterate_gtk, wait_until

pytestmark = [
    needs_display,
    pytest.mark.skipif(
        not os.environ.get("ATERM_TEST_CLIPBOARD_KEYS"),
        reason="needs the isolated CI clipboard and keyboard fixtures",
    ),
]

_RECORDER = """
import os, sys, tty

tty.setraw(0)
with open(sys.argv[1], "wb", buffering=0) as trace:
    os.write(1, b"ATerm selection")
    while data := os.read(0, 4096):
        trace.write(data)
"""

# Linux evdev codes used by Weston's private virtual keyboard.
_KEY_CODES = {"ctrl": 29, "shift": 42, "c": 46, "v": 47}


def _press(window: Gtk.Window, chord: str) -> None:
    if os.environ["ATERM_TEST_CLIPBOARD_KEYS"] == "x11":
        gi.require_version("GdkX11", "3.0")
        from gi.repository import GdkX11

        xid = str(GdkX11.X11Window.get_xid(window.get_window()))
        subprocess.run(
            ["xdotool", "windowfocus", "--sync", xid, "key", chord],
            check=True, timeout=5,
        )
        return

    assert os.environ["ATERM_TEST_CLIPBOARD_KEYS"] == "wayland"
    fifo = Path(os.environ["ATERM_WESTON_KEY_FIFO"])
    assert fifo.is_fifo() and fifo.parent == Path(os.environ["XDG_RUNTIME_DIR"])
    codes = [_KEY_CODES[key] for key in chord.split("+")]
    events = [code * 2 + 1 for code in codes] + [code * 2 for code in reversed(codes)]
    fd = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
    try:
        payload = struct.pack(f"={len(events)}I", *events)
        assert os.write(fd, payload) == len(payload)
    finally:
        os.close(fd)


def _until(predicate, timeout: float = 5.0) -> bool:
    return wait_until(predicate, timeout=timeout, iterate=iterate_gtk)


def test_clipboard_shortcuts_with_a_real_vte_and_tmux_pane(live_server, tmp_path):
    display = Gdk.Display.get_default()
    assert display is not None
    assert display.__gtype__.name == {
        "x11": "GdkX11Display",
        "wayland": "GdkWaylandDisplay",
    }[os.environ["ATERM_TEST_CLIPBOARD_KEYS"]]

    trace = tmp_path / "input"
    terminal = Terminal("t_clipboard", "Clipboard")
    project = Project("p_clipboard", "Clipboard", str(tmp_path))
    name = terminal.session_name
    for args in (
        ("new-session", "-d", "-s", name, sys.executable, "-c", _RECORDER, str(trace)),
        ("set-option", "-g", "status", "off"),
    ):
        result = live_server.run(*args)
        assert result.returncode == 0, result.stderr

    window = Gtk.Window()
    window.set_default_size(560, 320)
    tab = TerminalTab(project, terminal, live_server.tmux)
    window.add(tab.widget)
    window.show_all()
    board = clipboard()
    try:
        tab.attach()
        vte = tab._vte
        assert _until(lambda: trace.exists() and "ATerm selection" in (
            vte.get_text_format(Vte.Format.TEXT) or ""
        )), (tab.state(), vte.get_text_format(Vte.Format.TEXT))
        tab.grab_focus()
        assert _until(vte.is_focus)

        _press(window, "ctrl+c")
        assert _until(lambda: trace.read_bytes() == b"\x03")

        board.set_text("clipboard sentinel", -1)
        vte.select_all()
        assert vte.get_has_selection()
        _press(window, "ctrl+shift+c")
        assert _until(lambda: trace.read_bytes() == b"\x03\x03")
        assert board.wait_for_text() == "clipboard sentinel"

        vte.select_all()
        _press(window, "ctrl+c")
        assert _until(lambda: (board.wait_for_text() or "").strip() == "ATerm selection")
        assert trace.read_bytes() == b"\x03\x03"

        paste = "paste café"
        board.set_text(paste, -1)
        _press(window, "ctrl+v")
        expected = b"\x03\x03" + paste.encode()
        assert _until(lambda: trace.read_bytes() == expected)
        assert not _until(lambda: trace.read_bytes() != expected, timeout=0.2)
    finally:
        board.clear()
        tab.destroy()
        window.destroy()
