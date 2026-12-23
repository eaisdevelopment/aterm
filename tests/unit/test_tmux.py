import types

import pytest

from aterm.tmux import (
    AsyncRunner,
    CommandResult,
    ProcessEntry,
    TmuxError,
    attach_session_argv,
    create_session_argv,
    descendant_commands,
    discover_recovery_sessions,
    discover_sessions,
    ensure_server_options,
    ergonomics_options_argv,
    has_session_argv,
    is_no_server,
    kill_session_argv,
    list_panes_argv,
    list_sessions_argv,
    list_sessions_state_argv,
    parse_pane_pids,
    parse_process_table,
    parse_session_list,
    parse_session_state_list,
    probe_tmux_version,
    process_table_argv,
    resolve_tmux_path,
    run_metadata,
    safety_options_argv,
    session_gone,
    verify_recovery_session,
)

TMUX = "/home/dev/.local/bin/tmux"
NAME = "aterm_t_abc123"


def test_create_argv_is_exact_and_isolated():
    argv = create_session_argv(TMUX, NAME, "/tmp/project")

    # Options first, then the session: history-limit only reaches panes created
    # after it is set (STB-08), so the order matters, not only the contents.
    assert argv == [
        TMUX,
        "-L",
        "aterm",
        "-f",
        "/dev/null",
        "start-server",
        ";",
        "set-option",
        "-g",
        "escape-time",
        "10",
        ";",
        "set-option",
        "-g",
        "status",
        "off",
        ";",
        "set-option",
        "-g",
        "history-limit",
        "10000",
        ";",
        "set-option",
        "-g",
        "mouse",
        "on",
        ";",
        "new-session",
        "-d",
        "-s",
        NAME,
        "-c",
        "/tmp/project",
    ]


def test_session_commands_use_exact_targeting():
    assert has_session_argv(TMUX, NAME) == [
        TMUX, "-L", "aterm", "has-session", "-t", "=" + NAME
    ]
    assert attach_session_argv(TMUX, NAME) == [
        TMUX,
        "-L",
        "aterm",
        "-f",
        "/dev/null",
        "attach-session",
        "-t",
        "=" + NAME,
    ]
    assert kill_session_argv(TMUX, NAME) == [
        TMUX, "-L", "aterm", "kill-session", "-t", "=" + NAME
    ]


def test_list_argv_requests_only_session_names():
    assert list_sessions_argv(TMUX) == [
        TMUX, "-L", "aterm", "list-sessions", "-F", "#{session_name}"
    ]


def test_all_argv_are_string_lists():
    for argv in (
        create_session_argv(TMUX, NAME, "/tmp/p"),
        has_session_argv(TMUX, NAME),
        attach_session_argv(TMUX, NAME),
        kill_session_argv(TMUX, NAME),
        list_sessions_argv(TMUX),
    ):
        assert isinstance(argv, list)
        assert all(isinstance(part, str) for part in argv)


@pytest.mark.parametrize(
    "bad", ["", "t_abc123", "aterm_bad name", "aterm_a.b", "aterm_a:b", "aterm_" + "x" * 95]
)
def test_unsafe_session_names_are_rejected(bad):
    with pytest.raises(ValueError):
        has_session_argv(TMUX, bad)
    with pytest.raises(ValueError):
        create_session_argv(TMUX, bad, "/tmp/p")


@pytest.mark.parametrize("bad", ["relative", "", "tmp/p"])
def test_relative_working_directory_is_rejected(bad):
    with pytest.raises(ValueError):
        create_session_argv(TMUX, NAME, bad)


def test_parse_session_list_handles_crlf_blank_and_safe_names():
    output = "aterm_t_1\r\naterm_t_2\n\n"
    assert parse_session_list(output) == ["aterm_t_1", "aterm_t_2"]
    assert parse_session_list("") == []


@pytest.mark.parametrize(
    "stderr",
    [
        "no server running on /tmp/tmux-1000/aterm\n",
        "error connecting to /tmp/tmux-1000/aterm (No such file or directory)\n",
    ],
)
def test_no_server_is_recognised(stderr):
    assert is_no_server(1, stderr) is True


