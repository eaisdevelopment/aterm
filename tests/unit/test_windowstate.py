import json
from unittest.mock import Mock

import pytest

from tests.waiting import iterate_gtk, wait_until

from aterm.windowstate import (
    MIN_WIDTH,
    WindowGeometry,
    clamp_to_screen,
    geometry_path,
    load_geometry,
    save_geometry,
)


def test_geometry_round_trips(tmp_path):
    path = geometry_path(tmp_path / "aterm" / "config.json")
    save_geometry(path, WindowGeometry(1200, 800, 40, 60, False))

    assert load_geometry(path) == WindowGeometry(1200, 800, 40, 60, False)
    assert path.name == "window.json"


def test_missing_or_corrupt_files_yield_none(tmp_path):
    path = tmp_path / "window.json"
    assert load_geometry(path) is None
    path.write_text("{not json", encoding="utf-8")
    assert load_geometry(path) is None
    path.write_text(json.dumps({"width": 10, "height": 10}), encoding="utf-8")
    assert load_geometry(path) is None


def test_a_saved_size_below_the_minimum_is_ignored(tmp_path):
    path = tmp_path / "window.json"
    path.write_text(json.dumps({"width": MIN_WIDTH - 1, "height": 600}), encoding="utf-8")
    assert load_geometry(path) is None


def test_geometry_is_clamped_to_the_screen():
    huge = WindowGeometry(9000, 9000, 8000, 8000, False)
    clamped = clamp_to_screen(huge, 1920, 1080)

    assert clamped.width == 1920
    assert clamped.height == 1080
    assert clamped.x <= 1920 - 48
    assert clamped.y <= 1080 - 48


def test_a_window_restored_above_the_screen_is_pulled_down():
    clamped = clamp_to_screen(WindowGeometry(800, 600, -400, -50), 1920, 1080)
    assert clamped.y == 0
    assert clamped.x >= 48 - 800


def test_a_window_without_a_position_stays_positionless():
    clamped = clamp_to_screen(WindowGeometry(800, 600, None, None), 1920, 1080)
    assert clamped.x is None and clamped.y is None


def test_the_file_is_written_privately(tmp_path):
    path = tmp_path / "window.json"
    save_geometry(path, WindowGeometry(900, 700))
    assert (path.stat().st_mode & 0o777) == 0o600


@pytest.fixture
def window_factory():
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    result = Gtk.init_check()
    available = bool(result[0]) if isinstance(result, tuple) else bool(result)
    if not available:
        pytest.skip("no display available")

    windows = []

    def create():
        window = Gtk.Window()
        windows.append(window)
        return window

    yield create

    for window in windows:
        window.destroy()


def test_immediate_close_saves_the_resize_before_the_debounce(
    tmp_path, monkeypatch, window_factory,
):
    from aterm import window_geometry

    monkeypatch.setattr(window_geometry, "SAVE_DELAY_MS", 30_000)
    config_path = tmp_path / "aterm" / "config.json"
    path = geometry_path(config_path)
    window = window_factory()
    window.set_default_size(760, 540)
    # GTK can apply a pending resize as part of unmapping the window.
    sizes_at_unmap = []
    window.connect("unmap", lambda widget: sizes_at_unmap.append(widget.get_size()))
    window_geometry.WindowGeometryTracker(window, config_path)
    window.show()
    assert wait_until(window.get_mapped, iterate=iterate_gtk)
    window.resize(780, 560)

    assert load_geometry(path) is None
    on_wayland = window.get_display().__gtype__.name == "GdkWaylandDisplay"
    window.destroy()
    saved = load_geometry(path)
    assert saved is not None
    assert sizes_at_unmap == [(saved.width, saved.height)]
    if on_wayland:
        assert saved.x is None and saved.y is None

    reopened = window_factory()
    window_geometry.WindowGeometryTracker(reopened, config_path)
    assert reopened.get_size() == (saved.width, saved.height)


def test_configured_size_is_saved_while_the_window_is_open(tmp_path, window_factory):
    from aterm.window_geometry import WindowGeometryTracker

    config_path = tmp_path / "aterm" / "config.json"
    path = geometry_path(config_path)
    window = window_factory()
    window.set_default_size(760, 540)
    WindowGeometryTracker(window, config_path)
    window.show()
    assert wait_until(window.get_mapped, iterate=iterate_gtk)
    window.resize(820, 600)
    assert wait_until(lambda: load_geometry(path) is not None, iterate=iterate_gtk)
    saved = load_geometry(path)
    assert (saved.width, saved.height) == window.get_size()
    assert window.get_mapped()


def test_maximize_configures_keep_the_last_normal_allocation(tmp_path):
    from aterm.window_geometry import WindowGeometryTracker

    config_path = tmp_path / "config.json"
    callbacks = {}
    window = Mock()
    window.connect.side_effect = callbacks.__setitem__
    window.get_screen.return_value = None
    window.get_size.return_value = (810, 570)
    window.is_maximized.return_value = False
    WindowGeometryTracker(window, config_path)
    callbacks["size-allocate"](window, None)

    window.get_size.return_value = (1600, 976)
    callbacks["configure-event"](window, None)
    callbacks["configure-event"](window, None)
    window.is_maximized.return_value = True
    callbacks["unmap"](window)

    assert load_geometry(geometry_path(config_path)) == WindowGeometry(
        810, 570, maximized=True
    )
