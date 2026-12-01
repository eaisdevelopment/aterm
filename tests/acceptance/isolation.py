"""Refuse to run a standalone acceptance script against the owner's setup.

A script started by hand reaches whatever tmux server and configuration the
shell points at. On 2026-12-01 the owner's real `aterm` server was lost; the
cause is not confirmed, so this guard is not a claim about what caused it - it
is the floor that makes a repeat impossible to reach from here. The pytest
session is isolated at import time (`tests/conftest.py`); a script run outside
pytest has no such floor and must refuse to start rather than guess.

Use :func:`require_isolated_environment` at the top of anything that starts
ATerm or tmux, and :func:`private_environment` in the shell command it prints.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

DEFAULT_CONFIG = Path.home() / ".config"
# tmux uses TMUX_TMPDIR when it is set and /tmp otherwise. It never consults
# TMPDIR, so neither may this guard: reading tempfile.gettempdir() here redefined
# "the default" from whatever TMPDIR the shell inherited, and TMUX_TMPDIR=/tmp
# then passed while tmux still used /tmp and the owner's socket (acodex,
# 2026-12-01).
DEFAULT_TMUX = Path("/tmp")


def _problem(value: str, default: Path, name: str, detail: str) -> str | None:
    """Why this value is unsafe, or None when it is private and explicit.

    A relative path is refused before resolution: ATerm ignores a relative
    XDG_CONFIG_HOME and falls back to ~/.config, so a guard that only compared
    resolved paths would pass a value the application never uses (acodex,
    2026-12-01).
    """
    if not os.path.isabs(value):
        return (
            f"{name}={value} is not an absolute path, so ATerm ignores it and "
            "falls back to the owner's ~/.config"
        )
    try:
        resolved = Path(value).resolve()
    except OSError:  # pragma: no cover - unresolvable is not a default
        return None
    if resolved == default.resolve():
        return f"{name}={value} {detail}"
    return None


def _containment_problem(root: str, relative: str, label: str) -> str | None:
    """A child of ``root`` that must resolve to somewhere inside ``root``.

    Comparing only the root against the defaults is not enough: a private root
    can contain a symlink - the `aterm` directory itself, or one of the files
    inside it - that sends the effective path somewhere else entirely, and the
    application follows it. Every path ATerm and tmux actually touch is checked
    here, resolved, against the canonical root it was given; a path that cannot
    be resolved is refused rather than assumed safe (acodex, 2026-12-01).
    """
    try:
        canonical_root = Path(os.path.realpath(root, strict=True))
    except OSError as exc:
        return (
            f"{label}={root} cannot be resolved ({exc.strerror}); refusing to "
            "guess whether it is private"
        )
    target = os.path.join(root, relative) if relative else root
    try:
        resolved = Path(os.path.realpath(target, strict=False))
    except OSError as exc:
        return (
            f"{label} {target} cannot be resolved ({exc.strerror}); refusing to "
            "guess whether it points inside the private root"
        )
    if resolved == canonical_root or canonical_root in resolved.parents:
        return None
    return (
        f"{label} {target} resolves to {resolved}, outside the private root "
        f"{canonical_root}, so the script would use a path it was not given"
    )


def isolation_problems(needs_tmux: bool = True) -> list[str]:
    """Everything that would let this process reach the owner's setup.

    ``needs_tmux`` false is for a script that starts neither ATerm nor tmux but
    still must not read the owner's configuration - the measurement tools. It
    checks the config home and an inherited TMUX socket, and leaves TMUX_TMPDIR
    alone, since there is no server for it to reach.
    """
    problems: list[str] = []

    tmux_dir = ""
    if needs_tmux:
        tmux_dir = os.environ.get("TMUX_TMPDIR", "")
        if not tmux_dir:
            problems.append(
                "TMUX_TMPDIR is not set, so tmux would use its default /tmp"
            )
        else:
            problem = _problem(
                tmux_dir,
                DEFAULT_TMUX,
                "TMUX_TMPDIR",
                "is tmux's default directory, shared with the owner's server",
            )
            if problem:
                problems.append(problem)

    config_home = os.environ.get("XDG_CONFIG_HOME", "")
    if not config_home:
        problems.append(
            "XDG_CONFIG_HOME is not set, so ATerm would read and write ~/.config/aterm"
        )
    else:
        problem = _problem(
            config_home,
            DEFAULT_CONFIG,
            "XDG_CONFIG_HOME",
            "is the default, so ATerm would use the owner's configuration",
        )
        if problem:
            problems.append(problem)

        # The paths ATerm itself opens under the config home.
        for relative in (
            "aterm",
            os.path.join("aterm", "config.json"),
            os.path.join("aterm", "window.json"),
            os.path.join("aterm", "sets"),
        ):
            problem = _containment_problem(config_home, relative, "XDG_CONFIG_HOME")
            if problem:
                problems.append(problem)

    if needs_tmux and tmux_dir:
        # tmux creates <TMUX_TMPDIR>/tmux-<uid>/ and the socket inside it; the
        # directory name carries the tmux- prefix, not the bare uid.
        socket_dir = f"tmux-{os.getuid()}"
        for relative in (socket_dir, os.path.join(socket_dir, "aterm")):
            problem = _containment_problem(tmux_dir, relative, "TMUX_TMPDIR")
            if problem:
                problems.append(problem)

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
