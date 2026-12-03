"""The read never asks for more than cap + 1 bytes, and undo never exceeds its budget."""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")

import pytest

from display_marker import needs_display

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


@needs_display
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


def test_a_short_read_does_not_end_the_read(tmp_path, monkeypatch):
    """A short read is not EOF: FUSE files and pipes return one mid-file.

    acodex opened a 4 MiB file whose first read returned short and got an
    editable 16 KiB buffer with no warning (STB-06, release-blocking).
    """
    monkeypatch.setattr(viewer, "MAX_FILE_BYTES", 64)
    path = tmp_path / "stream.txt"
    content = "x" * 40
    path.write_text(content, encoding="utf-8")
    real_read = os.read

    def short_read(fd, count):
        # Never more than 8 bytes per call, and b"" only at EOF.
        return real_read(fd, min(count, 8))

    monkeypatch.setattr(viewer.os, "read", short_read)

    assert viewer.read_text_file(str(path)) == content


def test_a_file_that_grows_past_the_cap_is_refused_even_with_short_reads(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(viewer, "MAX_FILE_BYTES", 64)
    path = tmp_path / "grew.txt"
    path.write_text("x" * 65, encoding="utf-8")
    real_fstat = os.fstat
    real_read = os.read

    def small_fstat(fd):
        info = real_fstat(fd)
        # Pretend it was under the cap when we looked.
        return os.stat_result((info.st_mode, info.st_ino, info.st_dev, info.st_nlink,
                               info.st_uid, info.st_gid, 10, info.st_atime,
                               info.st_mtime, info.st_ctime))

    def short_read(fd, count):
        return real_read(fd, min(count, 8))

    monkeypatch.setattr(viewer.os, "fstat", small_fstat)
    monkeypatch.setattr(viewer.os, "read", short_read)

    with pytest.raises(viewer.ViewerError) as info:
        viewer.read_text_file(str(path))

    assert "too large" in str(info.value)


@needs_display
def test_undo_and_redo_together_stay_within_the_budget(tmp_path, monkeypatch):
    """The byte budget covers undo AND redo; redo used to keep unbounded text."""
    path = tmp_path / "notes.txt"
    text = "line\n" * 40
    path.write_text(text, encoding="utf-8")
    tab = viewer.ViewerTab(str(path), text)
    try:
        tab.UNDO_COALESCE_SECONDS = 0.0
        buffer = tab.text_view.get_buffer()
        for _ in range(10):
            buffer.insert(buffer.get_end_iter(), "x" * 40)
        # Undo must keep the combined budget too, not only recording: the text
        # it pushes onto redo has never been counted anywhere else.
        monkeypatch.setattr(viewer, "UNDO_BYTES_LIMIT", 500)
        # Undo until there is nothing left: every undone state lands in redo.
        for _ in range(20):
            if not tab.undo():
                break

        redo_bytes = sum(len(t.encode("utf-8")) for t in tab._redo_stack)
        assert sum(tab._undo_sizes) + redo_bytes <= 500
    finally:
        tab.destroy()


def test_a_4_mib_file_survives_short_reads_with_every_request_within_budget(
    tmp_path, monkeypatch
):
    """The case acodex reproduced: 4 MiB over FUSE, first read short.

    Two promises in one test. The payload must arrive complete - a short read
    is not EOF - and no single os.read may ask for more than the bytes still
    allowed by the cap + 1 budget, counting what has already been read.
    """
    path = tmp_path / "big.txt"
    path.write_text("x" * (4 * 1024 * 1024), encoding="utf-8")
    asked = []
    real_read = os.read

    def short_read(fd, count):
        chunk = real_read(fd, min(count, 1024))
        asked.append((count, len(chunk)))
        return chunk

    monkeypatch.setattr(viewer.os, "read", short_read)

    text = viewer.read_text_file(str(path))

    assert len(text) == 4 * 1024 * 1024
    assert text == "x" * (4 * 1024 * 1024)
    assert len(asked) > 4 * 1024, "the read really was short-read many times"

    budget = viewer.MAX_FILE_BYTES + 1
    read_so_far = 0
    for requested, returned in asked:
        assert requested <= budget - read_so_far, (
            f"asked for {requested} bytes with {budget - read_so_far} left in the budget"
        )
        read_so_far += returned


@needs_display
def test_a_reload_clears_the_byte_counts_with_the_entries(tmp_path, monkeypatch):
    """Stale counts from before a reload must not evict the first new snapshot."""
    monkeypatch.setattr(viewer, "UNDO_BYTES_LIMIT", 14)
    path = tmp_path / "notes.txt"
    path.write_text("aaaaaaaaa", encoding="utf-8")
    tab = viewer.ViewerTab(str(path), "aaaaaaaaa")
    try:
        tab.UNDO_COALESCE_SECONDS = 0.0
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "bbbb")   # records a 9-byte snapshot
        tab._apply_text("aaaaaaaaa")                   # the reload's reset path
        buffer.insert(buffer.get_end_iter(), "cc")

        assert tab.undo() is True, "the first post-reload snapshot was evicted"
        assert tab.text() == "aaaaaaaaa"
    finally:
        tab.destroy()


@needs_display
def test_redo_pruning_drops_the_farthest_future_not_the_next_state(
    tmp_path, monkeypatch
):
    """Undo twice then redo once must land on the middle state, not the newest."""
    monkeypatch.setattr(viewer, "UNDO_BYTES_LIMIT", 14)
    path = tmp_path / "notes.txt"
    path.write_text("aaa", encoding="utf-8")
    tab = viewer.ViewerTab(str(path), "aaa")
    try:
        tab.UNDO_COALESCE_SECONDS = 0.0
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "bbbb")   # aaabbbb
        buffer.insert(buffer.get_end_iter(), "cc")     # aaabbbbcc
        assert tab.undo() is True                      # aaabbbb
        assert tab.undo() is True                      # aaa
        assert tab.text() == "aaa"

        assert tab.redo() is True

        assert tab.text() == "aaabbbb", (
            "redo pruned its next state and jumped to a later one"
        )
    finally:
        tab.destroy()
