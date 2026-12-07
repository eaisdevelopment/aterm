"""Isolate every pytest invocation from the owner's tmux server and config.

On 2026-12-01 an unisolated `pytest` run reached the owner's real `aterm`
server and ended it, with every terminal in it. Isolation therefore cannot be a
fixture inside one directory: this module sits above `tests/unit`, so `pytest`,
`pytest tests/acceptance`, `pytest tests/unit/test_tmux.py` and any other entry
point all run under a private `TMUX_TMPDIR` and `XDG_CONFIG_HOME`, set at import
time before collection.

The unit-level fixtures (`isolated_env`, `tmux_binary`, `live_server`) remain in
`tests/unit/conftest.py`; the session root here is the floor, not the ceiling.
"""

from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import tempfile

import pytest

from aterm.tmux import TMUX_SERVER, resolve_tmux_path

ROOT_ENV = "ATERM_TEST_ISOLATED"


def _point_the_environment_at(root: str) -> None:
    """Set the private paths for ``root``, whatever the inherited env said.

    The reuse branch exists so a nested pytest shares one root instead of
    nesting directories, but it must not trust the rest of the environment: a
    session started from a shell that had no isolation would otherwise inherit
    the owner's `TMUX_TMPDIR` (or an exported `TMUX`) and reach the real server.
    """
    tmux_dir = os.path.join(root, "tmux")
    config_dir = os.path.join(root, "config")
    os.makedirs(tmux_dir, mode=0o700, exist_ok=True)
    os.makedirs(config_dir, exist_ok=True)
    os.environ["TMUX_TMPDIR"] = tmux_dir
    os.environ["XDG_CONFIG_HOME"] = config_dir
    telemetry_runtime = os.path.join(root, "telemetry-runtime")
    os.makedirs(telemetry_runtime, mode=0o700, exist_ok=True)
    os.environ["ATERM_TELEMETRY_RUNTIME"] = telemetry_runtime
    # An inherited TMUX names a server socket directly and outranks
    # TMUX_TMPDIR; it must never survive into a test run.
    os.environ.pop("TMUX", None)
    os.environ[ROOT_ENV] = root
    # Ordinary tests never contact GitHub; update tests inject their own release source.
    os.environ["ATERM_DISABLE_UPDATE_CHECK"] = "1"


def _cleanup(root: str) -> None:
    """Kill the private server under ``root``, then remove the tree.

    Without the kill, the server outlives the directory and its socket dies
    with it: a stray tmux process with no way to address it again.
    """
    tmux = shutil.which("tmux") or resolve_tmux_path()
    tmux_dir = os.path.join(root, "tmux")
    if tmux and os.path.isdir(tmux_dir):
        environment = {key: value for key, value in os.environ.items() if key != "TMUX"}
        environment["TMUX_TMPDIR"] = tmux_dir
        try:
            subprocess.run(
                [tmux, "-L", TMUX_SERVER, "kill-server"],
                capture_output=True,
                timeout=10,
                env=environment,
            )
        except Exception:  # noqa: BLE001 - cleanup must never fail a run
            pass
    shutil.rmtree(root, ignore_errors=True)


def isolate_the_session() -> str:
    """Return the session root, creating it on first use."""
    existing = os.environ.get(ROOT_ENV)
    if existing and os.path.isdir(existing):
        _point_the_environment_at(existing)
        return existing
    root = tempfile.mkdtemp(prefix="aterm-test-session-")
    _point_the_environment_at(root)
    atexit.register(_cleanup, root)
    return root


SESSION_ROOT = isolate_the_session()


@pytest.fixture(scope="session", autouse=True)
def _session_isolation_guard():
    """Fail loudly if something undoes the isolation mid-session."""
    assert os.environ.get(ROOT_ENV) == SESSION_ROOT
    assert os.environ["TMUX_TMPDIR"].startswith(SESSION_ROOT)
    assert os.environ["XDG_CONFIG_HOME"].startswith(SESSION_ROOT)
    assert "TMUX" not in os.environ
    yield
