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
ABOUT_SIZE = 160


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


def apply_about_logo(dialog: Gtk.AboutDialog) -> bool:
    """Let GTK choose device pixels for a compact, sharp About logo at any scale."""
    path = icon_directory() / "aterm-about.png"
    if not path.is_file():
        return False
    try:
        theme = Gtk.IconTheme.get_for_screen(dialog.get_screen())
        directory = str(icon_directory())
        if directory not in theme.get_search_path():
            theme.append_search_path(directory)
        if theme.lookup_icon_for_scale(
            "aterm-about", 128, dialog.get_scale_factor(), Gtk.IconLookupFlags.FORCE_SIZE,
        ) is None:
            return False
        # A separate name avoids an older desktop-theme copy of 'aterm'.
        # Unlike a pre-shrunk pixbuf, an icon name renders at the device scale.
        dialog.set_logo_icon_name("aterm-about")
        children = list(dialog.get_content_area().get_children())
        while children:
            child = children.pop()
            if isinstance(child, Gtk.Image) and child.get_storage_type() == Gtk.ImageType.ICON_NAME:
                name, _size = child.get_icon_name()
                if name == "aterm-about":
                    child.set_pixel_size(ABOUT_SIZE)
                    return True
            if isinstance(child, Gtk.Container):
                children.extend(child.get_children())
    except (GLib.Error, ValueError):
        return False
    return False
