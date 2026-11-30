import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

from aterm.gutter import LineNumberGutter, number_text


def test_number_text_is_empty_for_an_empty_buffer():
    assert number_text(0) == ""


def test_number_text_lists_and_right_aligns_numbers():
    assert number_text(3) == "1\n2\n3"
    rows = number_text(10).split("\n")
    assert rows[0] == " 1"
    assert rows[-1] == "10"
    assert len(rows) == 10


def _display_available() -> bool:
    result = Gtk.init_check()
    return isinstance(result, tuple) and bool(result[0]) or bool(result)


needs_display = pytest.mark.skipif(not _display_available(), reason="no display available")


@needs_display
def test_the_gutter_follows_the_buffer_as_lines_are_added():
    view = Gtk.TextView()
    buffer = view.get_buffer()
    buffer.set_text("one\ntwo\nthree")
    gutter = LineNumberGutter(view)

    assert gutter.get_buffer().get_text(
        gutter.get_buffer().get_start_iter(),
        gutter.get_buffer().get_end_iter(),
        True,
    ) == "1\n2\n3"

    buffer.insert(buffer.get_end_iter(), "\nfour")

    assert gutter.get_buffer().get_line_count() == 4
