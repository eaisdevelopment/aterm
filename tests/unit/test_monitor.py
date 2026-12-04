import os
import time
from concurrent.futures import Future
from types import SimpleNamespace

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")

import pytest

from monitor_probe import REASON, host_delivers_monitor_events
from gi.repository import Gdk, Gio, GLib, Gtk
from display_marker import needs_display

from tests.waiting import iterate_gtk, wait_until

from aterm import viewer
from aterm.viewer import (
    Debouncer,
    ViewerError,
    ViewerTab,
    classify_monitor_event,
    decode_text,
    read_text_file,
    read_text_snapshot,
)


def _pump(milliseconds=300):
    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


def test_decode_text_accepts_utf8():
    assert decode_text("héllo".encode("utf-8")) == "héllo"


@pytest.mark.parametrize("data", [b"a\x00b", b"\xff\xfe"])
def test_decode_text_rejects_binary_or_invalid_utf8(data):
    with pytest.raises(ViewerError):
        decode_text(data)


def test_read_text_file_reports_missing_and_directories(tmp_path):
    with pytest.raises(ViewerError):
        read_text_file(str(tmp_path / "missing.txt"))
    directory = tmp_path / "dir"
    directory.mkdir()
    with pytest.raises(ViewerError):
        read_text_file(str(directory))


@pytest.mark.parametrize(
    "event,file_name,other_name,expected",
    [
        ("changed", "open.txt", None, "reload"),
        ("changes-done-hint", "open.txt", None, "reload"),
        ("created", "open.txt", None, "reload"),
        ("renamed", None, "open.txt", "reload"),
        ("moved-in", None, "open.txt", "reload"),
        ("deleted", "open.txt", None, "lost"),
        ("moved-out", "open.txt", None, "lost"),
        ("renamed", "open.txt", "other.txt", "lost"),
        ("deleted", "temp.txt", None, None),
        ("changed", "other.txt", None, None),
    ],
)
def test_classify_monitor_event(event, file_name, other_name, expected):
    base = "/tmp/project"
    file_path = os.path.join(base, file_name) if file_name else None
    other_path = os.path.join(base, other_name) if other_name else None
    assert (
        classify_monitor_event(
            os.path.join(base, "open.txt"), file_path, other_path, event
        )
        == expected
    )


def test_debouncer_collapses_a_burst():
    calls = []
    debouncer = Debouncer(40, lambda: calls.append(1))
    debouncer.trigger()
    debouncer.trigger()
    debouncer.trigger()
    _pump(200)
    assert calls == [1]


def test_debouncer_cancel_prevents_the_call():
    calls = []
    debouncer = Debouncer(40, lambda: calls.append(1))
    debouncer.trigger()
    debouncer.cancel()
    _pump(150)
    assert calls == []


def test_debouncer_starts_immediately_and_pending_changes_cannot_postpone_it(monkeypatch):
    now = [10.0]
    scheduled = []
    calls = []
    monkeypatch.setattr(viewer, "time", SimpleNamespace(monotonic=lambda: now[0]))

    def schedule(delay, callback):
        scheduled.append((delay, callback))
        return len(scheduled)

    monkeypatch.setattr(GLib, "timeout_add", schedule)
    debouncer = Debouncer(1000, lambda: calls.append(now[0]))
    debouncer.trigger()
    assert scheduled[0][0] == 0
    scheduled[0][1]()
    assert calls == [10.0]
    now[0] = 10.125
    debouncer.trigger()
    assert scheduled[1][0] == 375
    for point in (10.25, 10.375):
        now[0] = point
        debouncer.trigger()
    assert len(scheduled) == 2
    now[0] = 10.5
    scheduled[1][1]()
    assert calls == [10.0, 10.5]


# QLT-53: the reload tests need the host to deliver file-monitor events.
monitor_gate = pytest.mark.skipif(
    not host_delivers_monitor_events(), reason=REASON
)


