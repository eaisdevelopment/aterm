"""Offer explicit per-user updates without interrupting terminal focus or startup."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
import os
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from aterm.updates import Release, UpdateError, check_for_update, install_update  # noqa: E402


class UpdateController:
    """One check/install at a time; late workers never touch a closed window."""

    def __init__(self, submit: Callable, closing: Callable[[], bool],
                 restart: Callable[[Path], None]) -> None:
        self._submit = submit
        self._closing = closing
        self._restart = restart
        self._container: Gtk.Box | None = None
        self.bar: Gtk.InfoBar | None = None
        self._closed = False
        self._busy = False
        self._manual = False
        self._release: Release | None = None
        self._installed: Path | None = None

    def attach(self, container: Gtk.Box) -> None:
        self._container = container

    def start(self) -> bool:
        if os.environ.get("ATERM_DISABLE_UPDATE_CHECK") != "1":
            self.check()
        return GLib.SOURCE_REMOVE

    def close(self) -> None:
        self._closed = True

    def _alive(self) -> bool:
        return not self._closed and not self._closing() and self._container is not None

    def check(self, manual: bool = False) -> None:
        if not self._alive():
            return
        if self._installed is not None:
            self._show_installed()
            return
        self._manual = self._manual or manual
        if self._busy:
            if manual:
                if self.bar is not None:
                    self.bar.show_all()
                else:
                    self._show("Checking for updates…")
            return
        self._busy = True
        if manual:
            self._show("Checking for updates…")
        self._submit(check_for_update, self._checked)

    def _checked(self, future: Future) -> bool:
        self._busy = False
        if not self._alive():
            return GLib.SOURCE_REMOVE
        try:
            current, release = future.result()
        except Exception:
            if self._manual:
                self._show("Could not check for updates. Check your connection and try again.",
                           (("Try again", lambda: self.check(manual=True)),))
        else:
            self._release = release
            if release is not None:
                version = current.removeprefix("v").split("-", 1)[0]
                self._show(f"ATerm {release.version} is available. You have {version}.",
                           (("Install update", self.install), ("Later", self.dismiss)))
            elif self._manual:
                self._show("ATerm is up to date.")
        self._manual = False
        return GLib.SOURCE_REMOVE

    def install(self) -> None:
        if not self._alive() or self._busy or self._release is None:
            return
        self._busy = True
        self._show(f"Downloading and installing ATerm {self._release.version}… "
                   "You can keep working.")
        release = self._release
        self._submit(lambda: install_update(release), self._installed_done)

    def _installed_done(self, future: Future) -> bool:
        self._busy = False
        if not self._alive():
            return GLib.SOURCE_REMOVE
        try:
            self._installed = future.result()
        except Exception as exc:
            message = str(exc) if isinstance(exc, UpdateError) else "Could not install the update. Try again later."
            self._show(message,
                       (("Try again", self.install), ("Later", self.dismiss)))
        else:
            self._show_installed()
        return GLib.SOURCE_REMOVE

    def _show_installed(self) -> None:
        self._show("The update is installed. Restart ATerm to use it; "
                   "your terminal sessions will keep running.",
                   (("Restart now", lambda: self._restart(self._installed)),
                    ("Later", self.dismiss)))

    def dismiss(self) -> None:
        if self.bar is not None:
            self.bar.hide()

    def _show(self, text: str, actions: tuple = ()) -> None:
        if not self._alive():
            return
        if self.bar is not None:
            self.bar.destroy()
        bar = Gtk.InfoBar()
        bar.set_message_type(Gtk.MessageType.INFO)
        bar.set_show_close_button(True)
        label = Gtk.Label(label=text, xalign=0)
        label.set_line_wrap(True)
        label.get_accessible().set_name("ATerm update status")
        bar.get_content_area().add(label)
        for response, (name, _) in enumerate(actions, 1):
            bar.add_button(name, response)

        def respond(_bar, response):
            if 1 <= response <= len(actions):
                actions[response - 1][1]()
            else:
                self.dismiss()

        bar.connect("response", respond)
        self._container.pack_start(bar, False, False, 0)
        from aterm.ui_style import style_notice
        style_notice(bar)
        bar.show_all()
        self.bar = bar
