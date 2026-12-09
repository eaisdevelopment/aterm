"""The test pump must service lower-priority work like a running GTK loop."""

from gi.repository import GLib

from tests.waiting import iterate_gtk, wait_until


def test_ready_timer_does_not_starve_lower_priority_work() -> None:
    """Sleeping after one dispatch must not keep an idle source waiting forever."""
    context = GLib.MainContext.default()
    observed = []
    timer = GLib.timeout_source_new(1)
    timer.set_priority(GLib.PRIORITY_DEFAULT)
    timer.set_callback(lambda *_: GLib.SOURCE_CONTINUE)
    idle = GLib.idle_source_new()
    idle.set_priority(GLib.PRIORITY_LOW)
    idle.set_callback(lambda *_: observed.append(True) or GLib.SOURCE_REMOVE)
    try:
        timer.attach(context)
        timer.set_ready_time(GLib.get_monotonic_time() - 1)
        idle.attach(context)
        assert wait_until(lambda: bool(observed), timeout=.15, iterate=iterate_gtk)
    finally:
        timer.destroy()
        idle.destroy()
