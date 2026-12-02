"""Build GTK layouts in tests that do not require application activation."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

if TYPE_CHECKING:
    from gi.repository import Gtk
    from aterm.app import AtermApplication


def build_test_window(app: AtermApplication) -> Gtk.ApplicationWindow:
    """Use the production layout builder with a standalone GTK window."""
    from aterm import app as app_module

    window_type = app_module.Gtk.ApplicationWindow

    def standalone_window(*, application, **properties):
        return window_type(**properties)

    with patch.object(app_module.Gtk, "ApplicationWindow", standalone_window):
        return app_module.build_window(app)