@monitor_gate
@needs_display
def test_viewer_reloads_an_in_place_change(tmp_path):
    path = tmp_path / "file.txt"
    path.write_text("one", encoding="utf-8")
    tab = ViewerTab(str(path), "one", debounce_ms=30)
    try:
        path.write_text("two", encoding="utf-8")
        _pump(400)
        assert tab.text() == "two"
        assert tab.reload_count >= 1
    finally:
        tab.destroy()


@needs_display
def test_reload_completion_runs_while_background_layout_is_pending(tmp_path):
    path = tmp_path / "file.txt"
    path.write_text("first\n", encoding="utf-8")
    tab = ViewerTab(str(path), "first\n")
    tab.disconnect_handlers()
    background_layout = GLib.idle_add(
        lambda: GLib.SOURCE_CONTINUE, priority=Gdk.PRIORITY_REDRAW + 2
    )
    try:
        path.write_text("first\nsecond\n", encoding="utf-8")
        tab.reload()
        assert wait_until(lambda: tab.text() == "first\nsecond\n", iterate=iterate_gtk)
    finally:
        GLib.source_remove(background_layout)
        tab.destroy()


@monitor_gate
@needs_display
def test_viewer_reloads_after_atomic_replacement(tmp_path):
    path = tmp_path / "file.txt"
    path.write_text("one", encoding="utf-8")
    tab = ViewerTab(str(path), "one", debounce_ms=30)
    try:
        temporary = tmp_path / ".file.tmp"
        temporary.write_text("three", encoding="utf-8")
        os.replace(temporary, path)
        _pump(400)
        assert tab.text() == "three"
    finally:
        tab.destroy()


@monitor_gate
@needs_display
def test_continuous_writes_reload_during_the_burst_and_keep_the_cursor(tmp_path, monkeypatch):
    path = tmp_path / "file.txt"
    body = "first\nsecond line\n"
    path.write_text(body, encoding="utf-8")
    tab = ViewerTab(str(path), body)
    buffer = tab.text_view.get_buffer()
    buffer.place_cursor(buffer.get_iter_at_line_offset(1, 4))
    timestamps = []
    apply_text = tab._apply_text

    def record_reload(text, **kwargs):
        apply_text(text, **kwargs)
        timestamps.append(time.monotonic())

    monkeypatch.setattr(tab, "_apply_text", record_reload)
    writes = 0

    def write():
        nonlocal writes
        writes += 1
        path.write_text(f"{writes:03d}\nsecond line\n", encoding="utf-8")
        return GLib.SOURCE_CONTINUE

    started = time.monotonic()
    writer = GLib.timeout_add(50, write)
    try:
        assert wait_until(
            lambda: writes >= 12 and len(timestamps) >= 2, timeout=1.3, iterate=iterate_gtk
        )
        assert timestamps[0] - started <= 0.35
        assert max(end - start for start, end in zip(timestamps, timestamps[1:])) <= 0.5
        cursor = buffer.get_iter_at_mark(buffer.get_insert())
        assert (cursor.get_line(), cursor.get_line_offset()) == (1, 4)
    finally:
        GLib.source_remove(writer)
        tab.destroy()


@monitor_gate
@needs_display
def test_failed_viewer_promotes_when_the_file_becomes_empty_text(tmp_path):
    path = tmp_path / "file.txt"
    path.write_bytes(b"\x00")
    tab = ViewerTab(str(path), status="unsupported binary file")
    try:
        assert not tab.is_editable()
        path.write_bytes(b"")
        assert wait_until(tab.is_editable, iterate=iterate_gtk)
        assert tab.text() == ""
        assert not tab.status_label.get_visible()
    finally:
        tab.destroy()


@needs_display
def test_identical_bytes_do_not_replace_the_buffer(tmp_path):
    path = tmp_path / "file.txt"
    path.write_text("same", encoding="utf-8")
    tab = ViewerTab(str(path), "same", debounce_ms=30)
    try:
        initial = tab.reload_count
        temporary = tmp_path / ".file.tmp"
        temporary.write_text("same", encoding="utf-8")
        os.replace(temporary, path)
        _pump(400)
        assert tab.reload_count == initial
    finally:
        tab.destroy()


