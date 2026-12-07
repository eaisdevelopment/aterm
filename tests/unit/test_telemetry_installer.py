"""Exercise the installer only against private fixtures and recording systemctl."""

import fcntl
import importlib.machinery
import importlib.util
import json
import os
import stat
import threading
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "bin" / "install-telemetry"
SERVICE = '''[Unit]
Description=ATerm read-only Supervisor telemetry

[Service]
Type=simple
ExecStart="@LAUNCHER@"
Slice=aterm-telemetry.slice
UMask=0077
NoNewPrivileges=yes
MemoryMax=64M
TasksMax=16
TimeoutStopSec=8
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
'''
SLICE = '''[Unit]
Description=ATerm Supervisor telemetry resource boundary

[Slice]
MemoryMax=64M
TasksMax=16
'''


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader("telemetry_installer", str(SCRIPT))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    source = tmp_path / 'source with spaces $cash%and"quote'
    (source / "bin").mkdir(parents=True)
    source.chmod(0o755)
    (source / "bin").chmod(0o755)
    launcher = source / "bin" / "aterm-telemetry"
    launcher.write_text("#!/bin/sh\nexit 0\n")
    launcher.chmod(0o755)
    templates = source / "packaging" / "telemetry"
    templates.mkdir(parents=True)
    templates.parent.chmod(0o755)
    templates.chmod(0o755)
    (templates / "aterm-telemetry.service.in").write_text(SERVICE)
    (templates / "aterm-telemetry.slice").write_text(SLICE)
    for template in templates.iterdir():
        template.chmod(0o644)
    tools = tmp_path / "tools"
    tools.mkdir()
    log = tmp_path / "manager.jsonl"
    systemctl = tools / "systemctl"
    systemctl.write_text('''#!/usr/bin/python3
import json, os, sys
args = sys.argv[1:]
with open(os.environ["TEST_SYSTEMCTL_LOG"], "a") as output:
    output.write(json.dumps(args) + "\\n")
responses = json.loads(os.environ.get("TEST_SYSTEMCTL_RESPONSES", "{}"))
response = responses.get(" ".join(args))
post_reload = os.environ.get("TEST_SYSTEMCTL_POST_RELOAD_RESPONSE")
post_reload_unit = os.environ.get("TEST_SYSTEMCTL_POST_RELOAD_UNIT", "aterm-telemetry.service")
if post_reload and "--property=FragmentPath" in args and args[-1] == post_reload_unit:
    with open(os.environ["TEST_SYSTEMCTL_LOG"]) as recorded:
        if ["--user", "daemon-reload"] in [json.loads(line) for line in recorded]:
            response = json.loads(post_reload)
if response is None and len(args) > 1 and args[1] == "show":
    fragment = os.path.join(os.path.dirname(os.environ["TEST_UNIT_PATH"]), args[-1])
    exists = os.path.isfile(fragment)
    state = "loaded" if exists or args[-1].endswith(".slice") else "not-found"
    if "--property=FragmentPath" in args:
        response = [0, "LoadState=" + state + "\\nActiveState=inactive\\nFragmentPath=" + (fragment if exists else "") + "\\nDropInPaths=\\n"]
    else:
        response = [0, state + "\\n"]
response = response or [0, ""]
print(response[1], end="")
sys.exit(response[0])
''')
    systemctl.chmod(0o755)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("PATH", str(tools))
    monkeypatch.setenv("TEST_SYSTEMCTL_LOG", str(log))
    monkeypatch.delenv("TEST_SYSTEMCTL_RESPONSES", raising=False)
    monkeypatch.delenv("TEST_SYSTEMCTL_POST_RELOAD_RESPONSE", raising=False)
    monkeypatch.delenv("TEST_SYSTEMCTL_POST_RELOAD_UNIT", raising=False)
    unit_dir, marker = module.layout()
    monkeypatch.setenv("TEST_UNIT_PATH", str(unit_dir / module.NAMES[0]))
    original_run = module.subprocess.run

    def recording_manager(command, **kwargs):
        # No real manager is contacted. Assert the production boundary before
        # redirecting its absolute executable to our disposable response script.
        assert command[0] == "/usr/bin/systemctl"
        runtime = f"/run/user/{os.getuid()}"
        assert kwargs["env"] == {
            "PATH": "/usr/bin:/bin", "LANG": "C", "LC_ALL": "C",
            "XDG_RUNTIME_DIR": runtime,
            "DBUS_SESSION_BUS_ADDRESS": f"unix:path={runtime}/bus",
            "SYSTEMD_COLORS": "0", "SYSTEMD_PAGER": "cat",
        }
        assert kwargs["stdin"] == module.subprocess.DEVNULL
        kwargs["env"] = {**kwargs["env"], **{
            key: value for key, value in os.environ.items() if key.startswith("TEST_")}}
        return original_run([str(systemctl), *command[1:]], **kwargs)

    monkeypatch.setattr(module.subprocess, "run", recording_manager)
    return module, source, unit_dir, marker, log


