"""Undo and redo: the stack, its bound, and what clears it."""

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
    ViewerError,
    ViewerTab,
)

def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")
def _editing_tab(tmp_path, text="start\n"):
    path = tmp_path / "notes.txt"
    path.write_text(text, encoding="utf-8")
    return path, ViewerTab(str(path), text)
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
def test_the_undo_budget_is_measured_in_bytes_not_characters(tmp_path, monkeypatch):
    """STB-06 a2: a byte budget must count encoded bytes.

    A character budget lets a multibyte file keep twice the memory it was
    promised: acodex measured 13.18 MiB of snapshots against an 8 MiB limit.
    """
    import aterm.viewer as viewer_module

    monkeypatch.setattr(viewer_module, "UNDO_BYTES_LIMIT", 4096)
    text = "ü" * 1000  # 1000 characters, 2000 bytes
    path = tmp_path / "wide.txt"
    path.write_text(text, encoding="utf-8")
    tab = ViewerTab(str(path), text)
    try:
        tab.UNDO_COALESCE_SECONDS = 0.0
        buffer = tab.text_view.get_buffer()
        for _ in range(10):
            buffer.insert(buffer.get_end_iter(), "ü" * 100)

        total = sum(len(snapshot.encode("utf-8")) for snapshot in tab._undo_stack)
        assert total <= 4096, f"{total} bytes of snapshots kept"
        assert tab._undo_stack, "one snapshot must survive the trim"
    finally:
        tab.destroy()