@needs_display
def test_closing_the_viewer_stops_monitoring(tmp_path):
    path = tmp_path / "file.txt"
    path.write_text("one", encoding="utf-8")
    tab = ViewerTab(str(path), "one", debounce_ms=30)
    tab.destroy()
    initial = tab.reload_count
    path.write_text("two", encoding="utf-8")
    _pump(300)
    assert tab.reload_count == initial


@needs_display
def test_cancelled_reload_ignores_a_late_result(tmp_path, monkeypatch):
    path = tmp_path / "file.txt"
    path.write_text("one", encoding="utf-8")
    tab = ViewerTab(str(path), "one", debounce_ms=30)
    future = Future()
    assert future.set_running_or_notify_cancel()
    monkeypatch.setattr(viewer, "submit_file_task", lambda _: future)

    try:
        tab.reload()
        tab.disconnect_handlers()
        path.write_text("two", encoding="utf-8")
        future.set_result(read_text_snapshot(str(path)))
        _pump(50)
        assert not tab.status_label.get_visible()
        assert tab.text() == "one"
    finally:
        tab.destroy()


@needs_display
def test_reload_refuses_a_fifo_and_recovers_after_it_is_replaced(tmp_path):
    path = tmp_path / "file.txt"
    path.write_text("one", encoding="utf-8")
    tab = ViewerTab(str(path), "one")
    try:
        path.unlink()
        os.mkfifo(path)
        tab.reload()
        assert wait_until(
            lambda: "not a regular file" in tab.status_label.get_text(), iterate=iterate_gtk
        )
        assert tab.text() == "one"
        path.unlink()
        path.write_text("two", encoding="utf-8")
        tab.reload()
        assert wait_until(lambda: tab.text() == "two", iterate=iterate_gtk)
    finally:
        tab.destroy()


@needs_display
def test_reload_can_discard_edits_when_disk_bytes_are_unchanged(tmp_path):
    path = tmp_path / "file.txt"
    path.write_text("one", encoding="utf-8")
    tab = ViewerTab(str(path), "one")
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), " edit")
        assert tab.is_dirty()
        tab.reload(discard_edits=True)
        assert wait_until(lambda: not tab.is_dirty(), iterate=iterate_gtk)
        assert tab.text() == "one"
    finally:
        tab.destroy()


@needs_display
def test_append_inserts_only_the_utf8_tail_and_keeps_the_viewport_and_selection(tmp_path):
    content = "héllo world\n" * 200
    path = tmp_path / "growing.txt"
    path.write_text(content, encoding="utf-8")
    tab = ViewerTab(str(path), content)
    tab.disconnect_handlers()  # Exercise the normal read pipeline without host watch timing.
    view = tab.text_view
    buffer = view.get_buffer()
    edits = []
    buffer.connect("insert-text", lambda _buffer, _where, text, _size: edits.append(text))
    buffer.connect("delete-range", lambda *_args: edits.append("delete"))
    window = Gtk.Window(default_width=500, default_height=270)
    window.add(tab.widget)
    window.show_all()
    scroll = tab.scrolled.get_vadjustment()
    try:
        buffer.select_range(buffer.get_end_iter(), buffer.get_iter_at_offset(len(content) - 9))
        assert wait_until(
            lambda: scroll.get_upper() - scroll.get_page_size() > 600, iterate=iterate_gtk
        )
        scroll.set_value(600)
        _pump(40)
        assert scroll.get_value() == 600
        position = scroll.get_value()
        tail = "新しい行 🚀\n"
        with path.open("a", encoding="utf-8") as stream:
            stream.write(tail)
        tab.reload()
        assert wait_until(lambda: tab.reload_count == 1, iterate=iterate_gtk)
        _pump(40)
        assert edits == [tail]
        assert tab.text() == content + tail
        assert scroll.get_value() == position
        assert buffer.get_iter_at_mark(buffer.get_insert()).get_offset() == len(content)
        assert buffer.get_iter_at_mark(buffer.get_selection_bound()).get_offset() == len(content) - 9
        assert not tab.is_dirty()

        # A same-inode file can grow after its beginning is rewritten.
        edited = "replacement\n" + content + tail
        path.write_text(edited, encoding="utf-8")
        edits.clear()
        tab.reload()
        assert wait_until(lambda: tab.reload_count == 2, iterate=iterate_gtk)
        assert edits == ["delete", edited]
        assert tab.text() == edited
    finally:
        tab.destroy()
        window.destroy()


