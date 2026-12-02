"""Path helpers and the text used by the file-tab menu.

Everything here is pure so the menu's behaviour can be tested without a
display: which strings get copied, and what File Info reports.
"""

from __future__ import annotations

import os
import stat as stat_module
import time

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio  # noqa: E402


def file_name(path: str) -> str:
    """Base name of a file path, tolerating a trailing separator."""
    cleaned = path.rstrip(os.sep) or path
    return os.path.basename(cleaned) or cleaned


def directory(path: str) -> str:
    return os.path.dirname(os.path.abspath(path))


def relative_path(path: str, project_root: str) -> str:
    """Path relative to the project root; ``../…`` when it lies outside."""
    try:
        return os.path.relpath(os.path.abspath(path), os.path.abspath(project_root))
    except ValueError:
        return os.path.abspath(path)


def file_uri(path: str) -> str:
    return Gio.File.new_for_path(os.path.abspath(path)).get_uri()


def format_size(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    for unit in ("KiB", "MiB", "GiB"):
        size /= 1024.0
        if size < 1024 or unit == "GiB":
            return f"{size:.1f} {unit}"
    return f"{size:.1f} GiB"


def format_mode(mode: int) -> str:
    return stat_module.filemode(mode)


def format_info(
    *,
    absolute: str,
    relative: str,
    size: int,
    modified: float,
    mode: int,
    editable: bool,
    is_link: bool,
    link_target: str | None = None,
    writable: bool = True,
    hard_links: int = 1,
) -> str:
    """The body of the File Info dialog."""
    lines = [
        f"Path:       {absolute}",
        f"Project:    {relative}",
        f"Size:       {format_size(size)} ({size} bytes)",
        f"Modified:   {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(modified))}",
        f"Permissions: {format_mode(mode)}",
        f"Editable:   {'yes' if editable else 'no (read-only)'}",
        f"Access:     {'read-write' if writable else 'read-only on disk'}",
        f"Hard links: {hard_links}",
        f"Symlink:    {'yes -> ' + link_target if is_link and link_target else ('yes' if is_link else 'no')}",
    ]
    return "\n".join(lines)
