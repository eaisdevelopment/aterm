"""Persistence hygiene: symlinks, umask and a tightened config directory (ARC-05)."""

from __future__ import annotations

import os
import stat

import pytest

from aterm import atomicfile
from aterm.atomicfile import new_file_mode, write_atomic
from aterm.config import load_config, save_config
from aterm.model import AppState


def test_the_shared_primitive_does_not_follow_a_symlink(tmp_path):
    """A planted link must not redirect a config or layout write (CWE-59)."""
    target = tmp_path / "real.json"
    target.write_text("one", encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(target)

    write_atomic(link, b"two")

    assert not link.is_symlink(), "the entry is replaced, not followed"
    assert link.read_text(encoding="utf-8") == "two"
    assert target.read_text(encoding="utf-8") == "one"


def test_save_as_through_a_symlink_writes_the_target(tmp_path):
    """The viewer, which names the file explicitly, does follow the link."""
    from aterm.viewer import ViewerTab

    target = tmp_path / "real.txt"
    target.write_text("one\n", encoding="utf-8")
    link = tmp_path / "link.txt"
    link.symlink_to(target)
    other = tmp_path / "other.txt"
    other.write_text("other\n", encoding="utf-8")
    tab = ViewerTab(str(other), "other\n")
    try:
        tab.save_as(str(link))
        assert link.is_symlink(), "Save As replaced the user's link"
        assert target.read_text(encoding="utf-8") == "other\n"
    finally:
        tab.destroy()


def test_a_new_file_honours_the_umask(monkeypatch, tmp_path):
    monkeypatch.setattr(atomicfile, "UMASK", 0o077)

    assert new_file_mode() == 0o600
    path = tmp_path / "new.txt"
    write_atomic(path, b"x", mode=new_file_mode())
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_new_file_mode_with_a_permissive_umask(monkeypatch):
    monkeypatch.setattr(atomicfile, "UMASK", 0o022)

    assert new_file_mode() == 0o644


def test_an_existing_world_readable_config_directory_is_tightened(tmp_path):
    directory = tmp_path / "aterm"
    directory.mkdir()
    directory.chmod(0o755)
    save_config(directory / "config.json", AppState())

    load_config(directory / "config.json")

    assert stat.S_IMODE(directory.stat().st_mode) == 0o700


def test_a_tightened_directory_is_left_alone(tmp_path):
    directory = tmp_path / "aterm"
    directory.mkdir(mode=0o700)
    save_config(directory / "config.json", AppState())

    load_config(directory / "config.json")

    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