def run(fixture, *args):
    module, source, _, _, _ = fixture
    return module.main(["--source-root", str(source), *args])


def calls(fixture):
    log = fixture[4]
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def changes(fixture):
    return [call for call in calls(fixture) if call[1] != "show"]


def snapshot(root):
    return {str(path.relative_to(root)): (path.lstat().st_mode,
            path.read_bytes() if path.is_file() and not path.is_symlink()
            else str(path.readlink()) if path.is_symlink() else None)
            for path in root.rglob("*")}


def assert_install(fixture):
    module, source, unit_dir, marker, _ = fixture
    record = json.loads(marker.read_text())
    assert record["source_root"] == str(source)
    assert record["units"].keys() == {str(unit_dir / name) for name in module.NAMES}
    assert stat.S_IMODE(marker.stat().st_mode) == 0o600
    assert stat.S_IMODE(marker.parent.stat().st_mode) == 0o700
    for name in module.NAMES:
        path = unit_dir / name
        assert stat.S_IMODE(path.stat().st_mode) == 0o644
        assert module.digest(path.read_bytes()) == record["units"][str(path)]["sha256"]
    return record


@pytest.mark.parametrize("operation", [[], ["--stop"], ["--uninstall"]])
def test_default_dry_run_never_writes_or_calls_manager(fixture, operation):
    before = snapshot(fixture[1].parent)
    assert run(fixture, *operation) == 0
    assert snapshot(fixture[1].parent) == before
    assert calls(fixture) == []


def test_explicit_apply_installs_only_fixed_units_and_quotes_source(fixture):
    module, source, unit_dir, marker, _ = fixture
    config = unit_dir.parents[1]
    config.mkdir(mode=0o755)
    canary = config / "provider-profile.json"
    canary.write_bytes(b"private data must survive")
    assert run(fixture, "--apply") == 0
    assert_install(fixture)
    text = (unit_dir / module.NAMES[0]).read_text()
    assert '@LAUNCHER@' not in text
    assert 'source with spaces $$cash%%and\\"quote/bin/aterm-telemetry"' in text
    assert canary.read_bytes() == b"private data must survive"
    assert changes(fixture) == [
        ["--user", "daemon-reload"], ["--user", "enable", "--now", module.NAMES[0]],
    ]
    assert sorted(path.name for path in unit_dir.iterdir()) == sorted(module.NAMES)
    assert not (marker.parent / "aterm").exists()  # No application source export.


def test_manager_selection_cannot_be_redirected_by_inherited_environment(fixture, monkeypatch):
    for key in ("DBUS_SESSION_BUS_ADDRESS", "DBUS_SYSTEM_BUS_ADDRESS", "XDG_RUNTIME_DIR",
                "SYSTEMD_BUS_ADDRESS", "SYSTEMD_HOST", "SYSTEMD_MACHINE",
                "SYSTEMD_UNIT_PATH", "LD_PRELOAD", "PYTHONPATH", "PATH"):
        monkeypatch.setenv(key, "/foreign-manager-or-executable")
    # recording_manager checks the exact safe environment for every query and
    # action; only its test-only response script receives TEST_* variables.
    assert run(fixture, "--apply") == 0
    assert run(fixture, "--apply", "--stop") == 0
    assert run(fixture, "--apply", "--uninstall") == 0
    assert any(call[1] == "stop" for call in calls(fixture))


@pytest.mark.parametrize("unsafe", ["unmarked", "marker-symlink", "unit-symlink",
                                    "marker-mode", "bad-hash", "extra-path", "duplicate"])
