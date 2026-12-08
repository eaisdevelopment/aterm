"""D6 menu uses real persistence, rejects stale writes and ignores closed-window callbacks."""

from concurrent.futures import Future

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from display_marker import needs_display
from aterm import interface_preferences as settings
from aterm.interface_controls import InterfaceTextSize

pytestmark = needs_display


def fixture(tmp_path):
    jobs, applied = [], []
    def submit(work, done):
        jobs.append((work, done))
    control = InterfaceTextSize(tmp_path / "interface.json", submit)
    window = Gtk.Window()
    control.attach(window, applied.append)
    assert not jobs  # Merely constructing/attaching chrome starts no worker.
    control.start()
    control.start()
    assert len(jobs) == 1  # Repeated activation cannot start another read.
    def finish():
        work, done = jobs.pop(0)
        future = Future()
        try:
            future.set_result(work())
        except Exception as error:
            future.set_exception(error)
        done(future)
    return control, window, applied, finish


def test_menu_persists_then_applies_size_and_restores_desktop_default(tmp_path):
    control, window, applied, finish = fixture(tmp_path)
    try:
        assert not control._items[150].get_sensitive()
        finish()
        assert applied == [100]
        control._items[150].set_active(True)
        assert applied == [100] and not control.path.exists()
        finish()
        assert applied == [100, 150]
        assert settings.load_preferences(control.path).preferences.text_scale == 150
        control._items[100].set_active(True)
        finish()
        assert applied == [100, 150, 100]
        assert settings.load_preferences(control.path).preferences.text_scale == 100
    finally:
        window.destroy()


def test_external_change_is_not_overwritten_or_applied(tmp_path, monkeypatch):
    errors = []
    monkeypatch.setattr('aterm.interface_controls.dialogs.show_error', lambda *args: errors.append(args))
    control, window, applied, finish = fixture(tmp_path)
    try:
        finish()
        control._items[200].set_active(True)
        control.path.write_bytes(b'{"version":1,"text_scale":125}')
        finish()
        assert applied == [100]
        assert settings.load_preferences(control.path).preferences.text_scale == 125
        assert errors and control._items[100].get_active()
    finally:
        window.destroy()


def test_close_while_loading_does_not_apply_to_a_dead_window(tmp_path):
    control, window, applied, finish = fixture(tmp_path)
    window.destroy()
    finish()
    assert applied == [] and not control._ready


def test_fresh_controls_load_the_last_saved_choice(tmp_path):
    control, window, applied, finish = fixture(tmp_path)
    finish()
    control._items[175].set_active(True)
    finish()
    window.destroy()
    control, window, applied, finish = fixture(tmp_path)
    try:
        finish()
        assert applied == [175] and control._items[175].get_active()
    finally:
        window.destroy()
