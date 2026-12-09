"""Launch ATerm for automated GUI acceptance on a headless X server.

On this stack, GApplication.run() and an explicit Gtk.init() stall before
activation when the display is Xvfb, so this launcher initializes GTK through
normal widget construction, registers the application, and emits its activate
signal. The application object, window, tmux and terminal code
are unchanged.

Run from the repository root:

    DISPLAY=:99 GDK_BACKEND=x11 \
    XDG_CONFIG_HOME=/tmp/aterm-accept/config \
    TMUX_TMPDIR=/tmp/aterm-accept/tmux \
    NO_AT_BRIDGE=1 GTK_A11Y=none GSETTINGS_BACKEND=memory \
    python3 tests/acceptance/gui_launcher.py
"""

import os
import sys

# A script run by hand has no pytest isolation; refuse to touch the owner's
# server or configuration unless the shell points at a private root.
from isolation import require_isolated_environment

require_isolated_environment(__file__)

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from aterm.app import create_application  # noqa: E402
from aterm.tmux import resolve_tmux_path  # noqa: E402

app = create_application(resolve_tmux_path())
if not app.register(None) or app.get_is_remote():
    print("ERROR: application registration did not create a local instance", file=sys.stderr)
    raise SystemExit(1)


def check_smoke():
    for dialog in Gtk.Window.list_toplevels():
        if isinstance(dialog, Gtk.Dialog) and dialog.get_mapped():
            if (check_smoke.allow_recovery and not check_smoke.recovered
                    and isinstance(dialog, Gtk.MessageDialog)
                    and dialog.get_title() == "Recover last workspace?"):
                check_smoke.recovered = True
                response = (Gtk.ResponseType.APPLY if dialog.get_widget_for_response(Gtk.ResponseType.APPLY)
                            is not None else Gtk.ResponseType.YES)
                print("workspace recovery selected", flush=True)
                dialog.response(response)
                return GLib.SOURCE_CONTINUE
            print(f"ERROR: unexpected startup dialog: {dialog.get_title()}",
                  file=sys.stderr, flush=True)
            os._exit(1)
    if (app.window is not None and app.window.get_mapped() and app.window.get_sensitive()
            and not check_smoke.mapped):
        print("window mapped", flush=True)
        check_smoke.mapped = True
    return GLib.SOURCE_CONTINUE


check_smoke.mapped = False
check_smoke.recovered = False
check_smoke.allow_recovery = "--recover-workspace" in sys.argv[1:]
if (any(arg not in {"--smoke", "--recover-workspace"} for arg in sys.argv[1:])
        or (check_smoke.allow_recovery and "--smoke" not in sys.argv[1:])):
    raise SystemExit("Use --smoke [--recover-workspace]")
if "--smoke" in sys.argv[1:]:
    # Schedule before activation so it also sees dialogs with nested main loops.
    GLib.timeout_add(50, check_smoke)
app.activate()
if app.window is None:
    print("ERROR: activation built no window", file=sys.stderr)
    raise SystemExit(1)
app.window.connect("destroy", lambda *_: Gtk.main_quit())
Gtk.main()
