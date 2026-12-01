"""Persistence hygiene: symlinks, umask and a tightened config directory (ARC-05)."""

from __future__ import annotations

import os
import stat

import pytest

from aterm import atomicfile
from aterm.atomicfile import new_file_mode, write_atomic
from aterm.config import load_config, save_config
from aterm.model import AppState


def test_writing_through_a_symlink_keeps_the_link(tmp_path):
    target = tmp_path / "real.json"
    target.write_text("one", encoding="utf-8")
    link = tmp_path / "link.json"
    link.symlink_to(target)

    write_atomic(link, b"two")

    assert link.is_symlink(), "the link was replaced by a regular file"
    assert target.read_text(encoding="utf-8") == "two"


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
