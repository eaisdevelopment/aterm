"""Explicit management actions share the app's lifecycle and verified ownership paths."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import CancelledError
from pathlib import Path
from typing import TYPE_CHECKING

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

from aterm import dialogs
from aterm.atomicfile import write_atomic
from aterm.management_diagnostics import diagnostic_bytes
from aterm.model import iter_projects
from aterm.state import StateStore
from aterm.server_control import inspect_server_target, stop_server_verified
from aterm.startup_recovery import wait_for_startup_work
from aterm.tmux import TmuxError
from aterm.tmux_preferences import DEFAULT_HISTORY_LIMIT, MAX_HISTORY_LIMIT, load_tmux_preferences, save_tmux_preferences
from aterm.ui_style import role, run_dialog

if TYPE_CHECKING:
    from aterm.terminal_attachment import TerminalAttachment
    from aterm.workspace import Workspace


class ManagementActions:
    """No construction work; each explicit action holds a current lifecycle claim."""

    def __init__(self, store: StateStore, workspace: Workspace, *, attachment: TerminalAttachment,
                 close_terminal: Callable, config_path: Callable,
                 owners: Callable, begin: Callable, closing: Callable,
                 submit_file: Callable, submit_session: Callable, tmux_path: Callable,
                 after_server: Callable) -> None:
        self._store, self._workspace, self._attachment = store, workspace, attachment
        self._close_terminal, self._config_path, self._owners = close_terminal, config_path, owners
        self._begin, self._closing = begin, closing
        self._submit_file, self._submit_session, self._tmux_path = submit_file, submit_session, tmux_path
        self._after_server = after_server
        self._folder: str | None = None

    @property
    def available(self) -> bool:
        return not self._closing() and self._store.operation is None

    def _visible(self, name):
        return next(((project, terminal) for project in iter_projects(self._store.layout)
                     for terminal in project.terminals if terminal.session_name == name), None)

    def capabilities(self, name: str) -> tuple[bool, bool]:
        """Retained sessions use recovery; only a current visible client can detach."""
        live = self._visible(name)
        if self._closing() or self._store.operation is not None or live is None:
            return False, False
        tab = self._workspace.tab_for(live[0].id, live[1].id)
        return bool(tab is not None and tab.state() == 'terminal'), True

    def detach(self, name: str) -> None:
        live = self._visible(name)
        if live is not None and self.capabilities(name)[0]:
            self._attachment.detach(live[1].id)

    def close_terminal(self, name: str) -> None:
        live = self._visible(name)
        if live is not None and self.capabilities(name)[1]:
            self._close_terminal(live[1].id)

    def _run(self, parent, operation, action) -> bool:
        if self._closing() or not self._begin(operation):
            return False
        alive = [True]
        handler = parent.connect('destroy', lambda *_: alive.__setitem__(0, False))
        generation, owners = self._store.generation, self._owners()
        def current():
            return (alive[0] and not self._closing() and self._store.operation == operation
                    and generation == self._store.generation and owners == self._owners())
        try:
            return action(current, owners)
        except (OSError, ValueError, TmuxError, RuntimeError) as exc:
            if current():
                dialogs.show_error(parent, 'Management action could not finish', str(exc))
            return False
        except CancelledError:
            return False
        finally:
            self._store.release_operation(operation)
            if alive[0]:
                parent.disconnect(handler)

    def request_history(self, parent) -> bool:
        def change(current, _owners):
            previous = wait_for_startup_work(self._submit_file, lambda: load_tmux_preferences(self._config_path()))
            if not current():
                return False
            dialog = Gtk.Dialog(title='History for New Terminals', transient_for=parent, modal=True,
                                destroy_with_parent=True)
            dialog.add_buttons('_Cancel', Gtk.ResponseType.CANCEL, '_Save for New Terminals', Gtk.ResponseType.OK)
            dialog.set_default_response(Gtk.ResponseType.CANCEL)
            content = dialog.get_content_area()
            content.set_border_width(12)
            label = Gtk.Label(label='History lines per new ATerm terminal or Supervisor.\n'
                              'Existing pane histories keep their original capacity; saving does not clear them.', xalign=0)
            content.pack_start(label, False, False, 8)
            spin = Gtk.SpinButton.new_with_range(0, MAX_HISTORY_LIMIT, 1000)
            spin.set_value(previous.history_limit)
            spin.set_numeric(True)
            spin.get_accessible().set_name('History lines for new terminals')
            content.pack_start(spin, False, False, 8)
            content.show_all()
            try:
                if run_dialog(dialog) != Gtk.ResponseType.OK or not current():
                    return False
                spin.update()
                limit = spin.get_value_as_int()
            finally:
                dialog.destroy()
            wait_for_startup_work(self._submit_file, lambda: save_tmux_preferences(self._config_path(), previous, limit))
            return current()
        return self._run(parent, 'saving terminal history settings', change)

    def request_export(self, parent, inventory, events) -> bool:
        def export(current, _owners):
            payload = diagnostic_bytes(inventory, events)
            if not dialogs.confirm(parent, 'Export management diagnostics?',
                    'The file includes server PID/start identity, CPU/RSS counters, session/pane IDs, '
                    'project/terminal labels, ownership, history counts and up to 32 observed events.\n\n'
                    'Terminal contents, entered commands, clipboard, credentials and file contents are excluded. '
                    'Choose a new filename; existing files are never replaced.', '_Export…') or not current():
                return False
            chooser = Gtk.FileChooserNative(title='Export Management Diagnostics…', transient_for=parent,
                modal=True, action=Gtk.FileChooserAction.SAVE, accept_label='_Export', cancel_label='_Cancel')
            chooser.set_current_folder(self._folder or str(Path.home()))
            chooser.set_current_name('aterm-diagnostics.json')
            try:
                chosen = chooser.get_filename() if chooser.run() == Gtk.ResponseType.ACCEPT else None
            finally:
                chooser.destroy()
            if chosen is None or not current():
                return False
            path = Path(chosen)
            self._folder = str(path.parent)
            wait_for_startup_work(self._submit_file, lambda: write_atomic(path, payload, replace_existing=False))
            if current():
                dialogs.show_info(parent, 'Diagnostics exported', str(path))
            return current()
        return self._run(parent, 'exporting management diagnostics', export)

    def request_server(self, parent, *, restart: bool = False) -> bool:
        def control(current, owners):
            path = self._tmux_path()
            if not path:
                raise TmuxError('tmux is unavailable')
            target = wait_for_startup_work(self._submit_session, lambda: inspect_server_target(path, owners))
            if not current() or not self._confirm_server(parent, target, restart) or not current():
                return False
            limit = DEFAULT_HISTORY_LIMIT
            if restart:
                preference = wait_for_startup_work(self._submit_file, lambda: load_tmux_preferences(self._config_path()))
                limit = preference.history_limit
            if not current():
                return False
            result = wait_for_startup_work(self._submit_session, lambda: stop_server_verified(
                path, target, owners, still_current=current, restart=restart,
                config_path=self._config_path(), history_limit=limit))
            if not current():
                return False
            dialogs.show_info(parent, 'Server restarted empty' if result.restarted else 'Server stopped',
                              'The listed sessions have ended. Their programs were not restored.' +
                              (' Some processes could not be verified and may still be running.'
                               if result.uncertain_processes else ''))
            return True
        success = self._run(parent, 'restarting the tmux server' if restart else 'stopping the tmux server', control)
        if success:
            self._after_server()
        return success

    @staticmethod
    def _confirm_server(parent, target, restart):
        dialog = Gtk.Dialog(title='Restart ATerm tmux Server?' if restart else 'Stop ATerm tmux Server?',
                            transient_for=parent, modal=True, destroy_with_parent=True)
        dialog.set_default_size(720, 430)
        dialog.add_button('_Cancel', Gtk.ResponseType.CANCEL)
        button = dialog.add_button('_Restart Empty Server' if restart else '_Stop Server', Gtk.ResponseType.OK)
        button.get_style_context().add_class('destructive-action')
        dialog.set_default_response(Gtk.ResponseType.CANCEL)
        content = dialog.get_content_area()
        content.set_border_width(12)
        server = target.inventory.server
        label = Gtk.Label(label=f'ATerm dedicated server · PID {server.pid} · start ticks {server.start_ticks}\n'
                          f'{len(target.targets)} sessions will end, including retained terminals and Supervisor.\n'
                          'This terminates the listed sessions and their programs. '
                          + ('Restart creates an empty server; it cannot restore programs.' if restart else
                             'Reopening ATerm cannot restore these programs.'), xalign=0)
        label.set_line_wrap(True)
        content.pack_start(label, False, False, 8)
        model = Gtk.ListStore(str, str, int, int)
        for row in target.inventory.sessions:
            model.append((row.label, row.identity.name, row.panes, row.clients))
        table = Gtk.TreeView(model=model)
        table.get_accessible().set_name('Complete server stop scope')
        for index, title in enumerate(('Project / terminal', 'Session', 'Panes', 'Clients')):
            table.append_column(Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=index))
        role(table, 'list')
        scroll = Gtk.ScrolledWindow()
        scroll.add(table)
        content.pack_start(scroll, True, True, 8)
        content.show_all()
        try:
            return run_dialog(dialog) == Gtk.ResponseType.OK
        finally:
            dialog.destroy()
