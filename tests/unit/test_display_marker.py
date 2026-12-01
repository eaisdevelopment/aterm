"""QLT-52: one display check for the whole suite.

Twenty-odd modules each carried their own ``_display_available`` and gate.
This test keeps them from growing back: the implementation lives in
``display_marker.py`` and nowhere else.
"""

from __future__ import annotations

import pathlib

from display_marker import display_available, needs_display


def test_no_module_keeps_its_own_display_check():
    here = pathlib.Path(__file__).parent
    offenders = [
        path.name
        for path in sorted(here.glob("test_*.py"))
        # This file names the pattern it searches for, so it would always
        # match itself; exclude it rather than hide the needle in a string.
        if path.name != "test_display_marker.py"
        and "def _display_available(" in path.read_text(encoding="utf-8")
    ]
    assert offenders == [], offenders


def test_the_shared_marker_is_a_skip_marker():
    assert hasattr(needs_display, "mark")
    assert callable(display_available)
