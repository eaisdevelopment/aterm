"""Launch ATerm for automated GUI acceptance on a headless X server.

On this stack, GApplication.run() and an explicit Gtk.init() stall before
activation when the display is Xvfb, so this launcher initializes GTK through
normal widget construction, registers the application, and calls the real
do_activate() directly. The application object, window, tmux and terminal code
are unchanged.

Run from the repository root:

    DISPLAY=:99 GDK_BACKEND=x11 \
    XDG_CONFIG_HOME=/tmp/aterm-accept/config \
    TMUX_TMPDIR=/tmp/aterm-accept/tmux \
    NO_AT_BRIDGE=1 GTK_A11Y=none GSETTINGS_BACKEND=memory \
    python3 tests/acceptance/gui_launcher.py
"""

import sys

# A script run by hand has no pytest isolation; refuse to touch the owner's
# server or configuration unless the shell points at a private root.
from isolation import require_isolated_environment

require_isolated_environment(__file__)

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk

from aterm.app import create_application  # noqa: E402
from aterm.tmux import resolve_tmux_path  # noqa: E402

app = create_application(resolve_tmux_path())
if not app.register(None):
    print("ERROR: application registration failed", file=sys.stderr)
    raise SystemExit(1)
app.do_activate()
if app.window is None:
    print("ERROR: do_activate built no window", file=sys.stderr)
    raise SystemExit(1)
app.window.connect("destroy", lambda *_: Gtk.main_quit())
Gtk.main()
