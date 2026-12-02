"""Persistence hygiene: symlinks, umask and a tightened config directory (ARC-05)."""

from __future__ import annotations

import stat

import pytest

from aterm import atomicfile
from aterm.atomicfile import new_file_mode, write_atomic
from aterm.config import load_config, save_config, secure_config_directory
from aterm.model import AppState
from aterm.sets import save_set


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


@pytest.fixture
def viewer_type():
    from aterm.viewer import Gtk, ViewerTab

    result = Gtk.init_check()
    available = result[0] if isinstance(result, tuple) else result
    if not available:
        pytest.skip("no display available")
    return ViewerTab


def test_save_as_through_a_symlink_writes_the_target(tmp_path, viewer_type):
    target = tmp_path / "real.txt"
    target.write_text("one\n", encoding="utf-8")
    link = tmp_path / "link.txt"
    link.symlink_to(target)
    other = tmp_path / "other.txt"
    other.write_text("other\n", encoding="utf-8")
    tab = viewer_type(str(other), "other\n")
    try:
        tab.save_as(str(link))
        assert link.is_symlink(), "Save As replaced the user's link"
        assert target.read_text(encoding="utf-8") == "other\n"
        assert tab.path == str(link)
    finally:
        tab.destroy()


def test_viewer_save_as_honours_the_umask(monkeypatch, tmp_path, viewer_type):
    monkeypatch.setattr(atomicfile, "UMASK", 0o077)

    assert new_file_mode() == 0o600
    source = tmp_path / "existing.txt"
    source.write_text("content\n", encoding="utf-8")
    target = tmp_path / "new.txt"
    tab = viewer_type(str(source), "content\n")
    try:
        tab.save_as(str(target))
        assert stat.S_IMODE(target.stat().st_mode) == 0o600
    finally:
        tab.destroy()


def test_new_file_mode_with_a_permissive_umask(monkeypatch):
    monkeypatch.setattr(atomicfile, "UMASK", 0o022)

    assert new_file_mode() == 0o644


def test_an_existing_world_readable_config_directory_is_tightened(tmp_path):
    directory = tmp_path / "aterm"
    directory.mkdir()
    directory.chmod(0o755)
    save_config(directory / "config.json", AppState())

    secure_config_directory(directory)

    assert stat.S_IMODE(directory.stat().st_mode) == 0o700


def test_reading_an_imported_config_leaves_its_parent_permissions_alone(tmp_path):
    directory = tmp_path / "import"
    directory.mkdir()
    directory.chmod(0o755)
    config = directory / "config.json"
    save_config(config, AppState())

    load_config(config)

    assert stat.S_IMODE(directory.stat().st_mode) == 0o755


def test_saving_config_replaces_the_named_entry(tmp_path):
    target = tmp_path / "other.json"
    target.write_text('{"version": 3, "groups": []}', encoding="utf-8")
    original = target.read_bytes()
    config = tmp_path / "config.json"
    config.symlink_to(target)

    save_config(config, AppState())

    assert not config.is_symlink()
    assert target.read_bytes() == original


def test_saving_layout_replaces_the_named_entry(tmp_path):
    config = tmp_path / "config.json"
    state = AppState()
    saved = save_set(config, "Work", state)
    target = tmp_path / "external-layout.json"
    original = saved.path.read_bytes()
    saved.path.rename(target)
    saved.path.symlink_to(target)

    assert save_set(config, "Work", state).id == saved.id
    assert not saved.path.is_symlink()
    assert target.read_bytes() == original
