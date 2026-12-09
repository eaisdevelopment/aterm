import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

from gi.repository import Gtk

from display_marker import needs_display

from aterm.model import Project, Terminal
from aterm.terminal import TerminalTab


pytestmark = needs_display


def _tab() -> TerminalTab:
    project = Project(id="p_1", name="One", path="/tmp/one")
    terminal = Terminal(id="t_1", name="Terminal 1")
    return TerminalTab(project, terminal, "/home/dev/.local/bin/tmux")


def test_initial_state_is_the_terminal_page():
    tab = _tab()
    try:
        assert tab.state() == "terminal"
        assert tab.widget.get_visible_child_name() == "terminal"
    finally:
        tab.destroy()


def test_explicit_detach_preserves_session_and_reattaches_a_new_client(live_server, tmp_path):
    from tests.waiting import iterate_gtk, wait_until
    terminal = Terminal('t_detach', 'Detach')
    project = Project('p_detach', 'Project', str(tmp_path), [terminal])
    live_server.new_session(terminal.session_name, str(tmp_path))
    original = live_server.pane_pid(terminal.session_name)
    tab = TerminalTab(project, terminal, live_server.tmux)
    window = Gtk.Window()
    window.add(tab.widget)
    window.show_all()
    try:
        tab.attach()
        assert wait_until(lambda: tab._attached, iterate=iterate_gtk)
        first = tab._attach_pid
        tab.detach(tab.reattach)
        assert tab.state() == 'detached' and tab._vte is None and not tab._attached
        assert live_server.pane_pid(terminal.session_name) == original
        tab.click_reattach()
        assert wait_until(lambda: tab._attached, iterate=iterate_gtk)
        assert tab._attach_pid != first and live_server.pane_pid(terminal.session_name) == original
    finally:
        tab.disconnect_handlers()
        window.destroy()


def test_show_ended_switches_to_status_and_hides_reattach():
    tab = _tab()
    try:
        tab.show_ended("Session ended. It was not recovered.")
        assert tab.state() == "ended"
        assert tab.widget.get_visible_child_name() == "status"
        assert tab.status_text() == "Session ended. It was not recovered."
        assert tab.reattach_visible() is False
    finally:
        tab.destroy()


def test_show_detached_offers_a_reattach_action():
    tab = _tab()
    called = []
    try:
        tab.show_detached(lambda: called.append("reattach"))
        assert tab.state() == "detached"
        assert tab.widget.get_visible_child_name() == "status"
        assert tab.reattach_visible() is True
        tab.click_reattach()
        assert called == ["reattach"]
    finally:
        tab.destroy()


def test_show_terminal_returns_to_the_terminal_page():
    tab = _tab()
    try:
        tab.show_ended("ended")
        tab.show_terminal()
        assert tab.state() == "terminal"
        assert tab.widget.get_visible_child_name() == "terminal"
    finally:
        tab.destroy()


def test_show_detached_can_explain_why_the_client_exited():
    tab = _tab()
    try:
        tab.show_detached(
            lambda: None,
            message="Attachment client exited (exit 7). The session is still running.",
        )
        assert "exit 7" in tab.status_text()
        assert "still running" in tab.status_text()
    finally:
        tab.destroy()


def test_show_unknown_offers_a_retry_action():
    tab = _tab()
    called = []
    try:
        tab.show_unknown(lambda: called.append("retry"))
        assert tab.state() == "unknown"
        assert tab.reattach_visible() is True
        assert "could not be verified" in tab.status_text().lower()
        tab.click_reattach()
        assert called == ["retry"]
    finally:
        tab.destroy()


def test_child_exit_is_inert_after_handlers_are_disconnected():
    project = Project(id="p_1", name="One", path="/tmp/one")
    terminal = Terminal(id="t_1", name="Terminal 1")
    exits = []
    tab = TerminalTab(
        project,
        terminal,
        "/home/dev/.local/bin/tmux",
        on_exit=exits.append,
    )
    try:
        tab.disconnect_handlers()
        tab._on_child_exited(None, 0)
        assert exits == []
    finally:
        tab.destroy()


def test_show_ended_clears_a_previous_reattach_action():
    tab = _tab()
    called = []
    try:
        tab.show_detached(lambda: called.append("reattach"))
        tab.show_ended("ended")
        tab.click_reattach()
        assert called == []
        assert tab.reattach_visible() is False
    finally:
        tab.destroy()


def test_vte_scrollback_is_bounded():
    tab = _tab()
    window = Gtk.Window()
    window.add(tab.widget)
    window.show_all()
    try:
        # VTE 0.76 emits a critical on teardown without a window hierarchy.
        # Parent the fixture the same way as a terminal in the app.
        tab._create_vte()
        assert tab._vte is not None
        assert tab._vte.get_scrollback_lines() == 5000
    finally:
        tab.destroy()
        window.destroy()


def test_a_show_all_does_not_bring_back_the_reattach_button_on_an_ended_tab():
    """CRIT-04: the workspace calls show_all() on every page it adds.

    A plain show_all() re-shows children that were hidden with set_visible, so
    an ended tab came back with a Reattach button that could never work.
    """
    tab = _tab()
    try:
        tab.show_ended("Session ended. It was not recovered.")

        tab.widget.show_all()

        assert tab.reattach_visible() is False
    finally:
        tab.destroy()


def test_a_show_all_keeps_the_reattach_button_on_a_detached_tab():
    tab = _tab()
    try:
        tab.show_detached(lambda: None)

        tab.widget.show_all()

        assert tab.reattach_visible() is True
    finally:
        tab.destroy()


def test_the_unknown_tab_offers_retry_not_reattach():
    """The button re-checks the session; nothing is reattached (STB-07 review)."""
    tab = _tab()
    try:
        tab.show_unknown(lambda: None)

        assert tab.action_label() == "Retry"
    finally:
        tab.destroy()


def test_the_detached_tab_offers_reattach():
    tab = _tab()
    try:
        tab.show_detached(lambda: None)

        assert tab.action_label() == "Reattach"
    finally:
        tab.destroy()


def test_the_unknown_status_does_not_claim_it_happened_at_startup():
    """The same wording has to be true for a startup check and a failed creation."""
    tab = _tab()
    try:
        tab.show_unknown(lambda: None)

        assert "startup" not in tab.status_text().lower()
        assert "may still be running" in tab.status_text().lower()
    finally:
        tab.destroy()


def test_reattach_returns_an_unknown_tab_to_the_terminal_page(tmp_path):
    """#19: a successful reattach must leave the tab showing its terminal.

    The spawn is stubbed out with _create_vte, so this exercises reattach(),
    attach() and show_terminal() without launching tmux.
    """
    tab = _tab()
    try:
        tab.show_unknown(lambda: None, "Session state could not be verified.")
        assert tab.state() == "unknown"
        assert tab.widget.get_visible_child_name() == "status"

        tab._create_vte = lambda: None  # no spawn, same code path after it
        tab.reattach()

        assert tab.state() == "terminal"
        assert tab.widget.get_visible_child_name() == "terminal"
    finally:
        tab.destroy()
