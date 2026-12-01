"""Nothing in this suite may see the owner's tmux server or config.

On 2026-12-01 the owner lost a tmux server that had been running for days,
with every session in it. The incident report could not name the killer, but
it named the class: a test process that inherits `TMUX_TMPDIR` unset reaches
`/tmp/tmux-<uid>/aterm`, which is the real server. These tests fail the suite
when that is possible, instead of trusting the fixture that is supposed to
prevent it.
"""

from __future__ import annotations

import os
import pathlib

import pytest


def test_the_session_is_isolated_before_any_test_runs():
    root = os.environ.get("ATERM_TEST_ISOLATED")
    assert root, "tests/conftest.py did not isolate this session"
    assert pathlib.Path(root).is_dir()


def test_tmux_tmpdir_is_set_and_private():
    root = os.environ["ATERM_TEST_ISOLATED"]
    tmux_dir = os.environ.get("TMUX_TMPDIR")
    assert tmux_dir, "TMUX_TMPDIR is unset: a tmux call would reach the owner's server"
    assert os.path.realpath(tmux_dir).startswith(os.path.realpath(root)), tmux_dir
    assert pathlib.Path(tmux_dir).is_dir()


def test_xdg_config_home_never_points_at_the_owner_config():
    root = os.environ["ATERM_TEST_ISOLATED"]
    config = os.environ.get("XDG_CONFIG_HOME")
    assert config, "XDG_CONFIG_HOME is unset"
    owner = pathlib.Path.home() / ".config"
    assert os.path.realpath(config) != os.path.realpath(owner), config
    assert os.path.realpath(config).startswith(os.path.realpath(root)), config


def test_an_inherited_tmux_socket_is_dropped():
    """TMUX outranks TMUX_TMPDIR and would name a server directly."""
    assert "TMUX" not in os.environ


def test_the_unit_fixture_also_stays_under_the_session_root(isolated_env):
    """A per-test socket must still be one the session cleanup owns."""
    config_home, tmux_dir = isolated_env
    root = os.environ["ATERM_TEST_ISOLATED"]
    assert str(tmux_dir).startswith(root), tmux_dir
    assert str(config_home).startswith(root), config_home
