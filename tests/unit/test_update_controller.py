"""Update offers leave focus, terminal lifetime and closed-window state alone."""

from concurrent.futures import Future
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
import pytest

from display_marker import needs_display
from aterm.update_controller import UpdateController
from aterm.updates import Release, UpdateError
from tests.waiting import iterate_gtk, wait_until

pytestmark = needs_display


@pytest.fixture
def controller():
    jobs, restarts = [], []
    value = UpdateController(lambda work, done: jobs.append((work, done)),
                             closing=lambda: False, restart=restarts.append)
    window = Gtk.Window()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    window.add(box)
    value.attach(box)
    window.show_all()
    yield value, jobs, restarts, window
    value.close()
    window.destroy()


def finish(jobs, result=None, error=None):
    _, callback = jobs.pop(0)
    future = Future()
    if error:
        future.set_exception(error)
    else:
        future.set_result(result)
    callback(future)


def release():
    return Release("v1.4.0", "unused-source", "unused-checksum")


def label(value):
    return value.bar.get_content_area().get_children()[0].get_text()


def test_automatic_check_is_queued_and_equal_version_is_silent(controller, monkeypatch):
    value, jobs, _, _ = controller
    monkeypatch.delenv("ATERM_DISABLE_UPDATE_CHECK", raising=False)
    value.start()
    assert len(jobs) == 1 and value.bar is None
    finish(jobs, ("1.3.0", None))
    assert value.bar is None


def test_offline_startup_is_silent_but_manual_check_offers_retry(controller):
    value, jobs, _, _ = controller
    value.check()
    finish(jobs, error=UpdateError("offline"))
    assert value.bar is None
    value.check(manual=True)
    assert label(value) == "Checking for updates…"
    finish(jobs, error=UpdateError("offline"))
    assert "Could not check" in label(value)


def test_later_performs_no_install_and_install_requires_explicit_action(controller):
    value, jobs, _, _ = controller
    value.check()
    finish(jobs, ("v1.3.0", release()))
    assert "1.4.0" in label(value) and "1.3.0" in label(value)
    assert not jobs
    value.bar.response(2)  # Later
    assert not value.bar.get_visible() and not jobs
    value.check(manual=True)
    finish(jobs, ("1.3.0", release()))
    value.bar.response(1)  # Install update
    assert "You can keep working" in label(value)
    assert len(jobs) == 1
    value.install()
    assert len(jobs) == 1


def test_install_success_offers_restart_without_restarting_automatically(controller):
    value, jobs, restarts, _ = controller
    value.check()
    finish(jobs, ("1.3.0", release()))
    value.install()
    target = Path("/installed release")
    finish(jobs, target)
    assert "sessions will keep running" in label(value) and not restarts
    value.bar.response(2)  # Later
    assert not restarts
    value.check(manual=True)
    value.bar.response(1)  # Restart now
    assert restarts == [target]


def test_install_failure_is_visible_and_retryable(controller):
    value, jobs, restarts, _ = controller
    value.check()
    finish(jobs, ("1.3.0", release()))
    value.install()
    finish(jobs, error=UpdateError("checksum mismatch"))
    assert "checksum mismatch" in label(value) and not restarts
    value.bar.response(1)
    assert len(jobs) == 1


@pytest.mark.parametrize("phase", ["check", "install"])
def test_late_worker_results_do_not_touch_closed_widgets(controller, phase):
    value, jobs, restarts, window = controller
    value.check()
    if phase == "install":
        finish(jobs, ("1.3.0", release()))
        value.install()
    value.close()
    window.destroy()
    finish(jobs, ("1.3.0", release()) if phase == "check" else Path("/new"))
    assert not restarts


def test_automatic_checks_can_be_disabled_without_disabling_manual_check(controller, monkeypatch):
    value, jobs, _, _ = controller
    monkeypatch.setenv("ATERM_DISABLE_UPDATE_CHECK", "1")
    value.start()
    assert not jobs
    value.check(manual=True)
    assert len(jobs) == 1


def test_offer_does_not_move_the_existing_keyboard_focus(controller):
    value, jobs, _, window = controller
    entry = Gtk.Entry()
    window.get_child().pack_end(entry, False, False, 0)
    entry.show()
    entry.grab_focus()
    assert window.get_focus() is entry
    value.check()
    finish(jobs, ("1.3.0", release()))
    iterate_gtk()
    assert window.get_focus() is entry


def test_restart_cancel_leaves_the_window_and_current_install_running(tmp_path, monkeypatch):
    from aterm.app import create_application
    from gui_helpers import build_test_window
    app = create_application()
    app.config_path = tmp_path / "config.json"
    app.window = build_test_window(app)
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda: False)
    try:
        app.on_restart_updated(Path("/new"))
        assert app.window is not None and app.restart_target is None and not app._closing
    finally:
        app.window.destroy()
        app.work.close()


def test_failed_workspace_snapshot_aborts_restart_and_keeps_window_open(tmp_path, monkeypatch):
    from aterm.app import create_application
    from gui_helpers import build_test_window
    app = create_application()
    app.window = build_test_window(app)
    app.config_path = tmp_path / "config.json"
    app._workspace_started = True
    jobs = []
    errors = []
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda: True)
    monkeypatch.setattr(app.work, "submit_file", lambda work, done: jobs.append((work, done)))
    monkeypatch.setattr("aterm.app.dialogs.show_error", lambda *args: errors.append(args))
    monkeypatch.setattr("aterm.app.schedule_restart", lambda *_: pytest.fail("snapshot failed"))
    try:
        app.on_restart_updated(Path("/new"))
        finish(jobs, error=OSError("disk full"))
        assert errors and app.window is not None and app.window.get_sensitive()
        assert not app._closing and app.restart_target is None
    finally:
        app.window.destroy()
        app.work.close()


def test_restart_saves_workspace_and_schedules_waiter_before_normal_gui_close(tmp_path, monkeypatch):
    from aterm.app import create_application
    from gui_helpers import build_test_window
    app = create_application()
    app.window = build_test_window(app)
    app.window.connect("destroy", app._on_window_destroyed)
    app.config_path = tmp_path / "config.json"
    app._workspace_started = True
    targets = []
    monkeypatch.setattr(app.viewers, "confirm_dirty", lambda: True)
    monkeypatch.setattr("aterm.app.schedule_restart", targets.append)
    app.on_restart_updated(Path("/new"))
    assert wait_until(lambda: app.window is None, timeout=3, iterate=iterate_gtk)
    assert targets == [Path("/new")]
