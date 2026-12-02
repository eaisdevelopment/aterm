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
    row = Gtk.Box()
    row.add(gutter)
    row.add(view)
    window = Gtk.Window()
    window.add(row)
    window.show_all()
    numbers = gutter.get_buffer()
    changes = []
    numbers.connect("changed", lambda *_: changes.append(True))
    try:
        assert numbers.get_text(numbers.get_start_iter(), numbers.get_end_iter(), True) == "1\n2\n3"

        buffer.insert(buffer.get_end_iter(), "!")
        assert changes == []

        buffer.insert(buffer.get_end_iter(), "\nfour")
        assert numbers.get_line_count() == 4
        changes.clear()

        gutter.hide()
        buffer.insert(buffer.get_end_iter(), "\nfive")
        assert changes == []

        gutter.show()
        assert numbers.get_line_count() == 5
    finally:
        window.destroy()


@needs_display
def test_the_gutter_is_clipped_so_it_cannot_dictate_window_height(tmp_path):
    """Regression: an unclipped gutter made a 2000-line file 32767px tall.

    Measured before the fix: enabling line numbers on a 2000-line file grew a
    900x600 window to height 32767, because the gutter's natural height was the
    whole buffer. The gutter now lives in a scroller, which caps it.
    """
    from aterm.viewer import ViewerTab

    path = tmp_path / "big.py"
    path.write_text("\n".join(f"line {i}" for i in range(2000)), encoding="utf-8")
    tab = ViewerTab(str(path), path.read_text(encoding="utf-8"))

    tab.set_show_line_numbers(True)

    assert isinstance(tab.gutter_scroller, Gtk.ScrolledWindow)
    horizontal, vertical = tab.gutter_scroller.get_policy()
    assert horizontal == Gtk.PolicyType.NEVER
    assert vertical == Gtk.PolicyType.EXTERNAL
    assert tab.show_line_numbers() is True

    tab.set_show_line_numbers(False)
    tab.widget.show_all()
    assert tab.show_line_numbers() is False
    tab.destroy()
