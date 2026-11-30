"""Writing to the system clipboard.

Only ever writes. Reading the clipboard can block waiting for another owner,
which this project forbids on the main thread.
"""

from __future__ import annotations

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402


def clipboard():
    """The CLIPBOARD selection, acquired lazily so import stays display-free."""
    return Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)


def copy_text(text: str) -> None:
    """Put ``text`` on the system clipboard."""
    board = clipboard()
    board.set_text(text, -1)
    try:
        # Keeps the content available after ATerm exits, on X11.
        board.store()
    except Exception:  # noqa: BLE001 - storing is a best effort
        pass
