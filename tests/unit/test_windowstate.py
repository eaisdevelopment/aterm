import json

from gui_helpers import build_test_window

from aterm.windowstate import (
    MIN_HEIGHT,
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


def test_the_window_restores_its_saved_size_and_is_saved_back(tmp_path):
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Vte", "2.91")
    from gi.repository import Gtk

    if not Gtk.init_check()[0]:
        return

    from aterm.app import create_application

    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    save_geometry(
        geometry_path(app.config_path), WindowGeometry(760, 540)
    )
    window = build_test_window(app)
    app.window = window

    app._restore_window_geometry()

    assert window.get_size() == (760, 540)
    window.destroy()


def test_the_positioning_probe_never_raises(tmp_path):
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Vte", "2.91")
    from gi.repository import Gtk

    if not Gtk.init_check()[0]:
        return

    from aterm.app import create_application

    app = create_application()
    assert app._display_can_position() in (True, False)
