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


def _run(tmp_path, *args):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_STATE_HOME": str(home / ".local" / "state"),
        "PATH": "/usr/bin:/bin",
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