def test_no_server_does_not_mask_other_errors():
    assert is_no_server(1, "permission denied\n") is False
    assert is_no_server(0, "no server running\n") is False
    assert is_no_server(2, "no server running\n") is False


def test_no_server_does_not_mask_socket_connectivity_failures():
    assert is_no_server(
        1, "error connecting to /tmp/tmux-1000/aterm (Permission denied)\n"
    ) is False
    assert is_no_server(
        1, "error connecting to /tmp/tmux-1000/aterm (Connection refused)\n"
    ) is False


def test_safety_options_are_forced_on_the_dedicated_server():
    assert safety_options_argv(TMUX) == [
        TMUX,
        "-L",
        "aterm",
        "set-option",
        "-g",
        "destroy-unattached",
        "off",
        ";",
        "set-option",
        "-s",
        "exit-unattached",
        "off",
        ";",
        "set-option",
        "-gw",
        "remain-on-exit",
        "off",
    ]


def test_server_options_apply_survival_then_ergonomics():
    seen = []

    def fake_run(argv, timeout=5.0):
        seen.append(argv)
        return CommandResult(0, "", "")

    result = ensure_server_options(TMUX, run=fake_run)
    assert result.returncode == 0
    assert seen == [safety_options_argv(TMUX), ergonomics_options_argv(TMUX)]


def test_a_failed_survival_option_is_the_reported_failure():
    def fake_run(argv, timeout=5.0):
        if argv == safety_options_argv(TMUX):
            return CommandResult(1, "", "no server running on /tmp/aterm")
        return CommandResult(0, "", "")

    result = ensure_server_options(TMUX, run=fake_run)
    assert result.returncode == 1


def test_session_state_listing_includes_pane_dead():
    assert list_sessions_state_argv(TMUX) == [
        TMUX,
        "-L",
        "aterm",
        "list-sessions",
        "-F",
        "#{session_name}\t#{W:#{P:#{pane_dead}}}",
    ]
    assert parse_session_state_list("aterm_t_1\t0\naterm_t_2\t1\n") == [
        ("aterm_t_1", False),
        ("aterm_t_2", True),
    ]
    assert parse_session_state_list("") == []
    assert parse_session_state_list("malformed\n") == []
    assert parse_session_state_list("aterm_t_1\t0101\naterm_t_2\t111\n") == [
        ("aterm_t_1", False),
        ("aterm_t_2", True),
    ]


def test_resolve_tmux_prefers_which():
    path = resolve_tmux_path(
        which=lambda name: "/custom/tmux" if name == "tmux" else None,
        exists=lambda candidate: candidate == "/custom/tmux",
        extra_dirs=(),
    )
    assert path == "/custom/tmux"


def test_resolve_tmux_falls_back_to_common_directories():
    path = resolve_tmux_path(
        which=lambda name: None,
        exists=lambda candidate: candidate == "/home/u/.local/bin/tmux",
        extra_dirs=("/home/u/.local/bin", "/usr/bin"),
    )
    assert path == "/home/u/.local/bin/tmux"


def test_resolve_tmux_returns_none_when_absent():
    assert (
        resolve_tmux_path(which=lambda name: None, exists=lambda p: False, extra_dirs=())
        is None
    )


def test_probe_tmux_version_returns_reported_version():
    def fake_run(argv, **kwargs):
        assert argv == ["/custom/tmux", "-V"]
        return types.SimpleNamespace(returncode=0, stdout="tmux 3.4\n", stderr="")

    assert probe_tmux_version("/custom/tmux", run=fake_run) == "tmux 3.4"


def test_probe_tmux_version_returns_none_on_failure():
    def fake_run(argv, **kwargs):
        return types.SimpleNamespace(returncode=1, stdout="", stderr="broken")

    assert probe_tmux_version("/custom/tmux", run=fake_run) is None


def test_run_metadata_executes_without_a_shell():
    result = run_metadata(["/bin/sh", "-c", "printf hi"], timeout=2)
    assert result.returncode == 0
    assert result.stdout == "hi"
    assert result.stderr == ""


