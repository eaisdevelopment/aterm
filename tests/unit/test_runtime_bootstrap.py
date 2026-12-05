"""The KT03 renderer must be safe to run before anyone asks it to apply.

Dry-run fixtures only: every test here renders, and asserts that rendering
writes nothing and that a hostile --root is refused before it can become an
`rm -rf` target.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "packaging" / "runtime" / "bootstrap.sh"


def _run(tmp_path, *args, stub_dir=None):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    path = f"{stub_dir}:/usr/bin:/bin" if stub_dir else "/usr/bin:/bin"
    env = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_STATE_HOME": str(home / ".local" / "state"),
        "PATH": path,
    }
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


def test_a_dry_run_creates_nothing_in_the_owner_home(tmp_path):
    home = tmp_path / "home"
    root = home / ".local" / "lib" / "aterm-monitor"

    done = _run(tmp_path, "--root", str(root))

    assert done.returncode == 0, done.stderr
    assert not root.exists(), "a dry run must not create the render root"
    assert not (home / ".config" / "systemd").exists()
    assert "would create" in done.stdout or "would run" in done.stdout


def test_a_dry_run_writes_no_unit_file(tmp_path):
    home = tmp_path / "home"
    unit_dir = home / ".config" / "systemd" / "user"

    done = _run(tmp_path, "--root", str(home / "rt"))

    assert done.returncode == 0, done.stderr
    assert not unit_dir.exists()


@pytest.mark.parametrize(
    "hostile",
    ["/", "relative/path", ""],
)
def test_a_hostile_root_is_refused(tmp_path, hostile):
    done = _run(tmp_path, "--root", hostile)

    assert done.returncode == 2, done.stdout
    assert "refuse" in done.stderr.lower()


def test_a_root_that_contains_the_home_directory_is_refused(tmp_path):
    done = _run(tmp_path, "--root", str(tmp_path))

    assert done.returncode == 2
    assert "refuse" in done.stderr.lower()


def test_a_root_equal_to_home_is_refused(tmp_path):
    done = _run(tmp_path, "--root", str(tmp_path / "home"))

    assert done.returncode == 2
    assert "refuse" in done.stderr.lower()


def _run_apply(tmp_path, *args, systemctl_exit=0):
    """Run --apply against a fake systemctl, so no real manager is touched."""
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    shim = tmp_path / "bin"
    shim.mkdir(exist_ok=True)
    fake = shim / "systemctl"
    fake.write_text(
        "#!/bin/sh\n"
        f'echo "systemctl $*" >> "{tmp_path}/systemctl.log"\n'
        "if [ \"$1\" = \"--user\" ] && [ \"$2\" = \"show\" ]; then echo loaded; fi\n"
        "if [ \"$1\" = \"--user\" ] && [ \"$2\" = \"is-active\" ]; then echo active; fi\n"
        f"exit {systemctl_exit}\n"
    )
    fake.chmod(0o755)
    env = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_STATE_HOME": str(home / ".local" / "state"),
        "PATH": f"{shim}:/usr/bin:/bin",
    }
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )


def test_apply_marks_the_root_and_records_only_what_it_wrote(tmp_path):
    home = tmp_path / "home"
    root = home / "rt"
    unit_dir = home / ".config" / "systemd" / "user"
    state = home / ".local" / "state" / "aterm-monitor"

    done = _run_apply(tmp_path, "--root", str(root), "--apply")

    assert done.returncode == 0, done.stderr
    assert (root / ".aterm-monitor-root").is_file(), "the root must be marked"
    inventory = (state / "managed-files").read_text()
    assert str(unit_dir / "aterm-monitor.service") in inventory
    assert str(unit_dir / "aterm-monitor.slice") in inventory


def test_uninstall_refuses_a_root_this_tool_did_not_mark(tmp_path):
    home = tmp_path / "home"
    root = home / "someone-elses"
    root.mkdir(parents=True)
    (root / "precious.txt").write_text("keep me")

    done = _run_apply(tmp_path, "--root", str(root), "--uninstall", "--apply")

    assert done.returncode == 2
    assert "marker" in done.stderr
    assert (root / "precious.txt").is_file(), "an unmarked root must not be touched"


def test_uninstall_removes_inventory_files_and_leaves_a_foreign_one(tmp_path):
    home = tmp_path / "home"
    root = home / "rt"

    first = _run_apply(tmp_path, "--root", str(root), "--apply")
    assert first.returncode == 0, first.stderr
    foreign = root / "not-ours.txt"
    foreign.write_text("left by someone")

    done = _run_apply(tmp_path, "--root", str(root), "--uninstall", "--apply")

    assert done.returncode == 0, done.stderr
    assert not (root / ".aterm-monitor-root").exists()
    assert not (home / ".config" / "systemd" / "user" / "aterm-monitor.service").exists()
    assert foreign.is_file(), "a file the inventory does not list must survive"
    assert root.is_dir(), "the root stays because a foreign file is still in it"


def test_a_failed_stop_aborts_the_uninstall(tmp_path):
    home = tmp_path / "home"
    root = home / "rt"
    first = _run_apply(tmp_path, "--root", str(root), "--apply")
    assert first.returncode == 0, first.stderr

    done = _run_apply(
        tmp_path, "--root", str(root), "--uninstall", "--apply", systemctl_exit=1
    )

    assert done.returncode == 1
    assert "failed to stop" in done.stderr
    assert (root / ".aterm-monitor-root").is_file(), "nothing may be removed"


# ---- KT03 review: validate the whole manifest before any systemd call ----

def _systemctl_stub(tmp_path):
    """A systemctl that records every invocation instead of acting."""
    stub = tmp_path / "stub"
    stub.mkdir(exist_ok=True)
    log = tmp_path / "systemctl.log"
    script = stub / "systemctl"
    script.write_text(
        f'#!/bin/sh\nprintf "%s\\n" "$*" >> {log}\nexit 0\n', encoding="utf-8"
    )
    script.chmod(0o755)
    return stub, log


def _owned_fixture(tmp_path, inventory_lines):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    root = home / "rt"
    root.mkdir(exist_ok=True)
    state = home / ".local" / "state" / "aterm-monitor"
    state.mkdir(parents=True, exist_ok=True)
    unit = home / ".config" / "systemd" / "user"
    unit.mkdir(parents=True, exist_ok=True)
    (root / ".aterm-monitor-root").write_text(
        "aterm-monitor v1\n"
        f"root={root}\n"
        "unit=aterm-monitor.service\n"
        "unit=aterm-monitor.slice\n",
        encoding="utf-8",
    )
    (state / "managed-files").write_text(
        "\n".join(inventory_lines) + "\n", encoding="utf-8"
    )
    return root, unit, state


def test_a_foreign_root_is_refused_before_any_systemd_call(tmp_path):
    home = tmp_path / "home"
    root = home / "rt"
    (root / "mine").mkdir(parents=True)
    (root / "mine" / "keep.txt").write_text("keep", encoding="utf-8")
    stub, log = _systemctl_stub(tmp_path)

    done = _run(tmp_path, "--root", str(root), "--uninstall", "--apply", stub_dir=stub)

    assert done.returncode != 0
    assert "refuse" in done.stderr
    assert not log.exists(), "systemd was contacted for a root we do not own"
    assert (root / "mine" / "keep.txt").read_text(encoding="utf-8") == "keep"


def test_a_traversal_entry_is_refused_and_deletes_nothing(tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep", encoding="utf-8")
    root, unit, _state = _owned_fixture(
        tmp_path,
        [],
    )
    state = tmp_path / "home" / ".local" / "state" / "aterm-monitor"
    (state / "managed-files").write_text(
        f"{root}/../victim.txt\n"
        f"{unit}/aterm-monitor.service\n"
        f"{unit}/aterm-monitor.slice\n",
        encoding="utf-8",
    )
    stub, log = _systemctl_stub(tmp_path)

    done = _run(tmp_path, "--root", str(root), "--uninstall", "--apply", stub_dir=stub)

    assert done.returncode != 0
    assert "traversal" in done.stderr
    assert victim.read_text(encoding="utf-8") == "keep"
    assert not log.exists()


def test_a_symlinked_entry_is_refused(tmp_path):
    victim = tmp_path / "victim.txt"
    victim.write_text("keep", encoding="utf-8")
    root, unit, state = _owned_fixture(tmp_path, [])
    (root / "link").symlink_to(victim)
    (state / "managed-files").write_text(
        f"{root}/link\n{unit}/aterm-monitor.service\n{unit}/aterm-monitor.slice\n",
        encoding="utf-8",
    )
    stub, log = _systemctl_stub(tmp_path)

    done = _run(tmp_path, "--root", str(root), "--uninstall", "--apply", stub_dir=stub)

    assert done.returncode != 0
    assert "symlink" in done.stderr
    assert victim.read_text(encoding="utf-8") == "keep"
    assert not log.exists()


def test_an_entry_naming_another_unit_is_refused(tmp_path):
    root, unit, state = _owned_fixture(tmp_path, [])
    (state / "managed-files").write_text(
        f"{unit}/somebody-else.service\n"
        f"{unit}/aterm-monitor.service\n"
        f"{unit}/aterm-monitor.slice\n",
        encoding="utf-8",
    )
    stub, log = _systemctl_stub(tmp_path)

    done = _run(tmp_path, "--root", str(root), "--uninstall", "--apply", stub_dir=stub)

    assert done.returncode != 0
    assert "not a file this tool writes" in done.stderr
    assert not log.exists()


def test_a_missing_inventory_is_refused(tmp_path):
    root, _unit, state = _owned_fixture(tmp_path, [])
    (state / "managed-files").unlink()
    stub, log = _systemctl_stub(tmp_path)

    done = _run(tmp_path, "--root", str(root), "--uninstall", "--apply", stub_dir=stub)

    assert done.returncode != 0
    assert "inventory" in done.stderr
    assert not log.exists()


def test_a_fully_owned_manifest_is_accepted(tmp_path):
    """The guards must not refuse what this tool actually wrote."""
    root, unit, state = _owned_fixture(tmp_path, [])
    (root / "aterm-monitor.py").write_text("# runtime\n", encoding="utf-8")
    (state / "managed-files").write_text(
        f"{root}/.aterm-monitor-root\n"
        f"{root}/aterm-monitor.py\n"
        f"{unit}/aterm-monitor.service\n"
        f"{unit}/aterm-monitor.slice\n",
        encoding="utf-8",
    )

    done = _run(tmp_path, "--root", str(root), "--uninstall")

    assert done.returncode == 0, done.stderr
    assert "would remove 4 managed file(s)" in done.stdout


# ---- KT03 review: the inventory is an allowlist, not a permission to delete ----

def test_an_inventory_entry_for_a_foreign_file_inside_the_root_is_refused(tmp_path):
    """Existing inside $ROOT is not the same as written by this tool.

    The validator accepted any real file whose canonical path sat under the
    root, so an inventory naming somebody else's file inside it was deleted.
    """
    root, unit, state = _owned_fixture(tmp_path, [])
    precious = root / "precious.txt"
    precious.write_text("keep me", encoding="utf-8")
    (state / "managed-files").write_text(
        f"{precious}\n"
        f"{unit}/aterm-monitor.service\n"
        f"{unit}/aterm-monitor.slice\n",
        encoding="utf-8",
    )
    stub, log = _systemctl_stub(tmp_path)

    done = _run(tmp_path, "--root", str(root), "--uninstall", "--apply", stub_dir=stub)

    assert done.returncode != 0
    assert "not a file this tool writes" in done.stderr
    assert precious.read_text(encoding="utf-8") == "keep me"
    assert not log.exists(), "systemd was contacted before the inventory was validated"


def test_a_symlinked_ownership_marker_is_refused(tmp_path):
    """The marker is the proof of ownership; a link is somebody else's file."""
    root, unit, state = _owned_fixture(tmp_path, [])
    marker = root / ".aterm-monitor-root"
    forged = tmp_path / "forged-marker"
    forged.write_text(marker.read_text(encoding="utf-8"), encoding="utf-8")
    marker.unlink()
    marker.symlink_to(forged)
    (state / "managed-files").write_text(
        f"{unit}/aterm-monitor.service\n{unit}/aterm-monitor.slice\n",
        encoding="utf-8",
    )
    stub, log = _systemctl_stub(tmp_path)

    done = _run(tmp_path, "--root", str(root), "--uninstall", "--apply", stub_dir=stub)

    assert done.returncode != 0
    assert "marker" in done.stderr and "symlink" in done.stderr
    assert forged.is_file(), "the file the marker pointed at must survive"
    assert not log.exists()


