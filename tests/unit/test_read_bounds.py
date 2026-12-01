"""The read never asks for more than cap + 1 bytes, and undo never exceeds its budget."""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")

import pytest

from aterm import viewer


def test_no_read_requests_more_than_the_cap_plus_one(tmp_path, monkeypatch):
    monkeypatch.setattr(viewer, "MAX_FILE_BYTES", 64)
    path = tmp_path / "small.txt"
    path.write_text("x" * 64, encoding="utf-8")
    asked = []
    real_read = os.read

    def recording_read(fd, count):
        asked.append(count)
        return real_read(fd, count)

    monkeypatch.setattr(viewer.os, "read", recording_read)

    assert viewer.read_text_file(str(path)) == "x" * 64

    assert asked, "the file was read"
    # Every single call asks for no more than the cap + 1 budget; the buffered
    # reader this replaces asked for 4,095 bytes more than it was told.
    assert max(asked) <= 65, f"asked for {max(asked)} bytes, cap + 1 is 65"


def test_undo_keeps_nothing_when_one_snapshot_exceeds_the_budget(tmp_path, monkeypatch):
    path = tmp_path / "notes.txt"
    text = "0123456789abcdef\n"  # 17 bytes, above the 8-byte budget below
    path.write_text(text, encoding="utf-8")
    tab = viewer.ViewerTab(str(path), text)
    try:
        monkeypatch.setattr(viewer, "UNDO_BYTES_LIMIT", 8)
        tab.UNDO_COALESCE_SECONDS = 0.0
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "x\n")

        assert tab._undo_stack == []
        assert sum(tab._undo_sizes) == 0, "the byte bound holds"
        assert tab.undo() is False
    finally:
        tab.destroy()
