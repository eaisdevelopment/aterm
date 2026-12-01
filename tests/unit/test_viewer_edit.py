import os
import stat

import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

from aterm.viewer import (
    SaveConflictError,
    SaveError,
    SaveRefusedError,
    ViewerTab,
)


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _viewer(tmp_path, text="one\ntwo\n", name="file.txt"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return ViewerTab(str(path), text)


def _type(tab, addition="three\n"):
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), addition)


def test_a_loaded_viewer_is_editable(tmp_path):
    tab = _viewer(tmp_path)
    assert tab.is_editable() is True
    assert tab.is_dirty() is False


def test_typing_marks_the_buffer_dirty(tmp_path):
    tab = _viewer(tmp_path)
    _type(tab)
    assert tab.is_dirty() is True


def test_save_writes_the_buffer_and_clears_the_dirty_state(tmp_path):
    tab = _viewer(tmp_path)
    _type(tab)

    tab.save()

    assert (tmp_path / "file.txt").read_text(encoding="utf-8") == "one\ntwo\nthree\n"
    assert tab.is_dirty() is False


def test_save_preserves_permission_bits_and_leaves_no_temporary_file(tmp_path):
    tab = _viewer(tmp_path)
    target = tmp_path / "file.txt"
    os.chmod(target, 0o640)
    _type(tab)

    tab.save()

    assert stat.S_IMODE(target.stat().st_mode) == 0o640
    assert sorted(p.name for p in tmp_path.iterdir()) == ["file.txt"]


def test_saving_unchanged_content_does_not_write(tmp_path, monkeypatch):
    tab = _viewer(tmp_path)
    calls = []
    monkeypatch.setattr(os, "replace", lambda *a, **k: calls.append(a))

    tab.save()

    assert calls == []
    assert tab.is_dirty() is False


def test_an_external_change_while_editing_blocks_a_plain_save(tmp_path):
    tab = _viewer(tmp_path)
    _type(tab)
    (tmp_path / "file.txt").write_text("changed by someone else\n", encoding="utf-8")

    with pytest.raises(SaveConflictError):
        tab.save()

    assert tab.is_dirty() is True
    assert (tmp_path / "file.txt").read_text(encoding="utf-8") == "changed by someone else\n"


def test_forcing_a_save_overwrites_the_external_change(tmp_path):
    tab = _viewer(tmp_path)
    _type(tab)
    (tmp_path / "file.txt").write_text("changed by someone else\n", encoding="utf-8")

    tab.save(force=True)

    assert (tmp_path / "file.txt").read_text(encoding="utf-8") == "one\ntwo\nthree\n"
    assert tab.is_dirty() is False


def test_a_viewer_that_could_not_decode_stays_read_only_and_refuses_to_save(tmp_path):
    path = tmp_path / "blob.bin"
    path.write_bytes(b"a\x00b")
    tab = ViewerTab(str(path), None, status="unsupported binary file")
    assert tab.is_editable() is False

    with pytest.raises(SaveRefusedError):
        tab.save()

    assert path.read_bytes() == b"a\x00b"


def test_a_failed_save_keeps_the_edits_and_reports_the_error(tmp_path, monkeypatch):
    tab = _viewer(tmp_path)
    _type(tab)

    def boom(*args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", boom)

    with pytest.raises(SaveError):
        tab.save()

    assert tab.is_dirty() is True
    assert (tmp_path / "file.txt").read_text(encoding="utf-8") == "one\ntwo\n"


def test_save_as_writes_a_new_file_and_the_tab_follows_it(tmp_path):
    tab = _viewer(tmp_path)
    _type(tab)
    new_path = tmp_path / "copy.txt"

    tab.save_as(str(new_path))

    assert new_path.read_text(encoding="utf-8") == "one\ntwo\nthree\n"
    assert tab.path == os.path.abspath(str(new_path))
    assert tab.is_dirty() is False
    assert (tmp_path / "file.txt").read_text(encoding="utf-8") == "one\ntwo\n"


def test_a_cancelled_save_as_writes_nothing(tmp_path):
    tab = _viewer(tmp_path)
    _type(tab)

    tab.save_as(None)

    assert tab.is_dirty() is True
    assert sorted(p.name for p in tmp_path.iterdir()) == ["file.txt"]


def test_our_own_save_does_not_trigger_a_reload(tmp_path):
    tab = _viewer(tmp_path)
    _type(tab)
    tab.save()
    before = tab.reload_count

    tab.reload()
    from gi.repository import GLib

    loop = GLib.MainLoop()
    GLib.timeout_add(200, loop.quit)
    loop.run()

    assert tab.reload_count == before
    assert tab.text() == "one\ntwo\nthree\n"


def test_an_external_change_does_not_replace_pending_edits(tmp_path):
    tab = _viewer(tmp_path)
    _type(tab)

    tab.apply_external_text("replaced from disk\n")

    assert tab.is_dirty() is True
    assert tab.text() == "one\ntwo\nthree\n"
    assert tab.conflict_pending is True


def test_saving_a_symlinked_file_writes_through_the_link(tmp_path):
    target = tmp_path / "real.txt"
    target.write_text("one\n", encoding="utf-8")
    link = tmp_path / "link.txt"
    link.symlink_to(target)
    tab = ViewerTab(str(link), "one\n")
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), "more\n")

    tab.save()

    assert link.is_symlink(), "saving must not replace the symlink with a regular file"
    assert target.read_text(encoding="utf-8") == "one\nmore\n"


