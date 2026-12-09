"""Recover a configuration through the real startup dialog and private tmux."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from isolation import require_isolated_environment, require_process_scope

require_isolated_environment(__file__)
require_process_scope()

from activity_dashboard_live import check, key, until  # noqa: E402
from aterm.app import create_application  # noqa: E402
from aterm.config import resolve_config_path, save_config  # noqa: E402
from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal  # noqa: E402
from aterm.tmux import create_session_argv, kill_session_argv, resolve_tmux_path  # noqa: E402
from gi.repository import GLib, Gtk  # noqa: E402
from workspace_startup_fixture import activate_saved_workspace_fixture  # noqa: E402

PROJECT_ID = "p_recovery"
VISIBLE = Terminal("t_recovery", "Synthetic terminal")
HIDDEN = Terminal("t_retained", "Retained terminal")
FOREIGN = Terminal("t_foreign", "External terminal")


def snapshot_config_tree(root: Path) -> dict[str, tuple[int, str]]:
    """Compare every private config entry, including nested D30 history."""
    entries: dict[str, tuple[int, str]] = {}
    total_bytes = 0

    def visit(path: Path, depth: int) -> None:
        nonlocal total_bytes
        if depth > 8 or len(entries) >= 256:
            raise AssertionError("private configuration snapshot exceeds fixture bounds")
        mode = path.lstat().st_mode
        relative = str(path.relative_to(root))
        if stat.S_ISDIR(mode):
            entries[relative] = (mode, "directory")
            for child in sorted(path.iterdir()):
                visit(child, depth + 1)
        elif stat.S_ISLNK(mode):
            entries[relative] = (mode, os.readlink(path))
        elif stat.S_ISREG(mode):
            with path.open("rb") as stream:
                data = stream.read(32 * 1024**2 + 1)
            total_bytes += len(data)
            if len(data) > 32 * 1024**2 or total_bytes > 384 * 1024**2:
                raise AssertionError("private configuration bytes exceed fixture bounds")
            entries[relative] = (mode, hashlib.sha256(data).hexdigest())
        else:
            raise AssertionError(f"unexpected configuration entry type: {relative}")

    visit(root, 0)
    return entries


def startup(stage: str, tmux: str, config: Path) -> None:
    app = create_application(tmux)
    check(f"{stage}.private", app.register(None) and not app.get_is_remote())

    previews: list[str] = []
    if stage != "initial":
        seen_dialogs: set[Gtk.MessageDialog] = set()

        def respond() -> bool:
            dialog = next((window for window in Gtk.Window.list_toplevels()
                           if isinstance(window, Gtk.MessageDialog) and window.get_mapped()
                           and window.get_title() == "Cannot read configuration"), None)
            if dialog is None or dialog in seen_dialogs:
                return GLib.SOURCE_CONTINUE
            seen_dialogs.add(dialog)
            previews.append(dialog.props.secondary_text)
            if stage == "cancelled":
                dialog.response(Gtk.ResponseType.CLOSE)
                return GLib.SOURCE_REMOVE
            chooser = next(child for child in dialog.get_message_area().get_children()
                           if isinstance(child, Gtk.ComboBoxText))
            chooser.set_active(0)
            if len(previews) == 1:
                backup = config.with_name("config.json.bak")
                backup.write_bytes(backup.read_bytes() + b"\n")
            restore = dialog.get_widget_for_response(Gtk.ResponseType.APPLY)
            restore.grab_focus()
            GLib.idle_add(key, dialog, "Return", os.environ["GDK_BACKEND"], ["xdotool"])
            return GLib.SOURCE_CONTINUE if len(previews) == 1 else GLib.SOURCE_REMOVE

        GLib.timeout_add(20, respond)

    verified_copy = False

    def verify_installed_copy(_dialog=None) -> None:
        nonlocal verified_copy
        # Configuration restore precedes WM-07. Its separately requested
        # Restore Latest can legitimately serialize config again, so inspect
        # the exact installed bytes before that additional startup decision.
        backup = config.with_name("config.json.bak")
        check("restored.exact-copy", config.read_bytes() == backup.read_bytes(),
              checkpoint="before separate workspace startup choice")
        verified_copy = True

    if stage == "restored":
        activate_saved_workspace_fixture(app, before_response=verify_installed_copy)
        if not verified_copy:  # No workspace history was available to offer.
            verify_installed_copy()
    else:
        app.do_activate()
    if stage == "cancelled":
        detail, = previews
        # The preview must describe the selected backup's declared schema,
        # which can differ from the current loader's schema after migration.
        # Read that independent document, not the preview/loader metadata.
        version = json.loads(config.with_name("config.json.bak").read_bytes())["version"]
        check("preview.valid-copy", str(config.with_name("config.json.bak")) in detail
              and f"Version {version} · Groups 1 · Projects 1 · Terminals 1 · Outside layout 1" in detail
              and "Modified " in detail and ".pre-v3" not in detail, preview=detail)
        check("cancelled.no-workspace", app.window is None)
        return

    if stage == "restored":
        check("restored.fresh-confirmation", len(previews) == 2 and "changed" in previews[1])
    window = app.window
    check(f"{stage}.mapped", window is not None and until(window.get_mapped))
    try:
        check(f"{stage}.loaded", app.state.groups[0].name == "Original profile")
        app.navigator.select_project(PROJECT_ID)
        check(f"{stage}.attached", until(lambda:
              (tab := app.workspace.tab_for(PROJECT_ID, VISIBLE.id)) is not None and tab._attached))
        check(f"{stage}.retained", [entry.terminal.id for entry in app.state.outside_layout]
              == [HIDDEN.id])
        check(f"{stage}.foreign-unowned", [terminal.id for group in app.state.groups
              for project in group.projects for terminal in project.terminals] == [VISIBLE.id])
    finally:
        window.destroy()


def main() -> None:
    config = resolve_config_path()
    tmux = resolve_tmux_path()
    if len(sys.argv) > 1:
        startup(sys.argv[1], tmux, config)
        return

    with tempfile.TemporaryDirectory(prefix="aterm-config-recovery-") as directory:
        profile = AppState(
            [Group("g_recovery", "Original profile",
                   [Project(PROJECT_ID, "Private project", directory, [VISIBLE])])],
            outside_layout=[OutsideTerminal(HIDDEN, "p_retained", "Former project")],
        )
        save_config(config, profile)
        original = config.read_bytes()
        sessions = [terminal.session_name for terminal in (VISIBLE, HIDDEN, FOREIGN)]
        try:
            for session in sessions:
                subprocess.run([*create_session_argv(tmux, session, directory), "/usr/bin/sleep", "90"],
                               check=True, timeout=5)

            def panes() -> list[str]:
                return sorted(subprocess.check_output(
                    [tmux, "-L", "aterm", "list-panes", "-a", "-F",
                     "#{session_name}:#{pane_id}:#{pane_pid}"], text=True, timeout=5,
                ).splitlines())

            def launch(stage: str) -> None:
                subprocess.run([sys.executable, __file__, stage], check=True, timeout=20)

            expected_panes = panes()
            launch("initial")
            profile.groups[0].name = "Later profile"
            save_config(config, profile)
            corrupt = b'\xff{"broken":\n'
            config.write_bytes(corrupt)
            backup = config.with_name("config.json.bak")
            invalid = config.with_name("config.json.pre-v3")
            invalid.write_bytes(b"invalid migration copy")
            files = snapshot_config_tree(config.parent)
            launch("cancelled")
            check("cancelled.files-kept",
                  files == snapshot_config_tree(config.parent), entries=len(files))
            check("cancelled.panes-kept", panes() == expected_panes)

            launch("restored")
            preserved, = config.parent.glob("config.json.unreadable-*")
            check("restored.unreadable-kept", preserved.read_bytes() == corrupt)
            check("restored.backup-exact-fixture", backup.read_bytes() == original + b"\n")
            check("restored.panes-kept", panes() == expected_panes)
        finally:
            for session in sessions:
                subprocess.run(kill_session_argv(tmux, session), capture_output=True, timeout=5)


if __name__ == "__main__":
    main()