def test_run_metadata_rejects_non_string_argv():
    with pytest.raises(TypeError):
        run_metadata(["/bin/true", 1])


def test_run_metadata_times_out():
    with pytest.raises(TmuxError):
        run_metadata(["/bin/sh", "-c", "sleep 2"], timeout=0.05)


def test_async_runner_returns_a_future():
    runner = AsyncRunner(max_workers=1)
    try:
        future = runner.submit(["/bin/sh", "-c", "printf async"], timeout=2)
        result = future.result(timeout=3)
        assert result.stdout == "async"
    finally:
        runner.close()


def test_async_runner_runs_a_callable():
    runner = AsyncRunner(max_workers=1)
    try:
        future = runner.submit_callable(lambda: 42)
        assert future.result(timeout=3) == 42
    finally:
        runner.close()


def test_discover_sessions_reads_live_and_dead():
    def fake_run(argv, timeout=5.0):
        assert argv == list_sessions_state_argv(TMUX)
        return CommandResult(0, "aterm_t_1\t0\naterm_t_2\t1\n", "")

    discovery = discover_sessions(TMUX, run=fake_run)
    assert discovery.server_present is True
    assert discovery.error is None
    assert discovery.is_live("aterm_t_1") is True
    assert discovery.is_live("aterm_t_2") is False
    assert discovery.is_live("aterm_t_missing") is False


def test_discover_sessions_absent_server_is_not_an_error():
    def fake_run(argv, timeout=5.0):
        return CommandResult(
            1,
            "",
            "error connecting to /tmp/tmux-1000/aterm (No such file or directory)",
        )

    discovery = discover_sessions(TMUX, run=fake_run)
    assert discovery.server_present is False
    assert discovery.error is None
    assert discovery.sessions == {}
    assert discovery.is_live("aterm_t_1") is False


def test_discover_sessions_connectivity_error_is_reported():
    def fake_run(argv, timeout=5.0):
        return CommandResult(
            1,
            "",
            "error connecting to /tmp/tmux-1000/aterm (Permission denied)",
        )

    discovery = discover_sessions(TMUX, run=fake_run)
    assert discovery.server_present is False
    assert discovery.error is not None
    assert "Permission" in discovery.error


def test_discover_sessions_malformed_lines_are_ignored():
    def fake_run(argv, timeout=5.0):
        return CommandResult(0, "aterm_t_1\t0\nmalformed\n\n", "")

    discovery = discover_sessions(TMUX, run=fake_run)
    assert discovery.sessions == {"aterm_t_1": False}
    assert not discovery.complete
    assert not discovery.definitely_ended("aterm_t_missing")


def test_recovery_checks_the_exact_live_session_and_creation_identity():
    row = f"{NAME}\t0\t1234\t5678\t$4\n"
    commands = []

    def run(argv):
        commands.append(argv)
        return CommandResult(0, row, "")

    observed = discover_recovery_sessions(TMUX, run)
    assert observed.complete
    assert observed.is_live(NAME)
    assert verify_recovery_session(TMUX, observed.identities[NAME], run)
    assert commands[0][:5] == [TMUX, "-L", "aterm", "list-sessions", "-F"]
    assert commands[1][0:7] == [TMUX, "-L", "aterm", "display-message", "-p", "-t", f"={NAME}:"]

    for different in (row.replace("1234", "1235"), row.replace("$4", "$5"), row.replace("\t0\t", "\t1\t")):
        assert not verify_recovery_session(
            TMUX, observed.identities[NAME], lambda _: CommandResult(0, different, "")
        )


def test_duplicate_or_malformed_recovery_rows_cannot_prove_absence():
    row = f"{NAME}\t0\t1234\t5678\t$4\n"
    result = discover_recovery_sessions(
        TMUX, lambda _: CommandResult(0, row + row + "malformed\n", "")
    )

    assert NAME not in result.identities
    assert not result.definitely_ended("aterm_t_missing")


