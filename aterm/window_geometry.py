"""Save the geometry of a GTK window while its display state is available."""

from __future__ import annotations

from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, GLib, Gtk

from aterm import windowstate


SAVE_DELAY_MS = 400


def _display_can_position(display: Gdk.Display) -> bool:
    try:
        gi.require_version("GdkX11", "3.0")
        from gi.repository import GdkX11
    except (ValueError, ImportError):
        return False
    return isinstance(display, GdkX11.X11Display)


class WindowGeometryTracker:
    """Restore a window and flush pending geometry before GTK destroys it."""

    def __init__(self, window: Gtk.Window, config_path: Path) -> None:
        self._window = window
        self._path = windowstate.geometry_path(config_path)
        self._can_position = _display_can_position(window.get_display())
        self._normal_size: tuple[int, int] | None = None
        self._position: tuple[int, int] | None = None
        self._source: int | None = None
        self._restore()

        window.connect("map", self._on_map)
        window.connect("size-allocate", self._on_size_allocate)
        window.connect("configure-event", self._on_configure)
        window.connect("unmap", self._on_unmap)
        window.connect("destroy", self._on_destroy)

    def _restore(self) -> None:
        saved = windowstate.load_geometry(self._path)
        if saved is None:
            return
        screen = self._window.get_screen()
        if screen is not None:
            saved = windowstate.clamp_to_screen(
                saved, screen.get_width(), screen.get_height()
            )
        self._normal_size = saved.width, saved.height
        self._window.resize(saved.width, saved.height)
        if self._can_position and saved.x is not None and saved.y is not None:
            self._window.move(saved.x, saved.y)
        if saved.maximized:
            self._window.maximize()

    def _remember_position(self) -> None:
        if self._can_position and self._window.get_mapped():
            self._position = self._window.get_position()

    def _on_map(self, _window: Gtk.Window) -> None:
        self._remember_position()

    def _on_size_allocate(self, window: Gtk.Window, _allocation: Gdk.Rectangle) -> None:
        # X11 can report the maximized dimensions in configure-event before
        # GTK receives the maximize state. Remember the size at allocation.
        if not window.is_maximized():
            self._normal_size = window.get_size()

    def _on_configure(self, _window: Gtk.Window, _event: Gdk.EventConfigure) -> bool:
        self._remember_position()
        self._cancel_save()
        self._source = GLib.timeout_add(SAVE_DELAY_MS, self._save_after_resize)
        return False

    def _cancel_save(self) -> None:
        if self._source is not None:
            GLib.source_remove(self._source)
            self._source = None

    def _save_after_resize(self) -> bool:
        self._source = None
        if self._window.get_mapped():
            self._remember_position()
            self._write()
        return GLib.SOURCE_REMOVE

    def _on_unmap(self, _window: Gtk.Window) -> None:
        # GTK still reports the size here. X11 has already lost the position.
        self._cancel_save()
        self._write()

    def _on_destroy(self, _window: Gtk.Window) -> None:
        self._cancel_save()

    def _write(self) -> None:
        width, height = self._window.get_size()
        maximized = self._window.is_maximized()
        if not maximized:
            self._normal_size = width, height
        geometry = windowstate.current_geometry(
            width,
            height,
            normal_size=self._normal_size,
            maximized=maximized,
            position=self._position,
        )
        try:
            windowstate.save_geometry(self._path, geometry)
        except OSError:
            pass
