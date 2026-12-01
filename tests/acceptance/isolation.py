"""Refuse to run a standalone acceptance script against the owner's setup.

A script started by hand reaches whatever tmux server and configuration the
shell points at. On 2026-12-01 an unisolated run ended the owner's real `aterm`
server and every terminal in it, so the pytest session is isolated at import
time (`tests/conftest.py`); a script run outside pytest has no such floor and
must refuse to start rather than guess.

Use :func:`require_isolated_environment` at the top of anything that starts
ATerm or tmux, and :func:`private_environment` in the shell command it prints.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

DEFAULT_CONFIG = Path.home() / ".config"
DEFAULT_TMUX = Path(tempfile.gettempdir())


def _is_default(value: str, default: Path) -> bool:
    try:
        return Path(value).resolve() == default.resolve()
    except OSError:  # pragma: no cover - a path that cannot resolve is not a default
        return False


def isolation_problems(needs_tmux: bool = True) -> list[str]:
    """Everything that would let this process reach the owner's setup.

    ``needs_tmux`` false is for a script that starts neither ATerm nor tmux but
    still must not read the owner's configuration - the measurement tools. It
    checks the config home and an inherited TMUX socket, and leaves TMUX_TMPDIR
    alone, since there is no server for it to reach.
    """
    problems: list[str] = []

    tmux_dir = os.environ.get("TMUX_TMPDIR", "") if needs_tmux else "private"
    if not tmux_dir:
        problems.append("TMUX_TMPDIR is not set, so tmux would use its default /tmp")
    elif _is_default(tmux_dir, DEFAULT_TMUX):
        problems.append(
            f"TMUX_TMPDIR={tmux_dir} is tmux's default directory, shared with "
            "the owner's server"
        )

    config_home = os.environ.get("XDG_CONFIG_HOME", "")
    if not config_home:
        problems.append(
            "XDG_CONFIG_HOME is not set, so ATerm would read and write ~/.config/aterm"
        )
    elif _is_default(config_home, DEFAULT_CONFIG):
        problems.append(
            f"XDG_CONFIG_HOME={config_home} is the default, so ATerm would use "
            "the owner's configuration"
        )

    if "TMUX" in os.environ:
        problems.append(
            "TMUX is set, which names a server socket directly and outranks TMUX_TMPDIR"
        )
    return problems


def private_environment(label: str = "aterm-accept") -> dict[str, str]:
    """Export lines that point a shell at a fresh private root."""
    root = Path(tempfile.mkdtemp(prefix=f"{label}-"))
    (root / "tmux").mkdir()
    (root / "config").mkdir()
    return {
        "TMUX_TMPDIR": str(root / "tmux"),
        "XDG_CONFIG_HOME": str(root / "config"),
    }


def require_isolated_environment(script: str, needs_tmux: bool = True) -> None:
    """Exit 2 with instructions unless both paths are private and explicit."""
    problems = isolation_problems(needs_tmux=needs_tmux)
    if not problems:
        return
    lines = [f"{script} refuses to start: it would not be isolated from the owner's setup."]
    lines.extend(f"  - {problem}" for problem in problems)
    lines.append("")
    lines.append("Start it with a private root instead, for example:")
    lines.append(
        "  export TMUX_TMPDIR=$(mktemp -d)/tmux XDG_CONFIG_HOME=$(mktemp -d)/config"
    )
    lines.append("  mkdir -p \"$TMUX_TMPDIR\" \"$XDG_CONFIG_HOME\"")
    lines.append(f"  PYTHONPATH=. python3 {script}")
    sys.stderr.write("\n".join(lines) + "\n")
    raise SystemExit(2)