def test_invalid_ownership_rejection_has_no_calls_or_changes(fixture, unsafe):
    module, _, unit_dir, marker, log = fixture
    if unsafe == "unmarked":
        unit_dir.mkdir(parents=True)
        (unit_dir / module.NAMES[0]).write_bytes(b"someone else's unit")
    else:
        assert run(fixture, "--apply") == 0
        log.unlink()
        if unsafe == "marker-symlink":
            canary = marker.parent / "marker-canary"
            marker.rename(canary)
            marker.symlink_to(canary)
        elif unsafe == "unit-symlink":
            path = unit_dir / module.NAMES[0]
            canary = unit_dir / "unit-canary"
            path.rename(canary)
            path.symlink_to(canary)
        elif unsafe == "marker-mode":
            marker.chmod(0o644)
        elif unsafe == "bad-hash":
            (unit_dir / module.NAMES[0]).write_bytes(b"modified foreign content")
        elif unsafe == "extra-path":
            record = json.loads(marker.read_text())
            record["units"][str(unit_dir / "aterm-monitor.service")] = {}
            marker.write_text(json.dumps(record))
        elif unsafe == "duplicate":
            data = marker.read_bytes().rstrip()
            marker.write_bytes(data[:-1] + b',"version":1}')
    before = snapshot(fixture[1].parent)
    assert run(fixture, "--apply", "--uninstall") == 1
    assert calls(fixture) == []
    assert snapshot(fixture[1].parent) == before


@pytest.mark.parametrize("kind", ["relative", "dotdot", "config-link", "state-link",
                                   "source-link", "private-state-mode"])
def test_noncanonical_or_unsafe_roots_fail_without_changes(fixture, monkeypatch, kind):
    _, source, unit_dir, marker, _ = fixture
    arguments = ["--apply"]
    if kind == "relative":
        monkeypatch.setenv("XDG_CONFIG_HOME", "relative/config")
    elif kind == "dotdot":
        monkeypatch.setenv("XDG_STATE_HOME", str(source.parent / ".." / source.parent.name / "state"))
    elif kind in ("config-link", "state-link"):
        link = unit_dir.parents[1] if kind == "config-link" else marker.parent.parent
        target = source.parent / "canary-dir"
        target.mkdir()
        link.symlink_to(target, target_is_directory=True)
    elif kind == "source-link":
        link = source.parent / "source-link"
        link.symlink_to(source, target_is_directory=True)
        arguments += ["--source-root", str(link)]
    else:
        marker.parent.mkdir(parents=True)
        marker.parent.chmod(0o755)
    before = snapshot(source.parent)
    assert run(fixture, *arguments) == 1
    assert calls(fixture) == []
    assert snapshot(source.parent) == before


@pytest.mark.parametrize("target", ["marker", "unit"])
@pytest.mark.parametrize("owner", [0, -1])
def test_foreign_installed_file_refused_before_manager_or_mutation(fixture, monkeypatch, target, owner):
    module, _, unit_dir, marker, log = fixture
    if owner == os.getuid():
        pytest.skip("this simulated owner is the current UID")
    assert run(fixture, "--apply") == 0
    log.unlink()
    original = module.os.fstat
    def foreign(fd):
        result = original(fd)
        path = marker if target == "marker" else unit_dir / module.NAMES[0]
        if os.readlink(f"/proc/self/fd/{fd}") == str(path):
            values = list(result)
            values[4] = owner if owner >= 0 else os.getuid() + 1
            return os.stat_result(values)
        return result
    monkeypatch.setattr(module.os, "fstat", foreign)
    before = snapshot(fixture[1].parent)
    assert run(fixture, "--apply", "--stop") == 1
    assert snapshot(fixture[1].parent) == before
    assert calls(fixture) == []


@pytest.mark.parametrize("operation", [[], ["--uninstall"], ["--stop"]])
def test_failed_stop_retains_owned_files_and_marker(fixture, monkeypatch, operation):
    module, _, _, _, log = fixture
    assert run(fixture, "--apply") == 0
    log.unlink()
    monkeypatch.setenv("TEST_SYSTEMCTL_RESPONSES", json.dumps({
        f"--user stop {module.NAMES[0]}": [1, ""],
        f"--user show --property=LoadState --value {module.NAMES[0]}": [0, "loaded\n"],
    }))
    before = snapshot(fixture[1].parent)
    assert run(fixture, "--apply", *operation) == 1
    after = snapshot(fixture[1].parent)
    after.pop("manager.jsonl")
    assert after == before
    assert all("disable" not in call and "daemon-reload" not in call for call in calls(fixture))


