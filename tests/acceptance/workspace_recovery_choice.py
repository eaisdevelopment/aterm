"""Explicit GTK dialog responses for component/schema checks, not native input evidence."""

from contextlib import contextmanager

@contextmanager
def respond_to_workspace_recovery(response, *, prefer_current=False):
    """Choose explicitly in the new startup modal; remove the watcher afterward."""
    from gi.repository import GLib, Gtk
    answered, pending = [], [None]

    def respond():
        dialog = next((window for window in Gtk.Window.list_toplevels()
                       if isinstance(window, Gtk.MessageDialog) and window.get_mapped()
                       and window.get_title() == "Recover last workspace?"), None)
        if dialog is None:
            return GLib.SOURCE_CONTINUE
        pending[0] = None
        answered.append(dialog.props.secondary_text)
        chosen = Gtk.ResponseType.APPLY if (prefer_current and
                    dialog.get_widget_for_response(Gtk.ResponseType.APPLY) is not None) else response
        dialog.response(chosen)
        return GLib.SOURCE_REMOVE

    pending[0] = GLib.timeout_add(20, respond)
    try:
        yield answered
    finally:
        if pending[0] is not None:
            GLib.source_remove(pending[0])

