"""File context-menu actions shared by the viewer and the Files tree.

Building the menu as a list of actions keeps the ordering, the labels and the
sensitivity rules testable without a display; the GTK menu is a thin rendering
of this list.
"""

from __future__ import annotations

from dataclasses import dataclass
import os

from aterm import filepaths

COPY_FILE_NAME = "copy_file_name"
COPY_RELATIVE = "copy_relative"
COPY_ABSOLUTE = "copy_absolute"
COPY_DIRECTORY = "copy_directory"
COPY_URI = "copy_uri"
COPY_TEXT = "copy_text"
SAVE = "save"
SAVE_AS = "save_as"
RELOAD = "reload"
DISCARD_RELOAD = "discard_reload"
REVEAL = "reveal"
OPEN_EXTERNAL = "open_external"
OPEN_TERMINAL = "open_terminal"
FILE_INFO = "file_info"
LINE_NUMBERS = "line_numbers"
WRAP_LINES = "wrap_lines"
CLOSE_TAB = "close_tab"
CLOSE_OTHERS = "close_others"


@dataclass(frozen=True)
class MenuAction:
    id: str
    label: str
    enabled: bool = True
    checkable: bool = False
    checked: bool = False
    separator_before: bool = False


_PATH_ACTIONS = (
    MenuAction(COPY_FILE_NAME, "Copy File Name"),
    MenuAction(COPY_RELATIVE, "Copy Relative Path"),
    MenuAction(COPY_ABSOLUTE, "Copy Absolute Path"),
    MenuAction(COPY_DIRECTORY, "Copy Directory Path"),
    MenuAction(COPY_URI, "Copy File URI"),
)


def copy_path_actions() -> tuple[MenuAction, ...]:
    """Return the path-only actions in display order."""
    return _PATH_ACTIONS


def copy_path_value(action_id: str, path: str, project_root: str) -> str | None:
    """Resolve a path-copy action for the chosen item."""
    if action_id == COPY_FILE_NAME:
        return filepaths.file_name(path)
    if action_id == COPY_RELATIVE:
        return filepaths.relative_path(path, project_root)
    if action_id == COPY_ABSOLUTE:
        return os.path.abspath(path)
    if action_id == COPY_DIRECTORY:
        return filepaths.directory(path)
    if action_id == COPY_URI:
        return filepaths.file_uri(path)
    return None


def actions_for(
    *,
    editable: bool,
    dirty: bool,
    exists: bool,
    line_numbers: bool,
    has_other_tabs: bool,
    wrap_lines: bool = False,
) -> list[MenuAction]:
    """The menu for one file tab, in display order."""
    return [
        *copy_path_actions(),
        MenuAction(COPY_TEXT, "Copy All Text"),
        MenuAction(
            SAVE,
            "Save",
            enabled=editable and dirty and exists,
            separator_before=True,
        ),
        MenuAction(SAVE_AS, "Save As…", enabled=editable),
        MenuAction(RELOAD, "Reload from Disk", enabled=not dirty, separator_before=True),
        MenuAction(
            DISCARD_RELOAD,
            "Discard Changes and Reload",
            enabled=dirty,
        ),
        MenuAction(
            REVEAL,
            "Reveal in File Manager",
            enabled=exists,
            separator_before=True,
        ),
        MenuAction(
            OPEN_EXTERNAL,
            "Open in External Editor",
            enabled=exists and not dirty,
        ),
        MenuAction(OPEN_TERMINAL, "Open Terminal Here", enabled=True),
        MenuAction(FILE_INFO, "File Info…", separator_before=True),
        MenuAction(
            LINE_NUMBERS,
            "Show Line Numbers",
            checkable=True,
            checked=line_numbers,
            separator_before=True,
        ),
        MenuAction(WRAP_LINES, "Wrap Lines", checkable=True, checked=wrap_lines),
        MenuAction(CLOSE_TAB, "Close Tab", separator_before=True),
        MenuAction(CLOSE_OTHERS, "Close Other File Tabs", enabled=has_other_tabs),
    ]
