"""Answer WM-07 only while a retained component fixture activates its app.

This is explicit fixture setup, never native recovery acceptance. Keep accepted
config when it differs from a backup; otherwise restore the matching snapshot.
No other dialog or normal application launch is intercepted.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from tests.acceptance.isolation import require_isolated_environment


def activate_saved_workspace_fixture(
    app: Any, *, before_response: Callable[[Any], None] | None = None,
) -> int | None:
    """Activate one isolated component app, disclosing any dialog API response."""
    require_isolated_environment(__file__)
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import GLib, Gtk

    responses = []
    failures: list[Exception] = []

    def choose() -> bool:
        for dialog in Gtk.Window.list_toplevels():
            if (isinstance(dialog, Gtk.MessageDialog) and dialog.get_mapped()
                    and dialog.get_title() == "Recover last workspace?"
                    and dialog.props.text == "Recover last workspace?"):
                response = (Gtk.ResponseType.APPLY
                            if dialog.get_widget_for_response(Gtk.ResponseType.APPLY) is not None
                            else Gtk.ResponseType.YES)
                if before_response is not None:
                    try:
                        before_response(dialog)
                    except Exception as error:
                        # GTK otherwise logs callback exceptions and keeps the
                        # modal loop running. Cancel setup and propagate below.
                        failures.append(error)
                        response = Gtk.ResponseType.CANCEL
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
    if failures:
        raise failures[0]
    return responses[0] if responses else None
