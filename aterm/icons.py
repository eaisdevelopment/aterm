"""Application icon assets.

The PNG sets live in ``packaging/icons`` beside the checkout. The application
applies the largest one as GTK's default icon, so the window, the taskbar and
the switcher show the ATerm mark instead of a generic terminal icon. Small
sizes carry the A mark alone; 128 px and above carry the full lockup with the
wordmark, which is illegible below that.
"""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

ICON_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)
DEFAULT_SIZE = 512


def icon_directory() -> Path:
    return Path(__file__).resolve().parent.parent / "packaging" / "icons"


def icon_path(size: int) -> Path | None:
    """Path to the packaged icon of ``size`` px, or None if it is absent."""
    if size not in ICON_SIZES:
        return None
    path = icon_directory() / f"aterm-{size}.png"
    return path if path.is_file() else None


def apply_default_icon() -> bool:
    """Make the ATerm mark GTK's default window icon.

    Returns False when the asset is missing or unreadable; startup carries on
    with the toolkit's own icon rather than failing.
    """
    path = icon_path(DEFAULT_SIZE)
    if path is None:
        return False
    try:
        Gtk.Window.set_default_icon_from_file(str(path))
    except (GLib.Error, ValueError):
        return False
    return True
