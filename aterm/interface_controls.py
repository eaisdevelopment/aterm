"""Offer explicit interface text sizes without intercepting terminal shortcuts."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from aterm import dialogs
from aterm.interface_preferences import (
    TEXT_SCALES, InterfacePreferences, PreferenceSnapshot,
    load_preferences, save_preferences,
)


class InterfaceTextSize:
    """One file operation at a time; apply only a durable preference to live chrome."""

    def __init__(self, path: Path, submit: Callable[..., None]) -> None:
        self.path, self._submit = path, submit
        self._window = None
        self._apply = lambda _scale: None
        self._snapshot = PreferenceSnapshot(InterfacePreferences(), None)
        self._ready = False
        self._busy = False
        self._closed = False
        self._started = False
        self._suppress = False
        self._error = "Loading interface settings"
        self._items = {}
        self.menu_item = Gtk.MenuItem(label="Interface Text Size")
        menu = Gtk.Menu()
        self.menu_item.set_submenu(menu)
        group = None
        for scale in TEXT_SCALES:
            label = "Desktop default (100%)" if scale == 100 else f"{scale}%"
            item = Gtk.RadioMenuItem.new_with_label_from_widget(group, label)
            group = item
            item.connect("toggled", self._chosen, scale)
            menu.append(item)
            self._items[scale] = item
        self._sync()

    def attach(self, window: Gtk.Window, apply: Callable[[int], None]) -> None:
        self._window, self._apply = window, apply
        window.connect("destroy", lambda *_: setattr(self, "_closed", True))

    def start(self) -> None:
        """Activation owns workers; building a widget tree starts no file pool."""
        if self._started or self._closed:
            return
        self._started = True
        try:
            self._submit(lambda: load_preferences(self.path), self._loaded)
        except Exception as error:
            failed = Future()
            failed.set_exception(error)
            self._loaded(failed)

    def _loaded(self, future: Future) -> bool:
        if self._closed:
            return False
        try:
            self._snapshot = future.result()
        except Exception as error:
            self._error = str(error)
        else:
            self._ready = True
            self._error = ""
            self._apply(self._snapshot.preferences.text_scale)
        self._sync()
        return False

    def _sync(self) -> None:
        self._suppress = True
        try:
            self._items[self._snapshot.preferences.text_scale].set_active(True)
            for item in self._items.values():
                item.set_sensitive(self._ready and not self._busy and not self._closed)
            self.menu_item.set_tooltip_text(
                f"{self._error}. File preserved: {self.path}" if self._error else
                "Changes ATerm controls only. Terminal and file-content fonts stay unchanged."
            )
        finally:
            self._suppress = False

    def _chosen(self, item: Gtk.RadioMenuItem, scale: int) -> None:
        if self._suppress or not item.get_active():
            return
        if (self._closed or not self._ready or self._busy
                or self._snapshot.preferences.text_scale == scale):
            self._sync()
            return
        previous, preferences = self._snapshot, InterfacePreferences(scale)
        self._busy = True
        self._sync()
        try:
            self._submit(lambda: save_preferences(self.path, previous, preferences), self._saved)
        except Exception as error:
            failed = Future()
            failed.set_exception(error)
            self._saved(failed)

    def _saved(self, future: Future) -> bool:
        if self._closed:
            return False
        self._busy = False
        try:
            snapshot = future.result()
        except Exception as error:
            dialogs.show_error(self._window, "Could not save interface text size",
                               f"{error}\n\nPrevious setting retained.\n{self.path}")
        else:
            self._snapshot = snapshot
            self._apply(snapshot.preferences.text_scale)
        self._sync()
        return False
