"""The lifetime promises, checked against a real tmux server (QLT-02).

Each test here runs a real `tmux -L aterm` against a throwaway TMUX_TMPDIR.
They skip visibly when tmux is absent; CI installs tmux, so a skip there is a
failure by the workflow's own no-skip rule.
"""

from __future__ import annotations

import os
import signal
import subprocess
from contextlib import suppress

import pytest

from tests.waiting import wait_until

from aterm.tmux import (
    escape_format,
    kill_session_argv,
    list_panes_argv,
    TMUX_SERVER,
)

pytestmark = pytest.mark.usefixtures("isolated_env")


def _pane_is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def test_a_session_and_its_pane_survive_the_client_being_sigkilled(
    live_server, tmp_path
):
    """The GUI is only a client: SIGKILLing it must not end the session."""
    name = "aterm_t_survive"
    live_server.new_session(name, str(tmp_path))
    pid = live_server.pane_pid(name)

    # A real client attached to a pty, killed the way a crashed GUI dies.
    # A known TERM: with TERM=dumb tmux refuses the client ("terminal does not
    # support clear"), the attach never happens, and the test would be reporting
    # on the environment rather than on the code. Reported by acodex.
    client = subprocess.Popen(
        ["script", "-qec", f"{live_server.tmux} -L {TMUX_SERVER} attach -t ={name}", "/dev/null"],
        # A noninteractive test runner supplies /dev/null on stdin. Keep an
        # owned input pipe open so script does not detach on immediate EOF.
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        env={**os.environ, "TERM": "xterm-256color"},
    )
    try:
        # Without this the test would pass if the client never attached at all.
        def client_attached():
            if client.poll() is not None:
                pytest.fail(
                    f"tmux attach client exited with status {client.returncode} "
                    "before attaching"
                )
            try:
                clients = live_server.run(
                    "list-clients", "-t", "=" + name, timeout=1
                )
            except subprocess.TimeoutExpired:
                pytest.fail("tmux list-clients timed out while waiting for the client to attach")
            return clients.returncode == 0 and bool(clients.stdout.strip())

        assert wait_until(client_attached, timeout=5, interval=0.1), "no tmux client attached"
        os.killpg(client.pid, signal.SIGKILL)
        assert client.wait(timeout=10) == -signal.SIGKILL
    finally:
        if client.poll() is None:
            with suppress(ProcessLookupError):
                os.killpg(client.pid, signal.SIGKILL)
            client.wait(timeout=10)
        client.stdin.close()

    assert live_server.has_session(name) is True
    assert live_server.pane_pid(name) == pid
    assert _pane_is_alive(pid) is True


def test_killing_by_exact_name_leaves_a_longer_name_alone(live_server, tmp_path):
    """"-t =name" must not prefix-match a longer session name.

    The dangerous case is a name that does *not* exist: without "=", tmux
    prefix-matches, so kill-session aterm_t_ab would end aterm_t_abc. With the
    two present it happens to pick the exact one, which is why the first
    version of this test passed even with the "=" removed.
    """
    long = "aterm_t_abc"
    live_server.new_session(long, str(tmp_path))

    absent = subprocess.run(
        kill_session_argv(live_server.tmux, "aterm_t_ab"),
        capture_output=True,
        text=True,
        timeout=10,
        env=dict(os.environ),
    )

    assert absent.returncode != 0, "killing a name that does not exist must fail"
    assert live_server.has_session(long) is True

    short = "aterm_t_ab"
    live_server.new_session(short, str(tmp_path))
    exact = subprocess.run(
        kill_session_argv(live_server.tmux, short),
        capture_output=True,
        text=True,
        timeout=10,
        env=dict(os.environ),
    )

    assert exact.returncode == 0, exact.stderr
    assert live_server.has_session(short) is False
    assert live_server.has_session(long) is True


