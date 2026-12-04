"""Prove the real window builds and maps on the test display.

``python3 -m aterm`` cannot do this on Xvfb: ``GApplication.run()`` stalls
before activation there (the same reason ``gui_launcher.py`` exists), so the
entry point is only ever observed running, never drawing. This probe uses the
application's own ``build_window`` and requires the window to be mapped.

Exit status is 0 only when a mapped window was observed.
"""

import os

# A script run by hand has no pytest isolation; refuse to touch the owner's
# server or configuration unless the shell points at a private root.
from isolation import require_isolated_environment

require_isolated_environment(__file__)

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from aterm.app import build_window, create_application  # noqa: E402
from aterm.tmux import resolve_tmux_path  # noqa: E402

app = create_application(resolve_tmux_path())
if not app.register(None) or app.get_is_remote():
    raise SystemExit("window probe could not register a private application")

display = Gdk.Display.get_default()
backend = {"GdkWaylandDisplay": "wayland", "GdkX11Display": "x11"}.get(
    display.__gtype__.name if display else ""
)
expected = os.environ.get("GDK_BACKEND")
if backend is None or (expected and backend != expected):
    raise SystemExit(f"window probe expected {expected!r}, got {backend!r}")
print(f"display backend: {backend}", flush=True)

window = build_window(app)
window.show_all()

state = {"mapped": False}
loop = GLib.MainLoop()


def _check():
    state["mapped"] = bool(window.get_mapped())
    loop.quit()
    return False


GLib.timeout_add(400, _check)
GLib.timeout_add(5000, loop.quit)
loop.run()

print("window mapped:", state["mapped"])
window.destroy()
raise SystemExit(0 if state["mapped"] else 1)
