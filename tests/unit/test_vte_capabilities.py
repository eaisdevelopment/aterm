"""What this VTE does with the clipboard, pinned as a test (SEC-13).

The mouse decision rests on two measured facts rather than on preference:

* tmux's ``set-clipboard`` is ``external``, so a copy-mode selection would have
  to reach the system clipboard through OSC 52;
* this VTE does not act on OSC 52, so that route does not exist, and with
  mouse mode on a drag would leave VTE with no selection while Ctrl+C would
  send 0x03 to the agent.

The first fact is asserted here so a future VTE that starts honouring OSC 52
turns this red and invites the mouse question again. Reading the clipboard is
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
        "this VTE acted on OSC 52: the mouse/clipboard decision must be revisited "
        "before enabling mouse mode"
    )


def test_tmux_mouse_mode_stays_off_while_the_copy_path_is_unproven():
    """The documented consequence of the OSC 52 finding, kept where it can fail."""
    options = dict(ERGONOMIC_OPTIONS)
    # The value, not the presence: an explicit ("mouse", "off") entry is the same
    # decision and must not fail this guard (SEC-13 audit).
    assert options.get("mouse", "off") != "on", (
        "enabling tmux mouse mode needs the clipboard path proven first: with it on, "
        "tmux takes the drag, VTE keeps no selection, and Ctrl+C interrupts instead "
        "of copying (see the OSC 52 test above)"
    )
