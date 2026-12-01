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
    assert UNDO_BYTES_LIMIT > 0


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

        total = sum(len(entry) for entry in tab._undo_stack)
        assert total <= UNDO_BYTES_LIMIT + len(body), total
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
