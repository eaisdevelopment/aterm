"""BL-D3: find next/previous, go-to-line and the Ln/Col readout in a viewer."""

from types import SimpleNamespace

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

import pytest
from gi.repository import Gdk, Gtk
from display_marker import needs_display

from tests.waiting import iterate_gtk, wait_until

from aterm.viewer import EDIT_CAP_BYTES, ViewerTab
from aterm.viewer_find import parse_line_target

TEXT = "alpha Ärger\nbeta\närger gamma\n"
CTRL = Gdk.ModifierType.CONTROL_MASK
SHIFT = Gdk.ModifierType.SHIFT_MASK


def _viewer(tmp_path, text=TEXT):
    path = tmp_path / "notes.txt"
    path.write_text(text, encoding="utf-8")
    tab = ViewerTab(str(path), text)
    window = Gtk.Window()
    window.add(tab.widget)
    window.show_all()
    tab.grab_focus()
    return tab, window


def _key(tab, keyval, state=CTRL):
    return tab._on_key_press(tab.text_view, SimpleNamespace(keyval=keyval, state=state))


def _selected(tab):
    buffer = tab.text_view.get_buffer()
    bounds = buffer.get_selection_bounds()
    if not bounds:
        return None
    return bounds[0].get_line(), bounds[0].get_line_offset(), buffer.get_text(*bounds, False)


def _caret(tab):
    return tab.navigation.position()


# ---- parsing (no display needed) --------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("1", (0, None)), (" 3 ", (2, None)), ("2:4", (1, 3)), ("10", (9, None)),
])
def test_line_targets_are_one_based(text, expected):
    assert parse_line_target(text, 10) == expected


@pytest.mark.parametrize("text", ["", "  ", "abc", "0", "11", "-1", "1.5", "3:", "3:0", "3:x",
                                  "١٢", "１"])
def test_invalid_or_out_of_range_line_targets_are_refused(text):
    with pytest.raises(ValueError):
        parse_line_target(text, 10)


# ---- shortcuts and bars -----------------------------------------------------

@needs_display
@pytest.mark.parametrize("read_only", [False, True])
def test_ctrl_f_and_ctrl_g_open_their_bar_in_editable_and_read_only_viewers(tmp_path, read_only):
    text = TEXT + ("x" * (EDIT_CAP_BYTES + 1) if read_only else "")
    tab, window = _viewer(tmp_path, text)
    assert tab.is_editable() is (not read_only)
    assert _key(tab, Gdk.KEY_f) is True
    assert tab.navigation.find_open() and tab.navigation.find_entry.is_focus()
    tab.grab_focus()
    assert tab.navigation.find_entry.is_focus()
    assert _key(tab, Gdk.KEY_g) is True
    assert tab.navigation.line_open() and not tab.navigation.find_open()
    tab.grab_focus()
    assert tab.navigation.line_entry.is_focus()
    window.destroy()


@needs_display
def test_shift_or_alt_with_ctrl_f_and_g_is_left_to_the_application(tmp_path):
    tab, window = _viewer(tmp_path)
    for keyval in (Gdk.KEY_F, Gdk.KEY_G):
        assert _key(tab, keyval, CTRL | SHIFT) is False
    assert _key(tab, Gdk.KEY_f, CTRL | Gdk.ModifierType.MOD1_MASK) is False
    assert _key(tab, Gdk.KEY_f, Gdk.ModifierType(0)) is False
    assert not tab.navigation.find_open() and not tab.navigation.line_open()
    window.destroy()


@needs_display
def test_escape_closes_the_bar_and_returns_focus_to_the_text(tmp_path):
    tab, window = _viewer(tmp_path)
    for opener, entry in ((tab.navigation.open_find, tab.navigation.find_entry),
                          (tab.navigation.open_go_to_line, tab.navigation.line_entry)):
        opener()
        assert entry.is_focus()
        entry.emit("stop-search")
        assert not tab.navigation.find_open() and not tab.navigation.line_open()
        assert tab.text_view.is_focus()
    window.destroy()


@needs_display
def test_window_show_all_neither_opens_nor_closes_a_bar(tmp_path):
    tab, window = _viewer(tmp_path)
    window.show_all()
    assert not tab.navigation.find_open() and not tab.navigation.line_open()
    assert tab.navigation.position_label.get_visible()
    tab.navigation.open_find()
    window.show_all()
    assert tab.navigation.find_open()
    window.destroy()


# ---- find -------------------------------------------------------------------

