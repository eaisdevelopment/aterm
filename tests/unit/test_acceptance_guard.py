"""The acceptance scripts must refuse an unisolated environment (QLT acceptance guard).

An unisolated run on 2026-12-01 killed the owner's real aterm tmux server. The
guard turns that class of mistake into a refusal with exit status 2.
"""

from __future__ import annotations

import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
GUARD = ROOT / "tests" / "acceptance" / "_guard.py"

spec = importlib.util.spec_from_file_location("acceptance_guard", GUARD)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


@pytest.mark.parametrize(
    "value",
    [None, "", "/tmp", "/tmp/", str(pathlib.Path.home() / ".config")],
)
def test_a_shared_or_missing_directory_is_a_problem(value):
    assert guard.problem("TMUX_TMPDIR", value) is not None


@pytest.mark.parametrize("value", ["/tmp/aterm-accept/tmux", "/var/tmp/private"])
def test_a_private_directory_is_accepted(value):
    assert guard.problem("TMUX_TMPDIR", value) is None


def test_both_variables_are_required(monkeypatch):
    monkeypatch.delenv("TMUX_TMPDIR", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)

    with pytest.raises(SystemExit) as exit_info:
        guard.require_isolated_environment("probe.py")

    assert exit_info.value.code == 2


def test_a_private_environment_passes(monkeypatch, tmp_path):
    monkeypatch.setenv("TMUX_TMPDIR", str(tmp_path / "tmux"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))

    assert guard.require_isolated_environment("probe.py") is None


@pytest.mark.parametrize(
    "name", ["gui_launcher.py", "window_probe.py", "viewer_measure.py"]
)
def test_every_script_that_starts_the_app_calls_the_guard(name):
    source = (ROOT / "tests" / "acceptance" / name).read_text(encoding="utf-8")
    assert "require_isolated_environment" in source, name
