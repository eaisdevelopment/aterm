"""tmux command construction and execution for the dedicated ``aterm`` server.

Every command addresses ``-L aterm``; destructive operations use ``=name``
exact matching. Argument arrays are built here, never shell strings.
"""

from __future__ import annotations

import os
import re
import shutil
import selectors
import time
import subprocess
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Callable, Iterable

from aterm.model import SESSION_PATTERN

TMUX_SERVER = "aterm"
_SESSION_PANE_STATES = "#{W:#{P:#{pane_dead}}}"

# Decision D1 (2026-11-30): ATerm draws its own tab bar and names, so tmux's
# chrome is redundant, and an agent should get Escape as soon as it is pressed.
# `mouse` is deliberately absent: with mouse mode on tmux takes the drag, VTE
# never forms a selection, and ATerm's Ctrl+C-copies-a-selection contract would
# then interrupt the agent instead; this VTE build does not honour OSC 52, so
# tmux's own selection could not reach the clipboard to compensate.
# The checks behind these values, so a future proposal to change one has to
# confront them rather than argue from taste:
#   * tests/unit/test_vte_capabilities.py pins what this VTE does with OSC 52
#     (it ignores it, under both terminators) and asserts that "mouse" stays
#     out of this tuple;
#   * the acceptance rows acodex is adding record the same two facts on the
#     real display path.
# Turning mouse mode on without revisiting both means Ctrl+C stops copying a
# selection and starts interrupting the agent.
ERGONOMIC_OPTIONS = (
    ("escape-time", "10"),
    ("status", "off"),
    ("history-limit", "10000"),
)
DEFAULT_EXTRA_DIRS = ("~/.local/bin", "/usr/local/bin", "/usr/bin", "/snap/bin")


class TmuxError(Exception):
    """A tmux command could not be executed or timed out."""


@dataclass(frozen=True)
class CommandResult:
    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class ProcessEntry:
    pid: int
    ppid: int
    command: str


@dataclass(frozen=True)
class HistoryPane:
    pane_id: str
    copy_mode: bool
    alternate: bool
    mouse_reporting: bool

    @property
    def program_receives_wheel(self) -> bool:
        return self.mouse_reporting and not self.copy_mode


@dataclass(frozen=True)
class SessionIdentity:
    """The identity observed for an existing session on the dedicated server."""

    name: str
    created: int
    server_pid: int
    session_id: str


@dataclass(frozen=True)
class Discovery:
    """Result of a read-only session discovery."""

    server_present: bool
    sessions: dict[str, bool]  # session name -> all panes ended
    error: str | None = None
    complete: bool = True
    identities: dict[str, SessionIdentity] = field(default_factory=dict)

    def is_live(self, session_name: str) -> bool:
        return (
            self.server_present
            and session_name in self.sessions
            and not self.sessions[session_name]
        )

    def definitely_ended(self, session_name: str) -> bool:
        """An incomplete listing cannot establish that an identity is gone."""
        return self.complete and self.error is None and not self.is_live(session_name)


def _validate_session_name(session_name: str) -> None:
    if not isinstance(session_name, str) or not SESSION_PATTERN.fullmatch(session_name):
        raise ValueError(f"unsafe tmux session name: {session_name!r}")


def _validate_directory(directory: str) -> None:
    if not isinstance(directory, str) or not os.path.isabs(directory):
        raise ValueError(f"working directory must be absolute: {directory!r}")


def escape_format(value: str) -> str:
    """Neutralise tmux format expansion in a value tmux would expand.

    tmux expands ``#`` formats in ``-c``, so a directory named ``#(cmd)`` runs
    ``cmd`` and a plain ``C#Sharp`` resolves somewhere else. ``##`` is a literal
    ``#``. Security item SEC-01.
    """
    return value.replace("#", "##")


SCOPE_SLICE = "aterm.slice"
SCOPE_UNIT = "aterm-tmux"


_SCOPE_AVAILABLE: bool | None = None


def reset_scope_cache() -> None:
    """Forget a cached probe result; the tests use it, nothing else does."""
    global _SCOPE_AVAILABLE
    _SCOPE_AVAILABLE = None


