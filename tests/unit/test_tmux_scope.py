"""The dedicated server starts inside its own systemd user scope (STB-15).

Synthetic tests only: they prove the argv and the fallback. Whether a real
user manager exists is a property of the machine, and the live check says so
rather than skipping.
"""

from __future__ import annotations

import os
import shutil
import subprocess

import pytest

from aterm import tmux

TMUX = "/home/dev/.local/bin/tmux"
NAME = "aterm_t_scope"


def test_the_creation_command_is_scoped_when_a_manager_exists(monkeypatch):
    monkeypatch.setattr(tmux, "systemd_run_available", lambda: True)

    argv = tmux.create_session_command(TMUX, NAME, "/tmp/project", use_scope=True)

    assert argv[:4] == ["systemd-run", "--user", "--scope", "--collect"]
    # The explicit slice puts the server outside app.slice, and environment
    # expansion is off so a "$" in a project path reaches tmux literally.
    assert argv[4] == "--slice=aterm.slice"
    assert argv[5] == "--expand-environment=no"
    assert argv[6].startswith("--unit=aterm-tmux-")
    assert argv[7:] == tmux.create_session_argv(TMUX, NAME, "/tmp/project")


def test_without_systemd_run_the_command_is_unchanged(monkeypatch):
    monkeypatch.setattr(tmux, "systemd_run_available", lambda: False)

    assert tmux.create_session_command(
        TMUX, NAME, "/tmp/project", use_scope=True
    ) == tmux.create_session_argv(TMUX, NAME, "/tmp/project")


def test_an_existing_server_is_never_re_scoped(monkeypatch):
    monkeypatch.setattr(tmux, "systemd_run_available", lambda: True)

    assert tmux.create_session_command(
        TMUX, NAME, "/tmp/project", use_scope=False
    ) == tmux.create_session_argv(TMUX, NAME, "/tmp/project")


def test_the_opt_out_environment_forces_the_fallback(monkeypatch):
    monkeypatch.delenv("ATERM_NO_SCOPE", raising=False)
    monkeypatch.setenv("ATERM_NO_SCOPE", "1")

    assert tmux.systemd_run_available() is False


def test_a_missing_user_manager_is_a_fallback_not_a_failure(monkeypatch, tmp_path):
    monkeypatch.delenv("ATERM_NO_SCOPE", raising=False)
    monkeypatch.setattr(tmux.shutil, "which", lambda name: "/usr/bin/systemd-run")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))  # no systemd/ inside
    tmux.reset_scope_cache()

    assert tmux.systemd_run_available() is False


def test_a_manager_that_refuses_the_probe_is_a_fallback(monkeypatch, tmp_path):
    """This host has the binary and the runtime dir, and still refuses."""
    monkeypatch.delenv("ATERM_NO_SCOPE", raising=False)
    monkeypatch.setattr(tmux.shutil, "which", lambda name: "/usr/bin/systemd-run")
    runtime = tmp_path / "runtime"
    (runtime / "systemd").mkdir(parents=True)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    tmux.reset_scope_cache()

    class _Refused:
        returncode = 1
        stderr = b"Failed to connect to bus: No medium found"

    monkeypatch.setattr(
        tmux.subprocess, "run", lambda *args, **kwargs: _Refused()
    )

    assert tmux.systemd_run_available() is False


def _own_cgroup() -> str:
    return open("/proc/self/cgroup", encoding="utf-8").read().strip()


def _pane_cgroup(tmux_path: str, name: str, env: dict) -> str:
    pane = subprocess.run(
        [tmux_path, "-L", tmux.TMUX_SERVER, "list-panes", "-t", "=" + name,
         "-F", "#{pane_pid}"],
        capture_output=True, text=True, env=env, timeout=10,
    )
    pid = int(pane.stdout.strip())
    return open(f"/proc/{pid}/cgroup", encoding="utf-8").read().strip()


@pytest.fixture
def private_server(tmp_path):
    real_tmux = shutil.which("tmux")
    if real_tmux is None:
        pytest.fail("tmux is not installed, so the live scope check cannot run here")
    socket_dir = tmp_path / "sock"
    socket_dir.mkdir()
    # Keep the caller's bus environment: a scope needs the user manager, and
    # stripping DBUS_SESSION_BUS_ADDRESS turns a working scope into "no medium".
    env = {**os.environ, "TMUX_TMPDIR": str(socket_dir)}
    yield real_tmux, env
    subprocess.run(
        [real_tmux, "-L", tmux.TMUX_SERVER, "kill-server"],
        capture_output=True, env=env, timeout=10,
    )


