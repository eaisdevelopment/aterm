"""Terminal creation and VTE attachment.

The creation order is fixed: allocate and persist the identity, create the tmux
session, verify it exists, and only then create the GUI tab and attach. A save
failure rolls the identity back; a session failure leaves the persisted
association for truthful reconciliation on the next startup.
"""

from __future__ import annotations

import os
from collections import deque
from concurrent.futures import Future
from typing import Callable

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")
from gi.repository import Gdk, Gio, GLib, Gtk, Vte  # noqa: E402

from aterm.activity_observer import ActivityObserver  # noqa: E402
from aterm.history_wheel import HistoryWheel, vertical_delta  # noqa: E402
from aterm.model import Project, Terminal  # noqa: E402
from aterm.state import TerminalState  # noqa: E402
from aterm.tmux import (  # noqa: E402
    CommandResult,
    HistoryPane,
    attach_session_argv,
    history_page_argv,
    history_pane_argv,
    history_wheel_argv,
    pane_mode_argv,
)

# Explicit bound: VTE's default is larger and the specification requires
# bounded scrollback rather than relying on a toolkit default.
SCROLLBACK_LINES = 5000


class TerminalKeptError(Exception):
    """The session exists but could not be ended; keep the record.

    Raised when the created session started somewhere unexpected *and* the
    attempt to end it failed. Removing the record would leave a live session
    that ATerm no longer tracks, so the caller keeps it as unverified instead
    (SEC-11, STB-07).
    """


class TerminalCreationError(Exception):
    """A persisted terminal could not be turned into a live session."""


class TerminalDiscardedError(TerminalCreationError):
    """The session is definitely absent because ATerm ended it (SEC-11).

    Distinct from a general failure so the record goes without a probe: killing
    the last session stops the server, and the follow-up has-session then says
    "no server running" - indistinguishable from an unreachable server, so a
    probe would keep a record for a session that no longer exists.
    """

def clipboard_action(keyval: int, state: int, has_selection: bool) -> str | None:
    """Decide whether a keypress is our clipboard shortcut.

    Returns ``"copy"`` only when Ctrl+C has a selection, ``"paste"`` for Ctrl+V,
    and ``None`` for everything else (including Ctrl+Shift and Alt/Meta), so
    VTE forwards the ordinary control byte.
    """
    mods = int(state) & int(Gtk.accelerator_get_default_mod_mask())
    ctrl = bool(mods & int(Gdk.ModifierType.CONTROL_MASK))
    shift = bool(mods & int(Gdk.ModifierType.SHIFT_MASK))
    alt = bool(
        mods
        & int(Gdk.ModifierType.MOD1_MASK | Gdk.ModifierType.META_MASK)
    )
    if not ctrl or shift or alt:
        return None
    key = Gdk.keyval_to_lower(keyval)
    if key == Gdk.KEY_c:
        return "copy" if has_selection else None
    if key == Gdk.KEY_v:
        return "paste"
    return None


def history_page_key(keyval: int, state: int) -> str | None:
    """Recognize the two D-05 page chords while ignoring lock and event flags."""
    mods = int(state) & int(Gtk.accelerator_get_default_mod_mask())
    if mods != Gdk.ModifierType.SHIFT_MASK:
        return None
    return {Gdk.KEY_Page_Up: "page-up", Gdk.KEY_Page_Down: "page-down"}.get(keyval)


