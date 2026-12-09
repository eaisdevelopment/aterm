"""Present bounded read-only samples without blocking GTK or retaining old results."""

from __future__ import annotations

import os
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import Future

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from aterm.resource_monitor import (  # noqa: E402
    INTERVAL, STALE_SECONDS, ResourceSampler, Sample, project_level, sorted_processes,
)
from aterm.ui_style import key_values, role  # noqa: E402


def size_text(value: int | None) -> str:
    if value is None:
        return "unavailable"
    if value >= 2**30:
        return f"{value / 2**30:.2f} GiB"
    return f"{value / 2**20:.1f} MiB"


class ResourceView(Gtk.Box):
    """One in-flight worker, bounded visible rows, explicit unavailable and stale state."""

    def __init__(
        self, submit: Callable[..., None], tmux_path: Callable[[], str | None],
        owners: Callable[[], dict[str, tuple[str, str]]],
        badges: Callable[[dict[str, tuple[str, str, str]]], None],
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        self.set_border_width(6)
        self.get_accessible().set_name("System resources and ATerm events")
        self._submit, self._tmux_path = submit, tmux_path
        self._owners, self._badges = owners, badges
        self._sampler = ResourceSampler()
        self._sample: Sample | None = None
        self._busy = False
        self._closed = False
        self._failed = False
        self._sources: list[int] = []
        self._stale_badges = False
        self._request_owners = None
        self._sort_column = "rss"
        self._sort_descending = True
        self._sort_selected = False
        self._sort_columns: dict[str, Gtk.TreeViewColumn] = {}
        self.freshness = self._label("Resources not sampled yet")
        self.host = self._label("Host CPU / memory unavailable")
        self.application = self._label("ATerm / tmux unavailable")
        self.state = self._label("Sessions / events unavailable")
        self.set_tooltip_text(
            "Samples every 5 seconds; stale after 15 seconds. CPU 100% = one logical CPU "
            "for a process. RAM is RSS: shared pages can appear in several processes. "
            "Unassigned includes workloads outside the current verified pane ancestry. "
            "No terminal contents or commands are read."
        )
        self.model = Gtk.ListStore(str, str, str, str, str)
        self.table = Gtk.TreeView(model=self.model)
        role(self.table, "list")
        self.table.get_accessible().set_name("Processes sorted by RAM, largest first")
        for index, title in enumerate(("PID", "Process", "CPU", "RAM (RSS)", "Project / terminal")):
            renderer = Gtk.CellRendererText()
            if index in (1, 4):
                renderer.set_property("ellipsize", Pango.EllipsizeMode.END)
            column = Gtk.TreeViewColumn(title, renderer, text=index)
            heading = Gtk.Label(label=title)
            role(heading, "field")
            column.set_widget(heading)
            heading.show()
            column.set_resizable(True)
            column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
            column.set_fixed_width((65, 120, 65, 95, 180)[index])
            sort_key = {1: "name", 2: "cpu", 3: "rss"}.get(index)
            if sort_key is not None:
                column.set_clickable(True)
                column.connect("clicked", self._sort_clicked, sort_key)
                self._sort_columns[sort_key] = column
            self.table.append_column(column)
        self._column_text_sizes = ()
        self._fitted_column_sizes = ()
        self.table.connect("style-updated", self._size_columns_for_text)
        self.table.set_has_tooltip(True)
        self.table.connect("query-tooltip", self._process_tooltip)
        self._compact_sort = {}
        self._compact_controls = Gtk.FlowBox()
        self._compact_controls.set_selection_mode(Gtk.SelectionMode.NONE)
        self._compact_controls.set_min_children_per_line(1)
        self._compact_controls.set_max_children_per_line(3)
        for key, title in (("name", "Process"), ("cpu", "CPU"), ("rss", "RAM")):
            button = Gtk.Button(label=title)
            button.connect("clicked", self._sort_clicked, key)
            self._compact_controls.add(button)
            self._compact_sort[key] = button
        self._compact_controls.show_all()
        self._compact_controls.hide()
        self._compact_controls.set_no_show_all(True)
        self.pack_start(self._compact_controls, False, False, 0)
        self.compact_table = Gtk.TreeView(model=self.model)
        role(self.compact_table, "list")
        self.compact_table.set_headers_visible(False)
        self._compact_cell = Gtk.CellRendererText()
        self._compact_cell.set_property("wrap-mode", Pango.WrapMode.WORD_CHAR)
        self._compact_column = Gtk.TreeViewColumn("Process details", self._compact_cell)
        self._compact_width = None
        self._compact_column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        self._compact_column.set_cell_data_func(self._compact_cell, self._render_compact)
        self.compact_table.append_column(self._compact_column)
        self._process_stack = Gtk.Stack()
        self._process_stack.set_hhomogeneous(False)
        self._process_stack.set_vhomogeneous(False)
        self._process_stack.add_named(self.table, "table")
        self._process_stack.add_named(self.compact_table, "compact")
        self._update_sort_indicators()
        scroll = Gtk.ScrolledWindow()
        self._process_scroll = scroll
        scroll.set_min_content_height(96)
        scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        scroll.add(self._process_stack)
        self.pack_start(scroll, True, True, 0)
        self.events = self._label("No lifecycle observations yet")
        self.events.set_selectable(True)
        self.connect("destroy", lambda *_: self.close())

    def _label(self, text: str) -> Gtk.Label:
        label = Gtk.Label(label=text, xalign=0)
        label.set_line_wrap(True)
        label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_width_chars(1)
        label.set_max_width_chars(55)
        self.pack_start(label, False, False, 0)
        return label

    def _size_columns_for_text(self, table: Gtk.TreeView) -> None:
        """Keep numeric fields whole when desktop/interface text size increases."""
        examples = ("4294967295", "Process 000000", "100000.0%", "9999.99 GiB", "Project / terminal")
        widths = tuple(max(default, table.create_pango_layout(text).get_pixel_size()[0] + 24)
                       for default, text in zip((65, 120, 65, 95, 180), examples))
        if widths == self._column_text_sizes:
            return  # A sample/selection refresh must preserve manual column resizing.
        self._column_text_sizes = widths
        self._fitted_column_sizes = ()
        for column, width in zip(table.get_columns(), widths):
            column.set_fixed_width(width)
        if hasattr(self, "_process_scroll"):
            height = table.create_pango_layout("Process").get_pixel_size()[1]
            self._process_scroll.set_min_content_height(max(96, 4 * height + 36))

    def preferred_column_widths(self) -> tuple[int, ...]:
        """Natural column widths reflect actual desktop and interface text size."""
        self._size_columns_for_text(self.table)
        return self._column_text_sizes

    def fit_columns(self, width: int) -> None:
        """Use full vertical process details when columns cannot fit the width."""
        widths = list(self.preferred_column_widths())
        compact = sum(widths) > width
        self._compact_controls.set_visible(compact)
        self._process_stack.set_visible_child_name("compact" if compact else "table")
        if width != self._compact_width:
            self._compact_width = width
            self._compact_column.set_fixed_width(max(1, width))
            self._compact_cell.set_property("wrap-width", max(1, width - 12))
        sizes = tuple(widths)
        if sizes != self._fitted_column_sizes:
            self._fitted_column_sizes = sizes
            for column, size in zip(self.table.get_columns(), sizes):
                column.set_fixed_width(size)

    @staticmethod
    def _render_compact(_column, cell, model, row, _data) -> None:
        pid, process, cpu, ram, owner = model[row]
        cell.set_property("text", f"{process}\nPID {pid}\nCPU {cpu}\nRAM {ram}\n{owner}")

    def _process_tooltip(self, table, x, y, keyboard, tooltip) -> bool:
        found, _x, _y, model, path, row = table.get_tooltip_context(x, y, keyboard)
        if not found:
            return False
        tooltip.set_text("\n".join(f"{name}: {model[row][index]}" for index, name in enumerate(
            ("PID", "Process", "CPU", "RAM (RSS)", "Project / terminal"))))
        table.set_tooltip_row(tooltip, path)
        return True

    def start(self) -> None:
        if self._sources or self._closed:
            return
        self.refresh()
        self._sources = [GLib.timeout_add_seconds(INTERVAL, self.refresh),
                         GLib.timeout_add_seconds(1, self._age)]

    def refresh(self) -> bool:
        if self._closed:
            return GLib.SOURCE_REMOVE
        if not self._busy:
            self._busy = True
            owners = self._owners()  # Copy GTK-owned layout context before the worker.
            self._request_owners = owners
            tmux_path = self._tmux_path()
            try:
                self._submit(lambda: self._sampler.sample(tmux_path, owners, os.getpid()), self._finish)
            except Exception:
                self._busy = False
                self._failed = True
        self._age()
        return GLib.SOURCE_CONTINUE

    def _finish(self, future: Future[Sample]) -> bool:
        if self._closed:
            return GLib.SOURCE_REMOVE
        self._busy = False
        if self._request_owners is not None and self._request_owners != self._owners():
            # A layout load can replace identical project IDs with different
            # terminals. Never paint its indicators from the previous layout.
            self._failed = True
            self._age()
            self.refresh()
            return GLib.SOURCE_REMOVE
        try:
            self._sample = future.result()
            self._failed = False
        except Exception:
            self._failed = True
            self._age()
            return GLib.SOURCE_REMOVE
        sample = self._sample
        cpu = f"{sample.host_cpu:.1f}%" if sample.host_cpu is not None else "warming up"
        ram = "unavailable"
        if sample.memory_total is not None and sample.memory_available is not None:
            ram = f"{size_text(sample.memory_total - sample.memory_available)} / {size_text(sample.memory_total)}"
        swap = "unavailable"
        if sample.swap_total is not None and sample.swap_free is not None:
            swap = f"{size_text(sample.swap_total - sample.swap_free)} / {size_text(sample.swap_total)}"
        load = " / ".join(f"{n:.2f}" for n in sample.load) if sample.load else "unavailable"
        key_values(self.host, [("Host CPU", cpu), ("Load", load), ("RAM", ram), ("Swap", swap)])
        app = next((p for p in sample.processes if p.pid == os.getpid()), None)
        servers = {p.server_pid for p in sample.panes}
        server = [p for p in sample.processes if p.pid in servers]
        key_values(self.application, [
            ("ATerm", size_text(app.rss if app else None)),
            ("tmux server", size_text(sum(p.rss for p in server) if server else None)),
            ("History storage", size_text(sum(p.history_bytes for p in sample.panes) if sample.tmux_complete else None)),
        ])
        sessions = str(len({p.session for p in sample.panes})) if sample.tmux_complete else "unavailable or partial"
        terminals = str(len(sample.panes)) if sample.tmux_complete else f"{len(sample.panes)} verified; partial"
        key_values(self.state, [("Sessions", sessions), ("Terminals", terminals),
                               ("Events this run", str(self._sampler.event_count))])
        self._render_processes()
        self.events.set_text("\n".join(event.text() for event in sample.events[-3:])
                             or "No lifecycle transitions observed")
        totals = defaultdict(lambda: [0.0, 0, True])
        for process in sample.processes:
            if process.project_id:
                values = totals[process.project_id]
                values[0] += process.cpu or 0
                values[1] += process.rss
                values[2] = values[2] and process.cpu is not None
        badges = {}
        projects = {p for p, _ in self._owners().values()}
        for project in projects:
            values = totals.get(project)
            if (values is None or not values[2] or not sample.tmux_complete
                    or not sample.process_complete):
                badges[project] = ("Unknown", "#757575", "Resource attribution unavailable or partial")
                continue
            level, colour = project_level(values[0], values[1])
            detail = (f"{level} resources: CPU {values[0]:.1f}% (100% = one CPU); "
                      f"summed RSS {size_text(values[1])}, shared pages may repeat. "
                      "Elevated: CPU ≥50% or RSS ≥2 GiB. High: CPU ≥100% or RSS ≥4 GiB. "
                      "These thresholds describe usage, not a fault.")
            badges[project] = level, colour, detail
        self._badges(badges)
        self._stale_badges = False
        self._age()
        return GLib.SOURCE_REMOVE

    def _sort_clicked(self, _column: Gtk.TreeViewColumn, key: str) -> None:
        self._sort_descending = (not self._sort_descending
                                 if self._sort_selected and self._sort_column == key
                                 else False)
        self._sort_column = key
        self._sort_selected = True
        self._update_sort_indicators()
        self._render_processes()

    def _update_sort_indicators(self) -> None:
        for key, column in self._sort_columns.items():
            column.set_sort_indicator(key == self._sort_column)
            column.set_sort_order(Gtk.SortType.DESCENDING if self._sort_descending
                                  else Gtk.SortType.ASCENDING)
        heading = {"name": "Process", "cpu": "CPU", "rss": "RAM"}[self._sort_column]
        direction = "descending" if self._sort_descending else "ascending"
        self.table.get_accessible().set_name(f"Processes sorted by {heading}, {direction}")
        self.compact_table.get_accessible().set_name(f"Processes sorted by {heading}, {direction}")
        for key, button in self._compact_sort.items():
            title = {"name": "Process", "cpu": "CPU", "rss": "RAM"}[key]
            arrow = (" ↓" if self._sort_descending else " ↑") if key == self._sort_column else ""
            button.set_label(title + arrow)
            # GtkButton.set_label can replace its child; restore the wrapping
            # and role on that actual label after every sort-arrow change.
            label = button.get_child()
            label.set_line_wrap(True)
            label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            label.set_width_chars(1)
            label.set_max_width_chars(10)
            role(label, "field")

    def _render_processes(self) -> None:
        if self._sample is None:
            return
        self.model.clear()
        for process in sorted_processes(self._sample.processes, self._sort_column,
                                         self._sort_descending):
            percent = "—" if process.cpu is None else f"{process.cpu:.1f}%"
            self.model.append((str(process.pid), process.name, percent,
                               size_text(process.rss), process.owner))

    def _age(self) -> bool:
        if self._closed:
            return GLib.SOURCE_REMOVE
        age = time.monotonic() - self._sample.captured if self._sample else None
        stale = self._failed or age is None or age >= STALE_SECONDS
        if age is None:
            message = "Resources unavailable" if self._failed else "Sampling resources…"
        else:
            message = f"{'Stale' if stale else 'Fresh'} · sampled {int(age)}s ago"
        if self._sample and self._sample.note:
            message += " · " + self._sample.note
        self.freshness.set_text(message)
        if stale and not self._stale_badges:
            self._badges({p: ("Unknown", "#757575", "Resource readings stale or unavailable")
                          for p, _ in self._owners().values()})
            self._stale_badges = True
        return GLib.SOURCE_CONTINUE

    def close(self) -> None:
        self._closed = True
        for source in self._sources:
            GLib.source_remove(source)
        self._sources.clear()
