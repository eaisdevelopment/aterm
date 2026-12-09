"""Persist an explicit future-terminal history limit without changing existing panes."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import stat
import threading

from aterm.atomicfile import write_atomic

DEFAULT_HISTORY_LIMIT = 10000
MAX_HISTORY_LIMIT = 2**31 - 1
_LOCK = threading.Lock()


@dataclass(frozen=True)
class TmuxPreferences:
    """A loaded immutable setting; original bytes fence stale writers."""
    history_limit: int = DEFAULT_HISTORY_LIMIT
    original: bytes | None = None


def validate_history_limit(value: int) -> int:
    """Use tmux's supported integer range, without inventing a RAM budget."""
    if type(value) is not int or not 0 <= value <= MAX_HISTORY_LIMIT:
        raise ValueError(f"History must be an integer from 0 to {MAX_HISTORY_LIMIT} lines")
    return value


def tmux_preferences_path(config_path: Path) -> Path:
    return config_path.with_name("tmux.json")


def _read(path: Path) -> bytes | None:
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_size > 65536:
            raise ValueError("tmux preferences must be an owned regular file of at most 64 KiB")
        chunks, length = [], 0
        while length <= 65536:
            block = os.read(descriptor, min(4096, 65537 - length))
            if not block:
                break
            chunks.append(block)
            length += len(block)
        if length > 65536:
            raise ValueError("tmux preferences exceed 64 KiB")
        return b"".join(chunks)
    finally:
        os.close(descriptor)


def load_tmux_preferences(config_path: Path) -> TmuxPreferences:
    """Refuse unknown data rather than silently erasing it during the next save."""
    raw = _read(tmux_preferences_path(config_path))
    if raw is None:
        return TmuxPreferences()
    def unique(pairs):
        value = {}
        for key, field in pairs:
            if key in value:
                raise ValueError("Duplicate tmux preference field")
            value[key] = field
        return value
    try:
        data = json.loads(raw, object_pairs_hook=unique)
        if (not isinstance(data, dict) or set(data) != {"version", "history_limit"}
                or type(data['version']) is not int or data['version'] != 1):
            raise ValueError("tmux preferences contain an unsupported version or fields")
        return TmuxPreferences(validate_history_limit(data['history_limit']), raw)
    except (ValueError, TypeError, RecursionError, UnicodeError) as exc:
        raise ValueError("Cannot read tmux preferences; the original file was preserved") from exc


def save_tmux_preferences(config_path: Path, previous: TmuxPreferences, limit: int) -> TmuxPreferences:
    """Compare and atomically publish; failure preserves the previously saved choice."""
    validate_history_limit(limit)
    path = tmux_preferences_path(config_path)
    payload = (json.dumps({'version': 1, 'history_limit': limit}, indent=2) + '\n').encode()
    def unchanged():
        if _read(path) != previous.original:
            raise ValueError("tmux preferences changed elsewhere; reopen management before saving")
    with _LOCK:
        unchanged()
        write_atomic(path, payload, mode=0o600, before_replace=unchanged)
    return TmuxPreferences(limit, payload)


def creation_history_limit(config_path: Path) -> int | None:
    """Read only on the creation worker; absence retains the existing default argv."""
    preference = load_tmux_preferences(config_path)
    return preference.history_limit if preference.original is not None else None
