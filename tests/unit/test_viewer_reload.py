"""Reload and monitoring: external changes, watches, and the warnings they raise."""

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
