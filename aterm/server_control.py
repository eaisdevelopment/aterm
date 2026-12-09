"""Confirmed server actions are fenced by the complete native scope and process identity."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from contextlib import ExitStack
from dataclasses import dataclass
import os
from pathlib import Path
import re
import tempfile
import time
import uuid

from aterm.management import Inventory, MAX_BYTES, read_inventory
from aterm.model import SESSION_PATTERN
from aterm.resource_monitor import read_process
from aterm.terminal_process_close import (
    CloseTarget, _pin_tree, _process, _signal_survivors, inspect_target,
)
from aterm.tmux import ERGONOMIC_OPTIONS, TMUX_SERVER, TmuxError, bounded_metadata, scope_argv, systemd_run_available
from aterm.tmux_preferences import validate_history_limit

SCOPE_FORMAT = '#{S:#{session_id}:#{session_name}:#{session_created}:#{W:#{P:#{pane_id}:#{pane_pid}:#{pane_dead}:#{window_linked}/}};}'
_STOPPING = 'aterm-management-stopping'
_CHANGED = 'Server, sessions or panes changed; refresh and confirm again'


@dataclass(frozen=True)
class ServerTarget:
    """Everything enumerated in a server-wide confirmation, including retained sessions."""
    inventory: Inventory
    targets: tuple[CloseTarget, ...]
    fingerprint: str


@dataclass(frozen=True)
class ServerResult:
    """A stopped server does not imply every formerly related process was observed."""
    restarted: bool
    uncertain_processes: bool


def _bounded_runner(seconds: float = 12) -> Callable:
    deadline = time.monotonic() + seconds
    def run(argv):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TmuxError('Management inspection exceeded its deadline; no new action was started')
        try:
            return bounded_metadata(argv, timeout=min(2, remaining), max_bytes=MAX_BYTES)
        except (OSError, ValueError, TimeoutError) as exc:
            raise TmuxError('Management command failed or exceeded its bound') from exc
    return run


def _scope_signature(fingerprint: str) -> tuple:
    if fingerprint and not fingerprint.endswith(';'):
        raise ValueError('Incomplete native scope')
    rows = []
    seen = set()
    for record in fingerprint.split(';')[:-1]:
        sid, name, created, pane_text = record.split(':', 3)
        if not SESSION_PATTERN.fullmatch(name) or not re.fullmatch(r'\$\d+', sid) or name in seen or int(created) <= 0:
            raise ValueError('Invalid native session scope')
        seen.add(name)
        panes = []
        for item in pane_text.split('/'):
            if not item:
                continue
            pane, pid, dead, shared = item.split(':')
            if not re.fullmatch(r'%\d+', pane) or int(pid) <= 0 or dead not in {'0', '1'} or shared not in {'0', '1'}:
                raise ValueError('Invalid native pane scope')
            panes.append((pane, int(pid), dead == '1', shared == '1'))
        rows.append((name, sid, int(created), tuple(sorted(panes))))
    return tuple(sorted(rows))


def _target_signature(targets: tuple[CloseTarget, ...]) -> tuple:
    return tuple(sorted((target.identity.name, target.identity.session_id, target.identity.created,
                         tuple(sorted((pane.id, pane.pid, pane.dead, pane.shared) for pane in target.panes)))
                        for target in targets))


def inspect_server_target(tmux_path: str, owners: Mapping[str, str], *, run: Callable | None = None) -> ServerTarget:
    """A bounded complete owned inventory is required before offering Stop/Restart."""
    run = run or _bounded_runner()
    inventory = read_inventory(tmux_path, owners)
    if (not inventory.complete or not inventory.present or inventory.server is None
            or inventory.server_started is None or any(not row.owned for row in inventory.sessions)):
        raise TmuxError('Stop/Restart requires a complete verified server with no unknown sessions')
    targets = tuple(inspect_target(tmux_path, row.identity.name, run=run) for row in inventory.sessions)
    if (any(target is None or target.identity != row.identity or target.server_started != inventory.server_started
            for target, row in zip(targets, inventory.sessions))):
        raise TmuxError(_CHANGED)
    answer = run([tmux_path, '-N', '-L', TMUX_SERVER, 'display-message', '-p',
                  '#{pid}\t#{start_time}\t' + SCOPE_FORMAT])
    try:
        pid, started, fingerprint = answer.stdout.rstrip('\n').split('\t', 2)
        if (answer.returncode or answer.stderr.strip() or int(pid) != inventory.server.pid
                or int(started) != inventory.server_started
                or _scope_signature(fingerprint) != _target_signature(targets)):
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise TmuxError(_CHANGED) from exc
    current = read_process(inventory.server.pid)
    if current is None or current.start_ticks != inventory.server.start_ticks:
        raise TmuxError(_CHANGED)
    return ServerTarget(inventory, targets, fingerprint)


def _guarded_stop_command(tmux_path: str, target: ServerTarget) -> list[str]:
    checks = [f'#{{==:#{{pid}},{target.inventory.server.pid}}}',
              f'#{{==:#{{start_time}},{target.inventory.server_started}}}',
              f'#{{==:{SCOPE_FORMAT},{target.fingerprint}}}']
    condition = checks.pop()
    for check in checks:
        condition = f'#{{&&:{check},{condition}}}'
    # -F evaluates a native format; neither branch runs a shell. Recheck the
    # complete session and pane set inside the command queue, before termination.
    return [tmux_path, '-N', '-L', TMUX_SERVER, 'if-shell', '-F', condition,
            f'display-message -p {_STOPPING} ; kill-server',
            'display-message -p aterm-management-scope-changed']


def stop_server_verified(tmux_path: str, target: ServerTarget, owners: Mapping[str, str], *,
                         still_current: Callable[[], bool], restart: bool = False,
                         config_path: Path | None = None, history_limit: int = 10000,
                         run: Callable | None = None) -> ServerResult:
    """Stop only the confirmed incarnation and scope; optional restart creates no sessions."""
    run = run or _bounded_runner(20)
    before = target.inventory
    if not still_current() or not 0 <= time.monotonic() - before.captured < 15:
        raise TmuxError(_CHANGED)
    fresh = inspect_server_target(tmux_path, owners, run=run)
    if (fresh.fingerprint != target.fingerprint or fresh.inventory.server_started != before.server_started
            or (fresh.inventory.server.pid, fresh.inventory.server.start_ticks) != (before.server.pid, before.server.start_ticks)):
        raise TmuxError(_CHANGED)
    with ExitStack() as stack:
        pinned, uncertain = [], False
        for session in target.targets:
            observed, partial = _pin_tree(session, stack, run)
            pinned.extend(observed)
            uncertain |= partial
        latest = inspect_server_target(tmux_path, owners, run=run)
        if (latest.fingerprint != target.fingerprint or latest.inventory.server.start_ticks != before.server.start_ticks
                or latest.inventory.server.pid != before.server.pid or not still_current()):
            raise TmuxError(_CHANGED)
        answer = run(_guarded_stop_command(tmux_path, target))
        if answer.returncode or answer.stderr.strip() or answer.stdout.strip() != _STOPPING:
            raise TmuxError(_CHANGED)
        deadline = time.monotonic() + 1
        while time.monotonic() < deadline:
            process = _process(before.server.pid)
            if process is None or process.started != before.server.start_ticks:
                break
            time.sleep(.01)
        else:
            raise TmuxError('tmux accepted Stop, but server exit could not be confirmed')
        uncertain |= _signal_survivors(pinned, set(), before.server.pid)
    if restart:
        if config_path is None or not still_current():
            raise TmuxError('Server stopped; restart was cancelled or its settings are unavailable')
        start_empty_server(tmux_path, config_path, history_limit, run=run)
    return ServerResult(restart, uncertain)


def start_empty_server(tmux_path: str, config_path: Path, history_limit: int, *, run: Callable | None = None) -> None:
    """A one-use startup config proves creation; an intervening server is left untouched."""
    validate_history_limit(history_limit)
    run = run or _bounded_runner()
    token = uuid.uuid4().hex
    config_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    descriptor, filename = tempfile.mkstemp(prefix='.aterm-server-', dir=config_path.parent)
    try:
        lines = [f'set-option -s @aterm-management-boot {token}', 'set-option -s exit-empty off']
        lines.extend(f'set-option -g {option} {history_limit if option == "history-limit" else value}'
                     for option, value in ERGONOMIC_OPTIONS)
        with os.fdopen(descriptor, 'w') as stream:
            stream.write('\n'.join(lines) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        argv = [tmux_path, '-L', TMUX_SERVER, '-f', filename, 'start-server', ';', 'if-shell', '-F',
                f'#{{==:#{{@aterm-management-boot}},{token}}}',
                'set-option -su @aterm-management-boot ; display-message -p aterm-management-started',
                'display-message -p aterm-management-existing-server']
        if systemd_run_available():
            argv = scope_argv(argv)
            argv.insert(1, '--quiet')
        result = run(argv)
        if result.returncode or result.stderr.strip() or result.stdout.strip() != 'aterm-management-started':
            raise TmuxError('Server stopped; a new empty server could not be verified. Existing servers were preserved')
    finally:
        Path(filename).unlink(missing_ok=True)
