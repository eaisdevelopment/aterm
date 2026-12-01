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


def test_creation_is_scoped_again_after_the_last_session_exits(tmp_path, monkeypatch):
    """The latch this replaces only ever became True (STB-15 review).

    Two creations in the same app, with the server absent both times because it
    exited in between, must both be scoped. With a latch the second one bypasses
    scoping and the next server inherits the launcher's scope.
    """
    from aterm import app as app_module
    from aterm.config import save_config
    from aterm.model import AppState, Group, Project
    from aterm.tmux import CommandResult

    app = app_module.create_application("/usr/bin/tmux-synthetic")
    app.tmux_path = "/usr/bin/tmux-synthetic"
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    app.state.selected_project_id = project.id
    save_config(app.config_path, app.state)
    app.window = object()

    scopes = []
    # Deterministic in both environments: without a user manager the app
    # correctly plans "plain", so the test forces the mode it is about. The
    # plain mode has its own case below (STB-15, acodex X11 run).
    monkeypatch.setattr(app_module, "systemd_run_available", lambda: True)
    monkeypatch.setattr(app_module, "server_presence", lambda path: False)
    monkeypatch.setattr(
        app_module,
        "create_session_command",
        lambda path, name, target, *, plan=None, use_scope=None: scopes.append(plan) or ["true"],
    )
    monkeypatch.setattr(
        app_module, "run_metadata", lambda argv, timeout=5.0: CommandResult(0, "", "")
    )
    monkeypatch.setattr(
        app, "_run_background",
        lambda work, done, *args: done(_FakeFuture(work()), *args),
    )

    app._create_terminal_tab(None)
    # The session existed, then exited: nothing is running any more.
    app._create_terminal_tab(None)

    assert scopes == ["scope", "scope"], scopes


class _FakeFuture:
    def __init__(self, value=None, error=None):
        self._value, self._error = value, error

    def result(self):
        if self._error:
            raise self._error
        return self._value


def test_creation_is_plain_in_both_attempts_without_a_user_manager(tmp_path, monkeypatch):
    """The same scenario with scoping unavailable: both attempts are plain.

    The point is that the decision is made per creation either way; it must not
    depend on a latch, and it must not fail the creation when there is no user
    manager to scope with.
    """
    from aterm import app as app_module
    from aterm.config import save_config
    from aterm.model import AppState, Group, Project
    from aterm.tmux import CommandResult

    app = app_module.create_application("/usr/bin/tmux-synthetic")
    app.tmux_path = "/usr/bin/tmux-synthetic"
    app.config_path = tmp_path / "aterm" / "config.json"
    project = Project(id="p_1", name="One", path=str(tmp_path))
    app.state = AppState(groups=[Group(id="g_1", name="A", projects=[project])])
    app.state.selected_project_id = project.id
    save_config(app.config_path, app.state)
    app.window = object()

    plans = []
    monkeypatch.setattr(app_module, "systemd_run_available", lambda: False)
    monkeypatch.setattr(app_module, "server_presence", lambda path: False)
    monkeypatch.setattr(
        app_module,
        "create_session_command",
        lambda path, name, target, *, plan=None, use_scope=None: plans.append(plan) or ["true"],
    )
    monkeypatch.setattr(
        app_module, "run_metadata", lambda argv, timeout=5.0: CommandResult(0, "", "")
    )
    monkeypatch.setattr(
        app, "_run_background",
        lambda work, done, *args: done(_FakeFuture(work()), *args),
    )

    app._create_terminal_tab(None)
    app._create_terminal_tab(None)

    assert plans == ["plain", "plain"]


def test_a_project_directory_containing_a_dollar_is_accepted(tmp_path):
    """tmux 3.4 reports "$" as "\\$"; the directory on disk has no backslash.

    The start-path check is what decides whether a creation succeeded, so the
    escaped report must not be read as a wrong target and kill the session.
    """
    from aterm.model import Project, Terminal
    from aterm.terminal import create_session_for
    from aterm.tmux import CommandResult

    directory = tmp_path / "project-$HOME"
    directory.mkdir()
    project = Project(id="p_1", name="One", path=str(directory))
    terminal = Terminal(id="t_1", name="T1", session_name="aterm_t_1")
    killed = []

    create_session_for(
        terminal,
        project,
        create_session=lambda name, target: CommandResult(0, "", ""),
        has_session=lambda name: True,
        pane_start_path=lambda name: str(directory).replace("$", "\\$"),
        kill_session=lambda name: killed.append(name) or CommandResult(0, "", ""),
    )

    assert killed == [], "the escaped report is not a wrong target"
