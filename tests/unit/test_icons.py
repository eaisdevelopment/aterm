import gi

gi.require_version("Gtk", "3.0")

from gi.repository import Gtk
from PIL import Image

from display_marker import needs_display

from aterm import icons

REQUIRED_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


def test_every_required_size_exists_as_a_transparent_png():
    for size in REQUIRED_SIZES:
        path = icons.icon_path(size)
        assert path is not None, f"missing icon for {size}px"
        with Image.open(path) as image:
            assert image.format == "PNG"
            assert image.size == (size, size)
            assert image.mode == "RGBA"
            alpha = image.getchannel("A")
            assert alpha.getextrema() == (0, 255), f"{size}px lacks transparency"


def test_icon_path_is_none_for_unsupported_sizes():
    assert icons.icon_path(17) is None


@needs_display
def test_default_icon_is_applied_when_a_display_is_available():
    assert icons.apply_default_icon() is True
    applied = Gtk.Window.get_default_icon_list()
    assert applied


def test_apply_default_icon_reports_failure_instead_of_raising(monkeypatch, tmp_path):
    monkeypatch.setattr(icons, "icon_directory", lambda: tmp_path)
    assert icons.apply_default_icon() is False


@needs_display
def test_about_logo_resolves_transparent_device_pixels_at_hidpi_scale():
    dialog = Gtk.AboutDialog()
    try:
        assert icons.apply_about_logo(dialog)
        assert dialog.get_logo_icon_name() == "aterm-about"
        theme = Gtk.IconTheme.get_for_screen(dialog.get_screen())
        logo = theme.load_icon_for_scale("aterm-about", 128, 2, Gtk.IconLookupFlags.FORCE_SIZE)
        assert (logo.get_width(), logo.get_height()) == (256, 256)
        assert logo.get_has_alpha()
        assert bytes(logo.get_pixels())[3] == 0
        dialog.show_all()
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        assert dialog.get_allocated_height() < 500
    finally:
        dialog.destroy()


def test_missing_about_logo_keeps_the_dialog_usable(monkeypatch, tmp_path):
    monkeypatch.setattr(icons, "icon_directory", lambda: tmp_path)
    assert icons.apply_about_logo(None) is False
