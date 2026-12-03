"""Wait for an observable test condition with a monotonic deadline."""

from collections.abc import Callable
import time


def wait_until(
    predicate: Callable[[], object],
    *,
    timeout: float = 4.0,
    interval: float = 0.01,
    iterate: Callable[[], object] | None = None,
) -> bool:
    """Return whether the condition becomes true before the deadline."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if iterate is not None:
            iterate()
        if predicate():
            return True
        remaining = deadline - time.monotonic()
        if remaining > 0:
            time.sleep(min(interval, remaining))
    return False


def iterate_gtk() -> None:
    """Let one item of queued GTK work run without blocking."""
    from gi.repository import GLib

    GLib.MainContext.default().iteration(False)


def visible_dialog(parent, dialog_type):
    """Find a visible GTK dialog attached to the given window."""
    from gi.repository import Gtk

    return next((
        window for window in Gtk.Window.list_toplevels()
        if isinstance(window, dialog_type)
        and window.get_transient_for() is parent
        and window.get_visible()
    ), None)
