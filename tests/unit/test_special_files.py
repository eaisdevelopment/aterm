"""Non-regular files must be refused before a byte is read (EDIT-02)."""

import os
import threading

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Vte", "2.91")

import pytest

from aterm.viewer import ViewerError, read_text_file


def _read_in_a_thread(path, milliseconds=2000):
    outcome = {}

    def worker():
        try:
            outcome["text"] = read_text_file(path)
        except Exception as exc:  # noqa: BLE001 - the type is what we assert on
            outcome["error"] = exc

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()
    thread.join(milliseconds / 1000)
    return thread, outcome


def test_a_fifo_is_refused_instead_of_blocking_the_worker(tmp_path):
    path = tmp_path / "pipe"
    os.mkfifo(path)

    thread, outcome = _read_in_a_thread(str(path))

    assert not thread.is_alive(), "opening a FIFO blocked the reader"
    assert isinstance(outcome.get("error"), ViewerError)
    assert "regular" in str(outcome["error"])


def test_a_device_is_refused(tmp_path):
    with pytest.raises(ViewerError) as info:
        read_text_file("/dev/null")

    assert "regular" in str(info.value)


def test_a_symlink_to_a_device_is_refused(tmp_path):
    link = tmp_path / "null.txt"
    os.symlink("/dev/null", link)

    with pytest.raises(ViewerError) as info:
        read_text_file(str(link))

    assert "regular" in str(info.value)


def test_a_regular_file_still_reads(tmp_path):
    path = tmp_path / "notes.txt"
    path.write_text("hello\n", encoding="utf-8")

    assert read_text_file(str(path)) == "hello\n"
