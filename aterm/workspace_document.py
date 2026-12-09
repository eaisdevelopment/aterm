"""Bounded workspace metadata; decoding never grants ownership or starts sessions."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import stat

from aterm.config import migrate_config_data, serialize_config, validate_config_data
from aterm.model import AppState, iter_projects
from aterm.workspace_state import WorkspaceTabs

DOCUMENT_VERSION = 1
MAX_DOCUMENT_BYTES = 10 * 2**20


class WorkspaceDocumentError(ValueError):
    """A document is invalid, unsupported, changed or outside the metadata limit."""


@dataclass
class WorkspaceDocument:
    """Parsed metadata only; installation must use the ownership/load transaction."""

    layout: AppState
    tabs: WorkspaceTabs


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise WorkspaceDocumentError(f"Duplicate field: {key}")
        result[key] = value
    return result


def decode_workspace(payload: bytes) -> WorkspaceDocument:
    """Reject unsupported data before exposing an independent candidate layout."""
    if not isinstance(payload, bytes) or len(payload) > MAX_DOCUMENT_BYTES:
        raise WorkspaceDocumentError("A session file must contain at most 10 MiB of metadata")
    try:
        data = json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object)
        fields = {"version", "configuration", "workspace", "selected_project_id"}
        if not isinstance(data, dict) or set(data) != fields:
            raise ValueError("Session file has missing or unknown fields")
        if type(data["version"]) is not int or data["version"] != DOCUMENT_VERSION:
            raise ValueError("Unsupported session file version")
        configuration, _crossed = migrate_config_data(data["configuration"])
        layout = validate_config_data(configuration, reject_unknown=True)
        projects = {project.id: project for project in iter_projects(layout)}
        selected = data["selected_project_id"]
        if selected is not None and (not isinstance(selected, str) or selected not in projects):
            raise ValueError("Selected project is not in this workspace")
        layout.selected_project_id = selected
        workspace = data["workspace"]
        if not isinstance(workspace, dict):
            raise ValueError("Workspace tab references must be an object")
        tabs = {}
        for project_id, records in workspace.items():
            if project_id not in projects or not isinstance(records, list):
                raise ValueError("Workspace tab references name an unknown project")
            terminals = {terminal.id for terminal in projects[project_id].terminals}
            references = []
            seen = set()
            for record in records:
                if not isinstance(record, list) or len(record) != 2:
                    raise ValueError("Invalid workspace tab reference")
                kind, value = record
                if not isinstance(value, str) or "\x00" in value:
                    raise ValueError("Invalid workspace tab path or identity")
                if kind == "terminal" and value in terminals:
                    reference = (kind, value)
                elif kind == "file" and Path(value).is_absolute():
                    reference = (kind, value)
                else:
                    raise ValueError("Unknown workspace tab kind, path or terminal")
                if reference in seen:
                    raise ValueError("Duplicate workspace tab reference")
                seen.add(reference)
                references.append(reference)
            tabs[project_id] = references
        return WorkspaceDocument(layout, tabs)
    except (ValueError, TypeError, KeyError, UnicodeError, RecursionError) as exc:
        raise WorkspaceDocumentError(f"Cannot read session metadata: {str(exc)[:400]}") from exc


def snapshot_workspace(layout: AppState, tabs: WorkspaceTabs) -> bytes:
    """Freeze accepted state on the UI thread before any asynchronous write.

    Only persisted model fields and tab identities are serialized. Runtime
    widgets, terminal output and viewer buffers are never visited.
    """
    try:
        payload = (json.dumps({
            "version": DOCUMENT_VERSION,
            "configuration": serialize_config(layout),
            "workspace": tabs,
            "selected_project_id": layout.selected_project_id,
        }, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")
    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
        raise WorkspaceDocumentError(f"Cannot save session metadata: {str(exc)[:400]}") from exc
    decode_workspace(payload)
    return payload


def read_workspace_file(path: str | os.PathLike) -> bytes:
    """Read a stable regular file with a hard byte cap; never wait on a FIFO."""
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or before.st_size > MAX_DOCUMENT_BYTES:
            raise WorkspaceDocumentError("Choose a regular session file no larger than 10 MiB")
        chunks, size = [], 0
        while size <= MAX_DOCUMENT_BYTES:
            chunk = os.read(descriptor, min(65536, MAX_DOCUMENT_BYTES + 1 - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        after = os.fstat(descriptor)
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise WorkspaceDocumentError("The session file changed while reading; select it again")
        payload = b"".join(chunks)
        decode_workspace(payload)
        return payload
    finally:
        os.close(descriptor)