def test_saving_a_file_deleted_on_disk_refuses_instead_of_recreating_it(tmp_path):
    """Regression: a deleted file was silently recreated at its old path."""
    tab = _viewer(tmp_path)
    _type(tab)
    target = tmp_path / "file.txt"
    os.unlink(target)

    with pytest.raises(SaveError):
        tab.save()

    assert not target.exists(), "saving must not resurrect a deleted file"
    assert tab.is_dirty() is True


def test_a_read_only_file_is_not_overwritten(tmp_path):
    path = tmp_path / "locked.txt"
    path.write_text("original\n", encoding="utf-8")
    path.chmod(0o444)
    tab = ViewerTab(str(path), "original\n")
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "more\n")

        with pytest.raises(SaveRefusedError) as info:
            tab.save()

        assert "read-only" in str(info.value)
        assert path.read_text(encoding="utf-8") == "original\n"
        assert tab.is_dirty() is True
    finally:
        path.chmod(0o644)
        tab.destroy()


def test_a_hard_linked_file_is_not_replaced(tmp_path):
    """os.replace would break the link and leave the other name stale."""
    path = tmp_path / "shared.txt"
    path.write_text("shared\n", encoding="utf-8")
    other = tmp_path / "elsewhere.txt"
    os.link(path, other)
    tab = ViewerTab(str(path), "shared\n")
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "more\n")

        with pytest.raises(SaveRefusedError) as info:
            tab.save()

        assert "link" in str(info.value)
        assert os.stat(path).st_ino == os.stat(other).st_ino
        assert other.read_text(encoding="utf-8") == "shared\n"
    finally:
        tab.destroy()


def _editing_tab(tmp_path, text="start\n"):
    path = tmp_path / "notes.txt"
    path.write_text(text, encoding="utf-8")
    return path, ViewerTab(str(path), text)


def test_undo_restores_the_previous_text(tmp_path):
    path, tab = _editing_tab(tmp_path)
    try:
        # Snapshot per edit; the default coalesces a burst of typing into one.
        tab.UNDO_COALESCE_SECONDS = 0.0
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "one\n")
        buffer.insert(buffer.get_end_iter(), "two\n")

        assert tab.undo() is True

        assert "one\n" in tab.text()
        assert "two" not in tab.text()
    finally:
        tab.destroy()


def test_redo_reapplies_the_undone_edit(tmp_path):
    path, tab = _editing_tab(tmp_path)
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "one\n")
        tab.undo()

        assert tab.redo() is True

        assert "one\n" in tab.text()
    finally:
        tab.destroy()


def test_undoing_back_to_the_saved_text_clears_the_dirty_state(tmp_path):
    path, tab = _editing_tab(tmp_path)
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "one\n")
        assert tab.is_dirty() is True

        tab.undo()

        assert tab.text() == "start\n"
        assert tab.is_dirty() is False
    finally:
        tab.destroy()


def test_the_undo_stack_is_bounded(tmp_path):
    path, tab = _editing_tab(tmp_path)
    try:
        tab.UNDO_COALESCE_SECONDS = 0.0
        buffer = tab.text_view.get_buffer()
        for index in range(ViewerTab.UNDO_LIMIT + 20):
            buffer.insert(buffer.get_end_iter(), str(index % 10))

        assert len(tab._undo_stack) == ViewerTab.UNDO_LIMIT
    finally:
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
