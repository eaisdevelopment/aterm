"""A hand-run acceptance script must refuse the owner's setup (QLT-test-isolation)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ACCEPTANCE = Path(__file__).resolve().parents[1] / "acceptance"
if str(ACCEPTANCE) not in sys.path:
    sys.path.insert(0, str(ACCEPTANCE))

import isolation  # noqa: E402


def _private(monkeypatch, tmp_path):
    tmux = tmp_path / "tmux"
    config = tmp_path / "config"
    tmux.mkdir()
    config.mkdir()
    monkeypatch.setenv("TMUX_TMPDIR", str(tmux))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    monkeypatch.delenv("TMUX", raising=False)


def test_a_private_root_is_accepted(monkeypatch, tmp_path):
    _private(monkeypatch, tmp_path)

    assert isolation.isolation_problems() == []
    isolation.require_isolated_environment("script.py")


def test_an_unset_tmux_dir_is_refused(monkeypatch, tmp_path):
    _private(monkeypatch, tmp_path)
    monkeypatch.delenv("TMUX_TMPDIR")

    with pytest.raises(SystemExit) as info:
        isolation.require_isolated_environment("script.py")

    assert info.value.code == 2


def test_the_default_tmux_dir_is_refused(monkeypatch):
    monkeypatch.setenv("TMUX_TMPDIR", "/tmp")
    monkeypatch.setenv("XDG_CONFIG_HOME", "/tmp/private-config")
    monkeypatch.delenv("TMUX", raising=False)

    problems = isolation.isolation_problems()

    assert any("tmux's default" in problem for problem in problems)


def test_the_default_config_home_is_refused(monkeypatch, tmp_path):
    _private(monkeypatch, tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(Path.home() / ".config"))

    problems = isolation.isolation_problems()

    assert any("default" in problem for problem in problems)


def test_an_inherited_tmux_socket_is_refused(monkeypatch, tmp_path):
    _private(monkeypatch, tmp_path)
    monkeypatch.setenv("TMUX", "/tmp/tmux-1000/default,123,0")

    problems = isolation.isolation_problems()

    assert any("TMUX is set" in problem for problem in problems)


def test_every_script_that_starts_the_app_is_guarded():
    """The guard is only useful if the entry points actually call it."""
    for name in ("gui_launcher.py", "window_probe.py", "viewer_measure.py"):
        text = (ACCEPTANCE / name).read_text(encoding="utf-8")
        assert "require_isolated_environment" in text, name
        # And it must be reached before anything imports ATerm or spawns a
        # process, otherwise the guard is decoration.
        guard = text.index("require_isolated_environment(")
        for later in ("from aterm", "import aterm", "subprocess."):
            first = text.find(later)
            if first != -1:
                assert guard < first, f"{name}: the guard comes after {later}"