def _probe_scope() -> bool:
    """Ask the user manager to run a no-op in a scope. Cached for the process.

    Checking for the binary and the runtime directory is not enough: this
    machine has both and still answers "Failed to connect to bus: No medium
    found", because no user bus is reachable from the calling session. Only
    actually asking proves it, and a fallback that fires when the scope would
    have failed is the behaviour the item asks for.
    """
    global _SCOPE_AVAILABLE
    if os.environ.get("ATERM_NO_SCOPE"):
        # The opt-out is a property of this run, not of the machine, so it is
        # checked before the cache rather than after it.
        return False
    if _SCOPE_AVAILABLE is not None:
        return _SCOPE_AVAILABLE
    if shutil.which("systemd-run") is None:
        _SCOPE_AVAILABLE = False
        return False
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime or not os.path.isdir(os.path.join(runtime, "systemd")):
        _SCOPE_AVAILABLE = False
        return False
    try:
        probe = subprocess.run(
            [
                "systemd-run",
                "--user",
                "--scope",
                "--collect",
                f"--slice={SCOPE_SLICE}",
                "--expand-environment=no",
                "true",
            ],
            capture_output=True,
            timeout=10,
        )
        _SCOPE_AVAILABLE = probe.returncode == 0
    except (OSError, subprocess.SubprocessError):
        _SCOPE_AVAILABLE = False
    return _SCOPE_AVAILABLE


def systemd_run_available() -> bool:
    """True when a user manager can actually host the server in a scope."""
    return _probe_scope()


def scope_argv(argv: list[str], unit: str | None = None) -> list[str]:
    """Run a command inside a transient user scope named for ATerm.

    ``--collect`` makes the unit disappear when it ends; ATerm never starts,
    stops or otherwise manages it (STB-15). The unit name is fixed because one
    dedicated server is one scope.
    """
    # A fixed unit name collides with a scope left by an earlier run ("Unit
    # aterm-tmux.scope was already loaded"), so each start gets its own suffix;
    # the prefix stays so the log tells you what it belongs to.
    name = unit or f"{SCOPE_UNIT}-{os.urandom(3).hex()}"
    return [
        "systemd-run",
        "--user",
        "--scope",
        "--collect",
        f"--slice={SCOPE_SLICE}",
        # A project directory may legitimately contain "$"; without this,
        # systemd-run expands it and the session starts somewhere else.
        "--expand-environment=no",
        f"--unit={name}",
        *argv,
    ]


def server_presence(
    tmux_path: str, run: Callable[..., CommandResult] | None = None
) -> bool | None:
    """Is a dedicated server running right now? None means "cannot tell".

    The creation path needs this at the moment it creates, not a latch from
    earlier in the session: after the last session exits, a fresh creation must
    be scoped again (STB-15 review). A definite "no server running" is False; a
    timeout, a refused connection or any unclear answer is None, and callers
    treat None as "assume absent", because an unscoped server is the failure the
    scope exists to prevent.
    """
    runner = run_metadata if run is None else run
    try:
        result = runner(list_sessions_argv(tmux_path), timeout=5.0)
    except Exception:  # noqa: BLE001 - an unclear answer is not an answer
        return None
    if result.returncode == 0:
        return True
    if is_no_server(result.returncode, getattr(result, "stderr", "") or ""):
        return False
    return None


def creation_plan(presence: bool | None, scope_available: bool) -> str:
    """How to create a session: "plain", "scope" or "refuse" (STB-15).

    A running server takes a plain creation. A definite absence is scoped when
    a scope can be had, and plain otherwise, as before. An unclear answer is
    the new case: one scoped attempt is allowed, because it attaches to the
    same dedicated socket if a server is in fact there and preserves its
    sessions, and it is never retried unscoped - an ambiguous scoped launch
    may have started a server. With no scoping at all, an unclear answer
    refuses: creating unscoped is the failure the scope exists to prevent.
    """
    if presence is True:
        return "plain"
    if presence is False:
        return "scope" if scope_available else "plain"
    return "scope" if scope_available else "refuse"