@needs_display
def test_find_next_and_previous_wrap_and_ignore_case_in_non_ascii_text(tmp_path):
    tab, window = _viewer(tmp_path)
    nav = tab.navigation
    nav.open_find()
    nav.find_entry.set_text("ärger")
    assert nav.find_next() is True
    assert _selected(tab) == (0, 6, "Ärger")
    assert nav.find_next() is True
    assert _selected(tab) == (2, 0, "ärger")
    assert nav.find_next() is True
    assert _selected(tab) == (0, 6, "Ärger")
    assert nav.find_status.get_text() == "Wrapped"
    assert nav.find_previous() is True
    assert _selected(tab) == (2, 0, "ärger")
    assert nav.find_status.get_text() == "Wrapped"
    nav.find_entry.set_text("delta")
    assert nav.find_next() is False
    assert nav.find_status.get_text() == "No matches"
    assert _selected(tab) == (2, 0, "ärger")
    window.destroy()


@needs_display
def test_typing_a_longer_term_keeps_the_current_match(tmp_path):
    tab, window = _viewer(tmp_path, "gamma gam gamut\n")
    nav = tab.navigation
    nav.open_find()
    nav.find_entry.set_text("gam")
    assert wait_until(lambda: _selected(tab) == (0, 0, "gam"), iterate=iterate_gtk)
    nav.find_entry.set_text("gamu")
    assert wait_until(lambda: _selected(tab) == (0, 10, "gamu"), iterate=iterate_gtk)
    window.destroy()


@needs_display
def test_the_selection_prefills_the_search(tmp_path):
    tab, window = _viewer(tmp_path)
    buffer = tab.text_view.get_buffer()
    buffer.select_range(buffer.get_iter_at_line(1), buffer.get_iter_at_line_offset(1, 4))
    tab.navigation.open_find()
    assert tab.navigation.find_entry.get_text() == "beta"
    window.destroy()


@needs_display
def test_find_and_go_to_line_leave_unsaved_edits_and_history_intact(tmp_path):
    tab, window = _viewer(tmp_path)
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), "ärger again\n")
    before = (tab.text(), tab.is_dirty(), list(tab._undo_stack), list(tab._redo_stack))
    assert before[1] is True
    nav = tab.navigation
    nav.open_find()
    nav.find_entry.set_text("ÄRGER")
    for _ in range(4):
        assert nav.find_next() and nav.find_previous()
    assert nav.go_to_line("4:3") is True
    assert nav.go_to_line("99") is False
    nav.close()
    assert (tab.text(), tab.is_dirty(), list(tab._undo_stack), list(tab._redo_stack)) == before
    assert tab.undo() is True
    assert tab.text() == TEXT
    window.destroy()


# ---- go to line and readout -------------------------------------------------

@needs_display
def test_go_to_line_moves_the_caret_and_clamps_the_column(tmp_path):
    tab, window = _viewer(tmp_path)
    nav = tab.navigation
    nav.open_go_to_line()
    assert nav.go_to_line("3") is True
    assert _caret(tab) == (3, 1)
    assert not nav.line_open() and tab.text_view.is_focus()
    assert nav.position_label.get_text() == "Ln 3, Col 1"
    assert nav.go_to_line("2:3") is True
    assert _caret(tab) == (2, 3)
    assert nav.go_to_line("2:99") is True
    assert _caret(tab) == (2, 5)
    window.destroy()


@needs_display
@pytest.mark.parametrize("text", ["0", "5", "abc", "", "2:0"])
def test_an_invalid_line_keeps_the_caret_and_says_why(tmp_path, text):
    tab, window = _viewer(tmp_path)
    nav = tab.navigation
    assert nav.go_to_line("2:2")
    nav.open_go_to_line()
    nav.line_entry.set_text(text)
    nav.line_entry.emit("activate")
    assert _caret(tab) == (2, 2)
    assert nav.line_open() and nav.line_status.get_text()
    window.destroy()


@needs_display
def test_the_readout_counts_characters_not_bytes(tmp_path):
    tab, window = _viewer(tmp_path)
    buffer = tab.text_view.get_buffer()
    buffer.place_cursor(buffer.get_iter_at_line_offset(0, 11))
    assert tab.navigation.position_label.get_text() == "Ln 1, Col 12"
    window.destroy()


@needs_display
def test_the_readout_follows_an_external_reload(tmp_path):
    tab, window = _viewer(tmp_path)
    try:
        # Set the pre-reload caret without starting a GTK scroll animation.
        # Go to Line and its focus behavior have separate tests above.
        buffer = tab.text_view.get_buffer()
        buffer.place_cursor(buffer.get_iter_at_line_offset(2, 3))
        assert tab.navigation.position_label.get_text() == "Ln 3, Col 4"
        (tmp_path / "notes.txt").write_text("one\n", encoding="utf-8")
        assert wait_until(lambda: tab.text() == "one\n", iterate=iterate_gtk)
        assert tab.navigation.position_label.get_text() == "Ln 2, Col 1"
    finally:
        tab.disconnect_handlers()
        window.destroy()