def test_only_manager_confirmed_not_found_makes_stop_idempotent(fixture, monkeypatch):
    module, _, unit_dir, marker, _ = fixture
    assert run(fixture, "--apply") == 0
    responses = {}
    for name in module.NAMES:
        responses[f"--user stop {name}"] = [5, "not found"]
        responses[f"--user show --property=LoadState --value {name}"] = [0, "not-found\n"]
    monkeypatch.setenv("TEST_SYSTEMCTL_RESPONSES", json.dumps(responses))
    assert run(fixture, "--apply", "--stop") == 0
    assert marker.exists() and all((unit_dir / name).exists() for name in module.NAMES)
    responses[f"--user show --property=LoadState --value {module.NAMES[0]}"] = [1, "not-found\n"]
    monkeypatch.setenv("TEST_SYSTEMCTL_RESPONSES", json.dumps(responses))
    assert run(fixture, "--apply", "--stop") == 1


def test_interrupted_unit_write_has_complete_inventory_and_retries(fixture, monkeypatch):
    module, _, unit_dir, marker, _ = fixture
    original = module._atomic_write
    writes = []
    def interrupted(path, data, mode):
        if path.name in module.NAMES:
            inventory = json.loads(marker.read_text())["units"]
            assert inventory.keys() == {str(unit_dir / name) for name in module.NAMES}
            writes.append(path.name)
            if len(writes) == 2:
                raise OSError("interrupted second unit write")
        original(path, data, mode)
    monkeypatch.setattr(module, "_atomic_write", interrupted)
    assert run(fixture, "--apply") == 1
    assert marker.exists()
    assert (unit_dir / module.NAMES[0]).exists()
    assert not (unit_dir / module.NAMES[1]).exists()
    assert changes(fixture) == []
    monkeypatch.setattr(module, "_atomic_write", original)
    assert run(fixture, "--apply") == 0
    assert_install(fixture)


def test_interrupted_removal_preserves_inventory_and_retries(fixture, monkeypatch):
    module, _, unit_dir, marker, _ = fixture
    assert run(fixture, "--apply") == 0
    original = module._remove_unit
    def interrupted(path):
        if path.name == module.NAMES[1]:
            raise OSError("interrupted second removal")
        original(path)
    monkeypatch.setattr(module, "_remove_unit", interrupted)
    assert run(fixture, "--apply", "--uninstall") == 1
    assert marker.exists()
    assert not (unit_dir / module.NAMES[0]).exists()
    assert (unit_dir / module.NAMES[1]).exists()
    monkeypatch.setattr(module, "_remove_unit", original)
    assert run(fixture, "--apply", "--uninstall") == 0
    assert not marker.exists()
    assert all(not (unit_dir / name).exists() for name in module.NAMES)


def test_upgrade_stops_before_publication_and_validates_old_hashes(fixture, monkeypatch):
    module, source, unit_dir, marker, log = fixture
    assert run(fixture, "--apply") == 0
    old = json.loads(marker.read_text())
    new_source = source.parent / "new source"
    (new_source / "bin").mkdir(parents=True)
    new_source.chmod(0o755)
    (new_source / "bin").chmod(0o755)
    launcher = new_source / "bin" / "aterm-telemetry"
    launcher.write_text("#!/bin/sh\nexit 0\n")
    launcher.chmod(0o755)
    templates = new_source / "packaging" / "telemetry"
    templates.mkdir(parents=True)
    templates.parent.chmod(0o755)
    templates.chmod(0o755)
    (templates / "aterm-telemetry.service.in").write_text(SERVICE)
    (templates / "aterm-telemetry.slice").write_text(SLICE)
    for template in templates.iterdir():
        template.chmod(0o644)
    log.unlink()
    before = snapshot(source.parent)
    assert run(fixture, "--source-root", str(new_source)) == 0
    assert snapshot(source.parent) == before
    assert calls(fixture) == []
    original = module._save_record
    def checked(path, record):
        assert changes(fixture)[:1] == [["--user", "stop", module.NAMES[0]]]
        if record["units"][str(unit_dir / module.NAMES[0])]["previous_sha256"]:
            assert record["units"][str(unit_dir / module.NAMES[0])]["previous_sha256"] == old["units"][str(unit_dir / module.NAMES[0])]["sha256"]
        original(path, record)
    monkeypatch.setattr(module, "_save_record", checked)
    assert run(fixture, "--apply", "--source-root", str(new_source)) == 0
    assert json.loads(marker.read_text())["source_root"] == str(new_source)
    assert str(new_source) in (unit_dir / module.NAMES[0]).read_text()


