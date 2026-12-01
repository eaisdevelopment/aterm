"""Undo and redo: the bounded snapshot stack and what clears it."""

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


def test_undo_restores_the_previous_text(tmp_path):
    path, tab = _editing_tab(tmp_path)
    try:
        # Snapshot per edit; the default coalesces a burst of typing into one.
        tab.UNDO_COALESCE_SECONDS = 0.0
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "one\n")
        buffer.insert(buffer.get_end_iter(), "two\n")

        assert tab.undo() is True

        assert "one\n" in tab.text()
        assert "two" not in tab.text()
    finally:
        tab.destroy()


def test_redo_reapplies_the_undone_edit(tmp_path):
    path, tab = _editing_tab(tmp_path)
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "one\n")
        tab.undo()

        assert tab.redo() is True

        assert "one\n" in tab.text()
    finally:
        tab.destroy()


def test_undoing_back_to_the_saved_text_clears_the_dirty_state(tmp_path):
    path, tab = _editing_tab(tmp_path)
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "one\n")
        assert tab.is_dirty() is True

        tab.undo()

        assert tab.text() == "start\n"
        assert tab.is_dirty() is False
    finally:
        tab.destroy()


def test_the_undo_stack_is_bounded(tmp_path):
    path, tab = _editing_tab(tmp_path)
    try:
        tab.UNDO_COALESCE_SECONDS = 0.0
        buffer = tab.text_view.get_buffer()
        for index in range(ViewerTab.UNDO_LIMIT + 20):
            buffer.insert(buffer.get_end_iter(), str(index % 10))

        assert len(tab._undo_stack) == ViewerTab.UNDO_LIMIT
    finally:
        tab.destroy()


def test_an_external_reload_clears_the_undo_history(tmp_path):
    """STB-11: after a reload, Ctrl+Z must not resurrect the pre-reload text."""
    path, tab = _editing_tab(tmp_path)
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "typed\n")
        assert tab.undo() is True  # the snapshot exists before the reload
        buffer.insert(buffer.get_end_iter(), "typed\n")

        # The path a reload takes: _apply_text replaces the buffer wholesale.
        tab._apply_text("external\n")

        assert tab.undo() is False
        assert tab.redo() is False
        assert tab.text() == "external\n"
    finally:
        tab.destroy()


def test_a_discard_reload_also_clears_redo(tmp_path):
    path, tab = _editing_tab(tmp_path)
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "typed\n")
        tab.undo()  # leaves something on the redo stack

        tab._apply_text("external\n")

        assert tab.redo() is False
    finally:
        tab.destroy()

