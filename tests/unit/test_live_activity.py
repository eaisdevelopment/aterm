"""Exercise activity events through a real VTE attachment to private tmux."""

import os
import time
from collections import deque
from hashlib import blake2b

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from aterm import activity_observer
from aterm.model import Project, Terminal
from aterm.terminal import TerminalTab, Vte


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


_PRODUCER = """
import os, sys, tty
from pathlib import Path
tty.setraw(0)
fd = os.open(sys.argv[1], os.O_RDWR)
os.write(1, b"Ready")
Path(sys.argv[2]).touch()
while True:
    os.write(1, os.read(fd, 4096))
"""


def _spin_until(predicate, timeout: float = 4.0) -> bool:
    context = GLib.MainContext.default()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        context.iteration(False)
        if predicate():
            return True
        time.sleep(0.01)
    return False


def test_observer_filters_redraws_and_rebaselines_the_same_pane(
    live_server, tmp_path, monkeypatch
):
    fifo = tmp_path / "producer"
    script, ready = tmp_path / "producer.py", tmp_path / "ready"
    script.write_text(_PRODUCER)
    os.mkfifo(fifo)
    fifo_fd = os.open(fifo, os.O_RDWR)
    terminal = Terminal(id="t_activity", name="Observer")
    project = Project(id="p_activity", name="Observer", path=str(tmp_path))
    session = terminal.session_name
    events = []
    failures = []
    exits = []
    samples = deque(maxlen=12)
    screen_text = activity_observer._screen_text

    def record_sample(text):
        stripped = screen_text(text)
        samples.append(stripped)
        return stripped

    monkeypatch.setattr(activity_observer, "_screen_text", record_sample)
    window = Gtk.Window()
    window.set_default_size(500, 260)
    stack = Gtk.Stack()
    window.add(stack)
    tab = TerminalTab(project, terminal, live_server.tmux, on_spawn_failed=failures.append)
    stack.add_named(tab.widget, "terminal")
    stack.add_named(Gtk.Label(label="Another project"), "other")
    window.show_all()

    def detached(status):
        exits.append(status)
        tab.show_detached(tab.reattach)

    tab.on_exit = detached

    def count(event):
        return sum(name == event for name, _ in events)

    def accepted_text_contains(expected):
        observer = tab._activity_observer
        frame = observer._frame if observer else None
        if frame is None:
            return False
        for text in samples:
            if frame.viewport:
                text = text.lstrip("\n")
            if expected not in text:
                continue
            digest = blake2b(text.encode("utf-8"), digest_size=16).digest()
            if digest == frame.digest:
                return True
        return False

    def update(raw, expected=None):
        previous = count("text")
        before = tab._activity_observer._frame if tab._activity_observer else None
        os.write(fifo_fd, raw)
        if not _spin_until(lambda: count("text") > previous and (
            expected is None or accepted_text_contains(expected)
        )):
            pytest.fail(
                f"Expected text event for {raw!r}\n"
                f"Previous screen {before!r}\n"
                f"Current screen {tab._activity_observer._frame!r}\n"
                f"Sampled text {list(samples)!r}",
                pytrace=False,
            )

    def stays_quiet(action):
        previous = count("text")
        before = tab._activity_observer._frame if tab._activity_observer else None
        action()
        if _spin_until(lambda: count("text") > previous, timeout=0.4):
            pytest.fail(
                f"Unexpected text event {events!r}\n"
                f"Previous screen {before!r}\n"
                f"Current screen {tab._activity_observer._frame!r}\n"
                f"Sampled text {list(samples)!r}",
                pytrace=False,
            )

    try:
        for argv in (
            ("new-session", "-d", "-s", session, "/usr/bin/python3", str(script), str(fifo), str(ready)),
            ("set-option", "-g", "status", "off"),
        ):
            result = live_server.run(*argv)
            assert result.returncode == 0, result.stderr
        assert _spin_until(ready.is_file), "private tmux producer did not start"
        pane = live_server.pane_pid(session)

        tab.set_activity_monitor(lambda name, timestamp: events.append((name, timestamp)))
        tab.attach()
        assert _spin_until(lambda: count("baseline") == 1), (
            tab.state(), failures, exits, live_server.has_session(session),
            tab._vte.get_text_format(Vte.Format.TEXT), events,
        )
        # An inherited frame can arrive after attach. Start the recolour
        # scenario after the observer has accepted the fixture's own text.
        assert _spin_until(lambda: accepted_text_contains("Ready")), list(samples)
        stays_quiet(lambda: None)

        update(b"\rNew text", "New text")
        stays_quiet(lambda: os.write(fifo_fd, b"\r\x1b[32mNew text\x1b[0m\r"))
        stays_quiet(lambda: os.write(fifo_fd, b"\x1b[1B"))
        stays_quiet(lambda: os.write(fifo_fd, b"\x1b[1A"))
        stays_quiet(lambda: window.resize(560, 310))
        stays_quiet(lambda: stack.set_visible_child_name("other"))
        update(b"\rDifferent text while hidden", "Different text while hidden")
        stays_quiet(lambda: stack.set_visible_child_name("terminal"))

        update(b"\x1b[2J\x1b[H" + b"SAME\r\n" * 64, "SAME\nSAME")
        update(b"SAME\r\n")
        stays_quiet(lambda: os.write(fifo_fd, b"\x1b[1A\rSAME\x1b[1B\r"))

        update(b"\x1b[?1049h\x1b[Htop\x1b[5;1Hwaiting\x1b[H", "waiting")
        update(b"\x1b[5;1Hworking\x1b[H", "working")
        stays_quiet(lambda: os.write(fifo_fd, b"\x1b[5;1Hworking\x1b[H"))

        result = live_server.run("detach-client", "-s", f"={session}")
        assert result.returncode == 0, result.stderr
        assert _spin_until(lambda: tab.state() == "detached")
        stays_quiet(lambda: os.write(fifo_fd, b"\x1b[5;1Hstill waiting\x1b[H"))
        tab.click_reattach()
        assert _spin_until(lambda: count("baseline") == 2), events
        stays_quiet(lambda: None)
        assert live_server.pane_pid(session) == pane

        tab.set_activity_monitor(None)
        stays_quiet(lambda: os.write(fifo_fd, b"\x1b[5;1Hfinished\x1b[H"))
    finally:
        tab.destroy()
        window.destroy()
        os.close(fifo_fd)