def test_uninstall_preserves_account_monitor_and_unrelated_data(fixture):
    module, _, unit_dir, marker, _ = fixture
    assert run(fixture, "--apply") == 0
    canaries = [unit_dir / "aterm-monitor.service", unit_dir / "aterm-monitor.slice",
                marker.parent / "unrelated-data.json"]
    for path in canaries:
        path.write_bytes(b"unrelated canary")
    assert run(fixture, "--apply", "--uninstall") == 0
    assert all(path.read_bytes() == b"unrelated canary" for path in canaries)
    assert not marker.exists()
    assert all("aterm-monitor" not in " ".join(call) for call in calls(fixture))


def test_held_install_lock_is_nonblocking_and_preserves_files(fixture):
    module, _, _, marker, log = fixture
    assert run(fixture, "--apply") == 0
    log.unlink()
    fd = os.open(marker.parent / ".install.lock", os.O_RDONLY)
    finished = threading.Event()
    results = []
    worker = None
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        before = snapshot(fixture[1].parent)
        def attempt():
            try:
                results.append(run(fixture, "--apply", "--uninstall"))
            finally:
                finished.set()
        worker = threading.Thread(target=attempt, daemon=True)
        worker.start()
        assert finished.wait(0.5), "installer waited for the held lock"
        assert results == [1]
        assert snapshot(fixture[1].parent) == before
        assert calls(fixture) == []
    finally:
        os.close(fd)
        if worker is not None:
            worker.join(1)


def test_stop_and_uninstall_are_mutually_exclusive(fixture):
    with pytest.raises(SystemExit) as error:
        run(fixture, "--apply", "--stop", "--uninstall")
    assert error.value.code == 2
    assert calls(fixture) == []


@pytest.mark.parametrize("operation", ["--stop", "--uninstall"])
def test_foreign_source_cannot_stop_or_uninstall_owned_installation(fixture, operation):
    _, source, _, _, log = fixture
    assert run(fixture, "--apply") == 0
    log.unlink()
    before = snapshot(source.parent)
    assert run(fixture, "--apply", operation, "--source-root", str(source.parent / "other-root")) == 1
    assert snapshot(source.parent) == before
    assert calls(fixture) == []


def test_root_owned_sources_are_trusted_but_installed_metadata_is_current_uid(fixture, monkeypatch):
    module, source, _, marker, _ = fixture
    original_fstat = module.os.fstat
    original_lstat = Path.lstat
    def root_owned(result):
        values = list(result)
        values[4] = 0
        return os.stat_result(values)
    def fstat(fd):
        result = original_fstat(fd)
        if os.readlink(f"/proc/self/fd/{fd}").startswith(str(source)):
            return root_owned(result)
        return result
    def lstat(path, *args, **kwargs):
        result = original_lstat(path, *args, **kwargs)
        if str(path).startswith(str(source)):
            return root_owned(result)
        return result
    monkeypatch.setattr(module.os, "fstat", fstat)
    monkeypatch.setattr(Path, "lstat", lstat)
    assert run(fixture, "--apply") == 0
    assert marker.stat().st_uid == os.getuid()
    assert all("stop" not in call or call[-1] == module.NAMES[0] for call in calls(fixture))


def test_interrupted_upgrade_admits_previous_hashes_and_retries(fixture, monkeypatch):
    module, source, unit_dir, marker, _ = fixture
    assert run(fixture, "--apply") == 0
    previous = json.loads(marker.read_text())
    templates = source / "packaging" / "telemetry"
    (templates / "aterm-telemetry.service.in").write_text(SERVICE + "# upgraded service\n")
    (templates / "aterm-telemetry.slice").write_text(SLICE + "# upgraded slice\n")
    original = module._atomic_write
    def interrupted(path, data, mode):
        if path.name == module.NAMES[1]:
            raise OSError("interrupted second upgraded unit")
        original(path, data, mode)
    monkeypatch.setattr(module, "_atomic_write", interrupted)
    assert run(fixture, "--apply") == 1
    transaction = json.loads(marker.read_text())
    for name in module.NAMES:
        assert transaction["units"][str(unit_dir / name)]["previous_sha256"] == previous["units"][str(unit_dir / name)]["sha256"]
    assert (unit_dir / module.NAMES[0]).read_text().endswith("# upgraded service\n")
    assert (unit_dir / module.NAMES[1]).read_text() == SLICE
    monkeypatch.setattr(module, "_atomic_write", original)
    assert run(fixture, "--apply") == 0
    final = assert_install(fixture)
    assert all(entry["previous_sha256"] is None for entry in final["units"].values())


