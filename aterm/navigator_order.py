"""Explicit project ordering; a drag handle never selects an inactive project."""

from __future__ import annotations

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GLib, Gtk, Pango

from aterm.navigator import COL_ID, KIND_PROJECT
from aterm.ui_style import role, style_menu

_TARGET = "application/x-aterm-project-order"


class NavigatorOrdering:
    """Use a private, same-widget drag target and persist before publishing rows."""

    def __init__(self, navigator, set_order, place_project) -> None:
        self.navigator, self.view = navigator, navigator.view
        self._set_order, self._place = set_order, place_project
        self._mode = "alphabetical"
        self._revision = 0
        self._pressed = None
        self._source = None
        self._pending_drop = None
        self._scroll_timer = None
        self._scroll_direction = 0
        self._scroll_context = None
        self._scroll_point = None
        self.heading = Gtk.MenuButton()
        self.heading.set_relief(Gtk.ReliefStyle.NONE)
        child = self.heading.get_child()
        if child is not None:
            self.heading.remove(child)
        self.label = Gtk.Label(xalign=0)
        role(self.label, "heading")
        self.label.set_ellipsize(Pango.EllipsizeMode.END)
        self.heading.add(self.label)
        self.menu = Gtk.Menu()
        self.heading.set_popup(self.menu)
        self.items = {}
        group = None
        for mode, text in (("alphabetical", "Alphabetical (A–Z)"), ("manual", "Manual order")):
            item = Gtk.RadioMenuItem.new_with_label_from_widget(group, text)
            group = item
            item.connect("activate", self._choose, mode)
            self.menu.append(item)
            self.items[mode] = item
        self.menu.connect("show", lambda *_: style_menu(self.menu, self.view))
        self.menu.show_all()
        self.view.connect("notify::has-focus", lambda *_: self._describe())
        self._target = Gtk.TargetEntry.new(_TARGET, Gtk.TargetFlags.SAME_WIDGET, 0)
        self._targets = Gtk.TargetList.new([self._target])
        renderer = Gtk.CellRendererPixbuf(icon_name="list-drag-handle-symbolic")
        self.column = Gtk.TreeViewColumn("Reorder project", renderer)
        self.column.set_cell_data_func(renderer, self._handle_cell)
        self.column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
        self.column.set_fixed_width(24)
        self.view.append_column(self.column)
        self.view.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK)
        self.view.connect("button-press-event", self._press)
        self.view.connect("button-release-event", self._release)
        self.view.connect("motion-notify-event", self._motion)
        self.view.connect("drag-data-get", self._data_get)
        self.view.connect("drag-motion", self._drag_motion)
        self.view.connect("drag-leave", self._leave)
        self.view.connect("drag-drop", self._drop)
        self.view.connect("drag-data-received", self._received)
        self.view.connect("drag-end", lambda *_: self._clear_drag())
        self.view.connect("destroy", lambda *_: self._clear_drag())
        self.view.drag_dest_set(Gtk.DestDefaults(0), [self._target], Gdk.DragAction.MOVE)
        self.load("alphabetical")

    def load(self, mode: str) -> None:
        self._revision += 1
        self._clear_drag()
        self._mode = mode
        self.column.set_visible(mode == "manual")
        self.items[mode].set_active(True)
        self._describe()

    def _describe(self) -> None:
        mode = "Manual" if self._mode == "manual" else "A–Z"
        focus = " · Keyboard focus" if self.view.has_focus() else ""
        self.label.set_markup(f"<b>PROJECTS · {mode}{focus} ▾</b>")
        self.heading.get_accessible().set_name(f"Project order: {self._mode}. Choose alphabetical or manual order")
        self.heading.set_tooltip_text(
            "Choose alphabetical display or the saved manual order. "
            "In manual mode, drag the handle within a group or use Move Up/Down."
        )

    def _choose(self, item: Gtk.RadioMenuItem, mode: str) -> None:
        if item.get_active() and mode != self._mode:
            self._set_order(mode)
            self.items[self._mode].set_active(True)  # Failed persistence keeps the old choice.

    def _handle_cell(self, column, renderer, model, row, _data) -> None:
        kind, _node = self.navigator.node_at_path(model.get_path(row))
        renderer.set_visible(kind == KIND_PROJECT)

    def _press(self, _view, event) -> bool:
        if self._mode != "manual" or event.button != 1:
            return False
        hit = self.view.get_path_at_pos(int(event.x), int(event.y))
        if not hit or hit[1] is not self.column:
            return False
        kind, project_id = self.navigator.node_at_path(hit[0])
        if kind != KIND_PROJECT:
            return False
        self._pressed = (project_id, int(event.x), int(event.y))
        return True  # Suppress row selection only on the explicit drag handle.

    def _release(self, _view, event) -> bool:
        pressed = self._pressed is not None
        self._pressed = None
        return pressed and event.button == 1

    def _motion(self, _view, event) -> bool:
        if self._pressed is None:
            return False
        project_id, x, y = self._pressed
        if not (event.state & Gdk.ModifierType.BUTTON1_MASK):
            self._pressed = None
            return False
        if self.view.drag_check_threshold(x, y, int(event.x), int(event.y)):
            self._pressed = None
            self._source = project_id
            context = self.view.drag_begin_with_coordinates(
                self._targets, Gdk.DragAction.MOVE, 1, event, -1, -1)
            Gtk.drag_set_icon_name(context, "list-drag-handle-symbolic", 0, 0)
        return True

    def _data_get(self, view, _context, selection, _info, _time) -> None:
        view.stop_emission_by_name("drag-data-get")
        if self._source is not None:
            selection.set(Gdk.Atom.intern(_TARGET, False), 8, self._source.encode("ascii"))

    def _destination(self, x: int, y: int):
        destination = self.view.get_dest_row_at_pos(x, y)
        if destination is None or self._source is None or self._mode != "manual":
            return None
        # PyGObject strips GTK's success boolean and returns (path, position).
        path, position = destination
        kind, project_id = self.navigator.node_at_path(path)
        source = self.navigator._find_project_iter(self._source)
        target = self.navigator._find_project_iter(project_id)
        if kind != KIND_PROJECT or source is None or target is None or self._source == project_id:
            return None
        model = self.navigator.store
        source_group, target_group = model.iter_parent(source), model.iter_parent(target)
        if model.get_value(source_group, COL_ID) != model.get_value(target_group, COL_ID):
            return None
        before = position in (Gtk.TreeViewDropPosition.BEFORE, Gtk.TreeViewDropPosition.INTO_OR_BEFORE)
        return path, project_id, before

    def _ours(self, context) -> bool:
        return self._source is not None and Gtk.drag_get_source_widget(context) is self.view

    def _drag_motion(self, view, context, x, y, timestamp) -> bool:
        if not self._ours(context):
            return False
        self._scroll_at(context, x, y)
        destination = self._destination(x, y)
        if destination is None:
            self._clear_highlight()
            Gdk.drag_status(context, Gdk.DragAction(0), timestamp)
        else:
            path, _project, before = destination
            view.set_drag_dest_row(path, Gtk.TreeViewDropPosition.BEFORE if before else Gtk.TreeViewDropPosition.AFTER)
            Gdk.drag_status(context, Gdk.DragAction.MOVE, timestamp)
        return True

    def _drop(self, view, context, x, y, timestamp) -> bool:
        if not self._ours(context):
            return False
        self._stop_scroll()
        destination = self._destination(x, y)
        if destination is None:
            Gtk.drag_finish(context, False, False, timestamp)
        else:
            _path, project_id, before = destination
            self._pending_drop = (self._source, project_id, before, self._revision)
            view.drag_get_data(context, Gdk.Atom.intern(_TARGET, False), timestamp)
        return True

    def _received(self, view, context, _x, _y, selection, _info, timestamp) -> None:
        view.stop_emission_by_name("drag-data-received")
        pending, self._pending_drop = self._pending_drop, None
        accepted = False
        data = selection.get_data()
        if (self._ours(context) and pending is not None and pending[3] == self._revision
                and selection.get_format() == 8 and data == pending[0].encode("ascii")):
            source, project_id, before, _revision = pending
            accepted = self._place(source, project_id, before=before)
        # The controller already moves the model after its durable write.
        Gtk.drag_finish(context, bool(accepted), False, timestamp)
        self._clear_drag()

    def _clear_highlight(self) -> None:
        self.view.set_drag_dest_row(None, Gtk.TreeViewDropPosition.BEFORE)

    def _scroll_at(self, context, x: int, y: int) -> None:
        direction = -1 if y < 24 else 1 if y > self.view.get_allocated_height() - 24 else 0
        if not direction:
            self._stop_scroll()
            return
        self._scroll_direction = direction
        self._scroll_context, self._scroll_point = context, (x, y)
        if self._scroll_timer is None:
            self._scroll_timer = GLib.timeout_add(75, self._scroll_tick)

    def _scroll_tick(self) -> bool:
        if self._source is None or self._scroll_point is None:
            self._scroll_timer = None
            return GLib.SOURCE_REMOVE
        adjustment = self.view.get_vadjustment()
        current = adjustment.get_value()
        target = min(max(adjustment.get_lower(), current + self._scroll_direction
                         * max(4, adjustment.get_step_increment())),
                     max(adjustment.get_lower(), adjustment.get_upper() - adjustment.get_page_size()))
        if target == current:
            self._scroll_timer = None
            return GLib.SOURCE_REMOVE
        adjustment.set_value(target)
        self._drag_motion(self.view, self._scroll_context, *self._scroll_point, Gdk.CURRENT_TIME)
        return GLib.SOURCE_CONTINUE

    def _stop_scroll(self) -> None:
        if self._scroll_timer is not None:
            GLib.source_remove(self._scroll_timer)
            self._scroll_timer = None
        self._scroll_context = self._scroll_point = None
        self._scroll_direction = 0

    def _leave(self, *_args) -> None:
        self._stop_scroll()
        self._clear_highlight()

    def _clear_drag(self) -> None:
        self._stop_scroll()
        self._pressed = self._source = self._pending_drop = None
        self._clear_highlight()
