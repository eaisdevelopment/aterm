"""Session decisions and tmux commands shared by the GTK lifecycle paths."""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable
from enum import Enum, auto

from aterm.model import AppState, Project, Terminal, iter_projects
from aterm.tmux import (
    AsyncRunner,
    CommandResult,
    Discovery,
    create_session_command,
    creation_plan,
    descendant_commands,
    has_session_argv,
    kill_session_argv,
    list_panes_argv,
    pane_start_path_argv,
    parse_pane_pids,
    parse_process_table,
    process_table_argv,
    run_metadata,
    server_presence,
    session_gone,
    systemd_run_available,
)


class TerminalKeptError(Exception):
    """The session exists but could not be ended; keep the record.

    Raised when the created session started somewhere unexpected *and* the
    attempt to end it failed. Removing the record would leave a live session
    that ATerm no longer tracks, so the caller keeps it as unverified instead
    (SEC-11, STB-07).
    """


class TerminalCreationError(Exception):
    """A persisted terminal could not be turned into a live session."""


class TerminalDiscardedError(TerminalCreationError):
    """The session is definitely absent because ATerm ended it (SEC-11).

    Distinct from a general failure so the record goes without a probe: killing
    the last session stops the server, and the follow-up has-session then says
    "no server running" - indistinguishable from an unreachable server, so a
    probe would keep a record for a session that no longer exists.
    """


def register_terminal(
    project: Project,
    name: str,
    *,
    save: Callable[[], object],
    still_valid: Callable[[], bool] | None = None,
) -> Terminal:
    """Add the terminal and persist it. MUST run on the GTK thread.

    Persisting before the session exists is the invariant; keeping this on the
    main thread means the worker never serialises live ``AppState``.
    """
    terminal = project.add_terminal(name)
    try:
        save()
    except Exception:
        project.terminals.remove(terminal)
        raise
    if still_valid is not None and not still_valid():
        project.terminals.remove(terminal)
        raise TerminalCreationError(
            "project was removed before the session could be created"
        )
    return terminal


def create_session_for(
    terminal: Terminal,
    project: Project,
    *,
    create_session: Callable[[str, str], CommandResult],
    has_session: Callable[[str], bool],
    directory: str | None = None,
    pane_start_path: Callable[[str], str] | None = None,
    kill_session: Callable[[str], CommandResult] | None = None,
) -> None:
    """Create and verify the session. Runs in a worker; writes no state."""
    create_named_session(
        terminal.session_name,
        directory or project.path,
        create_session=create_session,
        has_session=has_session,
        pane_start_path=pane_start_path,
        kill_session=kill_session,
    )


def create_named_session(
    session_name: str,
    directory: str,
    *,
    create_session: Callable[[str, str], CommandResult],
    has_session: Callable[[str], bool],
    pane_start_path: Callable[[str], str] | None = None,
    kill_session: Callable[[str], CommandResult] | None = None,
) -> None:
    """Create and verify the exact session using the persisted identity."""
    result = create_session(session_name, directory)
    if result.returncode != 0:
        detail = (result.stderr or "").strip() or "no error output"
        raise TerminalCreationError(
            f"could not create tmux session {session_name} "
            f"({result.returncode}): {detail}"
        )
    if not has_session(session_name):
        raise TerminalCreationError(
            f"tmux session {session_name} was not created"
        )
    if pane_start_path is not None:
        # SEC-01 escaped the '#' in -c; this proves the shell really started
        # there. A mismatch is a creation error, and STB-07's rule then decides
        # whether the record is removed or kept as unverified (SEC-11).
        expected = os.path.realpath(directory)
        actual = pane_start_path(session_name)
        if actual and os.path.realpath(actual) != expected:
            # The identity is about to be removed, so a session left behind
            # would be live and untracked. End it before reporting (SEC-11).
            if kill_session is not None:
                try:
                    ended = kill_session(session_name)
                except Exception as exc:  # noqa: BLE001 - reported below
                    raise TerminalKeptError(
                        f"tmux session {session_name} started in "
                        f"{actual!r} but ATerm asked for {expected!r}, and it "
                        f"could not be ended ({exc}). The terminal is kept as "
                        "unverified so the session is not left untracked."
                    ) from exc
                if getattr(ended, "returncode", 1) != 0:
                    detail = (getattr(ended, "stderr", "") or "").strip()
                    raise TerminalKeptError(
                        f"tmux session {session_name} started in "
                        f"{actual!r} but ATerm asked for {expected!r}, and it "
                        f"could not be ended ({detail or 'tmux refused'}). The "
                        "terminal is kept as unverified so the session is not "
                        "left untracked."
                    )
            raise TerminalDiscardedError(
                f"tmux session {session_name} started in {actual!r} "
                f"but ATerm asked for {expected!r}, so ATerm ended it"
            )