def test_failed_disable_after_stop_retains_files(fixture, monkeypatch):
    module, _, _, _, log = fixture
    assert run(fixture, "--apply") == 0
    log.unlink()
    monkeypatch.setenv("TEST_SYSTEMCTL_RESPONSES", json.dumps({
        f"--user disable {module.NAMES[0]}": [1, ""],
        f"--user show --property=LoadState --value {module.NAMES[0]}": [0, "loaded\n"],
    }))
    before = snapshot(fixture[1].parent)
    assert run(fixture, "--apply", "--uninstall") == 1
    after = snapshot(fixture[1].parent)
    after.pop("manager.jsonl")
    assert after == before
    assert changes(fixture)[0] == ["--user", "stop", module.NAMES[0]]


def test_ownership_and_parent_directory_durability_order(fixture, monkeypatch):
    module, _, unit_dir, marker, _ = fixture
    events = []
    original_sync = module._fsync_directory
    original_replace = module.os.replace
    original_mkdir = Path.mkdir
    original_unlink = Path.unlink
    def sync(path):
        events.append(("sync", Path(path)))
        original_sync(path)
    def replace(source, target):
        events.append(("replace", Path(target)))
        original_replace(source, target)
    def mkdir(path, *args, **kwargs):
        result = original_mkdir(path, *args, **kwargs)
        events.append(("mkdir", path))
        return result
    def unlink(path, *args, **kwargs):
        result = original_unlink(path, *args, **kwargs)
        events.append(("unlink", path))
        return result
    monkeypatch.setattr(module, "_fsync_directory", sync)
    monkeypatch.setattr(module.os, "replace", replace)
    monkeypatch.setattr(Path, "mkdir", mkdir)
    monkeypatch.setattr(Path, "unlink", unlink)
    assert run(fixture, "--apply") == 0
    first_marker = events.index(("replace", marker))
    marker_durable = events.index(("sync", marker.parent), first_marker)
    first_unit = events.index(("replace", unit_dir / module.NAMES[0]))
    assert first_marker < marker_durable < first_unit
    for index, (action, path) in enumerate(events):
        if action == "mkdir":
            assert events[index + 1:index + 3] == [("sync", path), ("sync", path.parent)]
    events.clear()
    assert run(fixture, "--apply", "--uninstall") == 0
    marker_removed = events.index(("unlink", marker))
    for name in module.NAMES:
        removed = events.index(("unlink", unit_dir / name))
        assert removed < events.index(("sync", unit_dir), removed) < marker_removed
    assert events[marker_removed + 1] == ("sync", marker.parent)


def test_uninstall_recovers_record_published_before_unit_directory_creation(fixture, monkeypatch):
    module, _, unit_dir, marker, _ = fixture
    original = module._ensure_directory
    def interrupted(path):
        if path == unit_dir:
            raise OSError("interrupted before unit directory creation")
        original(path)
    monkeypatch.setattr(module, "_ensure_directory", interrupted)
    assert run(fixture, "--apply") == 1
    assert marker.exists() and not unit_dir.exists()
    monkeypatch.setattr(module, "_ensure_directory", original)
    assert run(fixture, "--apply", "--uninstall") == 0
    assert not marker.exists()


