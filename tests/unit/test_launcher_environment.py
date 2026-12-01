"""The launcher must not leak ATerm's PYTHONPATH, and must not eat arguments.

SEC-12. The launcher used to put the repository on PYTHONPATH and export it, so
every tmux server ATerm started carried that variable into each project's
shell. It now puts the repository on sys.path for its own process only.

These tests drive the real ``bin/aterm`` - copied into a temporary tree so its
``HERE`` points there - against a stub ``aterm`` package that records what it
received. Testing tmux's environment directly would only prove that tmux
inherits what it is given, which is true on any code, so it would pass on the
code this item exists to change.
"""

from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess

import pytest

SOURCE = pathlib.Path(__file__).resolve().parents[2]

STUB = '''"""Stands in for the real package: records what the launcher handed over."""

import json
import os


def main(argv=None):
    with open(os.environ["PROBE_OUT"], "w", encoding="utf-8") as handle:
        json.dump(
            {
                "pythonpath": os.environ.get("PYTHONPATH"),
                "argv": list(argv or []),
            },
            handle,
        )
    return 0
'''


def _launcher_tree(tmp_path):
    """A copy of bin/aterm whose HERE is tmp_path, plus a stub aterm package."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    launcher = bin_dir / "aterm"
    shutil.copy2(SOURCE / "bin" / "aterm", launcher)
    launcher.chmod(0o755)
    package = tmp_path / "aterm"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "__main__.py").write_text(STUB, encoding="utf-8")
    return launcher


def _run(launcher, tmp_path, args, pythonpath):
    out = tmp_path / "probe.json"
    env = {
        "PATH": "/usr/bin:/bin",
        "PROBE_OUT": str(out),
    }
    if pythonpath is not None:
        env["PYTHONPATH"] = pythonpath
    completed = subprocess.run(
        [str(launcher), *args],
        capture_output=True,
        text=True,
        cwd=str(tmp_path),
        env=env,
        timeout=20,
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(out.read_text(encoding="utf-8"))


def test_the_launcher_does_not_export_pythonpath():
    text = (SOURCE / "bin" / "aterm").read_text(encoding="utf-8")
    assert "export PYTHONPATH" not in text
    assert "PYTHONPATH=" not in text


def test_the_launcher_leaves_the_callers_pythonpath_alone(tmp_path):
    launcher = _launcher_tree(tmp_path)

    seen = _run(launcher, tmp_path, [], "/caller/sentinel")

    assert seen["pythonpath"] == "/caller/sentinel", (
        "the launcher must not add its own directory to PYTHONPATH"
    )


def test_an_unset_pythonpath_stays_unset(tmp_path):
    launcher = _launcher_tree(tmp_path)

    seen = _run(launcher, tmp_path, [], None)

    assert seen["pythonpath"] is None


def test_the_launcher_passes_a_program_name_and_no_arguments_are_swallowed(tmp_path):
    launcher = _launcher_tree(tmp_path)

    seen = _run(launcher, tmp_path, ["--flag", "value"], None)

    argv = seen["argv"]
    assert argv[0] == "aterm", f"argv[0] must be the program name, got {argv!r}"
    assert argv[1:] == ["--flag", "value"], (
        f"every user argument must survive, got {argv!r}"
    )
