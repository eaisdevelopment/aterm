"""Supplement the clipboard acceptance rows with a real VTE and tmux pane."""

from __future__ import annotations

import os
import signal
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
from tests.pointer_input import NativePointer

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


@pytest.mark.parametrize("server_mouse", [False, True], ids=["tmux-mouse-off", "tmux-mouse-on"])
def test_clipboard_shortcuts_with_a_real_vte_and_tmux_pane(live_server, tmp_path, server_mouse):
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
        ("set-option", "-g", "mouse", "on" if server_mouse else "off"),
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


_MOUSE_RECORDER = r'''
import os, subprocess, sys, tty
from pathlib import Path
tty.setraw(0)
trace = Path(sys.argv[1])
trace.write_bytes(b"")
os.write(1, b"abcdefghijklmnopqrstuvwxyz\r\nMouse clipboard recorder\r\n")
child = subprocess.Popen([sys.executable, "-c",
    "import os,signal; os.write(1,b'\\x1b[?1000h\\x1b[?1002h\\x1b[?1003h\\x1b[?1006hMOUSE ARMED'); signal.pause()"])
Path(sys.argv[2]).write_text(str(child.pid))
try:
    with trace.open("ab", buffering=0) as output:
        while data := os.read(0, 4096):
            output.write(data)
finally:
    if child.poll() is None:
        child.terminate()
    child.wait()
'''


@pytest.mark.parametrize("server_mouse", [False, True], ids=["tmux-mouse-off", "tmux-mouse-on"])
def test_mouse_clipboard_survives_child_crash_and_same_pane_reconnect(live_server, tmp_path, server_mouse):
    """Native pointer/keys, real input bytes, abnormal exit and retained pane."""
    trace, child_file = tmp_path / "input", tmp_path / "mouse-child"
    terminal = Terminal("t_mouse_clipboard", "Mouse clipboard")
    project = Project("p_mouse_clipboard", "Mouse clipboard", str(tmp_path))
    name = terminal.session_name
    result = live_server.run("new-session", "-d", "-s", name,
                             sys.executable, "-c", _MOUSE_RECORDER,
                             str(trace), str(child_file))
    assert result.returncode == 0, result.stderr
    assert live_server.run("set-option", "-g", "status", "off").returncode == 0
    assert live_server.run("set-option", "-g", "mouse", "on" if server_mouse else "off").returncode == 0
    identity_format = "#{session_id}|#{pane_id}|#{pane_pid}"
    def value(fmt):
        result = live_server.run("list-panes", "-t", "=" + name, "-F", fmt)
        assert result.returncode == 0, result.stderr
        return result.stdout.strip()
    original = value(identity_format)
    windows, tabs = [], []
    def attach():
        window = Gtk.Window()
        window.set_decorated(False)
        if Gdk.Display.get_default().__gtype__.name == "GdkWaylandDisplay":
            window.fullscreen()
        window.set_default_size(600, 300)
        tab = TerminalTab(project, terminal, live_server.tmux)
        windows.append(window)
        tabs.append(tab)
        window.add(tab.widget)
        window.show_all()
        tab.attach()
        vte = tab._vte
        assert _until(lambda: tab._attached and "MOUSE ARMED" in
                      vte.get_text_format(Vte.Format.TEXT))
        if Gdk.Display.get_default().__gtype__.name == "GdkWaylandDisplay":
            assert _until(lambda: window.get_window().get_state() & Gdk.WindowState.FULLSCREEN)
        tab.grab_focus()
        assert _until(vte.is_focus)
        return window, tab
    board = clipboard()
    pointer = None
    try:
        window, tab = attach()
        assert _until(lambda: child_file.exists() and value("#{mouse_any_flag}") == "1")
        for phase in ("live-child", "abnormal-child-exit", "reattached"):
            if phase == "abnormal-child-exit":
                child_pid = int(child_file.read_text())
                pane_pid = int(original.rsplit("|", 1)[1])
                status = Path(f"/proc/{child_pid}/status").read_text()
                assert f"PPid:\t{pane_pid}\n" in status
                os.kill(child_pid, signal.SIGKILL)
                assert _until(lambda: "State:\tZ" in Path(f"/proc/{child_pid}/status").read_text())
            elif phase == "reattached":
                tab.destroy()
                window.destroy()
                window, tab = attach()
            assert value(identity_format) == original
            assert value("#{mouse_any_flag}") == "1", phase
            vte = tab._vte
            pointer = NativePointer(window, vte)
            width, height = vte.get_char_width(), vte.get_char_height()
            motion = []
            handler = vte.connect("motion-notify-event", lambda *_: motion.append(True) or False)
            pointer.move(2 * width, height / 2)
            assert _until(lambda: motion)
            # The all-motion hover is deliberately outside the clipboard gesture.
            assert _until(lambda: trace.read_bytes().endswith(b"M"))
            before = trace.read_bytes()
            board.set_text("KEEP REGULAR CLIPBOARD", -1)
            pointer.button(1, True)
            assert _until(lambda: vte.is_focus())
            pointer.move(9 * width, height / 2)
            pointer.button(1, False)
            assert _until(vte.get_has_selection), phase
            assert board.wait_for_text() == "KEEP REGULAR CLIPBOARD"
            _press(window, "ctrl+c")
            assert _until(lambda: board.wait_for_text() == "abcdefghijklmnopqrstuvwxyz"[2:9]), (
                phase, board.wait_for_text(), vte.get_text_format(Vte.Format.TEXT),
            )
            assert trace.read_bytes() == before, phase
            paste = "café\nsecond line"
            board.set_text(paste, -1)
            _press(window, "ctrl+v")
            # Native VTE converts pasted line feeds to terminal carriage returns.
            # There is no trailing line break, so no extra Enter is permitted.
            pasted_bytes = paste.encode().replace(b"\n", b"\r")
            assert _until(lambda: trace.read_bytes() == before + pasted_bytes), phase
            vte.unselect_all()
            _press(window, "ctrl+c")
            expected = before + pasted_bytes + b"\x03"
            assert _until(lambda: trace.read_bytes() == expected), phase
            assert not _until(lambda: trace.read_bytes() != expected, timeout=0.2)
            vte.disconnect(handler)
            # These are separate drags, not a double-click gesture at the same
            # cell across lifecycle phases.
            click_time = Gtk.Settings.get_default().get_property("gtk-double-click-time")
            _until(lambda: False, timeout=click_time / 1000 + 0.05)
    finally:
        if pointer is not None:
            pointer.button(1, False)
            pointer.button(3, False)
        board.clear()
        for tab in tabs:
            tab.destroy()
        for window in windows:
            window.destroy()
