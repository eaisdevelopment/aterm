"""Persisted and runtime data structures for ATerm.

Persisted entities (Group, Project, Terminal) deliberately carry no liveness
state. A session's live/detached/ended status is derived from tmux at startup
and never written to the configuration file.
"""

from __future__ import annotations

import os
import re
import secrets
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePosixPath

ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
SESSION_PREFIX = "aterm_"
# 6-character prefix + up to 94 characters keeps the name within 100.
SESSION_PATTERN = re.compile(r"^aterm_[A-Za-z0-9_-]{1,94}$")
_KIND_PATTERN = re.compile(r"^[a-z]{1,4}$")


def _require_identifier(value: str, what: str) -> None:
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ValueError(
            f"{what} id must match {ID_PATTERN.pattern!r}, got {value!r}"
        )


MAX_DISPLAY_NAME = 200
MAX_PATH_LENGTH = 4096
MAX_OUTSIDE_LAYOUT = 256
PROJECT_ORDER_MODES = ("alphabetical", "manual")


def _require_display_name(value: str, what: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{what} name must be a non-empty string")
    if len(value.strip()) > MAX_DISPLAY_NAME:
        raise ValueError(
            f"{what} name must be at most {MAX_DISPLAY_NAME} characters"
        )


def new_id(kind: str) -> str:
    """Allocate a new opaque identity such as ``t_1a2b3c4d5e6f7a8b``.

    Identities are random, so a deleted identity is never reused.
    """
    if not isinstance(kind, str) or not _KIND_PATTERN.fullmatch(kind):
        raise ValueError(f"id kind must be 1-4 lowercase letters, got {kind!r}")
    return f"{kind}_{secrets.token_hex(8)}"


def derive_session_name(terminal_id: str) -> str:
    """Return the dedicated-server session name for a terminal identity.

    The name is a pure function of the identity, so renaming a tab or moving a
    project never changes it. Unsafe identities are rejected rather than
    rewritten: tmux silently rewrites ':' and '.' and that could collide two
    distinct terminals.
    """
    _require_identifier(terminal_id, "terminal")
    name = SESSION_PREFIX + terminal_id
    if not SESSION_PATTERN.fullmatch(name):
        raise ValueError(f"derived session name is unsafe: {name!r}")
    return name


@dataclass
class Terminal:
    id: str
    name: str
    session_name: str = ""
    monitor_activity: bool = False
    slave_driver: bool = False
    marked: bool = False

    def __post_init__(self) -> None:
        _require_identifier(self.id, "terminal")
        _require_display_name(self.name, "terminal")
        if not isinstance(self.monitor_activity, bool):
            raise ValueError("monitor_activity must be a boolean")
        if not isinstance(self.slave_driver, bool):
            raise ValueError("slave_driver must be a boolean")
        if self.slave_driver and not self.monitor_activity:
            raise ValueError("slave_driver requires monitor_activity")
        if not isinstance(self.marked, bool):
            raise ValueError("marked must be a boolean")
        expected = derive_session_name(self.id)
        if self.session_name and self.session_name != expected:
            raise ValueError(
                f"session_name {self.session_name!r} does not match id {self.id!r}"
            )
        self.session_name = expected

    def rename(self, name: str) -> None:
        """Change only the display name; identity and session are untouched."""
        _require_display_name(name, "terminal")
        self.name = name


@dataclass
class Project:
    id: str
    name: str
    path: str
    terminals: list[Terminal] = field(default_factory=list)

    def __post_init__(self) -> None:
        _require_identifier(self.id, "project")
        _require_display_name(self.name, "project")
        if (
            not isinstance(self.path, str)
            or not os.path.isabs(self.path)
            or not 2 <= len(self.path) <= MAX_PATH_LENGTH
            or "\x00" in self.path
        ):
            raise ValueError(
                f"project path must be an absolute path of 2-{MAX_PATH_LENGTH} "
                f"characters without NUL, got {self.path!r}"
            )

    def rename(self, name: str) -> None:
        _require_display_name(name, "project")
        self.name = name

    def add_terminal(self, name: str) -> Terminal:
        terminal = Terminal(id=new_id("t"), name=name)
        self.terminals.append(terminal)
        return terminal


@dataclass
class Group:
    id: str
    name: str
    projects: list[Project] = field(default_factory=list)

    def __post_init__(self) -> None:
        _require_identifier(self.id, "group")
        _require_display_name(self.name, "group")

    def rename(self, name: str) -> None:
        _require_display_name(name, "group")
        self.name = name


@dataclass(frozen=True)
class OutsideTerminal:
    """Ownership and original project context for a terminal hidden by a layout."""

    terminal: Terminal
    project_id: str
    project_name: str

    def __post_init__(self) -> None:
        _require_identifier(self.project_id, "project")
        _require_display_name(self.project_name, "project")


@dataclass
class AppState:
    """Persist the visible hierarchy and outside ownership. Selection is ephemeral."""

    groups: list[Group] = field(default_factory=list)
    selected_project_id: str | None = None
    outside_layout: list[OutsideTerminal] = field(default_factory=list)
    project_order: str = "alphabetical"

    def __post_init__(self) -> None:
        if self.project_order not in PROJECT_ORDER_MODES:
            raise ValueError("project_order must be alphabetical or manual")


def iter_projects(state: AppState):
    for group in state.groups:
        yield from group.projects


def projects_in_display_order(group: Group, mode: str = "alphabetical") -> list[Project]:
    """Alphabetical display never mutates the group's durable manual order."""
    if mode == "manual":
        return list(group.projects)
    if mode != "alphabetical":
        raise ValueError("project_order must be alphabetical or manual")
    return sorted(group.projects, key=lambda project: project.name.casefold())


def project_path_context(state: AppState) -> dict[str, str]:
    """Return directory context for display names that need disambiguation."""
    projects = list(iter_projects(state))
    names = Counter(project.name for project in projects)
    parents = {
        project.id: PurePosixPath(project.path).parent
        for project in projects
        if names[project.name] > 1
    }
    labels = {project_id: parent.name or str(parent) for project_id, parent in parents.items()}
    contexts = Counter(
        (project.name, labels[project.id])
        for project in projects
        if project.id in labels
    )
    return {
        project.id: (
            labels[project.id]
            if contexts[project.name, labels[project.id]] == 1
            else project.path
        )
        for project in projects
        if project.id in labels
    }


def find_group(state: AppState, group_id: str) -> Group | None:
    for group in state.groups:
        if group.id == group_id:
            return group
    return None


def find_project(state: AppState, project_id: str) -> Project | None:
    for project in iter_projects(state):
        if project.id == project_id:
            return project
    return None


def find_terminal(state: AppState, terminal_id: str) -> tuple[Project, Terminal] | None:
    for project in iter_projects(state):
        for terminal in project.terminals:
            if terminal.id == terminal_id:
                return project, terminal
    return None


def add_group(state: AppState, name: str) -> Group:
    group = Group(id=new_id("g"), name=name)
    state.groups.append(group)
    return group


def reorder_group(state: AppState, group_id: str, offset: int) -> bool:
    """Move a group by ``offset`` in display order; no filesystem effect."""
    index = next(
        (i for i, group in enumerate(state.groups) if group.id == group_id),
        None,
    )
    if index is None:
        return False
    target = index + offset
    if target < 0 or target >= len(state.groups):
        return False
    state.groups[index], state.groups[target] = (
        state.groups[target],
        state.groups[index],
    )
    return True


def reorder_project(state: AppState, project_id: str, offset: int) -> bool:
    """Move a project within its current group's display order."""
    for group in state.groups:
        index = next(
            (i for i, project in enumerate(group.projects) if project.id == project_id),
            None,
        )
        if index is None:
            continue
        target = index + offset
        if target < 0 or target >= len(group.projects):
            return False
        group.projects[index], group.projects[target] = (
            group.projects[target],
            group.projects[index],
        )
        return True
    return False


def move_project(state: AppState, project_id: str, target_group_id: str) -> None:
    """Move a project between groups without touching identity or disk."""
    source_group = None
    project = None
    for group in state.groups:
        for candidate in group.projects:
            if candidate.id == project_id:
                source_group, project = group, candidate
                break
        if project is not None:
            break
    if project is None or source_group is None:
        raise KeyError(f"unknown project: {project_id}")
    target_group = find_group(state, target_group_id)
    if target_group is None:
        raise KeyError(f"unknown group: {target_group_id}")
    source_group.projects.remove(project)
    target_group.projects.append(project)


def place_project(state: AppState, project_id: str, target_id: str, *, before: bool) -> bool:
    """Reposition stable identities within one group, refusing cross-group drops."""
    if project_id == target_id or state.project_order != "manual":
        return False
    for group in state.groups:
        by_id = {project.id: project for project in group.projects}
        if project_id not in by_id or target_id not in by_id:
            continue
        ordered = [project for project in group.projects if project.id != project_id]
        index = next(i for i, project in enumerate(ordered) if project.id == target_id)
        ordered.insert(index + (not before), by_id[project_id])
        if ordered == group.projects:
            return False
        group.projects[:] = ordered
        return True
    return False


def remove_project(state: AppState, project_id: str) -> Project | None:
    """Remove only the ATerm entry; the directory on disk is never touched."""
    for group in state.groups:
        for project in group.projects:
            if project.id == project_id:
                group.projects.remove(project)
                return project
    return None