def create_session_command(
    tmux_path: str,
    session_name: str,
    directory: str,
    *,
    plan: str | None = None,
    use_scope: bool | None = None,
    history_limit: int | None = None,
) -> list[str]:
    """The creation argv, wrapped in a scope only when one can be had.

    ``plan`` says how to create and is what the app uses: "plain", "scope" or
    "refuse". ``use_scope`` remains for callers that only know whether to
    scope, and is mapped onto the same decision.
    """
    if plan is None:
        plan = "scope" if use_scope else "plain"
    if plan == "refuse":
        raise TmuxError(
            "ATerm could not tell whether its tmux server is running and "
            "cannot start one in its own scope, so it did not create a "
            "session outside a scope."
        )
    argv = create_session_argv(tmux_path, session_name, directory, history_limit=history_limit)
    if plan == "scope" and systemd_run_available():
        return scope_argv(argv)
    return argv


def create_session_argv(tmux_path: str, session_name: str, directory: str, *,
                        history_limit: int | None = None) -> list[str]:
    _validate_session_name(session_name)
    _validate_directory(directory)
    if history_limit is not None:
        from aterm.tmux_preferences import validate_history_limit
        validate_history_limit(history_limit)
    # tmux accepts several commands in one invocation, separated by ";".
    # The options come *before* new-session on purpose: history-limit applies
    # only to panes created after it is set, so a server whose options were
    # applied afterwards would give its first pane the default 2000 lines
    # while the global read 10000 (STB-08). start-server creates the server
    # without a session, so the first command still owns the socket.
    argv = [tmux_path, "-L", TMUX_SERVER, "-f", "/dev/null", "start-server"]
    for option, value in ERGONOMIC_OPTIONS:
        if option == "history-limit" and history_limit is not None:
            value = str(history_limit)
        argv.extend([";", "set-option", "-g", option, value])
    argv.extend(
        [
            ";",
            "new-session",
            "-d",
            "-s",
            session_name,
            "-c",
            escape_format(directory),
        ]
    )
    return argv


def has_session_argv(tmux_path: str, session_name: str) -> list[str]:
    _validate_session_name(session_name)
    return [tmux_path, "-L", TMUX_SERVER, "has-session", "-t", "=" + session_name]


def history_page_argv(tmux_path: str, session_name: str, page: str) -> list[str]:
    """Page on the exact session's current pane, with exit at the live bottom."""
    _validate_session_name(session_name)
    if page not in {"page-up", "page-down"}:
        raise ValueError(f"invalid history page command: {page!r}")
    return [
        tmux_path, "-L", TMUX_SERVER, "copy-mode", "-e", "-t", "=" + session_name + ":",
        ";", "send-keys", "-t", "=" + session_name + ":", "-X", page,
    ]


def history_pane_argv(tmux_path: str, session_name: str) -> list[str]:
    _validate_session_name(session_name)
    return [
        tmux_path, "-L", TMUX_SERVER, "display-message", "-p", "-t", "=" + session_name + ":",
        "#{pane_id} #{pane_dead} #{pane_in_mode} #{alternate_on} #{mouse_any_flag}",
    ]


def parse_history_pane(stdout: str) -> HistoryPane | None:
    fields = stdout.split()
    if len(fields) != 5:
        return None
    pane_id, dead, mode, alternate, mouse = fields
    if (
        re.fullmatch(r"%[0-9]+", pane_id) is None or dead != "0"
        or mode not in {"0", "1"} or alternate not in {"0", "1"} or mouse not in {"0", "1"}
    ):
        return None
    return HistoryPane(pane_id, mode == "1", alternate == "1", mouse == "1")


def history_wheel_argv(
    tmux_path: str, session_name: str, pane: HistoryPane, steps: int,
) -> list[str]:
    """Scroll only while the recorded live pane still qualifies for history."""
    _validate_session_name(session_name)
    if re.fullmatch(r"%[0-9]+", pane.pane_id) is None or not 1 <= abs(steps) <= 100:
        raise ValueError("invalid history pane or scroll count")
    target = f"={session_name}:"
    # This is tmux's format branch, not a shell command. Recheck the pane and
    # mouse mode at execution because the active pane or TUI can have changed.
    route = "#{||:#{pane_in_mode},#{!:#{mouse_any_flag}}}"
    if steps > 0:
        route = "#{pane_in_mode}"
    live = "#{&&:#{!:#{pane_dead}}," + route + "}"
    match = "#{&&:#{==:#{pane_id}," + pane.pane_id + "}," + live + "}"
    direction = "scroll-down" if steps > 0 else "scroll-up"
    command = f"copy-mode -e -t {target} ; send-keys -t {target} -N {abs(steps)} -X {direction}"
    return [
        tmux_path, "-L", TMUX_SERVER, "if-shell", "-F", "-t", "=" + session_name + ":",
        match, command,
    ]


