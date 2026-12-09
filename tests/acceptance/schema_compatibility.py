"""Run upgrade, restart and rollback with the actual historical GUI loaders.

Each case uses private config, tmux and telemetry runtime directories.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path

from isolation import require_isolated_environment
from workspace_recovery_choice import respond_to_workspace_recovery

SCRIPT = Path(__file__).resolve()
REPO = SCRIPT.parents[2]
SESSION = "aterm_t_compat"
HIDDEN_SESSION = "aterm_t_compat_hidden"
PROJECT = "p_compat"
ORIGINAL = "Compatibility project"
SAVED = "Compatibility project after upgrade"
PREVIOUS_SAVE = "Compatibility project saved by the previous version"
LAYOUT = "Compatibility layout"
RELEASES = (
    ("v0.1.0", 1, "8f1fb92c5ef2f85e631b4df43f0bfde939a8bc98"),
    ("v0.2.0", 2, "2691df8259a7fd276dfb5fab85c640308799dea7"),
    ("v0.2.1", 2, "8e294a109fa494e5ade0fe2e446fbee68e2bc03c"),
    ("v0.2.2", 2, "cbaef45f622dc3f637251b53baa86d8797aac54d"),
    ("v0.3.0", 3, "6c28a64b22a09274fff2c0bf1e94fbbc7eb73840"),
    ("v0.4.0", 4, "043f83ee1b61db05b8abb528f63acce640ea10ac"),
    ("v1.0.0", 4, "b6ab9d17711b4870f40b42bfc5917b231e114e01"),
    ("v1.2.0", 4, "0c25ee9b20a51b90a9846e04091edb89e7cfd514"),
)


def git_output(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=REPO, text=True, timeout=15).strip()


def historical_source(root: Path, tag: str, commit: str) -> tuple[Path, str]:
    ref = subprocess.run(
        ["git", "rev-parse", "--verify", "--quiet", f"refs/tags/{tag}^{{commit}}"],
        cwd=REPO, capture_output=True, text=True, timeout=15,
    )
    # The older 0.3 review path may use its candidate pin outside a tag build.
    allow_candidate = tag == "v0.3.0" and os.environ.get("GITHUB_REF_TYPE") != "tag"
    if ref.returncode == 1 and allow_candidate:
        label = f"{tag[1:]} candidate"
    elif ref.returncode == 0 and ref.stdout.strip() == commit:
        label = tag
    else:
        raise RuntimeError(f"Fetch the complete release history and verify the pin for {tag}")
    source = root / tag
    source.mkdir()
    archive = subprocess.check_output(
        ["git", "archive", commit, "aterm"], cwd=REPO, timeout=15,
    )
    with tarfile.open(fileobj=io.BytesIO(archive)) as members:
        members.extractall(source, filter="data")
    return source, label


def check_project(state, name: str, directory: str, watched: bool, *, owned: bool = False) -> None:
    group, = state.groups
    project, = group.projects
    terminal, = project.terminals
    assert group.id == "g_compat"
    assert (project.id, project.name, project.path) == (PROJECT, name, directory)
    assert (terminal.id, terminal.name, terminal.session_name) == (
        "t_compat", "Existing terminal", SESSION,
    )
    assert getattr(terminal, "monitor_activity", False) == watched
    assert not getattr(terminal, "slave_driver", False)
    assert getattr(terminal, "marked", False) is owned
    retained = getattr(state, "outside_layout", [])
    if owned:
        hidden, = retained
        assert (hidden.project_id, hidden.project_name) == ("p_previous", "Previous project")
        assert (hidden.terminal.id, hidden.terminal.name, hidden.terminal.session_name) == (
            "t_compat_hidden", "Owned outside this layout", HIDDEN_SESSION,
        )
        assert hidden.terminal.marked and hidden.terminal.monitor_activity
    else:
        assert not retained


def worker(action: str, directory: str, binary: str, version: str,
           schema: str, name: str, layout_id: str) -> None:
    """Load and exercise one version in its own Python and D-Bus session."""
    require_isolated_environment(str(SCRIPT))
    from aterm import __version__
    from aterm.config import ConfigError, load_config, resolve_config_path, save_config
    from aterm.model import AppState, Group, Project, Terminal
    from aterm.sets import load_set, save_set

    assert __version__ == version, (__version__, version)
    config = resolve_config_path()
    source_schema = int(schema)
    watch_enabled = source_schema >= 3
    owned = source_schema >= 4
    if action == "seed":
        terminal = Terminal("t_compat", "Existing terminal")
        if watch_enabled:
            terminal.monitor_activity = True
        project = Project(PROJECT, ORIGINAL, directory, [terminal])
        state = AppState(groups=[Group("g_compat", "Compatibility group", [project])])
        if owned:
            from aterm.model import OutsideTerminal

            terminal.marked = True
            hidden = Terminal("t_compat_hidden", "Owned outside this layout",
                              monitor_activity=True, marked=True)
            state.outside_layout.append(OutsideTerminal(hidden, "p_previous", "Previous project"))
        save_config(config, state)
        print(save_set(config, LAYOUT, state).id, flush=True)
        return
    if action == "reject":
        try:
            load_config(config)
        except ConfigError as error:
            assert "version" in str(error).lower(), str(error)
        else:
            raise AssertionError("The previous release accepted a newer configuration schema")
        return

    from aterm.app import create_application
    from gi.repository import GLib, Gtk

    app = create_application(binary)
    assert app.register(None) and not app.get_is_remote()
    with respond_to_workspace_recovery(Gtk.ResponseType.YES, prefer_current=True):
        app.do_activate()
    window = app.window
    assert window is not None and window.get_mapped()
    try:
        expected_display = {"x11": "GdkX11Display", "wayland": "GdkWaylandDisplay"}
        display = window.get_display().__gtype__.name
        assert display == expected_display[os.environ["GDK_BACKEND"]], display
        assert app.navigator.select_project(PROJECT)
        context = GLib.MainContext.default()
        clients = [binary, "-L", "aterm", "list-clients", "-t", "=" + SESSION, "-F", "#{client_pid}"]
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            context.iteration(False)
            if subprocess.check_output(clients, text=True, timeout=5).strip().isdecimal():
                break
            time.sleep(0.025)
        else:
            raise AssertionError("The mapped GUI did not attach to the seeded tmux session")
        check_project(app.state, name, directory, watch_enabled, owned=owned)
        if owned:
            hidden_clients = [binary, "-L", "aterm", "list-clients", "-t", "=" + HIDDEN_SESSION,
                              "-F", "#{client_pid}"]
            assert not subprocess.check_output(hidden_clients, text=True, timeout=5).strip()
        layout, snapshot = load_set(config, layout_id)
        assert (layout.id, layout.name) == (layout_id, LAYOUT)
        check_project(snapshot, ORIGINAL, directory, watch_enabled)
        if action == "save":
            assert app.rename_project(PROJECT, "First save")
            assert app.rename_project(PROJECT, SAVED)
        elif action == "save-previous":
            assert app.rename_project(PROJECT, PREVIOUS_SAVE)
    finally:
        window.destroy()


def run_phase(source: Path, env: dict[str, str], *args: str) -> str:
    bus = REPO / "tests" / "acceptance" / "isolated-session.conf"
    command = ["dbus-run-session", f"--config-file={bus}", "--",
               sys.executable, str(SCRIPT), "--worker", *args]
    with subprocess.Popen(
        command, cwd=source, env=env | {"PYTHONPATH": str(source)},
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
    ) as child:
        try:
            output, _ = child.communicate(timeout=30)
        except subprocess.TimeoutExpired as error:
            os.killpg(child.pid, signal.SIGKILL)
            output, _ = child.communicate()
            raise RuntimeError(f"{args[0]} timed out in {source.name}\n{output}") from error
    if child.returncode != 0:
        raise RuntimeError(f"{args[0]} failed in {source.name}\n{output}")
    return output.strip()


def exercise(root: Path, old: Path, label: str, old_version: str, schema: int,
             binary: str, revision: str, source_revision: str) -> None:
    from aterm import __version__
    from aterm.config import CONFIG_VERSION, pre_migration_suffix
    from tests.waiting import wait_until

    config_home, socket_dir, project = (root / name for name in ("config", "tmux", "project"))
    telemetry_runtime = root / "telemetry-runtime"
    for directory in (config_home, socket_dir, project, telemetry_runtime):
        directory.mkdir(mode=0o700, parents=True)
    env = os.environ | {
        "XDG_CONFIG_HOME": str(config_home),
        "TMUX_TMPDIR": str(socket_dir),
        "ATERM_TELEMETRY_RUNTIME": str(telemetry_runtime),
    }
    env.pop("TMUX", None)
    env.pop("TMUX_PANE", None)
    owned = schema >= 4
    config = config_home / "aterm" / "config.json"

    layout_id = run_phase(
        old, env, "seed", str(project), binary, old_version, str(schema), ORIGINAL, "",
    ).splitlines()[-1]
    layout = config.parent / "sets" / (layout_id + ".json")
    original = config.read_bytes()
    layout_bytes = layout.read_bytes()
    assert json.loads(original).get("version", 1) == schema
    tmux = [binary, "-L", "aterm", "-f", "/dev/null"]
    sessions = (SESSION, HIDDEN_SESSION) if owned else (SESSION,)

    def pane_identities() -> dict[str, str]:
        identities = {}
        for session in sessions:
            command = [*tmux, "display-message", "-t", f"={session}:", "-p",
                       "#{pid} #{session_id} #{session_created} #{window_id} #{pane_id} #{pane_pid}"]
            identities[session] = subprocess.check_output(
                command, env=env, text=True, timeout=5,
            ).strip()
        return identities

    clients = [*tmux, "list-clients", "-t", "=" + SESSION, "-F", "#{client_pid}"]

    def disconnected() -> bool:
        return not subprocess.check_output(clients, env=env, text=True, timeout=5).strip()

    def phase(source: Path, version: str, action: str, name: str = ORIGINAL) -> None:
        run_phase(source, env, action, str(project), binary, version, str(schema), name, layout_id)
        assert pane_identities() == original_panes, (label, action)
        assert wait_until(disconnected, timeout=5, interval=0.05), (label, action)

    try:
        for session in sessions:
            subprocess.run(
                [*tmux, "new-session", "-d", "-s", session, "-c", str(project),
                 "/usr/bin/sleep", "300"], env=env, check=True, timeout=10,
            )
        original_panes = pane_identities()
        for identity in original_panes.values():
            server, session, created, window, pane, pid = identity.split()
            assert server.isdecimal() and session.startswith("$") and created.isdecimal()
            assert window.startswith("@") and pane.startswith("%") and pid.isdecimal()

        if source_revision != revision:
            phase(old, old_version, "read")
            assert config.read_bytes() == original
        phase(REPO, __version__, "read")
        assert config.read_bytes() == original
        phase(REPO, __version__, "save")
        upgraded = config.read_bytes()
        assert json.loads(upgraded)["version"] == CONFIG_VERSION
        phase(REPO, __version__, "read", SAVED)
        assert config.read_bytes() == upgraded

        if schema < CONFIG_VERSION:
            backup = config.with_name(config.name + pre_migration_suffix(schema))
            assert backup.read_bytes() == original
            phase(old, old_version, "reject")
            assert config.read_bytes() == upgraded
            config.write_bytes(backup.read_bytes())
            phase(old, old_version, "read")
            assert config.read_bytes() == original
        elif source_revision != revision:
            phase(old, old_version, "read", SAVED)
            assert config.read_bytes() == upgraded
            if owned:
                phase(old, old_version, "save-previous", SAVED)
                reopened = config.read_bytes()
                assert json.loads(reopened)["version"] == CONFIG_VERSION
                phase(REPO, __version__, "read", PREVIOUS_SAVE)
                assert config.read_bytes() == reopened
        if schema == CONFIG_VERSION:
            assert not list(config.parent.glob("config.json.pre-v*"))
        assert layout.read_bytes() == layout_bytes
        print(json.dumps({
            "source": label, "source_commit": source_revision, "input_schema": schema,
            "target_commit": revision, "target_schema": CONFIG_VERSION,
            "display": os.environ["GDK_BACKEND"], "identity": original_panes[SESSION],
            "hidden_identity": original_panes.get(HIDDEN_SESSION),
            "written_by_both_versions": owned and schema == CONFIG_VERSION and source_revision != revision,
            "original_sha256": hashlib.sha256(original).hexdigest(),
            "rollback": schema < CONFIG_VERSION,
            "same_schema_reload": schema == CONFIG_VERSION and source_revision != revision,
        }), flush=True)
    finally:
        subprocess.run([*tmux, "kill-server"], env=env, capture_output=True, timeout=5)


def main() -> None:
    from aterm import __version__
    from aterm.config import CONFIG_VERSION
    from aterm.tmux import resolve_tmux_path

    if os.environ.get("GDK_BACKEND") not in {"x11", "wayland"}:
        raise RuntimeError("Set GDK_BACKEND to x11 or wayland for the test display")
    binary = resolve_tmux_path()
    if binary is None:
        raise RuntimeError("tmux is required")
    historical = [(tag, schema, commit) for tag, schema, commit in RELEASES if schema <= CONFIG_VERSION]
    old_schemas = {schema for _, schema, _ in historical if schema < CONFIG_VERSION}
    if old_schemas != set(range(1, CONFIG_VERSION)):
        raise RuntimeError("Pin a historical release for every older configuration schema")
    revision = git_output("rev-parse", "HEAD")
    with tempfile.TemporaryDirectory(prefix="aterm-schema-compat-") as directory:
        root = Path(directory)
        for tag, schema, commit in historical:
            old, label = historical_source(root, tag, commit)
            exercise(root / (tag + "-run"), old, label, tag[1:], schema, binary, revision, commit)
        exercise(root / "current", REPO, "current", __version__, CONFIG_VERSION,
                 binary, revision, revision)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(*sys.argv[2:])
    elif len(sys.argv) == 1:
        main()
    else:
        raise SystemExit(f"Usage: {SCRIPT.name}")