def test_unreadable_tmux_output_is_a_metadata_failure(monkeypatch):
    def unreadable(*_args, **_kwargs):
        raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")

    monkeypatch.setattr("aterm.tmux.subprocess.run", unreadable)
    with pytest.raises(TmuxError, match="unreadable session metadata"):
        discover_recovery_sessions(TMUX)


def test_discovery_keeps_a_session_with_a_dead_active_pane(tmp_path, live_server):
    from tests.waiting import wait_until

    live_server.new_session(NAME, str(tmp_path))
    target = f"={NAME}:"
    options = live_server.run("set-option", "-w", "-t", target, "remain-on-exit", "on")
    assert options.returncode == 0, options.stderr
    split = live_server.run("split-window", "-t", target, "/usr/bin/false")
    assert split.returncode == 0, split.stderr

    assert wait_until(
        lambda: live_server.run("display-message", "-p", "-t", target, "#{pane_dead}").stdout.strip() == "1",
        timeout=4,
    )
    assert discover_sessions(live_server.tmux).is_live(NAME)
    recovery = discover_recovery_sessions(live_server.tmux)
    assert recovery.is_live(NAME)
    assert verify_recovery_session(live_server.tmux, recovery.identities[NAME])


def test_list_panes_argv_names_the_exact_pane():
    assert list_panes_argv(TMUX, NAME) == [
        TMUX,
        "-L",
        "aterm",
        "list-panes",
        "-s",
        "-t",
        "=" + NAME,
        "-F",
        "#{pane_pid}",
    ]


def test_parse_pane_pids_ignores_empty_and_invalid_lines():
    assert parse_pane_pids("123\n\n456\nnot-a-pid\n") == [123, 456]
    assert parse_pane_pids("") == []


def test_parse_process_table_and_descendants():
    table = (
        "  100   1 bash\n"
        "  200 100 sleep\n"
        "  300 200 claude\n"
        "  400   1 other\n"
    )
    entries = parse_process_table(table)
    assert entries[0] == ProcessEntry(100, 1, "bash")
    assert descendant_commands(100, entries) == ["bash", "claude", "sleep"]


def test_process_table_argv_is_bounded_and_shell_free():
    assert process_table_argv() == ["ps", "-eo", "pid=,ppid=,comm="]


@pytest.mark.parametrize(
    "stderr",
    [
        "can't find session: aterm_t_1\n",
        "no server running on /tmp/tmux-1000/aterm\n",
        "no sessions\n",
        "error connecting to /tmp/tmux-1000/aterm (No such file or directory)\n",
    ],
)
def test_session_gone_recognises_absent_sessions(stderr):
    assert session_gone(1, stderr) is True


def test_session_gone_does_not_mask_permission_errors():
    assert (
        session_gone(
            1, "error connecting to /tmp/tmux-1000/aterm (Permission denied)\n"
        )
        is False
    )
    assert session_gone(0, "can't find session: x\n") is False


def test_a_directory_name_cannot_inject_a_tmux_format_command(tmp_path):
    """Regression (SEC-01): tmux expands formats in -c, so '#' must be escaped."""
    from aterm.tmux import create_session_argv

    hostile = str(tmp_path / "#(touch /tmp/aterm-sec-test)")
    argv = create_session_argv("/usr/bin/tmux", "aterm_t_sec", hostile)

    directory = argv[argv.index("-c") + 1]
    assert directory == hostile.replace("#", "##"), directory


def test_a_real_hash_name_still_reaches_tmux_as_the_same_directory(tmp_path):
    """Escaping must not stop ordinary '#' names from opening in the right place."""
    import shutil
    import subprocess

    from aterm.tmux import create_session_argv, resolve_tmux_path

    tmux = shutil.which("tmux") or resolve_tmux_path()
    if not tmux:
        return
    directory = tmp_path / "C#Sharp"
    directory.mkdir()
    socket_dir = tmp_path / "sock"
    socket_dir.mkdir()
    argv = create_session_argv(tmux, "aterm_t_sec2", str(directory))
    env = {"TMUX_TMPDIR": str(socket_dir), "PATH": "/usr/bin:/bin"}
    created = subprocess.run(argv, capture_output=True, text=True, env=env, timeout=10)
    try:
        assert created.returncode == 0, created.stderr
        shown = subprocess.run(
            [tmux, "-L", "aterm", "display-message", "-p", "-t", "aterm_t_sec2:", "#{pane_current_path}"],
            capture_output=True, text=True, env=env, timeout=10,
        )
        assert shown.stdout.strip() == str(directory)
    finally:
        subprocess.run([tmux, "-L", "aterm", "kill-server"], capture_output=True, env=env, timeout=10)


