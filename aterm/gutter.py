"""Place visible line numbers in the viewer's own left border window."""

from __future__ import annotations

from dataclasses import dataclass

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

LEFT = Gtk.TextWindowType.LEFT
LEFT_PADDING = 4
RIGHT_PADDING = 6


@dataclass
class _NumberLabel:
    widget: Gtk.Label
    top: int


class LineNumberGutter:
    """Reuse a label for each visible line and use the actual text geometry."""

    def __init__(self, view: Gtk.TextView, vertical: Gtk.Adjustment) -> None:
        self._view = view
        self._vertical = vertical
        self._buffer = view.get_buffer()
        self._labels: list[_NumberLabel] = []
        self._refresh_source = 0
        self._visible = False
        self._digits = 0
        self._width = 0
        self._buffer_handler = self._buffer.connect("changed", self._queue_refresh)
        self._scroll_handler = vertical.connect("value-changed", self._queue_refresh)
        view.connect("map", self._queue_refresh)
        view.connect_after("size-allocate", self._queue_refresh)
        view.connect("style-updated", self._style_updated)
        view.connect("destroy", self._destroy)

    def get_visible(self) -> bool:
        return self._visible

    def set_visible(self, visible: bool) -> None:
        if visible == self._visible:
            return
        self._visible = visible
        if visible:
            self._queue_refresh()
        else:
            self._cancel_refresh()
            self._trim_labels(0)
            self._view.set_border_window_size(LEFT, 0)

    def _cancel_refresh(self) -> None:
        if self._refresh_source:
            GLib.source_remove(self._refresh_source)
            self._refresh_source = 0

    def _destroy(self, _view: Gtk.TextView) -> None:
        self._visible = False
        self._cancel_refresh()
        self._buffer.disconnect(self._buffer_handler)
        self._vertical.disconnect(self._scroll_handler)
        self._labels.clear()

    def _style_updated(self, _view: Gtk.TextView) -> None:
        self._digits = 0
        self._queue_refresh()

    def _queue_refresh(self, *_args) -> None:
        if self._visible and self._view.get_mapped() and not self._refresh_source:
            # Follow GTK's layout and redraw work without waiting for the
            # background validation of every line in a newly opened file.
            self._refresh_source = GLib.idle_add(
                self._refresh, priority=Gdk.PRIORITY_REDRAW + 1
            )

    def _trim_labels(self, count: int) -> None:
        for row in self._labels[count:]:
            row.widget.destroy()
        del self._labels[count:]

    def _refresh(self) -> bool:
        self._refresh_source = 0
        view = self._view
        if not self._visible or not view.get_mapped():
            return GLib.SOURCE_REMOVE

        digits = len(str(self._buffer.get_line_count()))
        if digits != self._digits:
            self._digits = digits
            self._width, _ = view.create_pango_layout("0" * digits).get_pixel_size()
        border = self._width + LEFT_PADDING + RIGHT_PADDING
        if view.get_border_window_size(LEFT) != border:
            view.set_border_window_size(LEFT, border)

        rectangle = view.get_visible_rect()
        iterator, _ = view.get_line_at_y(rectangle.y)
        bottom = rectangle.y + rectangle.height
        index = 0
        while True:
            top, height = view.get_line_yrange(iterator)
            if top >= bottom:
                break
            line = iterator.get_line()
            self._position_label(index, line + 1, top, height)
            index += 1
            iterator.forward_line()
            if iterator.get_line() == line:
                break
        self._trim_labels(index)
        return GLib.SOURCE_REMOVE

    def _position_label(self, index: int, number: int, top: int, height: int) -> None:
        if index == len(self._labels):
            label = Gtk.Label()
            label.set_xalign(1.0)
            # A wrapped line is several rows tall; its number belongs on the
            # first row, not centred over the block (BL-D12).
            label.set_yalign(0.0)
            label.get_style_context().add_class("monospace")
            self._view.add_child_in_window(label, LEFT, LEFT_PADDING, top)
            self._labels.append(_NumberLabel(label, top))
            label.show()
        row = self._labels[index]
        text = str(number)
        if row.widget.get_text() != text:
            row.widget.set_text(text)
        size = (self._width, height)
        if row.widget.get_size_request() != size:
            row.widget.set_size_request(*size)
        if row.top != top:
            self._view.move_child(row.widget, LEFT_PADDING, top)
            row.top = top