class TerminalClipboard:
    """The terminal-only keyboard and context-menu clipboard contract.

    Accepts any terminal-like object exposing ``get_has_selection``,
    ``copy_clipboard_format``, ``paste_clipboard`` and ``set_context_menu``.
    """

    def __init__(self, vte) -> None:
        self.vte = vte
        self.copy_item: Gtk.MenuItem | None = None
        self.menu: Gtk.Menu | None = self._build_menu()
        self.vte.set_context_menu(self.menu)

    def _build_menu(self) -> Gtk.Menu:
        menu = Gtk.Menu()
        copy_item = Gtk.MenuItem(label="Copy")
        copy_item.connect("activate", lambda *_: self.copy_selection())
        copy_item.set_sensitive(False)
        paste_item = Gtk.MenuItem(label="Paste")
        paste_item.connect("activate", lambda *_: self.paste_from_clipboard())
        menu.append(copy_item)
        menu.append(paste_item)
        menu.show_all()
        self.copy_item = copy_item
        return menu

    def copy_selection(self) -> bool:
        """Copy only when a selection exists; never clear the clipboard."""
        if not self.vte.get_has_selection():
            return False
        self.vte.copy_clipboard_format(Vte.Format.TEXT)
        return True

    def paste_from_clipboard(self) -> bool:
        self.vte.paste_clipboard()
        return True

    def on_selection_changed(self, *_args) -> None:
        if self.copy_item is not None:
            self.copy_item.set_sensitive(self.vte.get_has_selection())

    def on_key_press(self, event) -> bool:
        action = clipboard_action(
            event.keyval,
            event.state,
            self.vte.get_has_selection(),
        )
        if action == "copy":
            return self.copy_selection()
        if action == "paste":
            return self.paste_from_clipboard()
        return False

    def disconnect(self) -> None:
        self.copy_item = None
        self.menu = None


def register_terminal(
    project: Project,
    name: str,
    *,
    save: Callable[[], object],
    still_valid: Callable[[], bool] | None = None,
) -> Terminal:
    """Add the terminal and persist it. MUST run on the GTK thread.

    Persisting before the session exists is the invariant; keeping this on the
    main thread means the worker never serialises live ``AppState``.
    """
    terminal = project.add_terminal(name)
    try:
        save()
    except Exception:
        project.terminals.remove(terminal)
        raise
    if still_valid is not None and not still_valid():
        project.terminals.remove(terminal)
        raise TerminalCreationError(
            "project was removed before the session could be created"
        )
    return terminal


def create_session_for(
    terminal: Terminal,
    project: Project,
    *,
    create_session: Callable[[str, str], CommandResult],
    has_session: Callable[[str], bool],
    directory: str | None = None,
    pane_start_path: Callable[[str], str] | None = None,
    kill_session: Callable[[str], CommandResult] | None = None,
) -> None:
    """Create and verify the session. Runs in a worker; writes no state."""
    create_named_session(
        terminal.session_name,
        directory or project.path,
        create_session=create_session,
        has_session=has_session,
        pane_start_path=pane_start_path,
        kill_session=kill_session,
    )


def create_named_session(
    session_name: str,
    directory: str,
    *,
    create_session: Callable[[str, str], CommandResult],
    has_session: Callable[[str], bool],
    pane_start_path: Callable[[str], str] | None = None,
    kill_session: Callable[[str], CommandResult] | None = None,
) -> None:
    """Create and verify the exact session using the persisted identity."""
    result = create_session(session_name, directory)
    if result.returncode != 0:
        detail = (result.stderr or "").strip() or "no error output"
        raise TerminalCreationError(
            f"could not create tmux session {session_name} "
            f"({result.returncode}): {detail}"
        )
    if not has_session(session_name):
        raise TerminalCreationError(
            f"tmux session {session_name} was not created"
        )
    if pane_start_path is not None:
        # SEC-01 escaped the '#' in -c; this proves the shell really started
        # there. A mismatch is a creation error, and STB-07's rule then decides
        # whether the record is removed or kept as unverified (SEC-11).
        expected = os.path.realpath(directory)
        actual = pane_start_path(session_name)
        if actual and os.path.realpath(actual) != expected:
            # The identity is about to be removed, so a session left behind
            # would be live and untracked. End it before reporting (SEC-11).
            if kill_session is not None:
                try:
                    ended = kill_session(session_name)
                except Exception as exc:  # noqa: BLE001 - reported below
                    raise TerminalKeptError(
                        f"tmux session {session_name} started in "
                        f"{actual!r} but ATerm asked for {expected!r}, and it "
                        f"could not be ended ({exc}). The terminal is kept as "
                        "unverified so the session is not left untracked."
                    ) from exc
                if getattr(ended, "returncode", 1) != 0:
                    detail = (getattr(ended, "stderr", "") or "").strip()
                    raise TerminalKeptError(
                        f"tmux session {session_name} started in "
                        f"{actual!r} but ATerm asked for {expected!r}, and it "
                        f"could not be ended ({detail or 'tmux refused'}). The "
                        "terminal is kept as unverified so the session is not "
                        "left untracked."
                    )
            raise TerminalDiscardedError(
                f"tmux session {session_name} started in {actual!r} "
                f"but ATerm asked for {expected!r}, so ATerm ended it"
            )