def test_ergonomics_options_are_applied_to_the_dedicated_server():
    """Decision D1: the app draws its own chrome, so tmux's must go."""
    assert ergonomics_options_argv(TMUX) == [
        TMUX,
        "-L",
        "aterm",
        "set-option",
        "-g",
        "escape-time",
        "10",
        ";",
        "set-option",
        "-g",
        "status",
        "off",
        ";",
        "set-option",
        "-g",
        "history-limit",
        "10000",
        ";",
        "set-option",
        "-g",
        "mouse",
        "on",
    ]


def test_the_ergonomics_options_reach_a_real_server(tmp_path):
    import shutil
    import subprocess

    from aterm.tmux import create_session_argv, resolve_tmux_path

    tmux = shutil.which("tmux") or resolve_tmux_path()
    if not tmux:
        return
    socket_dir = tmp_path / "sock"
    socket_dir.mkdir()
    env = {"TMUX_TMPDIR": str(socket_dir), "PATH": "/usr/bin:/bin"}
    created = subprocess.run(
        create_session_argv(tmux, "aterm_t_opt", str(tmp_path)),
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
    )
    try:
        assert created.returncode == 0, created.stderr
        applied = subprocess.run(
            ergonomics_options_argv(tmux),
            capture_output=True,
            text=True,
            env=env,
            timeout=10,
        )
        assert applied.returncode == 0, applied.stderr
        for option, expected in (
            ("escape-time", "10"),
            ("status", "off"),
            ("history-limit", "10000"),
            ("mouse", "on"),
        ):
            shown = subprocess.run(
                [tmux, "-L", "aterm", "show-options", "-gv", option],
                capture_output=True,
                text=True,
                env=env,
                timeout=10,
            )
            assert shown.stdout.strip() == expected
    finally:
        subprocess.run(
            [tmux, "-L", "aterm", "kill-server"],
            capture_output=True,
            env=env,
            timeout=10,
        )


def test_a_real_session_can_be_created_queried_and_killed(tmp_path):
    """QA-01: the lifetime promise, exercised against a real tmux server."""
    import shutil
    import subprocess

    from aterm.tmux import (
        create_session_argv,
        discover_sessions,
        kill_session_argv,
        resolve_tmux_path,
    )

    tmux = shutil.which("tmux") or resolve_tmux_path()
    if not tmux:
        return
    socket_dir = tmp_path / "sock"
    socket_dir.mkdir()
    env = {"TMUX_TMPDIR": str(socket_dir), "PATH": "/usr/bin:/bin"}
    name = "aterm_t_life"

    def run(argv):
        return subprocess.run(
            argv, capture_output=True, text=True, env=env, timeout=10
        )

    created = run(create_session_argv(tmux, name, str(tmp_path)))
    try:
        assert created.returncode == 0, created.stderr
        import os

        previous = os.environ.get("TMUX_TMPDIR")
        os.environ["TMUX_TMPDIR"] = str(socket_dir)
        try:
            discovery = discover_sessions(tmux)
        finally:
            if previous is None:
                os.environ.pop("TMUX_TMPDIR", None)
            else:
                os.environ["TMUX_TMPDIR"] = previous
        assert discovery.is_live(name) is True

        killed = run(kill_session_argv(tmux, name))
        assert killed.returncode == 0, killed.stderr
        leftover = run([tmux, "-L", "aterm", "has-session", "-t", "=" + name])
        assert leftover.returncode != 0
    finally:
        run([tmux, "-L", "aterm", "kill-server"])
