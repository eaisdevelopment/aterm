"""Editing basics: a viewer is editable and typing marks the buffer dirty."""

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

from viewer_helpers import _display_available, _editing_tab, _type, _viewer  # noqa: E402


def test_a_loaded_viewer_is_editable(tmp_path):
    tab = _viewer(tmp_path)
    assert tab.is_editable() is True
    assert tab.is_dirty() is False


def test_typing_marks_the_buffer_dirty(tmp_path):
    tab = _viewer(tmp_path)
    _type(tab)
    assert tab.is_dirty() is True

