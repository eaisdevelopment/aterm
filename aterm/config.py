"""Configuration persistence for ATerm.

One JSON document holds the visible hierarchy and retained terminal ownership.
Writes replace it atomically. Runtime liveness stays in memory.
"""

from __future__ import annotations

import json
import os
import stat
import threading
from dataclasses import dataclass
from pathlib import Path

from aterm.atomicfile import write_atomic  # noqa: E402
from aterm.model import (
    AppState,
    Group,
    MAX_OUTSIDE_LAYOUT,
    OutsideTerminal,
    Project,
    SESSION_PATTERN,
    Terminal,
    iter_projects,
)

APP_DIR_NAME = "aterm"
CONFIG_FILE_NAME = "config.json"

# Serializes the serialize+replace sequence across the GTK thread and the
# terminal-creation worker. Without this, a stale snapshot can land after a
# newer write and resurrect a closed terminal or drop a new project.
_SAVE_LOCK = threading.Lock()

CONFIG_VERSION = 4


def config_version_of(data: object) -> int:
    """Read the declared schema version, treating versionless objects as v1."""
    if not isinstance(data, dict):
        raise ValueError("configuration must be an object")
    version = data.get("version", 1)
    if type(version) is not int or version < 1:
        raise ValueError("version must be a positive integer")
    return version


def _migrate_1_to_2(data: dict) -> dict:
    """Record the v2 version without changing the hierarchy."""
    return {**data, "version": 2}


def _migrate_2_to_3(data: dict) -> dict:
    """Advance to v3, whose validator defaults absent terminal switches to off."""
    return {**data, "version": 3}


def _migrate_3_to_4(data: dict) -> dict:
    """Provide an empty ownership list for existing configurations."""
    return {"outside_layout": [], **data, "version": 4}


# from_version -> the step that produces from_version + 1. Every version below
# CONFIG_VERSION must have one, or a file from that version is refused rather
# than half-read.
MIGRATIONS = {1: _migrate_1_to_2, 2: _migrate_2_to_3, 3: _migrate_3_to_4}


def migrate_config_data(data: dict, target_version: int = CONFIG_VERSION) -> tuple[dict, list[int]]:
    """Apply the migration chain in order; return (data, versions crossed)."""
    version = config_version_of(data)
    if version > target_version:
        raise ValueError(
            f"this configuration was written by a newer ATerm (version {version}); "
            f"this build understands up to version {target_version}"
        )
    crossed = []
    while version < target_version:
        step = MIGRATIONS.get(version)
        if step is None:
            raise ValueError(f"no migration from version {version}")
        data = step(data)
        crossed.append(version)
        version += 1
    return data, crossed


_ALLOWED_ROOT = {"version", "groups", "outside_layout"}
_ALLOWED_GROUP = {"id", "name", "projects"}
_ALLOWED_PROJECT = {"id", "name", "path", "terminals"}
_ALLOWED_TERMINAL = {"id", "name", "session_name", "monitor_activity", "slave_driver"}
_TERMINAL_REQUIRED = {"id", "name", "session_name"}
_OUTSIDE_PROJECT_FIELDS = {"project_id", "project_name"}


class ConfigError(Exception):
    """A configuration could not be read, validated, or written."""

    def __init__(self, path: str | os.PathLike, message: str) -> None:
        self.path = Path(path)
        self.message = message
        super().__init__(f"{self.path}: {message}")


def _glib_config_dir() -> str | None:
    try:
        from gi.repository import GLib
    except Exception:
        return None
    try:
        return GLib.get_user_config_dir()
    except Exception:
        return None


def resolve_config_path(
    config_home: str | os.PathLike | None = None,
    home: str | os.PathLike | None = None,
) -> Path:
    """Return the configuration path, falling back to ``~/.config``.

    A relative ``XDG_CONFIG_HOME`` is invalid under the XDG specification and
    GLib 2.80 passes it through verbatim, so it is rejected here.
    """
    if config_home is None:
        config_home = _glib_config_dir()
    if config_home is not None:
        config_home = os.fspath(config_home)
    if not config_home or not os.path.isabs(config_home):
        base = os.fspath(home) if home is not None else os.path.expanduser("~")
        config_home = os.path.join(base, ".config")
    return Path(config_home) / APP_DIR_NAME / CONFIG_FILE_NAME


