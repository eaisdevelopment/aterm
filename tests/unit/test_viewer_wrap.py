"""BL-D12: viewer soft wrap is display-only, off by default and per tab."""

import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

import pytest
from gi.repository import Gdk, Gtk
from display_marker import needs_display

from tests.waiting import iterate_gtk, wait_until

from aterm import tabmenu
from aterm.viewer import ViewerTab

pytestmark = needs_display

LONG = "word " * 60
# CRLF, a long line, non-ASCII text and no final newline: every boundary a
# wrapped display could be tempted to rewrite.
TEXT = "short\r\n" + LONG + "Ärger\r\nlast line without newline"


def _viewer(tmp_path, text=TEXT, width=320, height=420):
    path = tmp_path / "log.txt"
    path.write_bytes(text.encode("utf-8"))
    tab = ViewerTab(str(path), text)
    window = Gtk.Window()
    window.set_default_size(width, height)
    window.add(tab.widget)
    window.show_all()
    wait_until(lambda: tab.text_view.get_mapped(), iterate=iterate_gtk)
    return tab, window, path


def _settle():
    for _ in range(200):
        iterate_gtk()


def test_wrap_is_off_by_default_and_toggles_per_tab(tmp_path):
    first, window, _path = _viewer(tmp_path)
    second = ViewerTab(str(tmp_path / "log.txt"), TEXT)
    assert first.wraps_lines() is False and second.wraps_lines() is False
    assert first.text_view.get_wrap_mode() == Gtk.WrapMode.NONE
    first.set_wrap_lines(True)
    assert first.wraps_lines() is True and second.wraps_lines() is False
    assert first.text_view.get_wrap_mode() == Gtk.WrapMode.WORD_CHAR
    first.set_wrap_lines(False)
    assert first.text_view.get_wrap_mode() == Gtk.WrapMode.NONE
    second.destroy()
    window.destroy()


def test_the_tab_menu_shows_and_flips_wrap_state():
    common = dict(editable=True, dirty=False, exists=True, line_numbers=False,
                  has_other_tabs=False)
    off = {a.id: a for a in tabmenu.actions_for(**common)}[tabmenu.WRAP_LINES]
    on = {a.id: a for a in tabmenu.actions_for(**common, wrap_lines=True)}[tabmenu.WRAP_LINES]
    assert off.checkable and not off.checked and on.checked
    assert off.label == "Wrap Lines"


def test_saved_bytes_and_newlines_are_identical_with_wrap_on_and_off(tmp_path):
    tab, window, path = _viewer(tmp_path)
    original = path.read_bytes()
    tab.set_wrap_lines(True)
    _settle()
    assert tab.text().encode("utf-8") == original
    tab.save(force=True)
    assert path.read_bytes() == original
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), "\r\nappended " + LONG)
    tab.save()
    wrapped_save = path.read_bytes()
    assert wrapped_save == original + ("\r\nappended " + LONG).encode("utf-8")
    tab.set_wrap_lines(False)
    _settle()
    tab.save(force=True)
    assert path.read_bytes() == wrapped_save
    window.destroy()


def test_line_numbers_stay_logical_across_display_wraps(tmp_path):
    tab, window, _path = _viewer(tmp_path)
    tab.set_wrap_lines(True)
    tab.set_show_line_numbers(True)
    view = tab.text_view
    buffer = view.get_buffer()

    def gutter_matches_layout():
        start = buffer.get_iter_at_line(1)
        continuation = start.copy()
        if not view.forward_display_line(continuation) or continuation.get_line() != 1:
            return False
        positions = [view.get_line_yrange(buffer.get_iter_at_line(line))[0]
                     for line in range(3)]
        rows = [(row.widget.get_text(), row.top) for row in tab.gutter._labels]
        return rows == list(zip(("1", "2", "3"), positions))

    assert wait_until(gutter_matches_layout, iterate=iterate_gtk)
    assert tab.gutter._labels[1].widget.get_yalign() == 0.0
    tab.navigation.go_to_line("3")
    assert tab.navigation.position_label.get_text() == "Ln 3, Col 1"
    buffer.place_cursor(buffer.get_iter_at_line_offset(1, 200))
    assert tab.navigation.position_label.get_text() == "Ln 2, Col 201"
    window.destroy()


@pytest.mark.skipif(
    not os.environ.get("ATERM_CLIPBOARD_PROBE"),
    reason="writes and reads the system clipboard; set ATERM_CLIPBOARD_PROBE=1 to run",
)
def test_copying_a_wrapped_line_copies_no_inserted_newlines(tmp_path):
    tab, window, _path = _viewer(tmp_path)
    tab.set_wrap_lines(True)
    _settle()
    buffer = tab.text_view.get_buffer()
    start = buffer.get_iter_at_line(1)
    end = start.copy()
    end.forward_to_line_end()
    buffer.select_range(start, end)
    tab.text_view.emit("copy-clipboard")
    clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
    assert clipboard.wait_for_text() == LONG + "Ärger"
    window.destroy()


def test_wrap_survives_reload_and_appended_log_output(tmp_path):
    tab, window, path = _viewer(tmp_path, text="first\n")
    tab.set_wrap_lines(True)
    with open(path, "a", encoding="utf-8") as log:
        log.write(LONG + "\n")
    assert wait_until(lambda: tab.text() == "first\n" + LONG + "\n", iterate=iterate_gtk)
    path.write_text("replaced\n", encoding="utf-8")
    assert wait_until(lambda: tab.text() == "replaced\n", iterate=iterate_gtk)
    assert tab.wraps_lines() is True
    assert tab.text_view.get_wrap_mode() == Gtk.WrapMode.WORD_CHAR
    window.destroy()


def test_search_reaches_the_end_of_a_long_wrapped_file(tmp_path):
    lines = [f"{index:06d} " + LONG for index in range(2500)]
    text = "\n".join(lines) + "\nneedle at the end\n"
    tab, window, _path = _viewer(tmp_path, text=text, width=500)
    tab.set_wrap_lines(True)
    nav = tab.navigation
    nav.open_find()
    nav.find_entry.set_text("NEEDLE")
    assert nav.find_next() is True
    assert nav.position()[0] == 2501
    assert tab.text() == text
    window.destroy()