def list_sessions_argv(tmux_path: str) -> list[str]:
    return [
        tmux_path,
        "-L",
        TMUX_SERVER,
        "list-sessions",
        "-F",
        "#{session_name}",
    ]


def list_sessions_state_argv(tmux_path: str) -> list[str]:
    """List session names with the state of every pane in every window."""
    return [
        tmux_path,
        "-L",
        TMUX_SERVER,
        "list-sessions",
        "-F",
        f"#{{session_name}}\t{_SESSION_PANE_STATES}",
    ]


def attach_session_argv(tmux_path: str, session_name: str) -> list[str]:
    _validate_session_name(session_name)
    return [
        tmux_path,
        "-L",
        TMUX_SERVER,
        "-f",
        "/dev/null",
        "attach-session",
        "-t",
        "=" + session_name,
    ]


def kill_session_argv(tmux_path: str, session_name: str) -> list[str]:
    _validate_session_name(session_name)
    return [tmux_path, "-L", TMUX_SERVER, "kill-session", "-t", "=" + session_name]


def list_panes_argv(tmux_path: str, session_name: str) -> list[str]:
    _validate_session_name(session_name)
    return [
        tmux_path,
        "-L",
        TMUX_SERVER,
        "list-panes",
        "-s",
        "-t",
        "=" + session_name,
        "-F",
        "#{pane_pid}",
    ]


def parse_pane_pids(stdout: str) -> list[int]:
    pids: list[int] = []
    if not stdout:
        return pids
    for line in stdout.splitlines():
        value = line.strip()
        if value.isdigit():
            pids.append(int(value))
    return pids


def pane_mode_argv(
    tmux_path: str, session_name: str, *, include_dead: bool = False
) -> list[str]:
    """Read the pane mode and optionally whether its program has exited."""
    _validate_session_name(session_name)
    fields = "#{pane_in_mode} #{pane_dead}" if include_dead else "#{pane_in_mode}"
    return [
        tmux_path, "-L", TMUX_SERVER, "display-message", "-p",
        "-t", "=" + session_name + ":", fields,
    ]


def process_table_argv() -> list[str]:
    return ["ps", "-eo", "pid=,ppid=,comm="]


def parse_process_table(stdout: str) -> list[ProcessEntry]:
    entries: list[ProcessEntry] = []
    if not stdout:
        return entries
    for line in stdout.splitlines():
        parts = line.split(None, 2)
        if len(parts) != 3:
            continue
        try:
            pid = int(parts[0])
            ppid = int(parts[1])
        except ValueError:
            continue
        command = parts[2].strip()
        if command:
            entries.append(ProcessEntry(pid, ppid, command))
    return entries


def descendant_commands(root_pid: int, table: list[ProcessEntry]) -> list[str]:
    """Return the root command and every descendant command, sorted."""
    by_parent: dict[int, list[ProcessEntry]] = {}
    root_command: str | None = None
    for entry in table:
        if entry.pid == root_pid:
            root_command = entry.command
        by_parent.setdefault(entry.ppid, []).append(entry)

    commands = [] if root_command is None else [root_command]
    seen: set[int] = set()
    stack = [root_pid]
    while stack:
        parent = stack.pop()
        for child in by_parent.get(parent, []):
            if child.pid in seen:
                continue
            seen.add(child.pid)
            commands.append(child.command)
            stack.append(child.pid)
    return sorted(set(commands))


