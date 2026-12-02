import os
import stat
from types import SimpleNamespace

import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

from aterm.viewer import (
    EDIT_CAP_BYTES,
    SaveConflictError,
    SaveError,
    SaveRefusedError,
    ViewerError,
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


def test_typing_reads_the_buffer_only_for_a_dirty_snapshot_after_a_pause(tmp_path, monkeypatch):
    from aterm import viewer

    tab = _viewer(tmp_path)
    now = 10.0
    monkeypatch.setattr(viewer, "time", SimpleNamespace(monotonic=lambda: now))
    get_text = tab.text
    reads = []

    def record_read():
        reads.append(now)
        return get_text()

    monkeypatch.setattr(tab, "text", record_read)
    try:
        _type(tab, "a")
        now = 11.0
        _type(tab, "b")
        now = 11.1
        _type(tab, "c")
        assert tab.is_dirty()
        assert reads == [11.0]
    finally:
        tab.destroy()


def test_undo_and_redo_to_a_save_boundary_clear_dirty_state(tmp_path):
    tab = _viewer(tmp_path)
    try:
        _type(tab, "saved revision\n")
        tab.save()
        _type(tab, "next revision\n")
        assert tab.is_dirty()

        assert tab.undo()
        assert tab.text().endswith("saved revision\n")
        assert not tab.is_dirty()

        assert tab.undo()
        assert tab.is_dirty()

        assert tab.redo()
        assert tab.text().endswith("saved revision\n")
        assert not tab.is_dirty()

        assert tab.redo()
        assert tab.is_dirty()
    finally:
        tab.destroy()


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


def _pump(milliseconds=200):
    from gi.repository import GLib

    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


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


def test_an_external_reload_clears_the_undo_history(tmp_path):
    """STB-11: after a reload, Ctrl+Z must not resurrect the pre-reload text."""
    path, tab = _editing_tab(tmp_path)
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "typed\n")
        assert tab.undo() is True  # the snapshot exists before the reload
        buffer.insert(buffer.get_end_iter(), "typed\n")

        # The path a reload takes: _apply_text replaces the buffer wholesale.
        tab._apply_text("external\n")

        assert tab.undo() is False
        assert tab.redo() is False
        assert tab.text() == "external\n"
    finally:
        tab.destroy()


def test_a_file_above_the_cap_is_not_opened(tmp_path, monkeypatch):
    import aterm.viewer as viewer

    path = tmp_path / "big.txt"
    path.write_text("x" * 64, encoding="utf-8")
    monkeypatch.setattr(viewer, "MAX_FILE_BYTES", 16)

    with pytest.raises(ViewerError) as info:
        viewer.read_text_file(str(path))

    assert "MiB limit" in str(info.value)


def test_a_file_above_the_edit_cap_opens_read_only(tmp_path, monkeypatch):
    """D-14: one constant decides where editing stops; above it, show only."""
    import aterm.viewer as viewer

    path = tmp_path / "medium.txt"
    path.write_text("x" * 64, encoding="utf-8")
    monkeypatch.setattr(viewer, "EDIT_CAP_BYTES", 16)
    tab = ViewerTab(str(path), "x" * 64)
    try:
        assert tab.is_editable() is False
        assert "Read-only" in tab.status_label.get_text()
        with pytest.raises(SaveRefusedError):
            tab.save()
    finally:
        tab.destroy()


def test_an_unavailable_watch_is_reported_persistently(tmp_path, monkeypatch):
    """QLT-53: when no watch can be placed, the viewer must say so and keep saying it."""
    from aterm import watchcap

    path = tmp_path / "notes.txt"
    path.write_text("start\n", encoding="utf-8")
    monkeypatch.setattr(
        watchcap, "can_watch", lambda directory: (False, watchcap.QUOTA_MESSAGE)
    )

    tab = ViewerTab(str(path), "start\n")
    try:
        assert tab.watch_warning.get_visible() is True
        assert "file-watch limit" in tab.watch_warning.get_text()
        assert "max_user_watches" in tab.watch_warning.get_text()
        # Nothing else changes: the file still opens and edits still work.
        assert tab.text() == "start\n"
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "more\n")
        assert tab.is_dirty() is True
        assert tab.watch_warning.get_visible() is True
    finally:
        tab.destroy()


