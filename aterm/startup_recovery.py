"""Let the operator choose a validated backup before opening a damaged profile."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from datetime import datetime
from pathlib import Path
from typing import TypeVar

from gi.repository import GLib, Gtk

from aterm import dialogs
from aterm.background_work import BackgroundWork
from aterm.config import (
    ConfigBackup,
    ConfigError,
    ConfigRecoveryChanged,
    ConfigRecoveryPreview,
    load_config,
    preview_config_recovery,
    restore_config_backup,
)
from aterm.model import AppState

_Result = TypeVar("_Result")
_RECOVERY_TITLE = "Cannot read configuration"
_CHANGED_NOTICE = "The configuration or the selected copy changed. Review the current copies before restoring."


def recover_startup_config(
    path: Path, *, help_url: str, work: BackgroundWork
) -> AppState | None:
    """Use the normal loader and offer explicit recovery only when it fails."""
    notice = ""
    while True:
        try:
            return load_config(path)
        except ConfigError as error:
            detail = f"ATerm did not modify the file.\n\n{error}"

        try:
            preview = _wait_for_file_work(work, lambda: preview_config_recovery(path))
        except ConfigRecoveryChanged:
            notice = _CHANGED_NOTICE
            continue

        if notice:
            detail += f"\n\n{notice}"
        backup = _choose_backup(preview, detail, help_url)
        if backup is None:
            return None

        try:
            _wait_for_file_work(work, lambda: restore_config_backup(preview, backup))
        except ConfigRecoveryChanged:
            notice = _CHANGED_NOTICE
        except ConfigError as error:
            notice = f"Restore failed.\n{error}"


def _wait_for_file_work(
    work: BackgroundWork, action: Callable[[], _Result]
) -> _Result:
    """Keep GTK responsive while the startup sequence waits for file work."""
    return wait_for_startup_work(work.submit_file, action)


def wait_for_startup_work(submit: Callable, action: Callable[[], _Result]) -> _Result:
    """Wait on the chosen existing worker without blocking GTK's main context."""
    loop = GLib.MainLoop()
    result: list[Future] = []

    def finished(future: Future) -> bool:
        result.append(future)
        loop.quit()
        return GLib.SOURCE_REMOVE

    submit(action, finished)
    loop.run()
    return result[0].result()


def _choose_backup(
    preview: ConfigRecoveryPreview, detail: str, help_url: str
) -> ConfigBackup | None:
    help_link = (help_url, "Configuration recovery guide")
    if preview.backups:
        copies = []
        for backup in preview.backups:
            modified = datetime.fromtimestamp(backup.modified_ns // 1_000_000_000).astimezone()
            copies.append(
                f"{backup.path}\n"
                f"Version {backup.version} · Groups {backup.groups} · "
                f"Projects {backup.projects} · Terminals {backup.terminals} · "
                f"Outside layout {backup.outside_layout}\n"
                f"Modified {modified:%Y-%m-%d %H:%M:%S %Z}"
            )
        detail += "\n\nReadable configuration copies\n" + "\n\n".join(copies)
    else:
        detail += "\n\nATerm found no readable configuration copies."

    if preview.preservation_error:
        detail += f"\n\nATerm could not preserve the original file: {preview.preservation_error}"
    if not preview.backups or preview.active_revision is None:
        dialogs.show_error(None, _RECOVERY_TITLE, detail, help_link=help_link)
        return None

    detail += (
        "\n\nChoose a copy to restore. The unreadable file will be kept in the same "
        f"folder under a name beginning with {preview.path.name}.unreadable-."
    )
    dialog = Gtk.MessageDialog(
        title=_RECOVERY_TITLE,
        modal=True,
        message_type=Gtk.MessageType.ERROR,
        buttons=Gtk.ButtonsType.CLOSE,
        text=_RECOVERY_TITLE,
        secondary_text=detail,
    )
    dialog.add_button("_Restore Configuration", Gtk.ResponseType.APPLY)
    dialog.set_default_response(Gtk.ResponseType.CLOSE)
    dialog.set_response_sensitive(Gtk.ResponseType.APPLY, False)

    chooser = Gtk.ComboBoxText()
    chooser.get_accessible().set_name("Configuration copy")
    for backup in preview.backups:
        chooser.append_text(backup.path.name)
    chooser.connect(
        "changed",
        lambda item: dialog.set_response_sensitive(
            Gtk.ResponseType.APPLY, item.get_active() >= 0
        ),
    )
    message_area = dialog.get_message_area()
    message_area.pack_start(chooser, False, False, 0)
    link = Gtk.LinkButton.new_with_label(*help_link)
    link.set_halign(Gtk.Align.START)
    message_area.pack_start(link, False, False, 0)
    chooser.show()
    link.show()
    try:
        response = dialog.run()
        selected = chooser.get_active()
        if response == Gtk.ResponseType.APPLY and selected >= 0:
            return preview.backups[selected]
        return None
    finally:
        dialog.destroy()