def session_gone(returncode: int, stderr: str) -> bool:
    """True when a session-level command failed because it no longer exists."""
    if returncode != 1:
        return False
    text = (stderr or "").lower()
    return (
        "can't find session" in text
        or "no server running" in text
        or "no sessions" in text
        or (
            "error connecting" in text
            and ("no such file or directory" in text or "no such file" in text)
        )
    )


def safety_options_argv(tmux_path: str) -> list[str]:
    """Force the survival options on an existing dedicated server.

    A server ATerm starts with ``-f /dev/null`` already has these defaults;
    this guards a server left by an earlier run or altered by the user.
    """
    return [
        tmux_path,
        "-L",
        TMUX_SERVER,
        "set-option",
        "-g",
        "destroy-unattached",
        "off",
        ";",
        "set-option",
        "-s",
        "exit-unattached",
        "off",
        ";",
        "set-option",
        "-gw",
        "remain-on-exit",
        "off",
    ]



def ergonomics_options_argv(tmux_path: str) -> list[str]:
    """Set the options ATerm relies on, on its own dedicated server.

    Like the survival options these are ``set-option`` calls, so an absent
    server simply returns non-zero. They apply globally, which means sessions
    that already exist pick them up too (``status`` repaints immediately).
    """
    argv = [tmux_path, "-L", TMUX_SERVER]
    for index, (option, value) in enumerate(ERGONOMIC_OPTIONS):
        if index:
            argv.append(";")
        argv.extend(["set-option", "-g", option, value])
    return argv


def classify_session_probe(result: CommandResult | None) -> str:
    """Decide what a failed creation meant, from an exact has-session answer.

    ``"present"`` - the session exists; the creation failed for another reason.
    ``"missing"`` - the server answered and has no such session: definite failure.
    ``"unknown"`` - timeout, unreachable server, or an answer that decides nothing.
    """
    if result is None:
        return "unknown"
    if result.returncode == 0:
        return "present"
    if is_no_server(result.returncode, result.stderr):
        return "unknown"
    text = (result.stderr or "").lower()
    if "can't find session" in text or "no such session" in text:
        return "missing"
    return "unknown"


def pane_start_path_argv(tmux_path: str, session_name: str) -> list[str]:
    """Ask the pane where it actually started (SEC-11)."""
    _validate_session_name(session_name)
    return [
        tmux_path,
        "-L",
        TMUX_SERVER,
        "display-message",
        "-p",
        "-t",
        "=" + session_name + ":",
        "#{pane_start_path}",
    ]


def parse_session_list(stdout: str) -> list[str]:
    """Return session names from ``list-sessions -F '#{session_name}'``."""
    if not stdout:
        return []
    return [line for line in stdout.splitlines() if line]


def _all_panes_ended(flags: str) -> bool:
    if not re.fullmatch(r"[01]+", flags):
        raise ValueError("invalid tmux pane state")
    return "0" not in flags


def parse_session_state_list(stdout: str) -> list[tuple[str, bool]]:
    """Parse session names and classify liveness across their panes."""
    states: list[tuple[str, bool]] = []
    if not stdout:
        return states
    for line in stdout.splitlines():
        if not line:
            continue
        parts = line.split("\t")
        if len(parts) != 2 or not parts[0]:
            continue
        try:
            ended = _all_panes_ended(parts[1].strip())
        except ValueError:
            continue
        states.append((parts[0], ended))
    return states


def is_no_server(returncode: int, stderr: str) -> bool:
    """True when a command failed because the dedicated server is absent.

    tmux reports an absent socket as ``error connecting ... (No such file or
    directory)`` and a stale socket as ``no server running on ...``; both mean
    "no live sessions", not an application error.
    """
    if returncode != 1:
        return False
    text = (stderr or "").lower()
    if "no server running" in text:
        return True
    # An absent socket is reported as "error connecting ... (No such file or
    # directory)". Permission or connection failures are real errors and must
    # not be treated as the normal first-launch case.
    if "error connecting" in text and (
        "no such file or directory" in text or "no such file" in text
    ):
        return True
    return False


