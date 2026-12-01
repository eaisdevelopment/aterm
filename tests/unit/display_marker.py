"""One display marker for the whole suite (QLT-52).

Twenty-odd modules used to carry their own copy of ``_display_available`` and
its ``pytestmark``. They drifted: a few checked only the first element of
``Gtk.init_check()``, others both. A single marker means the rule for "does
this environment have a display" is written once, and a CI that skips tests
says so in one place.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk


def display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


needs_display = pytest.mark.skipif(
    not display_available(), reason="no display available"
)
