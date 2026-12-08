"""UI-001/004: color roles, readable pairs and strict terminal/viewer exclusion."""

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gtk, Vte

from display_marker import needs_display
from aterm.ui_style import ChromeStyle, DARK, LIGHT, key_values, role

pytestmark = needs_display


def test_tracking_never_tags_terminal_or_viewer_text_and_keeps_terminal_font():
    window = Gtk.Window()
    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    window.add(content)
    field = Gtk.Label(label="CPU")
    content.add(field)
    terminal, viewer = Vte.Terminal(), Gtk.TextView()
    viewer.get_buffer().set_text("plain source <unchanged>\n")
    content.add(terminal)
    content.add(viewer)
    before = terminal.get_font().to_string()
    manager = ChromeStyle(window)
    try:
        assert field.get_style_context().has_class("aterm-label")
        assert terminal not in manager._widgets and viewer not in manager._widgets
        assert not terminal.get_style_context().has_class("aterm-label")
        assert terminal.get_font().to_string() == before
        assert viewer.get_buffer().get_text(*viewer.get_buffer().get_bounds(), True) == "plain source <unchanged>\n"
        dynamic = Gtk.Label(label="new control")
        content.add(dynamic)
        assert dynamic.get_style_context().has_class("aterm-label")
    finally:
        window.destroy()
    assert manager._closed and manager._signals == []


def test_values_are_bold_fields_are_colored_and_markup_is_escaped():
    window = Gtk.Window()
    label = Gtk.Label()
    window.add(label)
    role(label, "value")
    ChromeStyle(window)
    try:
        key_values(label, [("Host CPU", "18.4%"), ("Project <name>", "A&B <test>")])
        assert label.get_text() == "Host CPU  18.4%\nProject <name>  A&B <test>"
        assert "<b>18.4%</b>" in label.get_label()
        assert LIGHT.field in label.get_label() or DARK.field in label.get_label()
        assert "A&amp;B &lt;test&gt;" in label.get_label()
    finally:
        window.destroy()


def test_high_contrast_does_not_override_native_colors():
    window = Gtk.Window()
    field = Gtk.Label(label="CPU")
    window.add(field)
    manager = ChromeStyle(window)
    settings = window.get_settings()
    original = settings.get_property("gtk-theme-name")
    try:
        settings.set_property("gtk-theme-name", "HighContrast")
        manager.reload()
        key_values(field, [("CPU", "100%")])
        assert "foreground=" not in field.get_label()
        assert "font-weight" in manager._provider.to_string()
        assert "background-color" not in manager._provider.to_string()
    finally:
        settings.set_property("gtk-theme-name", original)
        window.destroy()
