"""Reloading: a save of our own, and an external change with pending edits."""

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


def test_our_own_save_does_not_trigger_a_reload(tmp_path):
    tab = _viewer(tmp_path)
    _type(tab)
    tab.save()
    before = tab.reload_count

    tab.reload()
    from gi.repository import GLib

    loop = GLib.MainLoop()
    GLib.timeout_add(200, loop.quit)
    loop.run()

    assert tab.reload_count == before
    assert tab.text() == "one\ntwo\nthree\n"


def test_an_external_change_does_not_replace_pending_edits(tmp_path):
    tab = _viewer(tmp_path)
    _type(tab)

    tab.apply_external_text("replaced from disk\n")

    assert tab.is_dirty() is True
    assert tab.text() == "one\ntwo\nthree\n"
    assert tab.conflict_pending is True