def resolve_tmux_path(
    which: Callable[[str], str | None] = shutil.which,
    exists: Callable[[str], bool] = os.path.exists,
    extra_dirs: Iterable[str] = DEFAULT_EXTRA_DIRS,
) -> str | None:
    """Resolve an executable tmux, preferring ``PATH`` then common locations.

    On this machine tmux is a user-local wrapper; ``/usr/bin/tmux`` is absent.
    """
    found = which("tmux")
    if found and exists(found):
        return os.path.abspath(found)
    for directory in extra_dirs:
        candidate = os.path.join(os.path.expanduser(directory), "tmux")
        if exists(candidate):
            return candidate
    return None


def ensure_server_options(
    tmux_path: str, run: Callable[..., CommandResult] | None = None
) -> CommandResult:
    """Force the survival and ergonomics options on an existing server.

    ``set-option`` does not start a server, so an absent server simply returns
    non-zero and there is nothing to enforce. Callers should run this after a
    successful discovery and report a non-zero result that is not an
    absent-server case.
    """
    runner = run_metadata if run is None else run
    safety = runner(safety_options_argv(tmux_path), timeout=5.0)
    ergonomics = runner(ergonomics_options_argv(tmux_path), timeout=5.0)
    return safety if safety.returncode != 0 else ergonomics


def probe_tmux_version(
    tmux_path: str,
    run: Callable[..., object] = subprocess.run,
    timeout: float = 5.0,
) -> str | None:
    """Return the output of ``tmux -V`` when it succeeds, else ``None``."""
    try:
        result = run(
            [tmux_path, "-V"], capture_output=True, text=True, timeout=timeout
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if getattr(result, "returncode", 1) != 0:
        return None
    version = (getattr(result, "stdout", "") or "").strip()
    return version or None


def run_metadata(argv: list[str], timeout: float = 5.0) -> CommandResult:
    """Run a bounded tmux metadata command without a shell.

    Callers must invoke this off the GTK main thread (or use
    :class:`AsyncRunner`). Non-zero exits are returned, not raised; only exec
    failure, timeout and unreadable output raise :class:`TmuxError`.
    """
    if (
        not isinstance(argv, (list, tuple))
        or not argv
        or not all(isinstance(part, str) for part in argv)
    ):
        raise TypeError("argv must be a non-empty list of strings")
    try:
        completed = subprocess.run(
            list(argv), capture_output=True, text=True, timeout=timeout
        )
    except subprocess.TimeoutExpired as exc:
        raise TmuxError(f"tmux command timed out after {timeout}s: {argv!r}") from exc
    except OSError as exc:
        raise TmuxError(f"could not execute {argv[0]!r}: {exc}") from exc
    except UnicodeError as exc:
        raise TmuxError("tmux returned unreadable session metadata") from exc
    return CommandResult(
        returncode=completed.returncode,
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
    )


def discover_sessions(
    tmux_path: str, run: Callable[..., CommandResult] | None = None
) -> Discovery:
    """Read sessions and whether their panes have all ended.

    rc 0 with names means the server is present. rc 1 for an absent/stale
    socket means no server (not an error). Any other failure is reported.
    """
    runner = run_metadata if run is None else run
    result = runner(list_sessions_state_argv(tmux_path))
    if result.returncode == 0:
        sessions = dict(parse_session_state_list(result.stdout))
        lines = [line for line in result.stdout.splitlines() if line]
        complete = len(sessions) == len(lines) and not result.stderr.strip()
        return Discovery(True, sessions, complete=complete)
    if is_no_server(result.returncode, result.stderr):
        return Discovery(False, {}, None)
    detail = (result.stderr or "").strip() or (
        f"list-sessions exited {result.returncode}"
    )
    return Discovery(False, {}, detail)


_RECOVERY_FORMAT = (
    f"#{{session_name}}\t{_SESSION_PANE_STATES}\t#{{session_created}}\t#{{pid}}\t#{{session_id}}"
)


def _read_recovery_row(line: str) -> tuple[SessionIdentity, bool]:
    name, dead, created, pid, session_id = line.split("\t")
    if not name or not re.fullmatch(r"\$[0-9]+", session_id):
        raise ValueError("invalid tmux session identity")
    identity = SessionIdentity(name, int(created), int(pid), session_id)
    if identity.created <= 0 or identity.server_pid <= 0:
        raise ValueError("invalid tmux session identity")
    return identity, _all_panes_ended(dead)


def discover_recovery_sessions(
    tmux_path: str, run: Callable[..., CommandResult] | None = None,
) -> Discovery:
    """Read liveness and creation identity together in one tmux request."""
    runner = run_metadata if run is None else run
    result = runner([tmux_path, "-L", TMUX_SERVER, "list-sessions", "-F", _RECOVERY_FORMAT])
    if result.returncode != 0:
        if is_no_server(result.returncode, result.stderr):
            return Discovery(False, {})
        return Discovery(False, {}, result.stderr.strip() or "tmux could not list sessions")

    sessions: dict[str, bool] = {}
    identities: dict[str, SessionIdentity] = {}
    complete = not result.stderr.strip()
    for line in result.stdout.splitlines():
        try:
            identity, dead = _read_recovery_row(line)
        except ValueError:
            complete = False
            continue
        if identity.name in sessions:
            complete = False
            identities.pop(identity.name, None)
            continue
        sessions[identity.name] = dead
        identities[identity.name] = identity
    return Discovery(True, sessions, complete=complete, identities=identities)


def verify_recovery_session(
    tmux_path: str, identity: SessionIdentity, run: Callable[..., CommandResult] | None = None,
) -> bool:
    """Check the exact session a recovery action was offered for."""
    _validate_session_name(identity.name)
    runner = run_metadata if run is None else run
    result = runner([
        tmux_path, "-L", TMUX_SERVER, "display-message", "-p",
        "-t", "=" + identity.name + ":", _RECOVERY_FORMAT,
    ])
    if result.returncode != 0 or result.stderr.strip():
        return False
    try:
        actual, dead = _read_recovery_row(result.stdout.rstrip("\r\n"))
    except ValueError:
        return False
    return not dead and actual == identity


class AsyncRunner:
    """A small worker pool for bounded tmux metadata commands.

    ``submit`` returns a future; the caller marshals the result back to the GTK
    loop (for example with ``GLib.idle_add``).
    """

    def __init__(self, max_workers: int = 2) -> None:
        self._pool = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="aterm-tmux"
        )

    def submit(self, argv: list[str], timeout: float = 5.0) -> Future[CommandResult]:
        return self._pool.submit(run_metadata, argv, timeout)

    def submit_callable(self, function: Callable[[], object]) -> Future:
        """Run arbitrary non-GUI work (for example a create sequence)."""
        return self._pool.submit(function)

    def close(self) -> None:
        self._pool.shutdown(wait=False)