def test_the_options_are_read_back_on_a_fresh_server(live_server, tmp_path):
    from aterm.tmux import ensure_server_options

    live_server.new_session("aterm_t_opts", str(tmp_path))

    result = ensure_server_options(live_server.tmux, run=live_server.raw)

    assert result.returncode == 0
    for option, expected in (
        ("escape-time", "10"),
        ("status", "off"),
        ("history-limit", "10000"),
    ):
        shown = live_server.run("show-options", "-gv", option)
        assert shown.stdout.strip() == expected, option


def test_a_decoy_default_server_is_never_touched(live_server, tmp_path):
    """Another tmux server, even with the same session name, stays private."""
    decoy_socket = "aterm_decoy"
    name = "aterm_t_shared"
    decoy = subprocess.run(
        [live_server.tmux, "-L", decoy_socket, "new-session", "-d", "-s", name, "-c", str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=10,
        env=dict(os.environ),
    )
    assert decoy.returncode == 0, decoy.stderr
    try:
        live_server.new_session(name, str(tmp_path))
        completed = subprocess.run(
            kill_session_argv(live_server.tmux, name),
            capture_output=True,
            text=True,
            timeout=10,
            env=dict(os.environ),
        )
        assert completed.returncode == 0, completed.stderr

        still_there = subprocess.run(
            [live_server.tmux, "-L", decoy_socket, "has-session", "-t", "=" + name],
            capture_output=True,
            text=True,
            timeout=10,
            env=dict(os.environ),
        )
        assert still_there.returncode == 0, "the decoy server lost its session"
    finally:
        subprocess.run(
            [live_server.tmux, "-L", decoy_socket, "kill-server"],
            capture_output=True,
            timeout=10,
            env=dict(os.environ),
        )


def test_the_dedicated_server_is_the_only_socket_used(live_server, tmp_path):
    """Every argv the app builds names the dedicated socket, never the default."""
    from aterm.tmux import (
        attach_session_argv,
        has_session_argv,
        list_sessions_argv,
    )

    for argv in (
        attach_session_argv(live_server.tmux, "aterm_t_x"),
        has_session_argv(live_server.tmux, "aterm_t_x"),
        list_sessions_argv(live_server.tmux),
        kill_session_argv(live_server.tmux, "aterm_t_x"),
        list_panes_argv(live_server.tmux, "aterm_t_x"),
    ):
        assert argv[1:3] == ["-L", TMUX_SERVER], argv


def test_a_hostile_directory_name_does_not_reach_the_shell(live_server, tmp_path):
    """Belt and braces for SEC-01 at the live server, not just in the argv."""
    hostile = tmp_path / "#(touch PWNED)"
    hostile.mkdir()
    name = "aterm_t_escape"

    live_server.new_session(name, str(hostile))

    # "=" too: without it aterm_t_escape could match aterm_t_escape2
    shown = live_server.run(
        "display-message", "-p", "-t", "=" + name + ":", "#{pane_current_path}"
    )
    assert shown.stdout.strip() == str(hostile)
    assert not (tmp_path / "PWNED").exists()
    assert escape_format(str(hostile)) == str(hostile).replace("#", "##")


@pytest.mark.parametrize(
    "name",
    [
        "#S",
        "#{pane_id}",
        "##",
        "quote'\"",
        "tab\there",
        "ünïcode",
        "#(touch PWNED)",
        "line\nbreak",
    ],
)
def test_an_awkward_directory_starts_exactly_there(live_server, tmp_path, name):
    """SEC-11: the escaping is only right if the shell really starts there.

    The session is created through ATerm's own argv builder, not through the
    fixture's convenience method, so the test exercises the production path -
    including escape_format on -c.
    """
    import subprocess

    from aterm.tmux import create_session_argv

    directory = tmp_path / name
    directory.mkdir()
    session = "aterm_t_awk"

    created = subprocess.run(
        create_session_argv(live_server.tmux, session, str(directory)),
        capture_output=True,
        text=True,
        timeout=10,
        env=dict(os.environ),
    )
    assert created.returncode == 0, created.stderr

    shown = live_server.run("display", "-p", "-t", "=" + session + ":", "#{pane_start_path}")
    assert shown.stdout.strip() == str(directory)
    assert not (tmp_path / "PWNED").exists()
    live_server.run("kill-session", "-t", "=" + session)