@needs_display
def test_verified_disk_append_keeps_unsaved_edits_until_discard(tmp_path):
    path = tmp_path / "growing.txt"
    path.write_text("one\n", encoding="utf-8")
    tab = ViewerTab(str(path), "one\n")
    tab.disconnect_handlers()
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "my edit\n")
        path.write_text("one\ntheir append\n", encoding="utf-8")
        tab.reload()
        assert wait_until(lambda: tab.conflict_pending, iterate=iterate_gtk)
        assert tab.text() == "one\nmy edit\n"
        assert tab._saved_text == "one\n"
        tab.reload(discard_edits=True)
        assert wait_until(lambda: not tab.is_dirty(), iterate=iterate_gtk)
        assert tab.text() == "one\ntheir append\n"
        assert not tab.conflict_pending
    finally:
        tab.destroy()


@needs_display
def test_an_append_crosses_the_edit_limit_using_bytes_not_characters(tmp_path, monkeypatch):
    monkeypatch.setattr(viewer, "EDIT_CAP_BYTES", 8)
    path = tmp_path / "growing.txt"
    path.write_text("éééé", encoding="utf-8")
    tab = ViewerTab(str(path), "éééé")
    tab.disconnect_handlers()
    try:
        assert tab.is_editable()
        path.write_text("éééé🐍", encoding="utf-8")
        tab.reload()
        assert wait_until(lambda: tab.reload_count == 1, iterate=iterate_gtk)
        assert tab.text() == "éééé🐍"
        assert not tab.is_editable()
        assert "12 bytes" in tab.status_label.get_text()
    finally:
        tab.destroy()


@needs_display
def test_sibling_event_skips_path_resolution(tmp_path, monkeypatch):
    path = tmp_path / "open.txt"
    path.write_text("one", encoding="utf-8")
    tab = ViewerTab(str(path), "one")
    tab.disconnect_handlers()
    classified = []
    monkeypatch.setattr(viewer, "classify_monitor_event", lambda *args: classified.append(args))
    try:
        tab._on_monitor_changed(
            None, Gio.File.new_for_path(str(tmp_path / "sibling.txt")),
            None, Gio.FileMonitorEvent.CHANGED,
        )
        assert classified == []
        tab._on_monitor_changed(
            None, Gio.File.new_for_path(str(tmp_path / "replacement.txt")),
            Gio.File.new_for_path(str(path)), Gio.FileMonitorEvent.RENAMED,
        )
        assert len(classified) == 1
    finally:
        tab.destroy()


@monitor_gate
@needs_display
def test_reload_updates_the_watch_when_a_link_points_at_a_different_file(tmp_path):
    old = tmp_path / "old.txt"
    new = tmp_path / "new.txt"
    link = tmp_path / "open.txt"
    old.write_text("earlier\n", encoding="utf-8")
    new.write_text("current\n", encoding="utf-8")
    link.symlink_to(old)
    tab = ViewerTab(str(link), "earlier\n")
    try:
        replacement = tmp_path / "replacement"
        replacement.symlink_to(new)
        os.replace(replacement, link)
        tab.reload()
        assert wait_until(lambda: tab.text() == "current\n", iterate=iterate_gtk)
        new.write_text("current\nnext line\n", encoding="utf-8")
        assert wait_until(lambda: tab.text() == "current\nnext line\n", iterate=iterate_gtk)
    finally:
        tab.destroy()