def test_a_discard_reload_also_clears_redo(tmp_path):
    path, tab = _editing_tab(tmp_path)
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "typed\n")
        tab.undo()  # leaves something on the redo stack

        tab._apply_text("external\n")

        assert tab.redo() is False
    finally:
        tab.destroy()
def test_the_warning_survives_a_save_and_clears_when_a_watch_is_possible(
    tmp_path, monkeypatch
):
    from aterm import watchcap

    path = tmp_path / "notes.txt"
    path.write_text("start\n", encoding="utf-8")
    state = {"ok": False}
    monkeypatch.setattr(
        watchcap,
        "can_watch",
        lambda directory: (True, None) if state["ok"] else (False, watchcap.QUOTA_MESSAGE),
    )
    tab = ViewerTab(str(path), "start\n")
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "more\n")
        tab.save()
        assert tab.watch_warning.get_visible() is True, "a save does not free watches"

        state["ok"] = True
        tab._restart_monitor()

        assert tab.watch_warning.get_visible() is False
    finally:
        tab.destroy()


def test_the_capability_check_leaves_no_watch_behind(tmp_path):
    """QLT-53: the probe must not consume the very resource it is measuring."""
    from aterm import watchcap

    before = len(os.listdir("/proc/self/fd"))
    for _ in range(20):
        ok, _message = watchcap.can_watch(str(tmp_path))
        assert ok is True
    after = len(os.listdir("/proc/self/fd"))

    assert after <= before + 1, "the check leaked descriptors"



def test_the_edit_cap_cannot_exceed_the_open_cap():
    import aterm.viewer as viewer

    assert viewer.EDIT_CAP_BYTES <= viewer.MAX_FILE_BYTES


class _FakeStream:
    """A GInputStream that returns short reads, as a FUSE mount may."""

    def __init__(self, chunks):
        self._chunks = list(chunks)
        self.closed = False

    def read_bytes_async(self, count, priority, cancellable, callback):
        payload = self._chunks.pop(0) if self._chunks else b""
        stream = self

        class _Bytes:
            def __init__(self, data):
                self._data = data

            def get_data(self):
                return self._data

        class _Result:
            def __init__(self, wrapped):
                self._wrapped = wrapped

            def result(self):
                return self._wrapped

        callback(stream, _Result(_Bytes(payload)))

    def read_bytes_finish(self, result):
        return result.result()

    def close(self, cancellable=None):
        self.closed = True


def test_a_short_read_stream_is_accumulated_until_eof(tmp_path):
    """GInputStream may return fewer bytes than asked; the file must be whole."""
    path = tmp_path / "notes.txt"
    body = "one two three\n" * 40
    path.write_text(body, encoding="utf-8")
    tab = ViewerTab(str(path), body)
    try:
        chunks = [body[index : index + 7].encode("utf-8") for index in range(0, len(body), 7)]
        stream = _FakeStream(chunks)
        tab._read_stream = stream
        tab._read_chunks = []
        tab._read_total = 0

        tab._request_chunk()

        assert tab.text() == body, "a short read must not truncate the file"
        assert stream.closed is True
    finally:
        tab.destroy()


