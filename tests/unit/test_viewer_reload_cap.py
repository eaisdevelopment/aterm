"""A reload must read at most cap+1 bytes (STB-06).

The open path already refused oversized files before reading them, but the
reload path used Gio.File.load_contents_async, which loads the whole file and
only then checked the size. A growing log could therefore take the GUI's
memory with it.
"""

from __future__ import annotations

import os

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import pytest
from gi.repository import GLib, Gtk

import aterm.viewer as viewer_module
from aterm.viewer import ViewerTab


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


def _pump(milliseconds=800):
    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


def test_a_reload_reads_only_cap_plus_one_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(viewer_module, "MAX_FILE_BYTES", 1024)
    path = tmp_path / "big.log"
    path.write_text("small\n", encoding="utf-8")
    tab = ViewerTab(str(path), "small\n")
    try:
        path.write_text("x" * 5000, encoding="utf-8")
        before = path.stat()
        read = os.read
        reads = []

        def record_read(fd, count):
            info = os.fstat(fd)
            if (info.st_dev, info.st_ino) != (before.st_dev, before.st_ino):
                return read(fd, count)
            if count == 1025:
                reads.append([])
            chunk = read(fd, min(97, count))
            reads[-1].append(len(chunk))
            return chunk

        monkeypatch.setattr(os, "read", record_read)
        tab.reload()
        _pump()

        status = tab.status_label.get_text() or ""
        assert "too large" in status
        assert reads and all(sum(lengths) == 1025 for lengths in reads)
        assert tab.text() == "small\n", "the buffer keeps what was open"
    finally:
        tab.destroy()
