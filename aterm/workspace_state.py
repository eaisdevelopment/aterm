"""Store open tab identities separately from configuration and named layouts."""

from __future__ import annotations

import json
from pathlib import Path

from aterm.atomicfile import write_atomic
from aterm.model import ID_PATTERN

TabOrder = list[tuple[str, str]]
WorkspaceTabs = dict[str, TabOrder]


def workspace_tabs_path(config_path: Path) -> Path:
    return config_path.with_name("workspace.json")


def load_workspace_tabs(path: Path) -> WorkspaceTabs:
    """Read valid tab references even when individual records are malformed."""
    try:
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    if not isinstance(data, dict) or data.get("version") != 1:
        return {}
    projects = data.get("projects")
    if not isinstance(projects, dict):
        return {}

    tabs = {}
    for project_id, records in projects.items():
        if not ID_PATTERN.fullmatch(project_id) or not isinstance(records, list):
            continue
        order = []
        seen = set()
        for entry in records:
            if not isinstance(entry, list) or len(entry) != 2:
                continue
            kind, value = entry
            if not isinstance(value, str) or chr(0) in value:
                continue
            if kind == "file" and Path(value).is_absolute():
                reference = ("file", value)
            elif kind == "terminal" and ID_PATTERN.fullmatch(value):
                reference = ("terminal", value)
            else:
                continue
            if reference not in seen:
                seen.add(reference)
                order.append(reference)
        if order:
            tabs[project_id] = order
    return tabs


def save_workspace_tabs(path: Path, projects: WorkspaceTabs) -> None:
    """Persist identities and ordering only, never document contents."""
    payload = json.dumps({"version": 1, "projects": projects}, indent=2) + "\n"
    write_atomic(path, payload.encode("utf-8"), mode=0o600)
