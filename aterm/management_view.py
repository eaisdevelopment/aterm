"""An on-demand native inventory window; observations never submit terminal input."""

from __future__ import annotations

from concurrent.futures import Future
import time

from gi.repository import GLib, Gtk

from aterm.management import Inventory, ManagedSession, read_inventory, verified_owned_selection
from aterm.resource_view import size_text


class ManagementWindow(Gtk.Window):
    """Discard late results after close and reverify a selection before navigation."""

    def __init__(self, parent, *, submit, tmux_path, owners, generation,
                 open_terminal, recover, events, actions=None) -> None:
        super().__init__(title="tmux & Sessions", transient_for=parent,
                         destroy_with_parent=True)
        self.set_default_size(850, 520)
        self._submit, self._tmux_path = submit, tmux_path
        self._owners, self._generation = owners, generation
        self._open_terminal, self._recover, self._events = open_terminal, recover, events
        self._actions = actions
        self._closed = False
        self._busy = False
        self._reading = False
        self._setting = False
        self._inventory: Inventory | None = None
        self._previous: Inventory | None = None
        self._context = None
        self._rows: dict[str, ManagedSession] = {}
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        content.set_border_width(12)
        self.add(content)
        self.summary = Gtk.Label(label="Reading ATerm's dedicated tmux server…", xalign=0)
        self.summary.set_line_wrap(True)
        content.pack_start(self.summary, False, False, 0)
        self.detail = Gtk.Label(xalign=0)
        self.detail.set_line_wrap(True)
        self.detail.set_selectable(True)
        content.pack_start(self.detail, False, False, 0)
        self.model = Gtk.ListStore(str, str, str, str, str, str, str)
        self.table = Gtk.TreeView(model=self.model)
        self.table.get_accessible().set_name("Sessions on ATerm's dedicated server")
        for index, title in enumerate(("Session", "Project / terminal", "Ownership", "Clients", "Terminals", "History", "Capacity / pane")):
            column = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=index)
            column.set_resizable(True)
            self.table.append_column(column)
        self.table.get_selection().connect("changed", self._selection_changed)
        scroll = Gtk.ScrolledWindow()
        scroll.add(self.table)
        content.pack_start(scroll, True, True, 0)
        self.status = Gtk.Label(xalign=0)
        self.status.set_line_wrap(True)
        content.pack_start(self.status, False, False, 0)
        controls = Gtk.Box(spacing=8)
        self.open_button = Gtk.Button(label="Open Terminal")
        self.open_button.connect("clicked", self._open)
        controls.pack_start(self.open_button, False, False, 0)
        self.detach_button = Gtk.Button(label='Detach Here')
        self.detach_button.connect('clicked', lambda *_: self._open(action='detach'))
        controls.pack_start(self.detach_button, False, False, 0)
        self.close_button = Gtk.Button(label='Close Session…')
        self.close_button.connect('clicked', lambda *_: self._open(action='close'))
        controls.pack_start(self.close_button, False, False, 0)
        self.recover_button = Gtk.Button(label="Recover Terminals…")
        self.recover_button.connect("clicked", lambda *_: self._recover())
        controls.pack_start(self.recover_button, False, False, 0)
        self.refresh_button = Gtk.Button(label="Refresh")
        self.refresh_button.connect("clicked", lambda *_: self.refresh())
        controls.pack_start(self.refresh_button, False, False, 0)
        self.close_window_button = Gtk.Button.new_with_mnemonic('_Close')
        self.close_window_button.connect('clicked', lambda *_: self.destroy())
        controls.pack_end(self.close_window_button, False, False, 0)
        content.pack_start(controls, False, False, 0)
        settings = Gtk.Box(spacing=8)
        self.history_button = Gtk.Button(label='History for New Terminals…')
        self.history_button.connect('clicked', lambda *_: self._run_setting('history'))
        self.export_button = Gtk.Button(label='Export Diagnostics…')
        self.export_button.connect('clicked', lambda *_: self._run_setting('export'))
        for button in (self.history_button, self.export_button):
            button.set_sensitive(actions is not None)
            settings.pack_start(button, False, False, 0)
        content.pack_start(settings, False, False, 0)
        advanced = Gtk.Expander(label='Advanced · ends running programs')
        advanced_box = Gtk.Box(spacing=8)
        self.stop_button = Gtk.Button(label='Stop Server…')
        self.restart_button = Gtk.Button(label='Restart Empty Server…')
        self.stop_button.connect('clicked', lambda *_: self._run_setting('stop'))
        self.restart_button.connect('clicked', lambda *_: self._run_setting('restart'))
        advanced_box.pack_start(self.stop_button, False, False, 0)
        advanced_box.pack_start(self.restart_button, False, False, 0)
        advanced.add(advanced_box)
        content.pack_start(advanced, False, False, 0)
        diagnostics = Gtk.Expander(label="Diagnostics · raw session and terminal identifiers")
        self.diagnostics = Gtk.Label(xalign=0)
        self.diagnostics.set_selectable(True)
        self.diagnostics.set_line_wrap(True)
        diagnostics.add(self.diagnostics)
        content.pack_start(diagnostics, False, False, 0)
        self.connect("destroy", self._destroyed)
        self._source = GLib.timeout_add_seconds(5, self.refresh)
        self._age_source = GLib.timeout_add_seconds(1, self._age)
        from aterm.ui_style import role, style_dialog
        role(self.summary, "heading")
        role(self.table, "list")
        role(self.status, "secondary")
        style_dialog(self)
        self._selection_changed()
        self.refresh()

    def _destroyed(self, *_args) -> None:
        self._closed = True
        for source in (self._source, self._age_source):
            GLib.source_remove(source)

    def refresh(self) -> bool:
        if self._closed:
            return GLib.SOURCE_REMOVE
        if self._busy or self._setting:
            return GLib.SOURCE_CONTINUE
        self._busy = True
        self._reading = True
        owners = self._owners()
        generation = self._generation()
        self.refresh_button.set_sensitive(False)
        self.open_button.set_sensitive(False)
        self.detach_button.set_sensitive(False)
        self.close_button.set_sensitive(False)
        self._selection_changed()
        path = self._tmux_path()
        self._submit(lambda: read_inventory(path, owners), self._finish, generation, owners)
        return GLib.SOURCE_CONTINUE

    def _finish(self, future: Future, generation: int, owners: dict) -> bool:
        if self._closed:
            return GLib.SOURCE_REMOVE
        self._busy = False
        self._reading = False
        self.refresh_button.set_sensitive(True)
        if generation != self._generation() or owners != self._owners():
            self._context = None
            self.status.set_text("Workspace changed; refreshing associations…")
            self.refresh()
            return GLib.SOURCE_REMOVE
        try:
            inventory = future.result()
        except Exception:
            self._context = None
            self.status.set_text("Inventory unavailable; previous observations retained")
            self._selection_changed()
            return GLib.SOURCE_REMOVE
        selected = self._selected_name()
        self._previous, self._inventory = self._inventory, inventory
        self._context = generation, owners
        self._rows = {row.identity.name: row for row in inventory.sessions}
        self.model.clear()
        for row in inventory.sessions:
            limits = {pane.history_limit for pane in row.pane_details}
            capacity = (str(next(iter(limits))) if len(limits) == 1 else
                        f'{min(limits)}–{max(limits)}' if limits else 'unavailable')
            iterator = self.model.append((row.identity.name, row.label,
                                         "Owned" if row.owned else "Inspect only",
                                         str(row.clients), str(row.panes), size_text(row.history_bytes), capacity))
            if row.identity.name == selected:
                self.table.get_selection().select_iter(iterator)
        server = inventory.server
        cpu = "unavailable"
        previous = self._previous
        if (server and previous and previous.server
                and (server.pid, server.start_ticks) == (previous.server.pid, previous.server.start_ticks)
                and inventory.captured > previous.captured and server.ticks >= previous.server.ticks):
            from aterm.resource_monitor import TICKS
            cpu = f"{100 * (server.ticks-previous.server.ticks) / TICKS / (inventory.captured-previous.captured):.1f}%"
        uptime = f"{int(inventory.uptime)}s" if inventory.uptime is not None else "unavailable"
        self.summary.set_text("ATerm tmux server · " + (
            "Running" if inventory.present else "Not running" if inventory.present is False else "Unavailable"))
        self.detail.set_text(
            f"PID {server.pid if server else 'unavailable'} · Start ticks {server.start_ticks if server else 'unavailable'} · Uptime {uptime}\n"
            f"Server CPU {cpu} · Server RSS {size_text(server.rss if server else None)}\n"
            f"{len(inventory.sessions)} observed sessions · "
            f"{sum(row.clients for row in inventory.sessions)} clients · "
            f"History {size_text(sum(row.history_bytes for row in inventory.sessions))}\n"
            "Server RSS excludes pane programs. History is reported storage, not total server RAM."
        )
        self.diagnostics.set_text("\n".join(event.text(diagnostic=True) for event in self._events())
                                  or "No observed terminal transitions this run")
        self._age()
        self._selection_changed()
        return GLib.SOURCE_REMOVE

    def _selected_name(self) -> str | None:
        model, iterator = self.table.get_selection().get_selected()
        return model.get_value(iterator, 0) if iterator is not None else None

    def _selection_changed(self, *_args) -> None:
        row = self._rows.get(self._selected_name())
        self.open_button.set_sensitive(bool(row and row.owned and self._current() and not self._busy and not self._setting))
        self.open_button.set_tooltip_text("Open the existing owned tab. Retained terminals use Recover Terminals.")
        valid = bool(row and row.owned and self._current() and not self._busy and not self._setting and self._actions is not None)
        detach, close = self._actions.capabilities(row.identity.name) if valid else (False, False)
        self.detach_button.set_sensitive(valid and detach)
        self.close_button.set_sensitive(valid and close)
        self.detach_button.set_tooltip_text("Detach only this app's client. The session and programs keep running.")
        self.close_button.set_tooltip_text("Confirm closing a visible owned terminal. Retained terminals use Recover Terminals first.")
        available = bool(self._actions is not None and self._actions.available and not self._setting)
        # Configuration and an immutable diagnostic snapshot do not depend on
        # the in-flight observation. Disabling their focused buttons on every
        # periodic read can discard the user's next Space/Return activation.
        settings_available = available and (not self._busy or self._reading)
        self.history_button.set_sensitive(settings_available)
        self.export_button.set_sensitive(settings_available and self._inventory is not None)
        server_action = bool(available and not self._busy and self._current()
                             and self._inventory.present and not any(not item.owned for item in self._inventory.sessions))
        for button in (self.stop_button, self.restart_button):
            button.set_sensitive(server_action)
            button.set_tooltip_text('Requires a complete owned scope; unknown or stale sessions prevent Stop/Restart.')

    def _current(self) -> bool:
        return bool(self._inventory and self._inventory.complete
                    and time.monotonic() - self._inventory.captured < 15
                    and self._context == (self._generation(), self._owners()))

    def _age(self) -> bool:
        if self._closed:
            return GLib.SOURCE_REMOVE
        inventory = self._inventory
        if inventory:
            age = max(0, int(time.monotonic() - inventory.captured))
            self.status.set_text(f"{'Fresh' if self._current() else 'Stale or partial'} · sampled {age}s ago"
                                 + (" · " + inventory.note if inventory.note else ""))
        self._selection_changed()
        return GLib.SOURCE_CONTINUE

    def _open(self, *_args, action='open') -> None:
        if not self._current() or self._busy or self._setting:
            return
        name, before, context = self._selected_name(), self._inventory, self._context
        if not name:
            return
        self._busy = True
        self._selection_changed()
        path, owners = self._tmux_path(), self._owners()
        self._submit(lambda: read_inventory(path, owners), self._finish_open, before, context, name, action)

    def _finish_open(self, future: Future, before: Inventory, context, name: str, action='open') -> bool:
        if self._closed:
            return GLib.SOURCE_REMOVE
        self._busy = False
        try:
            valid = context == (self._generation(), self._owners()) and verified_owned_selection(before, future.result(), name)
        except Exception:
            valid = False
        if valid:
            if action == 'open':
                self._open_terminal(name)
            elif self._actions is not None and action in ('detach', 'close'):
                getattr(self._actions, 'detach' if action == 'detach' else 'close_terminal')(name)
        else:
            self.status.set_text("Session or ownership changed; refresh before this action")
        self._selection_changed()
        return GLib.SOURCE_REMOVE

    def _run_setting(self, action) -> None:
        observation_only = action in ('history', 'export')
        if (self._actions is None or self._closed or self._setting
                or (self._busy and not (observation_only and self._reading))
                or (action == 'export' and self._inventory is None)):
            return
        self._setting = True
        if not observation_only:
            self._busy = True
        self._selection_changed()
        try:
            if action == 'history':
                self._actions.request_history(self)
            elif action == 'export':
                self._actions.request_export(self, self._inventory, tuple(self._events()))
            elif action in ('stop', 'restart'):
                self._actions.request_server(self, restart=action == 'restart')
        finally:
            self._setting = False
            if not observation_only:
                self._busy = False
            if not self._closed:
                self.refresh()