def test_an_oversize_stream_is_refused_at_cap_plus_one(tmp_path):
    from aterm.viewer import MAX_FILE_BYTES

    path = tmp_path / "big.txt"
    path.write_text("x", encoding="utf-8")
    tab = ViewerTab(str(path), "x")
    try:
        tab._read_stream = _FakeStream([b"x" * (1024 * 1024)] * (MAX_FILE_BYTES // (1024 * 1024) + 4))
        tab._read_chunks = []
        tab._read_total = 0

        tab._request_chunk()

        assert "too large" in (tab.status_label.get_text() or "").lower()
    finally:
        tab.destroy()


def test_the_undo_budget_is_measured_in_bytes_not_characters(tmp_path, monkeypatch):
    """STB-06 a2: a byte budget must count encoded bytes.

    A character budget lets a multibyte file keep twice the memory it was
    promised: acodex measured 13.18 MiB of snapshots against an 8 MiB limit.
    """
    import aterm.viewer as viewer_module

    monkeypatch.setattr(viewer_module, "UNDO_BYTES_LIMIT", 4096)
    text = "ü" * 1000  # 1000 characters, 2000 bytes
    path = tmp_path / "wide.txt"
    path.write_text(text, encoding="utf-8")
    tab = ViewerTab(str(path), text)
    try:
        tab.UNDO_COALESCE_SECONDS = 0.0
        buffer = tab.text_view.get_buffer()
        for _ in range(10):
            buffer.insert(buffer.get_end_iter(), "ü" * 100)

        total = sum(len(snapshot.encode("utf-8")) for snapshot in tab._undo_stack)
        assert total <= 4096, f"{total} bytes of snapshots kept"
        assert tab._undo_stack, "one snapshot must survive the trim"
    finally:
        tab.destroy()


def test_the_edit_cap_is_one_mebibyte_on_its_own():
    """D-14 revision: editing has its own limit, no longer tied to the open cap."""
    import aterm.viewer as viewer

    assert viewer.EDIT_CAP_BYTES == 1024 * 1024
    assert viewer.EDIT_CAP_BYTES != viewer.MAX_FILE_BYTES


def test_a_file_over_the_edit_cap_is_read_only_in_every_respect(tmp_path):
    """Banner, disabled Save, and no undo snapshots above the edit cap."""
    path = tmp_path / "big.txt"
    path.write_text("x" * (1024 * 1024 + 1), encoding="utf-8")
    tab = ViewerTab(str(path), "x" * (1024 * 1024 + 1))
    try:
        assert tab.is_editable() is False
        assert "Read-only" in tab.status_label.get_text()
        assert "MiB edit limit" in tab.status_label.get_text()
        assert tab.save_button.get_sensitive() is False
        assert tab._undo_stack == [] and tab._redo_stack == []
        tab._record_snapshot()
        assert tab._undo_stack == [], "a read-only viewer must not snapshot"
        with pytest.raises(SaveRefusedError):
            tab.save()
    finally:
        tab.destroy()


def test_a_file_under_the_edit_cap_is_editable(tmp_path):
    path = tmp_path / "half.txt"
    path.write_text("y" * (512 * 1024), encoding="utf-8")
    tab = ViewerTab(str(path), "y" * (512 * 1024))
    try:
        assert tab.is_editable() is True
    finally:
        tab.destroy()


def _sized_tab(tmp_path, size, content=None):
    path = tmp_path / "big.txt"
    path.write_text(content if content is not None else "x" * size, encoding="utf-8")
    return path, ViewerTab(str(path), path.read_text(encoding="utf-8"))


def test_exactly_one_mebibyte_is_editable(tmp_path):
    """The cap is inclusive: 1 MiB edits, 1 MiB + 1 does not (D-14)."""
    from aterm.viewer import EDIT_CAP_BYTES

    path, tab = _sized_tab(tmp_path, EDIT_CAP_BYTES)
    try:
        assert tab.is_editable() is True
    finally:
        tab.destroy()


def test_a_reload_that_grows_past_the_cap_turns_the_viewer_read_only(tmp_path):
    """Editability follows the content, not the size when the file was opened."""
    tab = ViewerTab(str(tmp_path / "notes.txt"), "small")
    path = tmp_path / "notes.txt"
    path.write_text("small", encoding="utf-8")
    try:
        assert tab.is_editable() is True
        assert tab.undo() is False

        big = "x" * (2 * 1024 * 1024)
        path.write_text(big, encoding="utf-8")
        assert tab.apply_external_text(big) is True

        assert tab.is_editable() is False
        assert tab.save_button.get_sensitive() is False
        assert "Read-only" in tab.status_label.get_text()
        assert "2 MiB edit limit" not in tab.status_label.get_text()
        assert tab._undo_stack == [] and tab._redo_stack == []
    finally:
        tab.destroy()


def test_a_reload_that_shrinks_below_the_cap_restores_editing(tmp_path):
    from aterm.viewer import EDIT_CAP_BYTES

    path = tmp_path / "notes.txt"
    big = "x" * (2 * 1024 * 1024)
    path.write_text(big, encoding="utf-8")
    tab = ViewerTab(str(path), big)
    try:
        assert tab.is_editable() is False
        assert "Read-only" in tab.status_label.get_text()

        small = "y" * (EDIT_CAP_BYTES // 2)
        path.write_text(small, encoding="utf-8")
        assert tab.apply_external_text(small) is True

        assert tab.is_editable() is True
        assert tab.status_label.get_visible() is False
    finally:
        tab.destroy()


def test_a_show_all_does_not_bring_back_the_toolbar_of_a_read_only_viewer(tmp_path):
    """The same GTK trap as the reattach button: show_all() re-shows children.

    A read-only viewer hides its toolbar; anything that calls show_all() on the
    widget tree afterwards - the workspace, a test, a future container - would
    put Save back on screen for a buffer that refuses to save.
    """
    path = tmp_path / "big.txt"
    text = "x" * (EDIT_CAP_BYTES + 10)
    path.write_text(text, encoding="utf-8")
    tab = ViewerTab(str(path), text)
    try:
        assert tab.is_editable() is False
        assert tab.toolbar.get_visible() is False

        tab.widget.show_all()

        assert tab.toolbar.get_visible() is False, "Save reappeared on a read-only viewer"
        assert tab.save_button.get_visible() is False
        assert tab.save_button.get_mapped() is False
    finally:
        tab.destroy()


def test_a_show_all_keeps_the_toolbar_of_an_editable_viewer(tmp_path):
    path = tmp_path / "small.txt"
    path.write_text("hello\n", encoding="utf-8")
    tab = ViewerTab(str(path), "hello\n")
    window = Gtk.Window()
    try:
        window.add(tab.widget)
        window.show_all()
        _pump(200)

        assert tab.toolbar.get_visible() is True
        # Visibility alone is not enough: no-show-all stops show_all() from
        # descending into the toolbar, so the button has to be shown and
        # mapped in its own right (PR 51 audit).
        assert tab.save_button.get_visible() is True
        assert tab.save_button.get_mapped() is True
    finally:
        window.destroy()
        tab.destroy()


def test_the_read_only_banner_survives_a_reload_that_stays_above_the_cap(tmp_path):
    """A reload resets the status line; the banner has to be re-applied (D-14)."""
    path = tmp_path / "big.txt"
    big = "x" * (2 * 1024 * 1024)
    path.write_text(big, encoding="utf-8")
    tab = ViewerTab(str(path), big)
    try:
        assert "Read-only" in tab.status_label.get_text()

        still_big = "y" * (3 * 1024 * 1024)
        path.write_text(still_big, encoding="utf-8")
        assert tab.apply_external_text(still_big) is True

        assert tab.is_editable() is False
        assert tab.status_label.get_visible() is True
        assert "Read-only" in tab.status_label.get_text()
        assert "3,145,728 bytes" in tab.status_label.get_text()
    finally:
        tab.destroy()


def test_a_shrunk_reload_banner_is_not_resurrected_by_show_all(tmp_path, monkeypatch):
    """#51: a stale banner came back after show_all(); the label owns visibility."""
    import aterm.viewer as viewer

    path = tmp_path / "medium.txt"
    path.write_text("x" * 64, encoding="utf-8")
    monkeypatch.setattr(viewer, "EDIT_CAP_BYTES", 16)
    tab = ViewerTab(str(path), "x" * 64)
    try:
        assert tab.status_label.get_visible() is True
        assert "edit limit" in tab.status_label.get_text()

        # The file shrinks under the viewer and is reloaded: it fits now.
        path.write_text("small\n", encoding="utf-8")
        tab.reload()
        # The reload is asynchronous: let its result be applied.
        from gi.repository import GLib

        loop = GLib.MainLoop()
        GLib.timeout_add(400, loop.quit)
        loop.run()

        assert tab.status_label.get_visible() is False
        assert tab.is_editable() is True

        tab.widget.show_all()

        assert tab.status_label.get_visible() is False, (
            "show_all() must not resurrect the stale edit-limit banner"
        )
        assert tab.save_button.get_visible() is True
    finally:
        tab.destroy()