@pytest.mark.parametrize("kind", ["config", "state", "unit-ancestor", "source", "source-file"])
def test_group_writable_storage_or_source_fails_before_manager_calls(fixture, monkeypatch, kind):
    module, source, unit_dir, marker, _ = fixture
    if kind == "config":
        unit_dir.parents[1].mkdir(mode=0o755)
        unit_dir.parents[1].chmod(0o775)
    elif kind == "state":
        marker.parent.parent.mkdir(mode=0o755)
        marker.parent.parent.chmod(0o775)
    elif kind == "unit-ancestor":
        unit_dir.mkdir(parents=True, mode=0o700)
        unit_dir.parents[1].chmod(0o755)
        unit_dir.parent.chmod(0o775)
    elif kind == "source":
        source.chmod(0o775)
    else:
        (source / "packaging" / "telemetry" / "aterm-telemetry.service.in").chmod(0o664)
    before = snapshot(source.parent)
    assert run(fixture, "--apply") == 1
    assert calls(fixture) == []
    assert snapshot(source.parent) == before


@pytest.mark.parametrize("kind", ["foreign", "dropin", "masked", "malformed"])
@pytest.mark.parametrize("unit", [0, 1])
def test_manager_binding_rejection_preserves_owned_files(fixture, monkeypatch, kind, unit):
    module, source, unit_dir, _, log = fixture
    assert run(fixture, "--apply") == 0
    log.unlink()
    name = module.NAMES[unit]
    fragment = str(unit_dir / name)
    state, dropins = "loaded", ""
    if kind == "foreign":
        fragment = "/foreign/" + name
    elif kind == "dropin":
        dropins = "/foreign/" + name + ".d/override.conf"
    elif kind == "masked":
        state = "masked"
    response = f"LoadState={state}\nActiveState=inactive\nFragmentPath={fragment}\nDropInPaths={dropins}\n"
    if kind == "malformed":
        response += "LoadState=loaded\n"
    key = "--user show --property=LoadState --property=ActiveState --property=FragmentPath --property=DropInPaths " + name
    monkeypatch.setenv("TEST_SYSTEMCTL_RESPONSES", json.dumps({key: [0, response]}))
    before = snapshot(source.parent)
    assert run(fixture, "--apply", "--uninstall") == 1
    after = snapshot(source.parent)
    after.pop("manager.jsonl")
    assert after == before
    assert changes(fixture) == []


@pytest.mark.parametrize("unit", [0, 1])
def test_unmarked_effective_manager_unit_is_rejected_before_state_creation(fixture, monkeypatch, unit):
    module, source, _, marker, _ = fixture
    name = module.NAMES[unit]
    key = "--user show --property=LoadState --property=ActiveState --property=FragmentPath --property=DropInPaths " + name
    monkeypatch.setenv("TEST_SYSTEMCTL_RESPONSES", json.dumps({key: [0,
        "LoadState=loaded\nActiveState=inactive\nFragmentPath=/vendor/" + name + "\nDropInPaths=\n"]}))
    before = snapshot(source.parent)
    assert run(fixture, "--apply") == 1
    after = snapshot(source.parent)
    after.pop("manager.jsonl")
    assert after == before
    assert not marker.parent.exists()
    assert changes(fixture) == []


@pytest.mark.parametrize("post_reload", [
    "LoadState=not-found\nActiveState=inactive\nFragmentPath=\nDropInPaths=\n",
    "LoadState=loaded\nActiveState=inactive\nFragmentPath=/foreign/aterm-telemetry.service\nDropInPaths=\n",
    "LoadState=loaded\nActiveState=inactive\nFragmentPath=/foreign/aterm-telemetry.service\nDropInPaths=/foreign/dropin.conf\n",
])
@pytest.mark.parametrize("unit", [0, 1])
def test_effective_fragment_after_reload_must_match_before_enable(fixture, monkeypatch, post_reload, unit):
    name = fixture[0].NAMES[unit]
    post_reload = post_reload.replace("aterm-telemetry.service", name)
    monkeypatch.setenv("TEST_SYSTEMCTL_POST_RELOAD_UNIT", name)
    monkeypatch.setenv("TEST_SYSTEMCTL_POST_RELOAD_RESPONSE", json.dumps([0, post_reload]))
    assert run(fixture, "--apply") == 1
    assert_install(fixture)  # Retained ownership makes a failed activation retryable.
    assert changes(fixture) == [["--user", "daemon-reload"]]
    monkeypatch.delenv("TEST_SYSTEMCTL_POST_RELOAD_RESPONSE")
    assert run(fixture, "--apply") == 0
    assert changes(fixture)[-1] == ["--user", "enable", "--now", fixture[0].NAMES[0]]


