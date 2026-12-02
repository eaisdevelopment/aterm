"""Grid layout for a group's terminals.

The split is chosen to maximise the smaller side of a cell, which is what
decides whether text stays readable. That depends on the window's aspect
ratio, so a wide window gets more columns than a tall one for the same count.
"""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Pango  # noqa: E402

from aterm.state import TerminalState  # noqa: E402
from aterm.terminal_status import apply_status  # noqa: E402

CELL_LABEL_MAX = 60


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
        self._cell_status: dict[Gtk.Widget, Gtk.Label] = {}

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
        self.show_all()

    # ---- content -------------------------------------------------------

    def set_cells(self, cells: list[tuple[str, Gtk.Widget]]) -> None:
        """Show ``cells`` as (title, widget) pairs, detaching them anywhere.

        The live widgets are taken out of their old cell boxes *before* the
        boxes are removed: a removed box loses its last reference, GTK disposes
        it, and disposing a container destroys its children - which would
        destroy the tab's stack and the VTE inside it, killing the attach
        client on every reflow (STB-02).
        """
        for _title, widget, _frame in self.cells:
            parent = widget.get_parent()
            if parent is not None:
                parent.remove(widget)
        for child in list(self.area.get_children()):
            self.area.remove(child)
        self.cells = []
        self._cell_status.clear()
        self._shape = None
        if cells:
            for title, widget in cells:
                parent = widget.get_parent()
                if parent is not None:
                    parent.remove(widget)
                frame = self._build_cell(title, widget)
                self.cells.append((title, widget, frame))
        self.reflow(*self._size)

    def _build_cell(self, title: str, widget: Gtk.Widget) -> Gtk.Widget:
        cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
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
        self._cell_status[widget] = status
        header.pack_start(label, True, True, 0)
        header.pack_end(status, False, False, 0)
        cell.pack_start(header, False, False, 0)
        cell.pack_start(widget, True, True, 0)
        # A VTE that is unmapped and mapped again can come back without a draw
        # scheduled, which shows as an empty terminal. Ask for one explicitly,
        # from the frame's map so the handler does not outlive this cell.
        cell.connect("map", _redraw_on_map, widget)
        cell.show_all()
        return cell

    def set_cell_state(self, widget: Gtk.Widget, state: TerminalState) -> None:
        status = self._cell_status.get(widget)
        if status is not None:
            apply_status(status, state)

    def has_placeholder(self) -> bool:
        return not self.cells

    # ---- layout --------------------------------------------------------

    def _on_size_allocate(self, _widget, allocation) -> None:
        self._size = (allocation.width, allocation.height)
        self.reflow(*self._size)

    def reflow(self, width: int, height: int) -> None:
        """Lay the cells out again when the area changes shape.

        A size-allocate arrives for reasons other than a real change, and
        removing a frame that holds the focus widget unsets the window's focus,
        so a layout identical to the one on screen is left alone (STB-02).
        """
        if self.cells:
            wanted = grid_shape(len(self.cells), width, height)
        else:
            wanted = (1, 1)
        if self._shape == wanted and self._size == (width, height):
            return
        # Removing a child from the grid unsets a focus held inside it, so a
        # real shape change used to take the keyboard out of the cell the user
        # was typing in. Remember it, re-attach, and give it back if it is
        # still on screen (STB-02 follow-up).
        window = self.get_ancestor(Gtk.Window)
        focused = window.get_focus() if window is not None else None
        keep = focused if focused is not None and self._holds(focused) else None
        for child in list(self.area.get_children()):
            self.area.remove(child)
        if not self.cells:
            self._shape = (1, 1)
            self._size = (width, height)
            self.area.attach(self.placeholder, 0, 0, 1, 1)
            self.placeholder.show()
            return
        columns, rows = grid_shape(len(self.cells), width, height)
        if columns == 1:
            self.area.set_row_homogeneous(False)
            self.area.set_column_homogeneous(False)
        else:
            self.area.set_row_homogeneous(True)
            self.area.set_column_homogeneous(True)
        widths = cell_widths(len(self.cells), columns)
        column, row = 0, 0
        for (_title, _widget, frame), span in zip(self.cells, widths, strict=True):
            self.area.attach(frame, column, row, span, 1)
            frame.show_all()
            column += span
            if column == columns:
                column = 0
                row += 1
        self._shape = (columns, rows)
        self._size = (width, height)
        if keep is not None and keep.get_mapped():
            keep.grab_focus()

    def _holds(self, widget) -> bool:
        """True when ``widget`` is inside the grid's area."""
        parent = widget.get_parent()
        while parent is not None:
            if parent is self.area:
                return True
            parent = parent.get_parent()
        return False

    def shape(self) -> tuple[int, int]:
        return self._shape or (1, 1)

    def _on_close_clicked(self, _button) -> None:
        if self._on_close is not None:
            self._on_close()
