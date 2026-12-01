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
        # The check must come before ATerm is imported: importing it is what
        # reads the environment (acodex review of #55).
        assert text.index("require_isolated_environment(") < text.index("from aterm"), name


def test_tmux_default_is_tmp_even_when_tmpdir_points_elsewhere(monkeypatch, tmp_path):
    """acodex's probe: an inherited TMPDIR must not hide tmux's real default.

    The module read tempfile.gettempdir() at import, so a shell with TMPDIR set
    decided what counted as the default, and TMUX_TMPDIR=/tmp then passed the
    guard while tmux used /tmp and the owner's socket. Reloading the module
    with TMPDIR changed reproduces exactly that import.
    """
    import importlib
    import tempfile

    (tmp_path / "elsewhere").mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp_path / "elsewhere"))
    monkeypatch.setenv("TMUX_TMPDIR", "/tmp")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("TMUX", raising=False)
    previous = tempfile.tempdir
    tempfile.tempdir = None
    try:
        importlib.reload(isolation)
        problems = isolation.isolation_problems()
    finally:
        tempfile.tempdir = previous
        monkeypatch.undo()
        importlib.reload(isolation)

    assert any("tmux's default" in problem for problem in problems), problems


def test_a_relative_config_home_is_refused(monkeypatch, tmp_path):
    """ATerm ignores a relative value and falls back to ~/.config."""
    _private(monkeypatch, tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative/config")

    problems = isolation.isolation_problems()

    assert any("absolute" in problem for problem in problems), problems


def test_a_relative_tmux_dir_is_refused(monkeypatch, tmp_path):
    _private(monkeypatch, tmp_path)
    monkeypatch.setenv("TMUX_TMPDIR", "relative/tmux")

    problems = isolation.isolation_problems()

    assert any("absolute" in problem for problem in problems), problems


def test_paths_that_alias_the_defaults_are_refused(monkeypatch, tmp_path):
    """Resolution, not string equality: /tmp/, /tmp/. and a link all reach /tmp."""
    link = tmp_path / "link-to-tmp"
    link.symlink_to("/tmp")
    nested = tmp_path / "nested"
    nested.symlink_to(link)

    for value in ("/tmp/", "/tmp/.", str(link), str(nested)):
        monkeypatch.setenv("TMUX_TMPDIR", value)
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
        monkeypatch.delenv("TMUX", raising=False)

        problems = isolation.isolation_problems()

        assert any("tmux's default" in problem for problem in problems), (value, problems)


def test_a_link_to_the_owner_config_home_is_refused(monkeypatch, tmp_path):
    link = tmp_path / "link-to-config"
    link.symlink_to(Path.home() / ".config")
    _private(monkeypatch, tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(link))

    problems = isolation.isolation_problems()

    assert any("the default" in problem for problem in problems), problems