class ReconcileAction(Enum):
    UNKNOWN = auto()
    ATTACH = auto()
    REATTACH = auto()
    ENDED = auto()


def reconcile_action(
    discovery: Discovery | None,
    session_name: str,
    tab_state: str | None,
    creating: bool,
) -> ReconcileAction | None:
    """Select an action without taking ownership of the tab widget."""
    # Retry reconciles existing Unknown tabs. An in-flight new session gets
    # its tab from the creation completion (STB-04 and STB-17).
    if tab_state is not None and tab_state != "unknown":
        return None
    if tab_state is None and creating:
        return None
    if discovery is None or discovery.error:
        return ReconcileAction.UNKNOWN if tab_state is None else None
    if discovery.is_live(session_name):
        return ReconcileAction.ATTACH if tab_state is None else ReconcileAction.REATTACH
    if discovery.definitely_ended(session_name):
        return ReconcileAction.ENDED
    return ReconcileAction.UNKNOWN if tab_state is None else None


def owned_terminals(layout: AppState) -> list[Terminal]:
    """Return the current layout's records in their displayed order."""
    return [terminal for project in iter_projects(layout) for terminal in project.terminals]


def session_names(terminals: Iterable[Terminal | str]) -> tuple[str, ...]:
    return tuple(
        terminal if isinstance(terminal, str) else terminal.session_name
        for terminal in terminals
    )


def kill_exact(
    tmux_path: str,
    session_name: str,
    *,
    run: Callable[..., CommandResult] = run_metadata,
) -> CommandResult:
    return run(kill_session_argv(tmux_path, session_name))


class SessionService:
    """Own the bounded executor for metadata on ATerm's dedicated server."""

    def __init__(self) -> None:
        self.runner = AsyncRunner(max_workers=2)

    @staticmethod
    def create(
        tmux_path: str,
        session_name: str,
        directory: str,
        *,
        run: Callable[..., CommandResult] = run_metadata,
        command: Callable[..., list[str]] = create_session_command,
        presence: Callable[[str], bool | None] = server_presence,
        scope_available: Callable[[], bool] = systemd_run_available,
        history_limit: int | None = None,
    ) -> None:
        """Create and verify a session for an identity already persisted."""
        # Evaluate server presence and scope availability on each attempt
        # inside the worker, so a prior server exit cannot skip scoping.
        def create(name: str, target: str) -> CommandResult:
            plan = creation_plan(presence(tmux_path), scope_available())
            options = {"history_limit": history_limit} if history_limit is not None else {}
            return run(command(tmux_path, name, target, plan=plan, **options))

        create_named_session(
            session_name,
            directory,
            create_session=create,
            has_session=lambda name: run(has_session_argv(tmux_path, name)).returncode == 0,
            pane_start_path=lambda name: run(pane_start_path_argv(tmux_path, name)).stdout.strip(),
            kill_session=lambda name: kill_exact(tmux_path, name, run=run),
        )

    @staticmethod
    def kill_sessions(
        tmux_path: str,
        names: Iterable[str],
        *,
        run: Callable[..., CommandResult] = run_metadata,
    ) -> tuple[set[str], list[str]]:
        """Attempt every confirmed target, recording each individual failure."""
        closed: set[str] = set()
        failures: list[str] = []
        for name in names:
            try:
                result = kill_exact(tmux_path, name, run=run)
            except Exception:  # noqa: BLE001 - preserve the other targets
                failures.append(name)
                continue
            if result.returncode == 0 or session_gone(
                result.returncode, getattr(result, "stderr", "") or ""
            ):
                closed.add(name)
            else:
                failures.append(name)
        return closed, failures

    @staticmethod
    def collect_session_processes(
        tmux_path: str | None,
        names: Iterable[str],
        *,
        run: Callable[..., CommandResult] = run_metadata,
    ) -> dict[str, list[str] | None]:
        """Processes per session; None marks a lookup that failed (STB-14).

        An empty list means the session is running nothing; None means ATerm
        could not tell, and the dialog says so instead of implying an idle
        terminal.
        """
        found: dict[str, list[str] | None] = {}
        if not tmux_path:
            return dict.fromkeys(names)
        try:
            table_result = run(process_table_argv())
        except Exception:  # noqa: BLE001 - reported per session
            table_result = None
        table = None
        if table_result is not None and table_result.returncode == 0:
            table = parse_process_table(table_result.stdout)
        for name in names:
            try:
                panes = run(list_panes_argv(tmux_path, name))
            except Exception:  # noqa: BLE001
                found[name] = None
                continue
            if panes.returncode != 0 or table is None:
                found[name] = None
                continue
            commands: list[str] = []
            for pid in parse_pane_pids(panes.stdout):
                commands.extend(descendant_commands(pid, table))
            found[name] = sorted(set(commands))
        return found
