"""Answer WM-07 only while a retained component fixture activates its app.

This is explicit fixture setup, never native recovery acceptance. Keep accepted
config when it differs from a backup; otherwise restore the matching snapshot.
No other dialog or normal application launch is intercepted.
"""

from __future__ import annotations

import json
from typing import Any

from tests.acceptance.isolation import require_isolated_environment


def activate_saved_workspace_fixture(app: Any) -> int | None:
    """Activate one isolated component app, disclosing any dialog API response."""
    require_isolated_environment(__file__)
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk

    responses = []

    def choose() -> bool:
        for dialog in Gtk.Window.list_toplevels():
            if (isinstance(dialog, Gtk.MessageDialog) and dialog.get_mapped()
                    and dialog.get_title() == "Recover last workspace?"
                    and dialog.props.text == "Recover last workspace?"):
                response = (Gtk.ResponseType.APPLY
                            if dialog.get_widget_for_response(Gtk.ResponseType.APPLY) is not None
                            else Gtk.ResponseType.YES)
                responses.append(int(response))
                dialog.response(response)
                return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    timer = GLib.timeout_add(20, choose)
    try:
        app.do_activate()
    finally:
        if GLib.MainContext.default().find_source_by_id(timer) is not None:
            GLib.source_remove(timer)
    # Force-closed legacy fixtures need not have completed a backup yet. This
    # record describes setup, not a passing assertion that a backup existed.
    print(json.dumps({"component_startup_fixture": "Gtk.Dialog.response",
                      "responses": responses, "native_recovery_acceptance": False}), flush=True)
    return responses[0] if responses else None