def test_the_rendered_runtime_files_are_still_removable(tmp_path):
    """The allowlist must not refuse what the service actually runs from $ROOT."""
    root, unit, state = _owned_fixture(tmp_path, [])
    runtime = root / "aterm-monitor.py"
    runtime.write_text("# runtime\n", encoding="utf-8")
    readme = root / "README.md"
    readme.write_text("runtime notes\n", encoding="utf-8")
    (state / "managed-files").write_text(
        f"{root}/.aterm-monitor-root\n"
        f"{runtime}\n"
        f"{readme}\n"
        f"{unit}/aterm-monitor.service\n"
        f"{unit}/aterm-monitor.slice\n",
        encoding="utf-8",
    )

    done = _run(tmp_path, "--root", str(root), "--uninstall")

    assert done.returncode == 0, done.stderr
    assert "would remove 5 managed file(s)" in done.stdout


def test_a_symlinked_inventory_entry_that_resolves_to_an_owned_file_is_refused(
    tmp_path,
):
    """Resolving both sides makes every link equal to its target (KT03 review).

    The entry names a link, not the file this tool wrote. A check that compares
    realpaths accepts it; exact strings refuse it.
    """
    root, unit, state = _owned_fixture(tmp_path, [])
    owned = root / "aterm-monitor.py"
    owned.write_text("# runtime\n", encoding="utf-8")
    link = root / "alias.py"
    link.symlink_to(owned)
    (state / "managed-files").write_text(
        f"{link}\n{unit}/aterm-monitor.service\n{unit}/aterm-monitor.slice\n",
        encoding="utf-8",
    )
    stub, log = _systemctl_stub(tmp_path)

    done = _run(tmp_path, "--root", str(root), "--uninstall", "--apply", stub_dir=stub)

    assert done.returncode != 0
    assert "reached through a link" in done.stderr
    assert owned.read_text(encoding="utf-8") == "# runtime\n"
    assert not log.exists()


def test_a_root_reached_through_a_link_is_refused(tmp_path):
    """The raw path is compared with its realpath before the resolved one is used."""
    real = tmp_path / "real-root"
    real.mkdir()
    alias = tmp_path / "alias-root"
    alias.symlink_to(real)
    home = tmp_path / "home"
    home.mkdir()
    stub, log = _systemctl_stub(tmp_path)

    done = _run(tmp_path, "--root", str(alias), "--uninstall", "--apply", stub_dir=stub)

    assert done.returncode != 0
    assert "reached through a link" in done.stderr
    assert not log.exists()