@dataclass(frozen=True)
class HistoryFindTarget:
    """The server, session and program behind one attached terminal."""

    server_pid: int
    session_id: str
    pane_id: str
    pane_pid: int


def _history_find_client(client_pid: int, session_name: str) -> str:
    if client_pid <= 0:
        raise ValueError("invalid tmux client PID")
    return (
        "#{L:#{?#{&&:#{==:#{client_pid}," + str(client_pid)
        + "},#{==:#{client_session}," + session_name + "}},1,}}"
    )


def history_find_target_argv(tmux_path: str, session_name: str, client_pid: int) -> list[str]:
    _validate_session_name(session_name)
    return [
        tmux_path, "-L", TMUX_SERVER, "display-message", "-p", "-t", "=" + session_name + ":",
        "#{pid} #{session_id} #{pane_id} #{pane_pid} #{pane_dead} "
        + _history_find_client(client_pid, session_name),
    ]


def parse_history_find_target(stdout: str) -> HistoryFindTarget | None:
    match = re.fullmatch(r"([1-9][0-9]*) (\$[0-9]+) (%[0-9]+) ([1-9][0-9]*) 0 1", stdout.strip())
    if match is None:
        return None
    server_pid, session_id, pane_id, pane_pid = match.groups()
    return HistoryFindTarget(int(server_pid), session_id, pane_id, int(pane_pid))


