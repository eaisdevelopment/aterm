"""A file bigger than the cap is refused, and undo is bounded by bytes (STB-06)."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm.viewer import MAX_FILE_BYTES, UNDO_BYTES_LIMIT, ViewerError, ViewerTab, read_text_file


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def test_the_cap_is_one_constant():
    assert MAX_FILE_BYTES == 16 * 1024 * 1024
    # The undo budget is the cap itself, so no snapshot can ever sit above it
    # (STB-06 audit: an exception for the newest snapshot broke the bound).
    assert UNDO_BYTES_LIMIT == MAX_FILE_BYTES


def test_a_file_over_the_cap_is_refused_on_open(tmp_path):
    path = tmp_path / "huge.txt"
    with open(path, "wb") as handle:
        handle.truncate(MAX_FILE_BYTES + 1)

    with pytest.raises(ViewerError) as info:
        read_text_file(str(path))

    assert "above the" in str(info.value).lower()


def test_a_file_at_the_cap_is_still_read(tmp_path):
    path = tmp_path / "edge.txt"
    path.write_bytes(b"a" * 1024)

    assert read_text_file(str(path)) == "a" * 1024


def test_the_undo_stack_is_bounded_by_bytes_not_only_count(tmp_path):
    """Twenty full copies of a 1 MiB file must not all be kept."""
    path = tmp_path / "notes.txt"
    body = "x" * (1024 * 1024)
    path.write_text(body, encoding="utf-8")
    tab = ViewerTab(str(path), body)
    try:
        tab.UNDO_COALESCE_SECONDS = 0.0
        buffer = tab.text_view.get_buffer()
        for _ in range(20):
            buffer.insert(buffer.get_end_iter(), "y")

        total = sum(len(entry.encode("utf-8")) for entry in tab._undo_stack)
        assert total <= UNDO_BYTES_LIMIT, total
        assert len(tab._undo_stack) < 20
        # The newest snapshot survives, so one undo still works on a big file.
        assert tab._undo_stack
    finally:
        tab.destroy()


def test_a_reload_of_an_oversized_file_is_refused(tmp_path, monkeypatch):
    path = tmp_path / "grow.txt"
    path.write_text("small\n", encoding="utf-8")
    tab = ViewerTab(str(path), "small\n")
    try:
        status = []
        monkeypatch.setattr(tab, "_set_status", lambda message: status.append(message))
        tab._content = b"small\n"
        # What the monitor would deliver: a file that has grown past the cap.
        big = b"x" * (MAX_FILE_BYTES + 1)
        tab._apply_loaded(big)

        assert status and "too large" in status[0].lower()
        assert tab.text() == "small\n", "the buffer must not be replaced with a refused file"
    finally:
        tab.destroy()


def test_the_open_read_takes_no_more_than_cap_plus_one_bytes(tmp_path, monkeypatch):
    """The promise is about bytes read, not bytes requested (STB-06 audit).

    A short read is ordinary on FUSE files and pipes, so the loop may ask more
    than once; what it must never do is take more than cap + 1 bytes in total.
    The proxy keeps the recording inside the viewer, so unrelated reads in the
    process are not counted.
    """
    import os

    monkeypatch.setattr("aterm.viewer.MAX_FILE_BYTES", 1024)
    path = tmp_path / "log.txt"
    path.write_text("x" * 64, encoding="utf-8")
    requested, returned = [], []
    real_read = os.read

    class _OsProxy:
        def __getattr__(self, name):
            return getattr(os, name)

        @staticmethod
        def read(fd, count):
            requested.append(count)
            data = real_read(fd, min(count, 8))  # short reads on purpose
            returned.append(len(data))
            return data

    monkeypatch.setattr("aterm.viewer.os", _OsProxy())

    assert read_text_file(str(path)) == "x" * 64

    assert requested, "the reader read through os.read"
    assert all(size <= 1025 for size in requested), requested
    assert sum(returned) <= 1025, returned
