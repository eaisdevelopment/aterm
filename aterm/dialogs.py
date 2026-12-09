"""Native GTK 3 dialogs and the message text they present.

The text builders are pure so the contract (naming the session and its
processes) is testable without a display; the wrappers are thin.
"""

from __future__ import annotations

import os
from typing import Sequence

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from aterm.ui_style import run_dialog  # noqa: E402

MAX_DISPLAY_NAME = 200


def _add_destructive_button(dialog: Gtk.Dialog, label: str, response: Gtk.ResponseType) -> None:
    button = dialog.add_button(label, response)
    button.get_style_context().add_class("destructive-action")


def validate_display_name(name: str) -> str | None:
    """Return an error message, or ``None`` when the name is acceptable."""
    if not isinstance(name, str):
        return "Name must be text."
    stripped = name.strip()
    if not stripped:
        return "Name cannot be empty."
    if len(stripped) > MAX_DISPLAY_NAME:
        return f"Name is too long (maximum {MAX_DISPLAY_NAME} characters)."
    return None


def close_confirmation_text(
    terminal_name: str,
    session_name: str,
    processes: Sequence[str] = (),
    *,
    live: bool = True,
) -> tuple[str, str]:
    """Build the close-confirmation title and detail.

    A live session's detail must make clear that the session and its processes
    end, and that nothing else is affected (§5.4). An ended tab is only a
    metadata removal and must not claim to end a running session.
    """
    if not live:
        title = f"Remove {terminal_name}?"
        detail = (
            f"The tmux session {session_name} has already ended. Removing this "
            "tab only removes the ATerm entry.\n\nOther terminals and sessions "
            "are not affected."
        )
        return title, detail

    title = f"Close {terminal_name}?"
    detail = (
        f"This will end the tmux session {session_name} and every process "
        "running in it.\n\nOther terminals and sessions are not affected."
    )
    names = [
        process.strip()
        for process in processes
        if isinstance(process, str) and process.strip()
    ]
    if names:
        detail += "\n\nRunning processes:\n" + "\n".join(
            f"  • {name}" for name in names
        )
    return title, detail


def confirm_close(
    parent,
    terminal_name: str,
    session_name: str,
    processes: Sequence[str] = (),
    *,
    live: bool = True,
) -> bool:
    """Show a modal confirmation; return True only on explicit confirmation."""
    title, detail = close_confirmation_text(
        terminal_name, session_name, processes, live=live
    )
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        destroy_with_parent=True,
        message_type=Gtk.MessageType.WARNING,
        buttons=Gtk.ButtonsType.NONE,
        text=title,
        secondary_text=detail,
    )
    dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
    _add_destructive_button(dialog, "Close _Terminal", Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    response = run_dialog(dialog)
    dialog.destroy()
    return response == Gtk.ResponseType.OK


def show_error(
    parent, title: str, detail: str, *, help_link: tuple[str, str] | None = None
) -> None:
    """Show a modal error dialog."""
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        destroy_with_parent=True,
        message_type=Gtk.MessageType.ERROR,
        buttons=Gtk.ButtonsType.CLOSE,
        text=title,
        secondary_text=detail,
    )
    if help_link is not None:
        uri, label = help_link
        link = Gtk.LinkButton.new_with_label(uri, label)
        link.set_halign(Gtk.Align.START)
        dialog.get_message_area().pack_start(link, False, False, 0)
        link.show()
    run_dialog(dialog)
    dialog.destroy()


def load_layout_labels(save_first: bool) -> tuple[str, str | None]:
    """Labels for the load dialog: (plain action, save-first action or None).

    With saving first offered, the plain button says what it does - load
    without saving - because "Load Layout" beside "Save Current Layout and
    Load" reads as a second way to do the same thing (acodex finding).
    """
    if save_first:
        return "Load Without Saving", "Save Current Layout and Load"
    return "Load Layout", None