def history_find_argv(
    tmux_path: str,
    session_name: str,
    client_pid: int,
    identity: HistoryFindTarget,
    direction: str = "live",
    query: str = "",
    reverse: bool = False,
) -> list[str]:
    """Apply a literal search or exit to the same live pane in one tmux queue."""
    _validate_session_name(session_name)
    if (
        re.fullmatch(r"\$[0-9]+", identity.session_id) is None
        or re.fullmatch(r"%[0-9]+", identity.pane_id) is None
        or identity.server_pid <= 0
        or identity.pane_pid <= 0
    ):
        raise ValueError("invalid history pane")
    target = f"={session_name}:"
    client = _history_find_client(client_pid, session_name)
    conditions = (
        client, "#{!:#{pane_dead}}",
        "#{==:#{pid}," + str(identity.server_pid) + "}",
        "#{==:#{session_id}," + identity.session_id + "}",
        "#{==:#{pane_id}," + identity.pane_id + "}",
        "#{==:#{pane_pid}," + str(identity.pane_pid) + "}",
    )
    live = "1"
    for condition in conditions:
        live = "#{&&:" + condition + "," + live + "}"

    if direction == "live":
        action = (
            f'if-shell -F -t {target} "#{{==:#{{pane_mode}},copy-mode}}" '
            f"{{ send-keys -t {target} -X cancel }} ; display-message -p live"
        )
    else:
        if direction not in {"backward", "forward"} or not query or "\0" in query:
            raise ValueError("invalid history search")
        # Encode every UTF-8 byte for tmux's quoted argument parser. In particular
        # '$', '#', quotes and semicolons cannot be parsed as syntax. Omitting
        # send-keys -F also disables expansion of the decoded query.
        literal = '"' + "".join(f"\\{byte:03o}" for byte in query.encode("utf-8")) + '"'
        send = f"send-keys -t {target} -X search-{direction}-text {literal}"
        # In Emacs bindings, moving backwards places the cursor before the match
        # and moving forwards places it after. On reversal the first result is
        # therefore still the same match. Vi bindings advance it themselves.
        repeat = (
            f'if-shell -F -t {target} "#{{==:#{{mode-keys}},emacs}}" {{ {send} }} ; '
            if reverse else ""
        )
        action = (
            f'display-message -p -t {target} "#{{?pane_in_mode,existing,entered}}" ; '
            f"copy-mode -t {target} ; {repeat}{send} ; "
            f'display-message -p -t {target} "#{{?search_present,match,no-match}}"'
        )
    protected = "#{||:#{selection_present},#{&&:#{pane_in_mode},#{!=:#{pane_mode},copy-mode}}}"
    command = (
        f'if-shell -F -t {target} "{protected}" '
        f"{{ display-message -p protected }} {{ {action} }}"
    )
    return [
        tmux_path, "-L", TMUX_SERVER, "if-shell", "-F", "-t", "=" + session_name + ":",
        live, command, "display-message -p stale",
    ]


def bounded_metadata(argv: list[str], timeout: float = 3.0, *, max_bytes: int = 128 * 1024) -> CommandResult:
    """Bound both output streams and total runtime; kill only our metadata client."""
    started = time.monotonic()
    child = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE)
    buffers = {"out": bytearray(), "err": bytearray()}
    try:
        with selectors.DefaultSelector() as selector:
            selector.register(child.stdout, selectors.EVENT_READ, "out")
            selector.register(child.stderr, selectors.EVENT_READ, "err")
            while selector.get_map():
                remaining = timeout - (time.monotonic() - started)
                if remaining <= 0:
                    raise TimeoutError("tmux inventory timed out")
                for key, _ in selector.select(remaining):
                    data = os.read(key.fileobj.fileno(), 4096)
                    if not data:
                        selector.unregister(key.fileobj)
                        continue
                    buffers[key.data].extend(data)
                    if sum(map(len, buffers.values())) > max_bytes:
                        raise ValueError("tmux inventory exceeds its output limit")
        code = child.wait(timeout=max(0.01, timeout - (time.monotonic() - started)))
        return CommandResult(code, buffers["out"].decode("utf-8", "strict"),
                             buffers["err"].decode("utf-8", "replace"))
    except subprocess.TimeoutExpired as error:
        raise TimeoutError("tmux inventory timed out") from error
    finally:
        if child.poll() is None:
            child.kill()
        child.wait(timeout=0.5)
        child.stdout.close()
        child.stderr.close()
