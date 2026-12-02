"""Keyboard history uses exact pane commands and an attachment-scoped queue."""

from concurrent.futures import Future
from types import SimpleNamespace

import pytest

from aterm.model import Project, Terminal
from aterm.terminal import Gdk, Gtk, TerminalTab, history_page_key
from aterm.tmux import CommandResult, history_page_argv


SHIFT = Gdk.ModifierType.SHIFT_MASK


@pytest.mark.parametrize(
    ("key", "mods", "action"),
    [
        (Gdk.KEY_Page_Up, SHIFT, "page-up"),
        (Gdk.KEY_Page_Down, SHIFT | Gdk.ModifierType.LOCK_MASK, "page-down"),
        (Gdk.KEY_Page_Up, 0, None),
        (Gdk.KEY_Page_Down, SHIFT | Gdk.ModifierType.CONTROL_MASK, None),
        (Gdk.KEY_Page_Up, SHIFT | Gdk.ModifierType.MOD1_MASK, None),
        (Gdk.KEY_F10, SHIFT, None),
    ],
)
def test_only_shift_page_chords_are_claimed(key, mods, action):
    assert history_page_key(key, mods) == action


def test_history_changes_copy_mode_on_the_exact_pane():
    assert history_page_argv("tmux", "aterm_t_a", "page-up") == [
        "tmux", "-L", "aterm", "copy-mode", "-e", "-t", "=aterm_t_a:",
        ";", "send-keys", "-t", "=aterm_t_a:", "-X", "page-up",
    ]
    with pytest.raises(ValueError):
        history_page_argv("tmux", "aterm_t_a", "send-prefix")
    with pytest.raises(ValueError):
        history_page_argv("tmux", "=invalid:", "page-down")


def test_history_pages_preserve_order_and_discard_an_old_attachment():
    result = Gtk.init_check()
    if not (result[0] if isinstance(result, tuple) else result):
        pytest.skip("no display available")
    project = Project("p_a", "Project", "/tmp")
    terminal = Terminal("t_a", "Terminal")
    tab = TerminalTab(project, terminal, "tmux")
    requests = []

    def submit(argv):
        request = Future()
        request.set_running_or_notify_cancel()
        requests.append((argv[-1], request))
        return request

    def press(key):
        assert tab._on_key_press(None, SimpleNamespace(keyval=key, state=SHIFT))

    def finish(request):
        request.set_result(CommandResult(0, "", ""))
        tab._finish_history_page(request)

    try:
        tab.history_submit = submit
        tab._attached = True
        press(Gdk.KEY_Page_Up)
        press(Gdk.KEY_Page_Down)
        assert [action for action, _future in requests] == ["page-up"]
        finish(requests[0][1])
        assert [action for action, _future in requests] == ["page-up", "page-down"]

        press(Gdk.KEY_Page_Up)
        tab._stop_activity()
        tab._attached = True
        press(Gdk.KEY_Page_Down)
        finish(requests[1][1])
        assert [action for action, _future in requests] == [
            "page-up", "page-down", "page-down",
        ]
        finish(requests[2][1])
        assert tab._history_request is None
    finally:
        tab.destroy()