def ask_load_layout(
    parent, title: str, detail: str, save_first: bool = False
) -> str | None:
    """Ask how to load a layout, with the safest action as the default.

    Returns "save" for "Save Current Layout and Load", "load" for a plain load,
    and None for Cancel. ``save_first`` is true when a live terminal that the
    target layout omits is not recorded in any saved layout, so loading could
    leave a running agent with no way back to it.
    """
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        destroy_with_parent=True,
        message_type=Gtk.MessageType.WARNING,
        buttons=Gtk.ButtonsType.NONE,
        text=title,
        secondary_text=detail,
    )
    plain_label, confirm_label = load_layout_labels(save_first)
    dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
    save_response = Gtk.ResponseType.NONE
    if confirm_label is not None:
        _add_destructive_button(dialog, f"_{plain_label}", Gtk.ResponseType.OK)
        save_response = Gtk.ResponseType.APPLY
        dialog.add_button(f"_{confirm_label}", Gtk.ResponseType.APPLY)
        dialog.set_default_response(Gtk.ResponseType.APPLY)
    else:
        dialog.add_button(f"_{plain_label}", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
    response = run_dialog(dialog)
    dialog.destroy()
    if response == save_response:
        return "save"
    if response == Gtk.ResponseType.OK:
        return "load"
    return None


def confirm(parent, title: str, detail: str, ok_label: str = "_OK") -> bool:
    """Ask for explicit confirmation; Cancel is the default."""
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        destroy_with_parent=True,
        message_type=Gtk.MessageType.WARNING,
        buttons=Gtk.ButtonsType.NONE,
        text=title,
        secondary_text=detail,
    )
    dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
    _add_destructive_button(dialog, ok_label, Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    response = run_dialog(dialog)
    dialog.destroy()
    return response == Gtk.ResponseType.OK


def save_changes_text(file_name: str) -> tuple[str, str]:
    """Title and detail for the unsaved-changes prompt."""
    title = f"Save changes to {file_name}?"
    detail = (
        "This file has unsaved edits.\n\n"
        "Save writes them to disk and closes the tab. Discard closes the tab "
        "and loses them. Cancel keeps the tab open."
    )
    return title, detail


def conflict_text(path: str) -> tuple[str, str]:
    """Title and detail for the "file changed underneath you" prompt."""
    name = path.rsplit("/", 1)[-1] or path
    title = f"{name} changed on disk"
    detail = (
        "This file was changed by something else while you were editing it.\n\n"
        "Overwrite replaces the file with your edits. Reload discards your "
        "edits and shows the version on disk. Cancel keeps your edits and "
        "writes nothing. To keep both, cancel and use Save As."
    )
    return title, detail


def save_changes_choice(response) -> str:
    """Map a dialog response to save / discard / cancel."""
    if response == Gtk.ResponseType.OK:
        return "save"
    if response == Gtk.ResponseType.REJECT:
        return "discard"
    return "cancel"


def conflict_choice(response) -> str:
    """Map a dialog response to overwrite / reload / cancel."""
    if response == Gtk.ResponseType.OK:
        return "overwrite"
    if response == Gtk.ResponseType.REJECT:
        return "reload"
    return "cancel"


def ask_save_changes(parent, file_name: str) -> str:
    """Ask what to do about unsaved edits: save, discard, or cancel."""
    title, detail = save_changes_text(file_name)
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        destroy_with_parent=True,
        message_type=Gtk.MessageType.QUESTION,
        buttons=Gtk.ButtonsType.NONE,
        text=title,
        secondary_text=detail,
    )
    dialog.add_button("_Save", Gtk.ResponseType.OK)
    _add_destructive_button(dialog, "_Discard", Gtk.ResponseType.REJECT)
    dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
    dialog.set_default_response(Gtk.ResponseType.OK)
    response = run_dialog(dialog)
    dialog.destroy()
    return save_changes_choice(response)


def ask_conflict(parent, path: str) -> str:
    """Ask how to resolve a file that changed while it was being edited."""
    title, detail = conflict_text(path)
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        destroy_with_parent=True,
        message_type=Gtk.MessageType.WARNING,
        buttons=Gtk.ButtonsType.NONE,
        text=title,
        secondary_text=detail,
    )
    dialog.add_button("_Cancel", Gtk.ResponseType.CANCEL)
    _add_destructive_button(dialog, "_Reload from Disk", Gtk.ResponseType.REJECT)
    _add_destructive_button(dialog, "_Overwrite File", Gtk.ResponseType.OK)
    dialog.set_default_response(Gtk.ResponseType.CANCEL)
    response = run_dialog(dialog)
    dialog.destroy()
    return conflict_choice(response)


def about_details() -> dict:
    """Fields for the About dialog."""
    from aterm import __version__

    return {
        "program_name": "ATerm",
        "version": __version__,
        "comments": (
            "Your projects, terminals and files in one workspace. "
            "Terminal sessions keep running when the window closes."
        ),
        "website": "https://github.com/eaisdevelopment/aterm",
        "license": (
            "Free for personal, non-commercial use. All other rights are "
            "reserved by Essential AI Solutions LTD."
        ),
    }


