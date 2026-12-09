"""Named saved layouts of groups, projects, and terminal associations.

A set is metadata only. Loading one restores the hierarchy and terminal
identities; it never creates, replaces, or kills a tmux session. Sessions that
no longer exist are reported as ended by the ordinary reconciliation path.

Each set is a separate JSON file under ``<config dir>/sets/`` so it can be
copied or backed up independently. The main configuration is untouched until a
set is explicitly loaded.
"""

from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from aterm.config import serialize_groups, validate_config_data
from aterm.atomicfile import write_atomic  # noqa: E402
from aterm.model import AppState, iter_projects, new_id

SET_NAME_MAX = 200
SET_ID_PATTERN = re.compile(r"^set_[0-9a-f]{16}$")
SET_FILE_GLOB = "set_*.json"


class SetError(Exception):
    """A saved layout could not be read, validated, written, or deleted."""


@dataclass(frozen=True)
class SavedSet:
    id: str
    name: str
    path: Path
    #: The file exists but could not be read; the menu lists it so the user
    #: can see that a layout is there and broken, rather than lose it silently.
    unreadable: bool = False


def sets_directory(config_path: str | os.PathLike) -> Path:
    return Path(config_path).parent / "sets"


def _clean_name(value) -> str:
    if not isinstance(value, str):
        raise SetError("Set name must be text.")
    name = value.strip()
    if not name:
        raise SetError("Set name cannot be empty.")
    if len(name) > SET_NAME_MAX:
        raise SetError(
            f"Set name is too long (maximum {SET_NAME_MAX} characters)."
        )
    return name


def _set_path(config_path: str | os.PathLike, set_id: str) -> Path:
    if not SET_ID_PATTERN.fullmatch(set_id or ""):
        raise SetError("Invalid saved-set identifier.")
    return sets_directory(config_path) / f"{set_id}.json"


def _read(path: Path, *, reject_unknown: bool = False) -> tuple[str, AppState]:
    try:
        raw_bytes = path.read_bytes()
    except OSError as exc:
        raise SetError(f"cannot read set {path.name}: {exc}") from exc
    # Decode explicitly: read_text would raise UnicodeDecodeError, which is not
    # a SetError, and one such file used to escape every caller.
    try:
        raw = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SetError(f"set {path.name} is not valid UTF-8: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise SetError(f"set {path.name} is not valid JSON: {exc}") from exc
    except RecursionError as exc:
        # A deeply nested file is a malformed layout, not a crash.
        raise SetError(f"set {path.name} is nested too deeply to read") from exc
    if not isinstance(data, dict):
        raise SetError(f"set {path.name} must be a JSON object")
    unknown = data.keys() - {"name", "groups", "project_order"}
    if reject_unknown and unknown:
        raise SetError(f"set {path.name} contains unknown fields {sorted(unknown)}")
    name = _clean_name(data.get("name"))
    groups = data.get("groups")
    if not isinstance(groups, list):
        raise SetError(f"set {path.name} has no groups list")
    try:
        state = validate_config_data(
            {"groups": groups, "project_order": data.get("project_order", "alphabetical")},
            reject_unknown=reject_unknown, saved_layout=True,
        )
    except (ValueError, TypeError) as exc:
        raise SetError(f"set {path.name} is invalid: {exc}") from exc
    return name, state


def _fsync_directory(directory: Path) -> None:
    try:
        fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _write(path: Path, name: str, state: AppState) -> None:
    data = {"name": name, "groups": serialize_groups(state, include_marks=False),
            "project_order": state.project_order}
    try:
        validate_config_data({"groups": data["groups"], "project_order": state.project_order}, saved_layout=True)
    except (ValueError, TypeError) as exc:
        raise SetError(f"refusing to save an invalid set: {exc}") from exc

    directory = path.parent
    try:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    except OSError as exc:
        raise SetError(f"cannot create {directory}: {exc}") from exc

    try:
        payload = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode(
            "utf-8"
        )
        write_atomic(path, payload, mode=0o600, prefix=".set.")
    except OSError as exc:
        raise SetError(f"could not write set {path.name}: {exc}") from exc


def list_sets(config_path: str | os.PathLike) -> list[SavedSet]:
    directory = sets_directory(config_path)
    if not directory.is_dir():
        return []
    result: list[SavedSet] = []
    for path in directory.glob(SET_FILE_GLOB):
        if not SET_ID_PATTERN.fullmatch(path.stem):
            continue
        try:
            name, _state = _read(path)
        except SetError:
            # Keep it in the list, marked unreadable: the alternative is a
            # layout that disappears from the menu with no explanation (STB-09).
            result.append(SavedSet(path.stem, path.stem, path, True))
            continue
        result.append(SavedSet(path.stem, name, path))
    result.sort(key=lambda item: (item.name.lower(), item.id))
    return result


def saved_terminal_hints(config_path: Path, session_names: set[str]) -> dict[str, str]:
    """Return a display name when readable layouts agree on it."""
    names: dict[str, set[str]] = defaultdict(set)
    for path in sets_directory(config_path).glob(SET_FILE_GLOB):
        if not SET_ID_PATTERN.fullmatch(path.stem):
            continue
        try:
            _, state = _read(path)
        except SetError:
            continue
        for project in iter_projects(state):
            for terminal in project.terminals:
                if terminal.session_name in session_names:
                    names[terminal.session_name].add(terminal.name)
    return {session: next(iter(labels)) for session, labels in names.items() if len(labels) == 1}


def save_set(
    config_path: str | os.PathLike,
    name: str,
    state: AppState,
) -> SavedSet:
    """Save the hierarchy under ``name``; an existing name is overwritten."""
    clean = _clean_name(name)
    # An unreadable entry is listed under its file stem, not its name, and it
    # must never be adopted as the target of a new save: its contents are
    # unknown, and overwriting it by name would be a guess (STB-09).
    existing = next(
        (
            item
            for item in list_sets(config_path)
            if not item.unreadable and item.name == clean
        ),
        None,
    )
    set_id = existing.id if existing is not None else new_id("set")
    path = _set_path(config_path, set_id)
    if existing is not None:
        _read(path, reject_unknown=True)
    _write(path, clean, state)
    return SavedSet(set_id, clean, path)


def load_set(
    config_path: str | os.PathLike, set_id: str
) -> tuple[SavedSet, AppState]:
    path = _set_path(config_path, set_id)
    if not path.is_file():
        raise SetError(f"saved layout {set_id} does not exist")
    name, state = _read(path)
    return SavedSet(set_id, name, path), state


def delete_set(config_path: str | os.PathLike, set_id: str) -> bool:
    path = _set_path(config_path, set_id)
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise SetError(f"could not delete set {set_id}: {exc}") from exc
    return True
