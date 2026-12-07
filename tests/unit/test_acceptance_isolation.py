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


def test_owner_telemetry_runtime_is_refused_with_private_config_and_tmux(monkeypatch, tmp_path):
    _private(monkeypatch, tmp_path)
    monkeypatch.setenv("ATERM_TELEMETRY_RUNTIME", f"/run/user/{os.getuid()}")
    assert any("telemetry runtime overlaps" in problem for problem in isolation.isolation_problems())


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


def test_a_nested_symlink_out_of_the_config_root_is_refused(monkeypatch, tmp_path):
    """acodex's guard-only repro: the root is private, its aterm child is not."""
    private = tmp_path / "private"
    synthetic_default = tmp_path / "synthetic-default"
    (synthetic_default / "aterm").mkdir(parents=True)
    private.mkdir()
    (private / "aterm").symlink_to(synthetic_default / "aterm")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(private))
    monkeypatch.setenv("TMUX_TMPDIR", str(tmp_path / "tmux"))
    (tmp_path / "tmux").mkdir()

    problems = isolation.isolation_problems()

    assert any("outside the private root" in p for p in problems), problems


def test_a_nested_symlink_file_out_of_the_config_root_is_refused(monkeypatch, tmp_path):
    """The directory can be private while one file inside it points elsewhere."""
    private = tmp_path / "private"
    elsewhere = tmp_path / "elsewhere"
    (private / "aterm").mkdir(parents=True)
    elsewhere.mkdir()
    (elsewhere / "config.json").write_text("{}", encoding="utf-8")
    (private / "aterm" / "config.json").symlink_to(elsewhere / "config.json")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(private))
    monkeypatch.setenv("TMUX_TMPDIR", str(tmp_path / "tmux"))
    (tmp_path / "tmux").mkdir()

    problems = isolation.isolation_problems()

    assert any("config.json" in p and "outside the private root" in p for p in problems), problems


def test_a_nested_symlink_out_of_the_tmux_root_is_refused(monkeypatch, tmp_path):
    """The socket directory is <TMUX_TMPDIR>/tmux-<uid>; it must stay inside."""
    private_tmux = tmp_path / "tmux"
    private_config = tmp_path / "config"
    synthetic = tmp_path / "synthetic"
    private_tmux.mkdir()
    private_config.mkdir()
    synthetic.mkdir()
    (private_tmux / f"tmux-{os.getuid()}").symlink_to(synthetic)
    monkeypatch.setenv("TMUX_TMPDIR", str(private_tmux))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(private_config))

    problems = isolation.isolation_problems()

    assert any("outside the private root" in p for p in problems), problems


def test_a_root_that_does_not_exist_is_refused(monkeypatch, tmp_path):
    """Fail closed: a root nobody can resolve is not evidence of privacy.

    A typo in XDG_CONFIG_HOME used to pass, because the check only compared the
    string with the default. It now refuses until the directory exists, which
    the documented recipe creates before it prints the variables.
    """
    missing = tmp_path / "not-created"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(missing))
    monkeypatch.setenv("TMUX_TMPDIR", str(tmp_path / "tmux"))
    (tmp_path / "tmux").mkdir()

    problems = isolation.isolation_problems()

    assert any("cannot be resolved" in p for p in problems), problems


def test_the_measurement_tools_need_no_tmux_directory(monkeypatch, tmp_path):
    """needs_tmux=False with a valid private config must not raise.

    The socket checks used to sit inside the config branch and read a name that
    only exists when tmux is required, so viewer_measure raised
    UnboundLocalError instead of answering (acodex, 2026-12-01).
    """
    private_config = tmp_path / "config"
    private_config.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(private_config))
    monkeypatch.delenv("TMUX_TMPDIR", raising=False)

    problems = isolation.isolation_problems(needs_tmux=False)

    assert problems == [], problems


def test_the_actual_socket_directory_is_the_one_checked(monkeypatch, tmp_path):
    """tmux uses tmux-<uid>, so that is the name a symlink escape must use."""
    private_tmux = tmp_path / "tmux"
    private_config = tmp_path / "config"
    synthetic = tmp_path / "synthetic"
    for directory in (private_tmux, private_config, synthetic):
        directory.mkdir()
    # A bare <uid> directory is not what tmux creates; the guard must not be
    # fooled into reporting a problem, nor into missing the real one.
    (private_tmux / str(os.getuid())).mkdir()
    monkeypatch.setenv("TMUX_TMPDIR", str(private_tmux))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(private_config))

    assert isolation.isolation_problems() == []


def test_a_config_home_that_is_an_ancestor_of_the_default_is_refused(
    monkeypatch, tmp_path
):
    """acodex, 2026-12-01: containment alone cannot see this case.

    If the root contains the default, a nested `aterm` symlink pointing at the
    owner's configuration resolves *inside* the root, so every containment
    check passes while ATerm reads the owner's setup.
    """
    _private(monkeypatch, tmp_path)
    root = tmp_path / "home"
    default = root / ".config"
    (default / "aterm").mkdir(parents=True)
    monkeypatch.setattr(isolation, "DEFAULT_CONFIG", default)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(root))

    problems = isolation.isolation_problems()

    assert any("overlaps the owner's" in problem for problem in problems), problems


def test_a_symlink_back_to_the_default_is_refused_even_when_contained(
    monkeypatch, tmp_path
):
    _private(monkeypatch, tmp_path)
    root = tmp_path / "home"
    default = root / ".config"
    (default / "aterm").mkdir(parents=True)
    monkeypatch.setattr(isolation, "DEFAULT_CONFIG", default)
    (root / "aterm").symlink_to(default / "aterm")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(root))

    problems = isolation.isolation_problems()

    assert any("overlaps the owner's" in problem for problem in problems), problems


def test_a_tmux_dir_inside_the_owner_socket_directory_is_refused(
    monkeypatch, tmp_path
):
    _private(monkeypatch, tmp_path)
    owner_socket = tmp_path / "tmux-owner" / f"tmux-{os.getuid()}"
    owner_socket.mkdir(parents=True)
    monkeypatch.setattr(isolation, "DEFAULT_TMUX", tmp_path / "tmux-owner")
    monkeypatch.setenv("TMUX_TMPDIR", str(owner_socket))

    problems = isolation.isolation_problems()

    assert any("socket directory" in problem for problem in problems), problems
