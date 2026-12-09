"""Grid layout for a group's terminals.

The split is chosen to maximise the smaller side of a cell, which is what
decides whether text stays readable. That depends on the window's aspect
ratio, so a wide window gets more columns than a tall one for the same count.
"""

from __future__ import annotations

from dataclasses import dataclass

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

from aterm.state import TerminalState  # noqa: E402
from aterm.terminal_status import apply_status  # noqa: E402

CELL_LABEL_MAX = 60
FOCUS_STYLE = b"""
.aterm-grid-cell { border: 2px solid transparent; }
.aterm-grid-cell.aterm-focused { border-color: @theme_selected_bg_color; }
"""


@dataclass
class _CellLabels:
    title: Gtk.Label
    status: Gtk.Label
    focus: Gtk.Label


def grid_shape(count: int, width: int, height: int) -> tuple[int, int]:
    """Return (columns, rows) for ``count`` cells in a width x height area."""
    if count <= 0:
        return (1, 1)
    if width <= 0 or height <= 0:
        width, height = count, 1
    best = (1, count)
    best_score = -1.0
    for columns in range(1, count + 1):
        rows = -(-count // columns)  # ceil division
        score = min(width / columns, height / rows)
        # Prefer the split that wastes the fewest slots when equally readable.
        if score > best_score + 1e-9 or (
            abs(score - best_score) <= 1e-9
            and columns * rows < best[0] * best[1]
        ):
            best_score = score
            best = (columns, rows)
    return best


def _redraw_on_map(_frame, target) -> None:
    """Repaint a terminal when its cell appears.

    Connected to the cell frame, which is rebuilt for every grid visit, so the
    handler dies with it; connecting it to the terminal instead would pile one
    handler up per visit for the life of the tab.
    """
    target.queue_draw()


def cell_widths(count: int, columns: int) -> list[int]:
    """Column span for each cell, so a short last row fills the width.

    Without this the last row leaves empty slots, which show as holes against
    the theme background. Only the first cell of a part-filled last row
    stretches; the rest of that row keeps one column each.
    """
    if count <= 0:
        return []
    if columns <= 0:
        return [1] * count
    rows = -(-count // columns)
    last_row_start = (rows - 1) * columns
    in_last_row = count - last_row_start
    widths = [1] * count
    if in_last_row < columns:
        widths[last_row_start] = columns - (in_last_row - 1)
    return widths


class TerminalGrid(Gtk.Box):
    """A live, tiling view of a group's terminals.

    The cells hold the real terminal widgets, moved here from their tabs while
    the grid is shown. Moving a widget never touches the tmux session behind
    it, so processes, scrollback and input keep working.
    """

    def __init__(self, on_close=None) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._on_close = on_close
        self._shape: tuple[int, int] | None = None
        self._size = (0, 0)
        self.cells: list[tuple[str, Gtk.Widget, Gtk.Widget]] = []
        self._cell_labels: dict[Gtk.Widget, _CellLabels] = {}
        self._focused_frame: Gtk.Widget | None = None
        self._focus_owner: Gtk.Window | None = None
        self._focus_handler: int | None = None
        self._focus_style = Gtk.CssProvider()
        self._focus_style.load_from_data(FOCUS_STYLE)

        self.title_label = Gtk.Label(label="")
        self.title_label.set_xalign(0.0)
        self.title_label.set_margin_start(10)
        self.title_label.set_margin_top(6)
        self.title_label.set_margin_bottom(6)
        self.close_button = Gtk.Button(label="Back to tabs")
        self.close_button.set_tooltip_text("Return to the normal tab view")
        self.close_button.set_margin_end(10)
        self.close_button.connect("clicked", self._on_close_clicked)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        header.pack_start(self.title_label, True, True, 0)
        header.pack_end(self.close_button, False, False, 0)

        self.area = Gtk.Grid()
        self.area.set_row_homogeneous(True)
        self.area.set_column_homogeneous(True)
        self.area.set_hexpand(True)
        self.area.set_vexpand(True)

        self.placeholder = Gtk.Label(
            label="This group has no terminals yet.\n"
            "Add a terminal to one of its projects."
        )
        self.placeholder.set_justify(Gtk.Justification.CENTER)

        self.pack_start(header, False, False, 0)
        self.pack_start(self.area, True, True, 0)
        self.connect("size-allocate", self._on_size_allocate)
        self.connect("map", self._watch_focus)
        self.connect("unmap", self._stop_watching_focus)
        self.show_all()

    # ---- content -------------------------------------------------------

    def set_cells(self, cells: list[tuple[str, Gtk.Widget]]) -> None:
        """Retain the live widget and frame for every cell still in the grid."""
        if cells == [(title, widget) for title, widget, _frame in self.cells]:
            return
        previous = {widget: frame for _title, widget, frame in self.cells}
        wanted = {widget for _title, widget in cells}
        for widget, frame in previous.items():
            if widget in wanted:
                continue
            if widget.get_parent() is frame:
                frame.remove(widget)
            self.area.remove(frame)
            self._cell_labels.pop(frame)

        self.cells = []
        for title, widget in cells:
            frame = previous.get(widget)
            if frame is None:
                parent = widget.get_parent()
                if parent is not None:
                    parent.remove(widget)
                frame = self._build_cell(title, widget)
            else:
                self._cell_labels[frame].title.set_text(title)
            self.cells.append((title, widget, frame))
        self._shape = None
        self.reflow(*self._size)

    def _build_cell(self, title: str, widget: Gtk.Widget) -> Gtk.Widget:
        cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        style = cell.get_style_context()
        style.add_provider(self._focus_style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        style.add_class("aterm-grid-cell")
        label = Gtk.Label(label=title)
        label.set_xalign(0.0)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        label.set_max_width_chars(CELL_LABEL_MAX)
        label.set_margin_start(6)
        label.set_margin_end(6)
        label.set_margin_top(2)
        label.set_margin_bottom(2)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        status = Gtk.Label()
        status.set_no_show_all(True)
        status.set_margin_end(6)
        focus = Gtk.Label(label="Focused")
        focus.set_no_show_all(True)
        focus.set_margin_end(6)
        self._cell_labels[cell] = _CellLabels(label, status, focus)
        header.pack_start(label, True, True, 0)
        header.pack_end(focus, False, False, 0)
        header.pack_end(status, False, False, 0)
        cell.pack_start(header, False, False, 0)
        cell.pack_start(widget, True, True, 0)
        # A VTE that is unmapped and mapped again can come back without a draw
        # scheduled, which shows as an empty terminal. Ask for one explicitly,
        # from the frame's map so the handler does not outlive this cell.
        cell.connect("map", _redraw_on_map, widget)
        cell.show_all()
        return cell

    def set_cell_state(
        self, widget: Gtk.Widget, state: TerminalState,
        activity_colour: str = "", activity: str | None = None,
    ) -> None:
        labels = self._cell_labels.get(widget.get_parent())
        if labels is not None:
            apply_status(labels.status, state, activity_colour, activity)

    def has_placeholder(self) -> bool:
        return not self.cells

    # ---- layout --------------------------------------------------------

    def _on_size_allocate(self, _widget, allocation) -> None:
        self.reflow(allocation.width, allocation.height)

    def reflow(self, width: int, height: int) -> None:
        """Move existing grid children through their attachment properties."""
        self._size = (width, height)
        shape = grid_shape(len(self.cells), width, height)
        if self._shape == shape:
            return
        self._shape = shape
        if not self.cells:
            if self.placeholder.get_parent() is None:
                self.area.attach(self.placeholder, 0, 0, 1, 1)
                self.placeholder.show()
            return
        if self.placeholder.get_parent() is self.area:
            self.area.remove(self.placeholder)

        columns, _rows = shape
        self.area.set_row_homogeneous(columns > 1)
        self.area.set_column_homogeneous(columns > 1)
        column, row = 0, 0
        widths = cell_widths(len(self.cells), columns)
        for (_title, _widget, frame), span in zip(self.cells, widths, strict=True):
            if frame.get_parent() is self.area:
                self.area.child_set_property(frame, "left-attach", column)
                self.area.child_set_property(frame, "top-attach", row)
                self.area.child_set_property(frame, "width", span)
            else:
                self.area.attach(frame, column, row, span, 1)
            column += span
            if column == columns:
                column = 0
                row += 1

    def _watch_focus(self, _widget) -> None:
        window = self.get_ancestor(Gtk.Window)
        if window is not None:
            self._focus_owner = window
            self._focus_handler = window.connect("set-focus", self._sync_focus)
            self._sync_focus(window, window.get_focus())

    def _stop_watching_focus(self, _widget) -> None:
        if self._focus_owner is not None:
            self._focus_owner.disconnect(self._focus_handler)
            self._focus_owner = self._focus_handler = None
        self._sync_focus(None, None)

    def _sync_focus(self, _window, focused) -> None:
        frame = focused
        while frame is not None and frame.get_parent() is not self.area:
            frame = frame.get_parent()
        if frame not in self._cell_labels:
            frame = None
        previous = self._focused_frame
        if previous is frame:
            return
        self._focused_frame = frame
        if previous in self._cell_labels:
            previous.get_style_context().remove_class("aterm-focused")
            self._cell_labels[previous].focus.hide()
        if frame is not None:
            frame.get_style_context().add_class("aterm-focused")
            self._cell_labels[frame].focus.show()

    def shape(self) -> tuple[int, int]:
        return self._shape or (1, 1)

    def _on_close_clicked(self, _button) -> None:
        if self._on_close is not None:
            self._on_close()
