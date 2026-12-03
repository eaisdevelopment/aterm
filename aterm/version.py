"""Identify the installed release or the checkout behind About ATerm."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from aterm import __version__


def runtime_version(root: Path | None = None) -> str:
    """Read local build metadata from a worker before presenting it in GTK."""
    if root is None:
        root = Path(__file__).resolve().parent.parent

    try:
        with (root / "_version.txt").open(encoding="ascii") as marker:
            version = marker.readline().strip()
    except (OSError, UnicodeError):
        pass
    else:
        if re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            return version

    # A release archive might itself be inside a different Git checkout.
    if not (root / ".git").exists():
        return __version__
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment["GIT_OPTIONAL_LOCKS"] = "0"
    try:
        result = subprocess.run(
            ["git", "describe", "--tags", "--always", "--dirty", "--match", "v[0-9]*"],
            cwd=root, env=environment, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=3,
        )
    except (OSError, subprocess.TimeoutExpired):
        return __version__
    if result.returncode:
        return __version__
    return result.stdout.strip() or __version__