def test_a_scoped_server_leaves_the_scope_the_caller_runs_in(tmp_path, private_server):
    """The point of the item: the server must not live in the caller's scope.

    tmux re-parents its own server into a tmux-spawn scope once systemd-run is
    involved, so the name is not aterm-tmux; what matters, and what is
    asserted, is that the server is in a different scope from the process that
    started it. The unit name the plan expected is tmux's to choose.
    """
    real_tmux, env = private_server
    tmux.reset_scope_cache()

    if not tmux.systemd_run_available():
        argv = tmux.create_session_command(real_tmux, NAME, str(tmp_path), use_scope=True)
        assert argv == tmux.create_session_argv(real_tmux, NAME, str(tmp_path))
        return

    own_scope = _own_cgroup()
    argv = tmux.create_session_command(real_tmux, NAME, str(tmp_path), use_scope=True)
    created = subprocess.run(argv, capture_output=True, text=True, env=env, timeout=20)
    assert created.returncode == 0, created.stderr

    server_scope = _pane_cgroup(real_tmux, NAME, env)

    assert server_scope != own_scope, "the server stayed in the caller's scope"
    assert ".scope" in server_scope, server_scope


def test_an_unscoped_server_stays_in_the_callers_scope(tmp_path, private_server):
    """The before picture, so the difference above is not an accident of tmux."""
    real_tmux, env = private_server
    name = NAME + "_plain"

    created = subprocess.run(
        tmux.create_session_command(real_tmux, name, str(tmp_path), use_scope=False),
        capture_output=True, text=True, env=env, timeout=20,
    )
    assert created.returncode == 0, created.stderr

    assert _pane_cgroup(real_tmux, name, env) == _own_cgroup()


def _presence(monkeypatch, result=None, error=None):
    from aterm import tmux as tmux_module

    def run(argv, timeout=5.0):
        if error is not None:
            raise error
        return result

    return tmux_module.server_presence("/usr/bin/tmux-synthetic", run=run)


def test_a_running_server_is_present(monkeypatch):
    from aterm.tmux import CommandResult

    assert _presence(monkeypatch, CommandResult(0, "aterm_t_1\n", "")) is True


def test_a_definite_absence_is_false(monkeypatch):
    from aterm.tmux import CommandResult

    assert (
        _presence(
            monkeypatch,
            CommandResult(1, "", "no server running on /tmp/tmux-1000/aterm\n"),
        )
        is False
    )


def test_an_unclear_answer_is_not_a_definite_absence(monkeypatch):
    from aterm.tmux import CommandResult, TmuxError

    timeout = _presence(monkeypatch, error=TmuxError("timed out"))
    refused = _presence(
        monkeypatch, CommandResult(1, "", "error connecting to socket: refused\n")
    )

    assert timeout is None
    assert refused is None


@pytest.mark.parametrize(("scope_available", "plan"), [(True, "scope"), (False, "plain")])
def test_creation_rechecks_scope_after_the_last_session_exits(
    tmp_path, monkeypatch, scope_available, plan,
):
    """The next server gets the current plan even after a prior server exited."""
    from creation_helpers import CreationFixture

    from aterm import terminal_creation
    from aterm.tmux import CommandResult

    fixture = CreationFixture(tmp_path, "/usr/bin/tmux-synthetic")
    scopes = []
    monkeypatch.setattr(terminal_creation, "systemd_run_available", lambda: scope_available)
    monkeypatch.setattr(terminal_creation, "server_presence", lambda _path: False)
    monkeypatch.setattr(
        terminal_creation,
        "create_session_command",
        lambda _path, _name, _target, *, plan: scopes.append(plan) or ["true"],
    )
    monkeypatch.setattr(
        terminal_creation, "run_metadata", lambda _argv: CommandResult(0, "", ""),
    )
    for _ in range(2):
        fixture.controller.start()
        work, *_ = fixture.pending[0]
        fixture.complete(value=work())

    assert scopes == [plan, plan]
