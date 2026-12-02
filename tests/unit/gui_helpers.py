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


def wait_for_listed_file(app: AtermApplication, path: str) -> bool:
    """Wait for an actual root file row after a project selection."""
    from aterm.files import COL_PATH
    from tests.waiting import iterate_gtk, wait_until

    return wait_until(
        lambda: any(row[COL_PATH] == path for row in app.file_tree.store),
        timeout=2,
        iterate=iterate_gtk,
    )
