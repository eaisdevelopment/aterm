"""Refuse to start ATerm or tmux from an acceptance script without isolation.

On 2026-12-01 an unisolated run killed the owner's real `aterm` tmux server.
Every script under `tests/acceptance/` that starts the application or a tmux
server must call this first: it refuses to continue unless both
``TMUX_TMPDIR`` and ``XDG_CONFIG_HOME`` are set to private directories, and it
says exactly which variable is wrong. Exit status 2, so a caller can tell a
refusal from a test failure.
"""

from __future__ import annotations

import os
import sys

# A trailing slash made "/tmp/" slip past an equality check once already.
_SHARED = ("/tmp", os.path.join(os.path.expanduser("~"), ".config"))
_REQUIRED = ("TMUX_TMPDIR", "XDG_CONFIG_HOME")


def problem(variable: str, value: str | None) -> str | None:
    """Return why ``variable`` is unsafe, or None when it is acceptable."""
    if not value:
        return f"{variable} is not set"
    cleaned = os.path.normpath(os.path.expanduser(value))
    for shared in _SHARED:
        if cleaned == os.path.normpath(shared):
            return (
                f"{variable}={value!r} points at {shared}, which is shared with "
                "the real ATerm: use a private directory, for example "
                "$(mktemp -d)"
            )
    return None


def require_isolated_environment(script: str | None = None) -> None:
    """Exit 2 with a clear message unless the environment is private."""
    name = script or os.path.basename(sys.argv[0] or "acceptance script")
    faults = [
        fault
        for variable in _REQUIRED
        if (fault := problem(variable, os.environ.get(variable)))
    ]
    if not faults:
        return
    print(f"{name}: refusing to start without an isolated environment.", file=sys.stderr)
    for fault in faults:
        print(f"  - {fault}", file=sys.stderr)
    print(
        "Set both variables to private directories, for example:\n"
        "  export XDG_CONFIG_HOME=$(mktemp -d) TMUX_TMPDIR=$(mktemp -d)",
        file=sys.stderr,
    )
    raise SystemExit(2)
