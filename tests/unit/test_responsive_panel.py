"""The sidebar must expose its columns and bounded chrome at useful window sizes."""

from concurrent.futures import Future
import time

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
import pytest

from display_marker import needs_display
from aterm.app import create_application
from gui_helpers import build_test_window
from aterm.resource_monitor import LifecycleEvent, Process, Sample
from tests.waiting import iterate_gtk, wait_until

pytestmark = needs_display


def mapped_window(width=1440, height=960, scale=100):
    app = create_application('/usr/bin/tmux')
    window = build_test_window(app)
    window.resize(width, height)
    window._aterm_chrome_style.set_text_scale(scale)
    result = Future()
    result.set_result(Sample(time.monotonic(), 12., (1., 2., 3.), 16 * 2**30, 8 * 2**30,
        0, 0, tuple(Process(1234567 + n, 1, 1, 'Synthetic Worker', 128 * 2**20, 0, 12.,
                           'p_one', 'Billing Worker / Tests') for n in range(20)), (), True, True,
        tuple(LifecycleEvent('13:30', 'Billing Worker / Tests', 'terminal detected') for _ in range(3)), ''))
    app.resources._finish(result)
    window.show_all()
    assert wait_until(lambda: window.get_mapped() and window.get_allocated_width() > 1,
                      iterate=iterate_gtk)
    return app, window


@pytest.mark.parametrize('width,height,scale', [(1440, 960, 100), (1600, 1000, 125),
                                               (1920, 1200, 200)])
def test_sidebar_fits_all_process_columns_without_horizontal_scrolling(width, height, scale):
    app, window = mapped_window(width, height, scale)
    try:
        scroll = app.resources._process_scroll
        assert wait_until(lambda: scroll.get_hadjustment().get_upper()
                          <= scroll.get_hadjustment().get_page_size() + 1, iterate=iterate_gtk), (
            'Process, CPU, RAM and ownership columns need the available sidebar width')
        assert app.workspace_pane.get_allocated_width() >= 320
        resource_scroll = app.right_panel.get_child2()
        assert wait_until(lambda: resource_scroll.get_vadjustment().get_upper()
                          <= resource_scroll.get_vadjustment().get_page_size() + 1, iterate=iterate_gtk), (
            'Bounded resource labels and process viewport must fit without outer scrolling')
        if window.get_display().__gtype__.name == 'GdkX11Display':
            assert window.get_size() == (width, height)
    finally:
        window.destroy()


def test_sidebar_adapts_to_resize_and_text_size_without_moving_focus():
    app, window = mapped_window()
    try:
        app.add_group_button.grab_focus()
        initial_width = app.right_panel.get_allocated_width()
        window.resize(1800, 1100)
        window._aterm_chrome_style.set_text_scale(175)
        assert wait_until(lambda: app.right_panel.get_allocated_width() > initial_width,
                          iterate=iterate_gtk), 'Larger text must increase sidebar allocation'
        assert window.get_focus() is app.add_group_button
        scroll = app.resources._process_scroll
        assert wait_until(lambda: scroll.get_hadjustment().get_upper()
                          <= scroll.get_hadjustment().get_page_size() + 1, iterate=iterate_gtk)
        assert window.get_focus() is app.add_group_button
    finally:
        window.destroy()


def test_manual_divider_width_survives_a_resource_refresh():
    app, window = mapped_window()
    try:
        split = app.right_panel.get_parent()
        assert wait_until(lambda: app.right_panel.get_allocated_width() > 500, iterate=iterate_gtk)
        split.set_position(split.get_position() - 60)
        assert wait_until(lambda: app.right_panel.get_allocated_width() > 650, iterate=iterate_gtk)
        position = split.get_position()
        app.resources._age()
        window.queue_resize()
        iterate_gtk()
        assert split.get_position() == position
    finally:
        window.destroy()
