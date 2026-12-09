"""Fit sidebar chrome to its text and window allocation without moving focus."""

from __future__ import annotations

from typing import TYPE_CHECKING

from gi.repository import GLib, Gtk

if TYPE_CHECKING:
    from aterm.resource_view import ResourceView


class ResponsiveSidebar:
    """Reflow on window/text changes; leave divider adjustments alone between them."""

    def __init__(self, split: Gtk.Paned, panel: Gtk.Paned, content: Gtk.Widget,
                 resources: ResourceView) -> None:
        self.split, self.panel, self.content, self.resources = split, panel, content, resources
        self._horizontal = None
        self._vertical = None
        self._source = None
        self._closed = False
        split.connect("size-allocate", self._queue)
        split.connect("notify::position", self._queue)
        panel.connect("size-allocate", self._queue)
        content.connect("size-allocate", self._queue)
        resources.table.connect("style-updated", self._queue)
        split.connect("destroy", self._close)

    def _queue(self, *_args) -> None:
        if not self._closed and self._source is None:
            self._source = GLib.idle_add(self._fit)

    def _fit(self) -> bool:
        self._source = None
        if self._closed or not self.panel.get_visible():
            return GLib.SOURCE_REMOVE
        width, height = self.split.get_allocated_width(), self.panel.get_allocated_height()
        if width < 2 or height < 2:
            return GLib.SOURCE_REMOVE
        columns = self.resources.preferred_column_widths()
        total = self.split.get_toplevel().get_allocated_width()
        cap = max(1, total * 15 // 100)
        key = width, total, columns
        # GTK themes can allocate a different separator width from the legacy
        # handle-size style property. Use the actual child allocations.
        handle = max(0, width - self.split.get_child1().get_allocated_width()
                     - self.panel.get_allocated_width())
        position = max(0, width - handle - cap)
        if key != self._horizontal or self.split.get_position() < position:
            self._horizontal = key
            # Owner rule: even a manual drag or large interface font must not
            # take more than 15% of the whole ATerm allocation from terminals.
            self.split.set_position(position)
        right = self.panel.get_allocated_width()
        self.resources.fit_columns(max(1, right - 14))
        minimum = self.content.get_preferred_height_for_width(max(1, right))[0]
        key = height, right, columns, minimum
        if key != self._vertical:
            self._vertical = key
            handle = self.panel.style_get_property("handle-size")
            top = self.panel.get_child1().get_preferred_height_for_width(max(1, right))[0]
            # Reserve the bounded resource summary, four-row process viewport
            # and event labels before giving spare height to Supervisor.
            self.panel.set_position(max(top, min(height // 2, height - handle - minimum)))
        return GLib.SOURCE_REMOVE

    def _close(self, *_args) -> None:
        self._closed = True
        if self._source is not None:
            GLib.source_remove(self._source)
            self._source = None
