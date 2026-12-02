import os
import time
from concurrent.futures import Future

import gi

gi.require_version("Gtk", "3.0")

import pytest

from monitor_probe import REASON, host_delivers_monitor_events
from gi.repository import GLib, Gtk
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


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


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


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")

# QLT-53: the reload tests need the host to deliver file-monitor events.
monitor_gate = pytest.mark.skipif(
    not host_delivers_monitor_events(), reason=REASON
)


@monitor_gate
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


@monitor_gate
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
def test_continuous_writes_reload_during_the_burst_and_keep_the_cursor(tmp_path, monkeypatch):
    path = tmp_path / "file.txt"
    body = "first\nsecond line\n"
    path.write_text(body, encoding="utf-8")
    tab = ViewerTab(str(path), body)
    buffer = tab.text_view.get_buffer()
    buffer.place_cursor(buffer.get_iter_at_line_offset(1, 4))
    timestamps = []
    apply_text = tab._apply_text

    def record_reload(text):
        apply_text(text)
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
        assert wait_until(lambda: len(timestamps) >= 2, timeout=1.3, iterate=iterate_gtk)
        assert timestamps[0] - started <= 0.65
        assert timestamps[1] - timestamps[0] <= 0.65
        assert writes >= 12
        cursor = buffer.get_iter_at_mark(buffer.get_insert())
        assert (cursor.get_line(), cursor.get_line_offset()) == (1, 4)
    finally:
        GLib.source_remove(writer)
        tab.destroy()


@monitor_gate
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


def test_closing_the_viewer_stops_monitoring(tmp_path):
    path = tmp_path / "file.txt"
    path.write_text("one", encoding="utf-8")
    tab = ViewerTab(str(path), "one", debounce_ms=30)
    tab.destroy()
    initial = tab.reload_count
    path.write_text("two", encoding="utf-8")
    _pump(300)
    assert tab.reload_count == initial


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