def validate_config_data(
    data, *, reject_unknown: bool = False, saved_layout: bool = False,
) -> AppState:
    """Validate parsed JSON and build the known hierarchy.

    A same-version file with extra fields can be read. Replacing it requires
    a build that understands those fields.
    """
    def require_object(value, what: str, allowed: set[str], required: set[str]) -> dict:
        if not isinstance(value, dict):
            raise ValueError(f"{what} must be a JSON object")
        keys = set(value)
        missing = required - keys
        if missing:
            raise ValueError(f"{what} is missing {sorted(missing)}")
        unknown = keys - allowed
        if reject_unknown and unknown:
            raise ValueError(f"{what} contains unknown fields {sorted(unknown)}")
        return value

    root = require_object(data, "configuration", _ALLOWED_ROOT, {"groups"})
    groups_raw = root["groups"]
    if not isinstance(groups_raw, list):
        raise ValueError("groups must be a list")

    groups: list[Group] = []
    group_ids: set[str] = set()
    project_ids: set[str] = set()
    terminal_ids: set[str] = set()
    session_names: set[str] = set()
    terminal_fields = _ALLOWED_TERMINAL if saved_layout else _ALLOWED_TERMINAL | {"marked"}

    def read_terminal(record: dict, where: str) -> Terminal:
        session_name = record["session_name"]
        if not isinstance(session_name, str) or not SESSION_PATTERN.fullmatch(session_name):
            raise ValueError(f"{where}.session_name is not a safe name")
        terminal = Terminal(
            id=record["id"],
            name=record["name"],
            session_name=session_name,
            monitor_activity=record.get("monitor_activity", False),
            slave_driver=record.get("slave_driver", False),
            marked=False if saved_layout else record.get("marked", False),
        )
        if terminal.id in terminal_ids:
            raise ValueError(f"duplicate terminal id: {terminal.id}")
        if terminal.session_name in session_names:
            raise ValueError(f"duplicate session name: {terminal.session_name}")
        terminal_ids.add(terminal.id)
        session_names.add(terminal.session_name)
        return terminal

    for group_index, group_raw in enumerate(groups_raw):
        where = f"groups[{group_index}]"
        group_raw = require_object(
            group_raw, where, _ALLOWED_GROUP, {"id", "name", "projects"}
        )
        projects_raw = group_raw["projects"]
        if not isinstance(projects_raw, list):
            raise ValueError(f"{where}.projects must be a list")

        projects: list[Project] = []
        for project_index, project_raw in enumerate(projects_raw):
            pwhere = f"{where}.projects[{project_index}]"
            project_raw = require_object(
                project_raw,
                pwhere,
                _ALLOWED_PROJECT,
                {"id", "name", "path", "terminals"},
            )
            terminals_raw = project_raw["terminals"]
            if not isinstance(terminals_raw, list):
                raise ValueError(f"{pwhere}.terminals must be a list")

            terminals: list[Terminal] = []
            for terminal_index, terminal_raw in enumerate(terminals_raw):
                twhere = f"{pwhere}.terminals[{terminal_index}]"
                terminal_raw = require_object(
                    terminal_raw,
                    twhere,
                    terminal_fields,
                    _TERMINAL_REQUIRED,
                )
                terminals.append(read_terminal(terminal_raw, twhere))

            project = Project(
                id=project_raw["id"],
                name=project_raw["name"],
                path=project_raw["path"],
                terminals=terminals,
            )
            if project.id in project_ids:
                raise ValueError(f"duplicate project id: {project.id}")
            project_ids.add(project.id)
            projects.append(project)

        group = Group(
            id=group_raw["id"], name=group_raw["name"], projects=projects
        )
        if group.id in group_ids:
            raise ValueError(f"duplicate group id: {group.id}")
        group_ids.add(group.id)
        groups.append(group)

    outside_raw = root.get("outside_layout", [])
    if not isinstance(outside_raw, list):
        raise ValueError("outside_layout must be a list")
    if len(outside_raw) > MAX_OUTSIDE_LAYOUT:
        raise ValueError(
            f"outside_layout has {len(outside_raw)} records (limit {MAX_OUTSIDE_LAYOUT})"
        )
    outside_layout = []
    for index, item in enumerate(outside_raw):
        where = f"outside_layout[{index}]"
        record = require_object(
            item, where, terminal_fields | _OUTSIDE_PROJECT_FIELDS,
            _TERMINAL_REQUIRED | _OUTSIDE_PROJECT_FIELDS,
        )
        outside_layout.append(OutsideTerminal(
            read_terminal(record, where), record["project_id"], record["project_name"]
        ))
    return AppState(groups=groups, outside_layout=outside_layout)


def _serialize_terminal(terminal: Terminal, *, include_mark: bool = True) -> dict:
    data = {
        "id": terminal.id,
        "name": terminal.name,
        "session_name": terminal.session_name,
        "monitor_activity": terminal.monitor_activity,
        "slave_driver": terminal.slave_driver,
    }
    if include_mark:
        data["marked"] = terminal.marked
    return data


def serialize_groups(state: AppState, *, include_marks: bool = True) -> list[dict]:
    """Return the hierarchy shared by the config and saved layouts."""
    return [
        {
            "id": group.id,
            "name": group.name,
            "projects": [
                {
                    "id": project.id,
                    "name": project.name,
                    "path": project.path,
                    "terminals": [
                        _serialize_terminal(terminal, include_mark=include_marks)
                        for terminal in project.terminals
                    ],
                }
                for project in group.projects
            ],
        }
        for group in state.groups
    ]


