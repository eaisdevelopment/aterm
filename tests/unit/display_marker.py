"""Skip display-dependent tests when GTK cannot connect to a display."""

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk


def display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


needs_display = pytest.mark.skipif(not display_available(), reason="no display available")
