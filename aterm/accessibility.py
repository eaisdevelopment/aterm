"""Send transient status messages through the GTK accessibility bridge."""

from __future__ import annotations

import gi

gi.require_version("Atk", "1.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Atk, GObject, Gtk  # noqa: E402


def announce(widget: Gtk.Widget | None, text: str, *, urgent: bool = False) -> None:
    """Announce only from a mapped widget that assistive technology can locate."""
    if not isinstance(widget, Gtk.Widget) or not widget.get_mapped():
        return
    accessible = widget.get_accessible()
    if GObject.signal_lookup("notification", type(accessible)):
        live = Atk.Live.ASSERTIVE if urgent else Atk.Live.POLITE
        accessible.emit("notification", text, int(live))
    elif GObject.signal_lookup("announcement", type(accessible)):
        accessible.emit("announcement", text)