def close_all_sessions_text(rows) -> tuple[str, str]:
    """Title and detail for quitting after ending every ATerm session.

    ``rows`` is a sequence of ``(group, project, terminal, processes)`` where
    ``processes`` is a list of commands or ``None`` when the lookup failed.
    Project and terminal names replace the raw session names: the operator
    recognises them, and the internal identity is not their business (STB-14).
    """
    count = len(rows)
    plural = "" if count == 1 else "s"
    title = f"Close {count} terminal session{plural} and quit?"
    lines = []
    for group, project, terminal, processes in rows:
        if processes is None:
            what = "process list unavailable"
        elif processes:
            what = ", ".join(processes)
        else:
            what = "no running processes"
        lines.append(f"  \u2022 {group} > {project} > {terminal}: {what}")
    detail = (
        f"These {count} session{plural} and the processes running in "
        f"{'it' if count == 1 else 'them'} will end:\n"
        + "\n".join(lines)
        + "\n\nThis is the current layout, not every session on the server: a "
        "live session that a layout change left out of ATerm is not listed and "
        "keeps running.\n\nSessions on other tmux servers and project files are "
        "not affected. ATerm's configuration loses only the entries for the "
        "sessions ended here."
    )
    return title, detail


def show_info(parent, title: str, detail: str) -> None:
    """A read-only information dialog."""
    dialog = Gtk.MessageDialog(
        transient_for=parent,
        modal=True,
        destroy_with_parent=True,
        message_type=Gtk.MessageType.INFO,
        buttons=Gtk.ButtonsType.CLOSE,
        text=title,
        secondary_text=detail,
    )
    run_dialog(dialog)
    dialog.destroy()


def ask_save_path(parent, current_path: str) -> str | None:
    """Choose a path for Save As; ``None`` when the user cancels."""
    dialog = Gtk.FileChooserDialog(
        title="Save As",
        transient_for=parent,
        action=Gtk.FileChooserAction.SAVE,
    )
    dialog.add_buttons(
        "_Cancel", Gtk.ResponseType.CANCEL, "_Save", Gtk.ResponseType.OK
    )
    dialog.set_do_overwrite_confirmation(True)
    dialog.set_current_name(os.path.basename(current_path) or "untitled.txt")
    folder = os.path.dirname(current_path)
    if folder and os.path.isdir(folder):
        dialog.set_current_folder(folder)
    dialog.set_default_response(Gtk.ResponseType.OK)
    response = run_dialog(dialog)
    path = dialog.get_filename() if response == Gtk.ResponseType.OK else None
    dialog.destroy()
    return path


def ask_session_path(parent, *, save: bool, folder: str) -> str | None:
    """Choose an explicit session metadata path, starting at Home or the last choice."""
    dialog = Gtk.FileChooserNative(
        title="Save Session As…" if save else "Load Session…",
        transient_for=parent, modal=True,
        action=Gtk.FileChooserAction.SAVE if save else Gtk.FileChooserAction.OPEN,
        accept_label="_Save" if save else "_Open", cancel_label="_Cancel",
    )
    dialog.set_current_folder(folder)
    dialog.set_local_only(True)
    if save:
        dialog.set_current_name("workspace.aterm.json")
        # The controller inspects and snapshots the target before its explicit
        # overwrite prompt, then checks that revision again on publication.
        dialog.set_do_overwrite_confirmation(False)
    types = Gtk.FileFilter()
    types.set_name("ATerm session files (*.json)")
    types.add_pattern("*.json")
    dialog.add_filter(types)
    all_files = Gtk.FileFilter()
    all_files.set_name("All files")
    all_files.add_pattern("*")
    dialog.add_filter(all_files)
    try:
        return dialog.get_filename() if dialog.run() == Gtk.ResponseType.ACCEPT else None
    finally:
        dialog.destroy()


def ask_display_name(parent, title: str, initial: str = "", *, strip: bool = True) -> str | None:
    """Prompt for a name; explicit filename callers preserve surrounding spaces."""
    dialog = Gtk.Dialog(
        title=title,
        transient_for=parent,
        modal=True,
        destroy_with_parent=True,
    )
    dialog.add_buttons(
        "_Cancel",
        Gtk.ResponseType.CANCEL,
        "_OK",
        Gtk.ResponseType.OK,
    )
    dialog.set_default_response(Gtk.ResponseType.OK)

    entry = Gtk.Entry(text=initial)
    entry.set_activates_default(True)
    entry.select_region(0, -1)
    content = dialog.get_content_area()
    content.add(entry)
    entry.show()
    error_label = Gtk.Label(xalign=0)
    error_label.set_line_wrap(True)
    error_label.set_no_show_all(True)
    content.add(error_label)

    def update_validation(*_args):
        error = validate_display_name(entry.get_text())
        dialog.set_response_sensitive(Gtk.ResponseType.OK, error is None)
        error_label.set_text(error or "")
        error_label.set_visible(error is not None)

    entry.connect("changed", update_validation)
    update_validation()
    response = run_dialog(dialog)
    candidate = entry.get_text().strip() if strip else entry.get_text()
    dialog.destroy()
    if response == Gtk.ResponseType.OK and validate_display_name(candidate) is None:
        return candidate
    return None
