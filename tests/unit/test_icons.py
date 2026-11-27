import gi

gi.require_version("Gtk", "3.0")

from gi.repository import Gtk
from PIL import Image

from aterm import icons

REQUIRED_SIZES = (16, 24, 32, 48, 64, 128, 256, 512)


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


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


def test_default_icon_is_applied_when_a_display_is_available():
    if not _display_available():
        return
    assert icons.apply_default_icon() is True
    applied = Gtk.Window.get_default_icon_list()
    assert applied


def test_apply_default_icon_reports_failure_instead_of_raising(monkeypatch, tmp_path):
    monkeypatch.setattr(icons, "icon_directory", lambda: tmp_path)
    assert icons.apply_default_icon() is False