@pytest.mark.parametrize("location", ["unit", "state", "source"])
@pytest.mark.parametrize("kind", ["group-write", "foreign", "symlink"])
def test_existing_private_leaf_cannot_hide_unsafe_ancestor(fixture, monkeypatch, location, kind):
    module, source, unit_dir, marker, log = fixture
    assert run(fixture, "--apply") == 0
    log.unlink()
    if location == "unit":
        ancestor = unit_dir.parent
    elif location == "state":
        ancestor = marker.parent.parent
    else:
        ancestor = source / "packaging"
    if kind == "group-write":
        ancestor.chmod(0o775)
    elif kind == "symlink":
        target = ancestor.with_name(ancestor.name + "-canary")
        ancestor.rename(target)
        ancestor.symlink_to(target, target_is_directory=True)
    else:
        original = Path.lstat
        def foreign(path, *args, **kwargs):
            result = original(path, *args, **kwargs)
            if path == ancestor:
                values = list(result)
                values[4] = os.getuid() + 1
                return os.stat_result(values)
            return result
        monkeypatch.setattr(Path, "lstat", foreign)
    before = snapshot(source.parent)
    assert run(fixture, "--apply") == 1
    assert snapshot(source.parent) == before
    assert calls(fixture) == []


@pytest.mark.parametrize("name", ["aterm-telemetry.service", "aterm-telemetry.slice"])
@pytest.mark.parametrize("kind", ["entry", "symlink", "dangling-symlink"])
@pytest.mark.parametrize("installed", [False, True])
def test_latent_local_dropins_fail_before_queries_or_changes(fixture, name, kind, installed):
    module, source, unit_dir, _, log = fixture
    if installed:
        assert run(fixture, "--apply") == 0
        log.unlink()
    else:
        module._ensure_directory(unit_dir)
    dropins = unit_dir / (name + ".d")
    if kind == "entry":
        dropins.mkdir(mode=0o700)
        (dropins / "override.conf").write_bytes(b"[Service]\nExecStart=/foreign/launcher\n")
    else:
        target = source.parent / "dropin-canary"
        if kind == "symlink":
            target.mkdir(mode=0o700)
        dropins.symlink_to(target, target_is_directory=True)
    before = snapshot(source.parent)
    assert run(fixture, "--apply") == 1
    assert calls(fixture) == []
    assert snapshot(source.parent) == before


def test_empty_owned_dropin_directories_are_preserved(fixture):
    module, _, unit_dir, _, _ = fixture
    module._ensure_directory(unit_dir)
    for name in module.NAMES:
        (unit_dir / (name + ".d")).mkdir(mode=0o700)
    assert run(fixture, "--apply") == 0
    assert run(fixture, "--apply", "--uninstall") == 0
    assert all((unit_dir / (name + ".d")).is_dir() for name in module.NAMES)
    assert all(call != ["--user", "stop", module.NAMES[1]] for call in calls(fixture))


@pytest.mark.parametrize("active", ["active", "activating", "failed"])
def test_unowned_implicit_slice_must_be_inactive_before_install(fixture, monkeypatch, active):
    module, source, _, marker, _ = fixture
    key = "--user show --property=LoadState --property=ActiveState --property=FragmentPath --property=DropInPaths " + module.NAMES[1]
    monkeypatch.setenv("TEST_SYSTEMCTL_RESPONSES", json.dumps({key: [0,
        f"LoadState=loaded\nActiveState={active}\nFragmentPath=\nDropInPaths=\n"]}))
    before = snapshot(source.parent)
    assert run(fixture, "--apply") == 1
    after = snapshot(source.parent)
    after.pop("manager.jsonl")
    assert after == before
    assert not marker.parent.exists()
    assert changes(fixture) == []


def test_implicit_inactive_slice_cannot_replace_exact_fragment_after_reload(fixture, monkeypatch):
    module, _, _, _, _ = fixture
    monkeypatch.setenv("TEST_SYSTEMCTL_POST_RELOAD_UNIT", module.NAMES[1])
    monkeypatch.setenv("TEST_SYSTEMCTL_POST_RELOAD_RESPONSE", json.dumps([0,
        "LoadState=loaded\nActiveState=inactive\nFragmentPath=\nDropInPaths=\n"]))
    assert run(fixture, "--apply") == 1
    assert_install(fixture)
    assert changes(fixture) == [["--user", "daemon-reload"]]
