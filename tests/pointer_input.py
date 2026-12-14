"""Native input for isolated X11 or the private Weston clipboard fixture."""

from __future__ import annotations

import os
import struct
import subprocess
from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
from gi.repository import Gdk  # noqa: E402
from tests.waiting import iterate_gtk, wait_until  # noqa: E402


class NativePointer:
    def __init__(self, window, widget):
        self.window = window
        self.widget = widget
        self.pressed = set()
        self.backend = Gdk.Display.get_default().__gtype__.name
        if self.backend == "GdkX11Display":
            gi.require_version("GdkX11", "3.0")
            from gi.repository import GdkX11
            self.xid = str(GdkX11.X11Window.get_xid(window.get_window()))
            subprocess.run(["xdotool", "windowfocus", self.xid], check=True, timeout=3)
        else:
            assert self.backend == "GdkWaylandDisplay"
            self.fifo = Path(os.environ["ATERM_WESTON_POINTER_FIFO"])
            assert self.fifo.is_fifo() and self.fifo.parent == Path(os.environ["XDG_RUNTIME_DIR"])
        # Mapping/configure can precede the first rendered Wayland surface.
        # Do not press on a view which has not committed a frame to the compositor.
        clock = window.get_frame_clock()
        frame = clock.get_frame_counter()
        clock.begin_updating()
        try:
            assert wait_until(lambda: clock.get_frame_counter() >= frame + 2,
                              timeout=3, iterate=iterate_gtk)
        finally:
            clock.end_updating()
        Gdk.Display.get_default().sync()

    def _send(self, kind, a, b):
        fd = os.open(self.fifo, os.O_WRONLY | os.O_NONBLOCK)
        try:
            payload = struct.pack("=iii", kind, int(a), int(b))
            assert os.write(fd, payload) == len(payload)
        finally:
            os.close(fd)

    def move(self, x, y):
        dx, dy = self.widget.translate_coordinates(self.window, 0, 0)
        x, y = int(dx + x), int(dy + y)
        if self.backend == "GdkX11Display":
            subprocess.run(["xdotool", "mousemove", "--window", self.xid, str(x), str(y)],
                           check=True, timeout=3)
        else:
            self._send(0, x, y)

    def button(self, button, pressed):
        if pressed == (button in self.pressed):
            return
        if self.backend == "GdkX11Display":
            subprocess.run(["xdotool", "mousedown" if pressed else "mouseup", str(button)],
                           check=True, timeout=3)
        else:
            self._send(1, {1: 272, 2: 274, 3: 273}[button], int(pressed))
        if pressed:
            self.pressed.add(button)
        else:
            self.pressed.remove(button)
