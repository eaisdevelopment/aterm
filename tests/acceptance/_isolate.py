"""Give a standalone acceptance helper a private tmux server and config.

The helpers run outside pytest, so `tests/conftest.py` is not loaded. Without
this, `python3 tests/acceptance/gui_launcher.py` inherits whatever the shell
had — and an unset `TMUX_TMPDIR` reaches `/tmp/tmux-<uid>/aterm`, the owner's
real server. That is the class of accident the 2026-12-01 incident belongs to,
so the helper refuses to guess: it creates its own root, points both variables
into it, drops an inherited `TMUX`, and kills the private server at exit.
"""

from __future__ import annotations

import atexit
import os
import pathlib
import shutil
import subprocess
import tempfile

ROOT_ENV = "ATERM_TEST_ISOLATED"


def ensure_private_environment() -> str:
    """Return a private session root, creating and cleaning it if needed."""
    existing = os.environ.get(ROOT_ENV)
    if existing and pathlib.Path(existing).is_dir():
        _point_at(existing)
        return existing
    root = tempfile.mkdtemp(prefix="aterm-acceptance-")
    _point_at(root)
    atexit.register(_cleanup, root)
    return root


def _point_at(root: str) -> None:
    tmux_dir = pathlib.Path(root) / "tmux"
    config_dir = pathlib.Path(root) / "config"
    tmux_dir.mkdir(parents=True, exist_ok=True)
    config_dir.mkdir(parents=True, exist_ok=True)
    os.environ["TMUX_TMPDIR"] = str(tmux_dir)
    os.environ["XDG_CONFIG_HOME"] = str(config_dir)
    os.environ.pop("TMUX", None)
    os.environ[ROOT_ENV] = root


def _cleanup(root: str) -> None:
    tmux = shutil.which("tmux")
    tmux_dir = pathlib.Path(root) / "tmux"
    if tmux and tmux_dir.is_dir():
        environment = {key: value for key, value in os.environ.items() if key != "TMUX"}
        environment["TMUX_TMPDIR"] = str(tmux_dir)
        try:
            subprocess.run(
                [tmux, "-L", "aterm", "kill-server"],
                capture_output=True,
                timeout=10,
                env=environment,
            )
        except Exception:  # noqa: BLE001 - cleanup must not fail a run
            pass
    shutil.rmtree(root, ignore_errors=True)
