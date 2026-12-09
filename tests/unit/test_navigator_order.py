"""WM-06: real heading actions and handle presses preserve selection and durable order."""

import gi

gi.require_version('Gtk', '3.0')
gi.require_version('Gdk', '3.0')
from gi.repository import Gdk, Gtk

from display_marker import needs_display
from gui_helpers import make_viewer_controller
from tests.waiting import iterate_gtk, wait_until
from aterm.config import load_config, save_config
from aterm.layout_editor import LayoutEditor
from aterm.model import AppState, Group, Project
from aterm.navigator import COL_ID, Navigator
from aterm.state import StateStore

pytestmark = needs_display


def create(tmp_path):
    layout = AppState([Group('g_work', 'Work', [
        Project('p_z', 'Zulu', '/tmp/zulu'),
        Project('p_a', 'Alpha', '/tmp/alpha'),
        Project('p_b', 'Beta', '/tmp/beta'),
    ]), Group('g_other', 'Other', [Project('p_c', 'C', '/tmp/c')])],
        selected_project_id='p_a')
    selected = []
    nav = Navigator(lambda pid, _focus: selected.append(pid),
                    on_set_order=lambda mode: editor.set_project_order(mode),
                    on_place_project=lambda *args, **kwargs: editor.place_project(*args, **kwargs))
    store = StateStore(layout, on_layout_change=lambda _pid: nav.load(layout))
    viewer = make_viewer_controller(layout)
    path = tmp_path / 'config.json'
    save_config(path, layout)
    editor = LayoutEditor(store, viewer.workspace, viewer,
                          persist=lambda state: save_config(path, state), window=lambda: None,
                          closing=lambda: False, submit=lambda *_args: None)
    nav.load(layout)
    window = Gtk.Window()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.pack_start(nav.ordering.heading, False, False, 0)
    box.pack_start(nav, True, True, 0)
    window.add(box)
    window.set_default_size(400, 400)
    return layout, nav, editor, window, path, selected, viewer.workspace


def shown(nav):
    return [row[COL_ID] for row in nav.store[0].iterchildren()]


def test_header_menu_switches_mode_without_erasing_order_or_selection(tmp_path):
    layout, nav, _editor, window, path, selected, workspace = create(tmp_path)
    try:
        assert shown(nav) == ['p_a', 'p_b', 'p_z']
        selected.clear()
        nav.ordering.items['manual'].activate()
        assert shown(nav) == ['p_z', 'p_a', 'p_b']
        assert layout.project_order == load_config(path).project_order == 'manual'
        assert nav.selected_project_id() == layout.selected_project_id == 'p_a'
        assert selected == [] and nav.ordering.column.get_visible()
        nav.ordering.items['alphabetical'].activate()
        assert shown(nav) == ['p_a', 'p_b', 'p_z']
        assert [p.id for p in layout.groups[0].projects] == ['p_z', 'p_a', 'p_b']
        assert nav.selected_project_id() == 'p_a' and selected == []
        assert not nav.ordering.column.get_visible()
    finally:
        window.destroy()
        workspace.destroy()


def test_pressing_an_inactive_project_drag_handle_does_not_select_it(tmp_path):
    layout, nav, _editor, window, _path, selected, workspace = create(tmp_path)
    try:
        nav.ordering.items['manual'].activate()
        window.show_all()
        assert wait_until(window.get_mapped, iterate=iterate_gtk)
        path = nav.store.get_path(nav._find_project_iter('p_z'))
        area = nav.view.get_cell_area(path, nav.ordering.column)
        event = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
        event.window = nav.view.get_bin_window()
        event.button, event.x, event.y = 1, area.x + area.width / 2, area.y + area.height / 2
        selected.clear()
        assert nav.view.emit('button-press-event', event)
        assert nav.ordering._pressed[0] == 'p_z'
        assert nav.selected_project_id() == layout.selected_project_id == 'p_a'
        assert selected == []
        event.type = Gdk.EventType.BUTTON_RELEASE
        assert nav.view.emit('button-release-event', event)
        assert nav.ordering._pressed is None and shown(nav) == ['p_z', 'p_a', 'p_b']
    finally:
        window.destroy()
        workspace.destroy()


def test_real_drop_hit_testing_accepts_only_same_group_project_rows(tmp_path):
    layout, nav, _editor, window, _path, _selected, workspace = create(tmp_path)
    try:
        nav.ordering.items['manual'].activate()
        window.show_all()
        nav.view.expand_all()
        painted = []
        clock = nav.view.get_frame_clock()
        signal = clock.connect('after-paint', lambda *_: painted.append(True))
        nav.view.queue_draw()
        assert wait_until(lambda: bool(painted), iterate=iterate_gtk)
        clock.disconnect(signal)
        nav.ordering._source = 'p_z'
        def position(project_id):
            row = nav._find_project_iter(project_id)
            area = nav.view.get_cell_area(nav.store.get_path(row), nav.ordering.column)
            return nav.view.convert_bin_window_to_widget_coords(area.x + area.width // 2, area.y + 2)
        target = nav.ordering._destination(*position('p_b'))
        assert target is not None and target[1:] == ('p_b', True)
        assert nav.ordering._destination(*position('p_c')) is None
        assert [p.id for p in layout.groups[0].projects] == ['p_z', 'p_a', 'p_b']
    finally:
        window.destroy()
        workspace.destroy()
