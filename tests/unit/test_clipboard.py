import types

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gdk, Gtk, Vte

from aterm.terminal import TerminalClipboard, clipboard_action
from display_marker import display_available  # noqa: E402


def display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


# ---- pure decision logic (no display needed) ---------------------------


def test_ctrl_c_with_selection_is_copy():
    assert (
        clipboard_action(
            Gdk.KEY_c, Gdk.ModifierType.CONTROL_MASK, has_selection=True
        )
        == "copy"
    )


def test_ctrl_c_without_selection_forwards():
    assert (
        clipboard_action(
            Gdk.KEY_c, Gdk.ModifierType.CONTROL_MASK, has_selection=False
        )
        is None
    )


def test_ctrl_shift_c_is_left_to_vte():
    assert (
        clipboard_action(
            Gdk.KEY_c,
            Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK,
            has_selection=True,
        )
        is None
    )


def test_ctrl_alt_c_is_not_intercepted():
    assert (
        clipboard_action(
            Gdk.KEY_c,
            Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK,
            has_selection=True,
        )
        is None
    )


def test_plain_c_is_not_intercepted():
    assert clipboard_action(Gdk.KEY_c, 0, has_selection=True) is None


def test_uppercase_c_with_control_is_copy():
    assert (
        clipboard_action(
            Gdk.KEY_C, Gdk.ModifierType.CONTROL_MASK, has_selection=True
        )
        == "copy"
    )


@pytest.mark.parametrize(
    "state",
    [
        Gdk.ModifierType.CONTROL_MASK,
        Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK,
        Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.MOD1_MASK,
    ],
)
def test_ctrl_v_decision(state):
    expected = "paste" if state == Gdk.ModifierType.CONTROL_MASK else None
    assert clipboard_action(Gdk.KEY_v, state, has_selection=False) == expected


# ---- controller wiring ------------------------------------------------


class FakeVte:
    def __init__(self):
        self.selection = False
        self.copied = []
        self.pasted = 0
        self.context_menu = None

    def get_has_selection(self):
        return self.selection

    def copy_clipboard_format(self, fmt):
        self.copied.append(fmt)

    def paste_clipboard(self):
        self.pasted += 1

    def set_context_menu(self, menu):
        self.context_menu = menu


def _ctrl(keyval, state):
    return types.SimpleNamespace(keyval=keyval, state=state)


pytestmark_menu = pytest.mark.skipif(
    not display_available(), reason="no display available"
)


@pytestmark_menu
def test_context_menu_is_installed_with_copy_and_paste():
    vte = FakeVte()
    clipboard = TerminalClipboard(vte)
    assert vte.context_menu is clipboard.menu
    labels = [item.get_label() for item in clipboard.menu.get_children()]
    assert labels == ["Copy", "Paste"]


@pytestmark_menu
def test_copy_sensitivity_follows_the_selection():
    vte = FakeVte()
    clipboard = TerminalClipboard(vte)
    assert clipboard.copy_item.get_sensitive() is False
    vte.selection = True
    clipboard.on_selection_changed()
    assert clipboard.copy_item.get_sensitive() is True
    vte.selection = False
    clipboard.on_selection_changed()
    assert clipboard.copy_item.get_sensitive() is False


@pytestmark_menu
def test_copy_selection_is_gated_on_a_selection():
    vte = FakeVte()
    clipboard = TerminalClipboard(vte)
    assert clipboard.copy_selection() is False
    assert vte.copied == []
    vte.selection = True
    assert clipboard.copy_selection() is True
    assert vte.copied == [Vte.Format.TEXT]


@pytestmark_menu
def test_ctrl_c_forwards_without_selection_and_copies_with_one():
    vte = FakeVte()
    clipboard = TerminalClipboard(vte)
    event = _ctrl(Gdk.KEY_c, Gdk.ModifierType.CONTROL_MASK)
    assert clipboard.on_key_press(event) is False
    vte.selection = True
    assert clipboard.on_key_press(event) is True
    assert vte.copied == [Vte.Format.TEXT]


@pytestmark_menu
def test_ctrl_v_consumes_the_event_and_pastes():
    vte = FakeVte()
    clipboard = TerminalClipboard(vte)
    assert (
        clipboard.on_key_press(
            _ctrl(Gdk.KEY_v, Gdk.ModifierType.CONTROL_MASK)
        )
        is True
    )
    assert vte.pasted == 1


@pytestmark_menu
def test_menu_actions_use_the_same_handlers():
    vte = FakeVte()
    clipboard = TerminalClipboard(vte)
    copy_item, paste_item = clipboard.menu.get_children()
    vte.selection = True
    copy_item.activate()
    paste_item.activate()
    assert vte.copied == [Vte.Format.TEXT]
    assert vte.pasted == 1
