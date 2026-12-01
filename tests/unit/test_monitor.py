import os

import gi

gi.require_version("Gtk", "3.0")

import pytest

from monitor_probe import REASON, host_delivers_monitor_events
from gi.repository import Gio, GLib, Gtk

from aterm.viewer import (
    Debouncer,
    ViewerError,
    ViewerTab,
    classify_monitor_event,
    decode_text,
    read_text_file,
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


def test_cancelled_reload_does_not_report_an_error(tmp_path):
    path = tmp_path / "file.txt"
    path.write_text("one", encoding="utf-8")
    tab = ViewerTab(str(path), "one", debounce_ms=30)
    error = GLib.Error.new_literal(
        Gio.io_error_quark(), "cancelled", int(Gio.IOErrorEnum.CANCELLED)
    )

    try:
        # The reload now reads through a stream; a cancelled read reaches the
        # same failure handler and must still stay silent.
        tab._read_failed(error)
        assert not tab.status_label.get_visible()
        assert tab.text() == "one"
    finally:
        tab.destroy()
