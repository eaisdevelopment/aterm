import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

from aterm.gutter import LEFT, LineNumberGutter
from tests.waiting import iterate_gtk, wait_until


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


@pytest.fixture
def gutter_view():
    view = Gtk.TextView(monospace=True, wrap_mode=Gtk.WrapMode.NONE)
    scroller = Gtk.ScrolledWindow()
    scroller.add(view)
    gutter = LineNumberGutter(view, scroller.get_vadjustment())
    window = Gtk.Window(default_width=440, default_height=250)
    window.add(scroller)
    window.show_all()
    gutter.set_visible(True)
    try:
        yield view, gutter, scroller.get_vadjustment()
    finally:
        window.destroy()


def _numbers(view):
    return sorted(
        (child for child in view.get_children() if isinstance(child, Gtk.Label)),
        key=lambda child: int(child.get_text()),
    )


def _matches_visible_lines(view):
    labels = _numbers(view)
    if not labels:
        return False
    rectangle = view.get_visible_rect()
    start, _ = view.get_line_at_y(rectangle.y)
    end, _ = view.get_line_at_y(rectangle.y + rectangle.height - 1)
    expected = list(range(start.get_line() + 1, end.get_line() + 2))
    if [int(label.get_text()) for label in labels] != expected:
        return False

    for label in labels:
        line = view.get_buffer().get_iter_at_line(int(label.get_text()) - 1)
        top, height = view.get_line_yrange(line)
        _, window_top = view.buffer_to_window_coords(LEFT, 0, top)
        allocation = label.get_allocation()
        if allocation.y != window_top or allocation.height != height:
            return False
    return True


def test_mixed_unicode_line_heights_match_the_gutter_before_and_after_scroll(gutter_view):
    view, _, scroll = gutter_view
    view.get_buffer().set_text("ASCII words\n世界\n👨‍🚀\n" * 350)
    assert wait_until(lambda: _matches_visible_lines(view), iterate=iterate_gtk)
    first = _numbers(view)[0]
    assert first.get_text() == "1"

    # GTK validates the scroll range after laying out a large buffer.
    assert wait_until(
        lambda: scroll.get_upper() - scroll.get_page_size() >= 510, iterate=iterate_gtk
    )
    scroll.set_value(510)
    assert wait_until(
        lambda: int(_numbers(view)[0].get_text()) > 10 and _matches_visible_lines(view),
        iterate=iterate_gtk,
    )
    assert _numbers(view)[0] is first
    assert first.get_parent() is view
    assert view.get_window(LEFT) is not None


def test_gutter_visits_only_visible_rows_when_a_file_is_large(gutter_view, monkeypatch):
    view, gutter, _ = gutter_view
    visited = []
    position = gutter._position_label

    def count(index, number, top, height):
        visited.append(number)
        position(index, number, top, height)

    monkeypatch.setattr(gutter, "_position_label", count)
    counts = []
    for lines in (200, 100_000):
        view.get_buffer().set_text("sample\n" * (lines - 1) + "sample")
        assert wait_until(lambda: _matches_visible_lines(view), iterate=iterate_gtk)
        visited.clear()
        gutter._refresh()
        assert visited == list(range(1, len(_numbers(view)) + 1))
        counts.append(len(visited))

    assert counts[0] == counts[1]
    _, line_height = view.get_line_yrange(view.get_buffer().get_start_iter())
    viewport_height = view.get_visible_rect().height
    # Both edges of the viewport can cut through a line.
    assert 0 < counts[1] <= (viewport_height + line_height - 1) // line_height + 1


def test_toggle_keeps_window_clipped_and_hides_numbers_through_show_all(tmp_path):
    from aterm.viewer import ViewerTab

    path = tmp_path / "large.txt"
    content = "\n".join(f"line {i}" for i in range(2000))
    path.write_text(content, encoding="utf-8")
    tab = ViewerTab(str(path), content)
    window = Gtk.Window(default_width=470, default_height=260)
    window.add(tab.widget)
    window.show_all()
    try:
        tab.set_show_line_numbers(True)
        view = tab.text_view
        assert wait_until(lambda: _matches_visible_lines(view), iterate=iterate_gtk)
        assert window.get_size()[1] <= window.get_screen().get_height()
        assert tab.show_line_numbers()
        tab.set_show_line_numbers(False)
        tab.widget.show_all()
        assert view.get_border_window_size(LEFT) == 0
        assert _numbers(view) == []
        assert not tab.show_line_numbers()

        view.get_buffer().set_text("first\nsecond\n")
        tab.set_show_line_numbers(True)
        assert wait_until(
            lambda: [label.get_text() for label in _numbers(view)] == ["1", "2", "3"],
            iterate=iterate_gtk,
        )
    finally:
        tab.destroy()
        window.destroy()