def build_spawn_arguments(
    project_path: str,
    session_name: str,
    tmux_path: str,
    cancellable: Gio.Cancellable,
    callback: Callable[..., object],
) -> tuple:
    """Return the verified 11-argument ``Vte.Terminal.spawn_async`` tuple.

    The binding includes ``child_setup_data`` between ``child_setup`` and
    ``timeout`` even though the introspection docstring omits it; keyword
    arguments are rejected.
    """
    return (
        Vte.PtyFlags.DEFAULT,
        project_path,
        attach_session_argv(tmux_path, session_name),
        None,  # envv: additive; inherits the GUI environment, VTE injects TERM
        GLib.SpawnFlags.DEFAULT,
        None,  # child_setup
        None,  # child_setup_data (undocumented positional)
        -1,  # no spawn timeout: the attach client is long-lived
        cancellable,
        callback,
        None,  # user_data
    )


class TerminalTab:
    """One terminal tab with a VTE page and a detached/ended status page.

    ``widget`` is the stable Gtk.Stack placed in the notebook. Switching to the
    status page never destroys the notebook tab, and reattaching replaces only
    the VTE child and its attachment client.
    """

    def __init__(
        self,
        project: Project,
        terminal: Terminal,
        tmux_path: str,
        *,
        on_exit: Callable[[int], object] | None = None,
        on_spawn_failed: Callable[[object], object] | None = None,
    ) -> None:
        self.project = project
        self.terminal = terminal
        self.tmux_path = tmux_path
        self.on_exit = on_exit
        self.on_spawn_failed = on_spawn_failed
        self.on_state_changed: Callable[[TerminalState], None] | None = None
        self._tearing_down = False
        self._state = "terminal"
        self._reattach_callback: Callable[[], object] | None = None
        self._vte: Vte.Terminal | None = None
        self._child_exited_id: int | None = None
        self._key_press_id: int | None = None
        self._selection_id: int | None = None
        self._scroll_id: int | None = None
        self._enter_id: int | None = None
        self._cancellable: Gio.Cancellable | None = None
        self._clipboard: TerminalClipboard | None = None
        self._activity_callback: Callable[[str, float], None] | None = None
        self._activity_observer: ActivityObserver | None = None
        self._attached = False
        self.history_submit: Callable[[list[str]], Future[CommandResult]] | None = None
        self._history_commands: deque[list[str]] = deque(maxlen=32)
        self._history_request: Future[CommandResult] | None = None
        self._history_wheel: HistoryWheel | None = None

        self.widget = Gtk.Stack()
        self._status_label = Gtk.Label()
        self._status_label.set_line_wrap(True)
        self._status_label.set_justify(Gtk.Justification.CENTER)
        self._status_label.set_max_width_chars(60)

        self._reattach_button = Gtk.Button(label="Reattach")
        # The workspace show_all()s every page it adds, and that would re-show
        # this button on a tab whose session has ended, advertising a recovery
        # that does not exist. no-show-all leaves visibility to show_ended and
        # show_detached (CRIT-04).
        self._reattach_button.set_no_show_all(True)
        self._reattach_button.connect("clicked", self._on_reattach_clicked)

        status_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        status_box.set_halign(Gtk.Align.CENTER)
        status_box.set_valign(Gtk.Align.CENTER)
        status_box.pack_start(self._status_label, False, False, 0)
        status_box.pack_start(self._reattach_button, False, False, 0)
        self.widget.add_named(status_box, "status")

        # A placeholder keeps the "terminal" page stable until attach() creates
        # the VTE. Ended tabs therefore hold no VTE at all.
        self._placeholder: Gtk.Label | None = Gtk.Label(label="Connecting…")
        self.widget.add_named(self._placeholder, "terminal")

        self.widget.show_all()
        self._reattach_button.set_visible(False)
        self.widget.set_visible_child_name("terminal")

    # ---- state ---------------------------------------------------------

    def state(self) -> str:
        return self._state

    def _report_state(self, state: TerminalState) -> None:
        if self.on_state_changed is not None:
            self.on_state_changed(state)

    def show_terminal(self) -> None:
        self._state = "terminal"
        self.widget.set_visible_child_name("terminal")

    def show_detached(
        self,
        on_reattach: Callable[[], object],
        message: str | None = None,
    ) -> None:
        self._stop_activity()
        self._state = "detached"
        self._reattach_callback = on_reattach
        self._status_label.set_text(
            message or "Session detached. The process is still running."
        )
        self._reattach_button.set_label("Reattach")
        self._reattach_button.set_visible(True)
        self.widget.set_visible_child_name("status")
        self._report_state(TerminalState.DETACHED)

    def show_unknown(
        self,
        on_retry: Callable[[], object],
        message: str | None = None,
    ) -> None:
        """The session state could not be verified; never claim ended."""
        self._stop_activity()
        self._state = "unknown"
        self._reattach_callback = on_retry
        self._status_label.set_text(
            message
            or "Session state could not be verified. The session may still be running."
        )
        # Nothing is reattached here: the button re-checks the session, so it
        # must not promise a reattach (STB-07 review).
        self._reattach_button.set_label("Retry")
        self._reattach_button.set_visible(True)
        self.widget.set_visible_child_name("status")
        self._report_state(TerminalState.UNKNOWN)

    def show_ended(self, reason: str) -> None:
        self._stop_activity()
        self._state = "ended"
        self._reattach_callback = None
        self._status_label.set_text(reason)
        self._reattach_button.set_visible(False)
        self.widget.set_visible_child_name("status")
        self._report_state(TerminalState.ENDED)

    def status_text(self) -> str:
        return self._status_label.get_text()

    def reattach_visible(self) -> bool:
        return self._reattach_button.get_visible()

    def action_label(self) -> str:
        """The status button's label: Reattach when detached, Retry when unknown."""
        return self._reattach_button.get_label()

    def click_reattach(self) -> None:
        if self._reattach_callback is not None:
            self._reattach_callback()

    def set_activity_monitor(
        self, callback: Callable[[str, float], None] | None
    ) -> None:
        """Set the timestamp callback for this tab and future attachments."""
        if callback is self._activity_callback:
            return
        self._activity_callback = callback
        self._sync_activity()

    def idle_prompt_ready(self) -> bool:
        """Require a live input connection and an up-to-date activity sample."""
        return (
            self._attached
            and self._state == "terminal"
            and self._vte is not None
            and self._vte.get_pty() is not None
            and self._vte.get_input_enabled()
            and self._activity_observer is not None
            and not self._activity_observer.has_pending_sample()
        )

    def send_idle_prompt(self, text: str) -> bool:
        """Paste and submit to this tab without changing focus."""
        if not self.idle_prompt_ready():
            return False
        self._vte.paste_text(text)
        self._vte.feed_child(b"\r")
        return True

    def _sync_activity(self) -> None:
        tab = self._vte
        callback = self._activity_callback
        if self._activity_observer is not None:
            self._activity_observer.close()
            self._activity_observer = None
        if (
            self._attached
            and self._state == "terminal"
            and tab is not None
            and callback is not None
            and hasattr(tab, "get_text_format")
        ):
            self._activity_observer = ActivityObserver(
                tab, callback, pane_mode_argv(self.tmux_path, self.terminal.session_name)
            )

    def _stop_activity(self) -> None:
        self._attached = False
        if self._history_wheel is not None:
            self._history_wheel.close()
            self._history_wheel = None
        self._cancel_history_pages()
        self._sync_activity()

    def _queue_history(self, argv: list[str]) -> None:
        self._history_commands.append(argv)
        if self._history_wheel is not None:
            self._history_wheel.invalidate()
        self._start_history_page()

    def _start_history_page(self) -> None:
        submit = self.history_submit
        if submit is None or self._history_request is not None or not self._history_commands:
            return
        try:
            request = submit(self._history_commands.popleft())
        except RuntimeError:
            self._history_commands.clear()
            return
        self._history_request = request
        request.add_done_callback(
            lambda completed: GLib.idle_add(self._finish_history_page, completed)
        )

    def _finish_history_page(self, request: Future[CommandResult]) -> bool:
        if request is not self._history_request:
            return GLib.SOURCE_REMOVE
        self._history_request = None
        try:
            ok = request.result().returncode == 0
        except Exception:  # noqa: BLE001 - failed requests cannot forward keys
            ok = False
        if ok:
            self._start_history_page()
        else:
            self._history_commands.clear()
        return GLib.SOURCE_REMOVE

    def _cancel_history_pages(self) -> None:
        self._history_commands.clear()
        request = self._history_request
        self._history_request = None
        if request is not None:
            request.cancel()

    # ---- VTE lifetime --------------------------------------------------

    def _create_vte(self) -> None:
        if self._placeholder is not None:
            self.widget.remove(self._placeholder)
            self._placeholder.destroy()
            self._placeholder = None
        self._cancellable = Gio.Cancellable()
        vte = Vte.Terminal()
        vte.set_scrollback_lines(SCROLLBACK_LINES)
        if hasattr(vte, "set_enable_fallback_scrolling"):
            # If mouse mode changes while a wheel event is in flight, VTE
            # must not convert the event into foreground cursor keys.
            vte.set_enable_fallback_scrolling(False)
        self._child_exited_id = vte.connect(
            "child-exited", self._on_child_exited
        )
        self._clipboard = TerminalClipboard(vte)
        self._key_press_id = vte.connect("key-press-event", self._on_key_press)
        vte.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK
                       | Gdk.EventMask.ENTER_NOTIFY_MASK)
        self._scroll_id = vte.connect("scroll-event", self._on_scroll)
        self._enter_id = vte.connect("enter-notify-event", self._on_pointer_enter)
        self._selection_id = vte.connect(
            "selection-changed", self._on_selection_changed
        )
        self.widget.add_named(vte, "terminal")
        vte.show()
        self._vte = vte

    def _remove_vte(self) -> None:
        self._stop_activity()
        if self._vte is None:
            return
        self._disconnect_vte_handlers()
        if self._cancellable is not None:
            self._cancellable.cancel()
            self._cancellable = None
        if self._clipboard is not None:
            self._clipboard.disconnect()
            self._clipboard = None
        self.widget.remove(self._vte)
        self._vte.destroy()
        self._vte = None

    def attach(self) -> None:
        if self._vte is None:
            self._create_vte()
        self.show_terminal()
        if self._vte is None or self._cancellable is None:
            return
        self._report_state(TerminalState.CONNECTING)
        args = build_spawn_arguments(
            self.project.path,
            self.terminal.session_name,
            self.tmux_path,
            self._cancellable,
            self._on_spawned,
        )
        self._vte.spawn_async(*args)

    def reattach(self) -> None:
        self._tearing_down = False
        self._remove_vte()
        self._create_vte()
        self.attach()

    def _on_spawned(self, widget, pid, error, user_data) -> None:
        if self._tearing_down or widget is not self._vte:
            return
        if error is not None or pid <= 0:
            self._report_state(TerminalState.UNKNOWN)
            if self.on_spawn_failed is not None:
                self.on_spawn_failed(error)
            return
        self._attached = True
        submit = self.history_submit
        if submit is not None:
            argv = history_pane_argv(self.tmux_path, self.terminal.session_name)
            self._history_wheel = HistoryWheel(
                lambda: submit(argv),
                self._scroll_history,
                lambda event: widget.get_mapped() and widget.event(event),
                lambda: self._history_request is None and not self._history_commands,
            )
            self._history_wheel.refresh()
        self._sync_activity()
        self._report_state(TerminalState.ATTACHED)

    def _on_reattach_clicked(self, *_args) -> None:
        self.click_reattach()

    # ---- clipboard -----------------------------------------------------

    def copy_selection(self) -> bool:
        if self._clipboard is None:
            return False
        return self._clipboard.copy_selection()

    def paste_from_clipboard(self) -> bool:
        if self._clipboard is None:
            return False
        return self._clipboard.paste_from_clipboard()

    def _on_selection_changed(self, *_args) -> None:
        if self._clipboard is not None:
            self._clipboard.on_selection_changed()

    def _on_key_press(self, widget, event) -> bool:
        if page := history_page_key(event.keyval, event.state):
            if self._attached and self.history_submit is not None:
                self._queue_history(history_page_argv(
                    self.tmux_path, self.terminal.session_name, page
                ))
            return True
        if self._clipboard is None:
            return False
        return self._clipboard.on_key_press(event)

    def _on_pointer_enter(self, _widget, _event) -> bool:
        if self._history_wheel is not None:
            self._history_wheel.refresh()
        return False

    def _on_scroll(self, _widget, event) -> bool:
        if self._history_wheel is None:
            return self.history_submit is not None and vertical_delta(event) is not None
        return self._history_wheel.scroll(event)

    def _scroll_history(self, pane: HistoryPane, steps: int) -> None:
        if self._vte is not None and self._vte.get_mapped():
            self._queue_history(history_wheel_argv(
                self.tmux_path, self.terminal.session_name, pane, steps
            ))

    def _on_child_exited(self, widget, status) -> None:
        if self._tearing_down:
            return
        self._stop_activity()
        self._report_state(TerminalState.UNKNOWN)
        try:
            code = os.waitstatus_to_exitcode(status)
        except Exception:
            code = status
        if self.on_exit is not None:
            self.on_exit(code)

    def grab_focus(self) -> None:
        if self._state == "terminal" and self._vte is not None:
            self._vte.grab_focus()
        elif self._reattach_button.get_visible():
            self._reattach_button.grab_focus()
        else:
            self.widget.grab_focus()

    def _disconnect_vte_handlers(self) -> None:
        if self._vte is None:
            return
        for attribute in (
            "_child_exited_id",
            "_key_press_id",
            "_selection_id",
            "_scroll_id",
            "_enter_id",
        ):
            handler_id = getattr(self, attribute)
            if handler_id is not None:
                try:
                    self._vte.disconnect(handler_id)
                except Exception:
                    pass
                setattr(self, attribute, None)

    def disconnect_handlers(self) -> None:
        """Detach callbacks without destroying the widget.

        Used when GTK is tearing the window down: VTE destroys the attachment
        client (SIGKILL) and would otherwise emit a misleading ``child-exited``.
        """
        self._tearing_down = True
        self._reattach_callback = None
        self._activity_callback = None
        self.on_state_changed = None
        self.on_exit = None
        self.on_spawn_failed = None
        self.history_submit = None
        self._stop_activity()
        self._disconnect_vte_handlers()
        if self._cancellable is not None:
            self._cancellable.cancel()
        if self._clipboard is not None:
            self._clipboard.disconnect()
            self._clipboard = None

    def destroy(self) -> None:
        """Disconnect handlers before destroying so teardown is not an exit."""
        self.disconnect_handlers()
        self._vte = None
        # Destroying the stack destroys the VTE child; doing both can warn on
        # an already-disposed instance.
        self.widget.destroy()
