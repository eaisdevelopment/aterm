"""Helpers shared by the viewer test modules, moved here verbatim.

Nothing in this file is a test; it only holds the fixture-style helpers the
viewer tests used before they were split by topic."""

import os
import stat

import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

from aterm.viewer import (
    SaveConflictError,
    SaveError,
    SaveRefusedError,
    ViewerTab,
)


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _viewer(tmp_path, text="one\ntwo\n", name="file.txt"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return ViewerTab(str(path), text)


def _type(tab, addition="three\n"):
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), addition)


def _editing_tab(tmp_path, text="start\n"):
    path = tmp_path / "notes.txt"
    path.write_text(text, encoding="utf-8")
    return path, ViewerTab(str(path), text)