def serialize_config(state: AppState) -> dict:
    """Return the persisted layout and ownership records."""
    return {
        "version": CONFIG_VERSION,
        "groups": serialize_groups(state),
        "outside_layout": [
            {
                **_serialize_terminal(entry.terminal),
                "project_id": entry.project_id,
                "project_name": entry.project_name,
            }
            for entry in state.outside_layout
        ],
    }


def load_config(path: str | os.PathLike) -> AppState:
    """Load and validate the configuration.

    A missing file means an empty project list. Any unreadable, non-UTF-8,
    malformed, or invalid file raises :class:`ConfigError` and is never
    rewritten or replaced.
    """
    path = Path(path)
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return AppState()
    except OSError as exc:
        raise ConfigError(path, f"cannot read configuration: {exc}") from exc

    _version, state = _load_config_bytes(path, raw)
    return state


def _decode_config(path: Path, raw: bytes) -> object:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ConfigError(path, f"configuration is not valid UTF-8: {exc}") from exc

    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigError(path, f"invalid JSON: {exc}") from exc
    except RecursionError as exc:
        raise ConfigError(path, "configuration is nested too deeply") from exc


def secure_config_directory(directory: Path) -> None:
    """Make the application's existing config directory owner-only."""
    try:
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return
    try:
        info = os.fstat(fd)
        if info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) != 0o700:
            os.fchmod(fd, 0o700)
    except OSError:
        pass
    finally:
        os.close(fd)


def _backup_path(path: Path) -> Path:
    return path.with_name(path.name + ".bak")


def pre_migration_suffix(from_version: int) -> str:
    """Name the one-time backup for the schema being upgraded."""
    return f".pre-v{from_version + 1}"


@dataclass(frozen=True)
class ConfigBackup:
    """A readable configuration copy and the records it would restore."""

    path: Path
    version: int
    groups: int
    projects: int
    terminals: int
    outside_layout: int


def valid_config_backups(path: Path) -> list[ConfigBackup]:
    """Describe readable recovery copies using the normal loader."""
    paths = [_backup_path(path)]
    paths.extend(
        path.with_name(path.name + pre_migration_suffix(version))
        for version in MIGRATIONS
    )
    backups = []
    for backup in paths:
        try:
            fd = os.open(backup, os.O_RDONLY | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as source:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    continue
                version, state = _load_config_bytes(backup, source.read())
        except (ConfigError, OSError):
            continue
        projects = list(iter_projects(state))
        backups.append(ConfigBackup(
            backup, version, len(state.groups), len(projects),
            sum(len(project.terminals) for project in projects), len(state.outside_layout),
        ))
    return backups


def _load_config_bytes(
    path: Path, raw: bytes, *, reject_unknown: bool = False
) -> tuple[int, AppState]:
    data = _decode_config(path, raw)
    try:
        migrated, _crossed = migrate_config_data(data)
        state = validate_config_data(migrated, reject_unknown=reject_unknown)
        return config_version_of(data), state
    except (ValueError, TypeError, RecursionError) as exc:
        raise ConfigError(path, f"invalid configuration: {exc}") from exc


def _prepare_rewrite(path: Path) -> None:
    """Check the current contents before making rollback copies."""
    try:
        raw = path.read_bytes()
    except FileNotFoundError:
        return
    try:
        version, _state = _load_config_bytes(path, raw, reject_unknown=True)
    except ConfigError as exc:
        raise ConfigError(
            path, f"refusing to replace the existing configuration: {exc.message}"
        ) from exc
    if version < CONFIG_VERSION:
        copy = path.with_name(path.name + pre_migration_suffix(version))
        if not copy.exists():
            write_atomic(copy, raw)
    try:
        write_atomic(_backup_path(path), raw, prefix=".config-bak.")
    except OSError:
        pass


def save_config(path: str | os.PathLike, state: AppState) -> None:
    """Validate, then atomically replace the configuration file.

    The whole serialize-and-replace sequence is serialized across threads so
    that the GTK thread and a terminal-creation worker cannot interleave a
    stale snapshot after a newer one. The temporary file is created in the
    target directory so ``os.replace`` cannot fail with ``EXDEV``. Returns only
    after the replacement. Raises :class:`ConfigError` on any failure, leaving
    the previous file intact.
    """
    path = Path(path)
    with _SAVE_LOCK:
        data = serialize_config(state)
        try:
            validate_config_data(data)
        except (ValueError, TypeError, RecursionError) as exc:
            raise ConfigError(
                path, f"refusing to write invalid configuration: {exc}"
            ) from exc

        try:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError as exc:
            raise ConfigError(
                path, f"cannot create configuration directory: {exc}"
            ) from exc

        try:
            _prepare_rewrite(path)
            payload = (
                json.dumps(data, ensure_ascii=False, indent=2) + "\n"
            ).encode("utf-8")
            write_atomic(path, payload, mode=0o600, prefix=".config.")
        except OSError as exc:
            raise ConfigError(path, f"cannot write configuration: {exc}") from exc
