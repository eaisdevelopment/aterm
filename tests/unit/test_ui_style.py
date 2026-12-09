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


def test_high_contrast_enabled_heading_uses_native_foreground():
    """An actionable column heading must not inherit the native muted header color."""
    from tests.waiting import iterate_gtk, wait_until
    window = Gtk.Window()
    table = Gtk.TreeView(model=Gtk.ListStore(str))
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    window.add(box)
    box.add(table)
    value = Gtk.Label(label="Host CPU 25%")
    box.add(value)
    heading = Gtk.Label(label="Process")
    role(heading, "field")
    column = Gtk.TreeViewColumn("Process", Gtk.CellRendererText(), text=0)
    column.set_widget(heading)
    column.set_clickable(True)
    table.append_column(column)
    heading.show()
    settings = window.get_settings()
    original = settings.get_property("gtk-theme-name")
    settings.set_property("gtk-theme-name", "HighContrast")
    ChromeStyle(window)
    window.show_all()
    try:
        assert wait_until(heading.get_mapped, iterate=iterate_gtk)
        context = heading.get_style_context()
        found, expected = context.lookup_color("theme_fg_color")
        assert found and heading.is_sensitive()
        def matches():
            actual = context.get_color(Gtk.StateFlags.NORMAL)
            return all(abs(getattr(actual, channel) - getattr(expected, channel)) < 0.001
                       for channel in ("red", "green", "blue", "alpha"))
        assert wait_until(matches, iterate=iterate_gtk)
        def inactive_value_matches():
            actual = value.get_style_context().get_color(Gtk.StateFlags.BACKDROP)
            return all(abs(getattr(actual, channel) - getattr(expected, channel)) < 0.001
                       for channel in ("red", "green", "blue", "alpha"))
        assert wait_until(inactive_value_matches, iterate=iterate_gtk)
        heading.set_sensitive(False)
        found, disabled = context.lookup_color("insensitive_fg_color")
        assert found
        def disabled_matches():
            actual = context.get_color(Gtk.StateFlags.INSENSITIVE)
            return all(abs(getattr(actual, channel) - getattr(disabled, channel)) < 0.001
                       for channel in ("red", "green", "blue", "alpha"))
        assert wait_until(disabled_matches, iterate=iterate_gtk)
    finally:
        settings.set_property("gtk-theme-name", original)
        window.destroy()


def test_interface_zoom_uses_one_desktop_baseline_and_excludes_content_fonts():
    from tests.waiting import iterate_gtk, wait_until
    window = Gtk.Window()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    window.add(box)
    label, viewer, terminal = Gtk.Label(label="Host CPU"), Gtk.TextView(), Vte.Terminal()
    box.add(label)
    table = Gtk.TreeView(model=Gtk.ListStore(str))
    role(table, "list")
    column = Gtk.TreeViewColumn("CPU", Gtk.CellRendererText(), text=0)
    heading = Gtk.Label(label="CPU")
    role(heading, "field")
    column.set_widget(heading)
    table.append_column(column)
    box.add(table)
    notebook = Gtk.Notebook()
    box.add(notebook)
    box.add(viewer)
    box.add(terminal)
    manager = ChromeStyle(window)
    window.show_all()
    def font(widget):
        return widget.get_style_context().get_font(Gtk.StateFlags.NORMAL).get_size()
    try:
        assert wait_until(window.get_mapped, iterate=iterate_gtk)
        baseline, contents, terminal_font = font(label), font(viewer), terminal.get_font().to_string()
        manager.set_text_scale(200)
        assert wait_until(lambda: font(label) == 2 * baseline, iterate=iterate_gtk)
        assert font(heading) == font(label) == font(table)  # Never double-scale the header.
        assert font(viewer) == contents
        assert terminal.get_font().to_string() == terminal_font
        dynamic = Gtk.Label(label="Attached")
        page = Gtk.Box()
        save = Gtk.Button(label="Save")
        page.pack_start(save, False, False, 0)
        notebook.append_page(page, dynamic)
        assert dynamic.get_style_context().has_class("aterm-ui-text")
        assert save.get_child().get_style_context().has_class("aterm-ui-text")
        manager.set_text_scale(100)
        assert wait_until(lambda: font(label) == baseline, iterate=iterate_gtk)
        assert "font-size" not in manager._provider.to_string()
    finally:
        window.destroy()
