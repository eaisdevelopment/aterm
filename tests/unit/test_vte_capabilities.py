"""What this VTE does with the clipboard, pinned as a test (SEC-13).

This VTE does not act on OSC 52. ClipboardTerminal now protects native VTE
selection and Copy/Paste under mouse reporting, so enabling program-wheel
input no longer depends on a tmux-buffer/OSC 52 bridge. Keep the OSC 52 finding
pinned so an emulator upgrade cannot silently change clipboard policy.
Reading the clipboard is
deliberately gated: the probe writes a sentinel, and only runs when
``ATERM_CLIPBOARD_PROBE`` is set (CI runs it under a throwaway Xvfb display).
"""

from __future__ import annotations

import base64
import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gdk, GLib, Gtk, Vte

from display_marker import needs_display

from aterm.tmux import ERGONOMIC_OPTIONS


def _pump(milliseconds: int = 300) -> None:
    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


@needs_display
@pytest.mark.parametrize(
    "terminator",
    [b"\x07", b"\x1b\\"],
    ids=["BEL", "ST"],
)
@pytest.mark.skipif(
    not os.environ.get("ATERM_CLIPBOARD_PROBE"),
    reason="writes and reads the system clipboard; set ATERM_CLIPBOARD_PROBE=1 to run",
)
def test_this_vte_ignores_an_osc52_clipboard_set(terminator):
    # A realized window is required: without one this process does not own the
    # clipboard well enough to read its own sentinel back, and the assertion
    # below would fail for a reason that has nothing to do with VTE.
    window = Gtk.Window()
    terminal = Vte.Terminal()
    window.add(terminal)
    window.show_all()
    _pump(200)
    clipboard = None
    try:
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        sentinel = "aterm-probe-sentinel"
        clipboard.set_text(sentinel, -1)
        clipboard.store()
        _pump(200)
        assert clipboard.wait_for_text() == sentinel, "the sentinel did not stick"

        payload = base64.b64encode(b"aterm-probe-osc52").decode()
        # Both terminators the sequence allows: BEL, and ST (ESC backslash).
        terminal.feed(b"\x1b]52;c;" + payload.encode() + terminator)
        _pump(400)
        observed = clipboard.wait_for_text()
    finally:
        window.destroy()

    assert observed == sentinel, (
        "this VTE acted on OSC 52: revisit the explicit clipboard-write policy"
    )


def test_program_mouse_policy_uses_the_protected_native_clipboard_path():
    """Owner's 23 December policy relies on BL-D34, not an OSC 52 bridge."""
    assert dict(ERGONOMIC_OPTIONS).get("mouse") == "on"
