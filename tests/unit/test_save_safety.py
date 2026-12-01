"""Save safety: what File Info reports and what a save refuses (STB-12)."""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import Gtk

from aterm import filepaths
from aterm.viewer import SaveError, SaveRefusedError, ViewerTab


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _info(**overrides):
    values = dict(
        absolute="/tmp/notes.txt",
        relative="notes.txt",
        size=12,
        modified=1_700_000_000.0,
        mode=0o100644,
        editable=True,
        is_link=False,
        writable=True,
        hard_links=1,
    )
    values.update(overrides)
    return filepaths.format_info(**values)


def test_file_info_says_read_only_on_disk():
    body = _info(writable=False, mode=0o100444)

    assert "read-only on disk" in body
    assert "read-write" not in body


def test_file_info_reports_the_hard_link_count():
    assert "Hard links: 3" in _info(hard_links=3)
    assert "Hard links: 1" in _info()


def test_a_file_owned_by_another_user_is_refused(tmp_path, monkeypatch):
    path = tmp_path / "notes.txt"
    path.write_text("original\n", encoding="utf-8")
    tab = ViewerTab(str(path), "original\n")
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "edit\n")
        monkeypatch.setattr(os, "geteuid", lambda: os.stat(path).st_uid + 1)

        with pytest.raises(SaveRefusedError) as info:
            tab.save()

        assert "owner" in str(info.value).lower()
        assert path.read_text(encoding="utf-8") == "original\n"
    finally:
        tab.destroy()


def test_a_save_into_an_unwritable_directory_names_the_directory(tmp_path):
    directory = tmp_path / "locked"
    directory.mkdir()
    path = directory / "notes.txt"
    path.write_text("original\n", encoding="utf-8")
    tab = ViewerTab(str(path), "original\n")
    directory.chmod(0o500)
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "edit\n")

        with pytest.raises(SaveError) as info:
            tab.save()

        assert str(directory) in str(info.value)
    finally:
        directory.chmod(0o700)
        tab.destroy()


def test_a_full_disk_is_reported_as_no_space_not_as_an_unwritable_directory(
    tmp_path, monkeypatch
):
    """ENOSPC means the device is full, not that the directory forbids writes."""
    import errno

    from aterm import viewer as viewer_module

    path = tmp_path / "notes.txt"
    path.write_text("start\n", encoding="utf-8")
    tab = ViewerTab(str(path), "start\n")
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "more\n")

        def full_device(target, text, mode):
            raise OSError(errno.ENOSPC, "No space left on device")

        monkeypatch.setattr(viewer_module, "write_text_atomic", full_device)

        with pytest.raises(SaveError) as info:
            tab.save()

        message = str(info.value)
        assert "no space left" in message.lower()
        assert "not writable" not in message
    finally:
        tab.destroy()


def test_an_unwritable_directory_still_says_so(tmp_path, monkeypatch):
    import errno

    from aterm import viewer as viewer_module

    path = tmp_path / "notes.txt"
    path.write_text("start\n", encoding="utf-8")
    tab = ViewerTab(str(path), "start\n")
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "more\n")

        def refused(target, text, mode):
            raise OSError(errno.EACCES, "Permission denied")

        monkeypatch.setattr(viewer_module, "write_text_atomic", refused)

        with pytest.raises(SaveError) as info:
            tab.save()

        assert "not writable" in str(info.value)
    finally:
        tab.destroy()


def test_a_file_that_is_read_only_on_disk_says_so_on_its_tab(tmp_path):
    """STB-12: the viewer must not look editable when the file is not."""
    path = tmp_path / "locked.txt"
    path.write_text("locked\n", encoding="utf-8")
    path.chmod(0o444)
    tab = ViewerTab(str(path), "locked\n")
    try:
        assert tab.warning_text() == (
            "This file is read-only on disk; Save is disabled. Use Save As."
        )
        assert tab.warning_visible() is True
        assert tab.save_button.get_sensitive() is False
    finally:
        path.chmod(0o644)
        tab.destroy()


def test_a_writable_file_has_no_warning(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("hello\n", encoding="utf-8")
    tab = ViewerTab(str(path), "hello\n")
    try:
        assert tab.warning_visible() is False
    finally:
        tab.destroy()


def test_save_as_from_a_read_only_file_enables_save_for_the_new_path(tmp_path):
    path = tmp_path / "locked.txt"
    destination = tmp_path / "draft.txt"
    path.write_text("locked\n", encoding="utf-8")
    path.chmod(0o444)
    tab = ViewerTab(str(path), "locked\n")
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "first\n")
        assert not tab.save_button.get_sensitive()

        tab.save_as(str(destination))
        buffer.insert(buffer.get_end_iter(), "second\n")
        assert not tab.warning_visible()
        assert tab.save_button.get_sensitive()
        tab.save()
        assert destination.read_text(encoding="utf-8") == "locked\nfirst\nsecond\n"
        assert path.read_text(encoding="utf-8") == "locked\n"
    finally:
        tab.destroy()
