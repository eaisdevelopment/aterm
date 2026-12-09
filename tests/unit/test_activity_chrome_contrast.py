"""Status indicators keep contrast on selected chrome and honor native HighContrast."""

import pytest
import gi

gi.require_version('Gtk', '3.0')
from gi.repository import Gtk

from display_marker import needs_display
from aterm.activity import ActivityBadge, ActivityRow, ActivityStatus
from aterm.activity_dashboard import ActivityDashboard
from aterm.model import AppState, Group, Project
from aterm.navigator import Navigator
from aterm.state import TerminalState
from aterm.terminal_status import apply_status
from aterm.ui_style import ChromeStyle, DARK, LIGHT
from tests.waiting import iterate_gtk, wait_until


def _luminance(colour):
    channels = [int(colour[i:i+2], 16) / 255 for i in (1, 3, 5)]
    channels = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4
                for x in channels]
    return sum(x * weight for x, weight in zip(channels, (.2126, .7152, .0722)))


@pytest.mark.parametrize('status', [s for s in ActivityStatus if s.colour])
@pytest.mark.parametrize('background', [LIGHT.panel, LIGHT.selected, DARK.panel, DARK.selected])
def test_activity_glyph_has_three_to_one_contrast_on_each_chrome_surface(status, background):
    lower, upper = sorted((_luminance(status.colour), _luminance(background)))
    assert (upper + .05) / (lower + .05) >= 3


@needs_display
@pytest.mark.parametrize('theme', ['HighContrast', 'HighContrastInverse'])
@pytest.mark.parametrize('surface', ['terminal', 'navigator', 'dashboard'])
def test_highcontrast_uses_native_status_foreground_and_restores_colour(theme, surface, tmp_path):
    window = Gtk.Window()
    settings = window.get_settings()
    original = settings.get_property('gtk-theme-name')
    settings.set_property('gtk-theme-name', 'Adwaita')
    child = None
    manager = ChromeStyle(window)
    try:
        status = ActivityStatus.QUIET_10M
        if surface == 'terminal':
            label = Gtk.Label()
            window.add(label)
            apply_status(label, TerminalState.ATTACHED, status.colour, status.label)
            def foreground():
                return 'foreground=' in label.get_label()
        elif surface == 'navigator':
            child = Navigator()
            window.add(child)
            child.load(AppState([Group('g_one', 'Work', [Project('p_one', 'Project', str(tmp_path))])]))
            child.set_activity_badges({'p_one': ActivityBadge(status, 'Agent')})
            column = child.view.get_column(1)
            row = child._find_project_iter('p_one')
            renderer = column.get_cells()[-1]
            def foreground():
                column.cell_set_cell_data(child.store, row, False, False)
                attributes = renderer.get_property('attributes')
                return attributes is not None and 'foreground' in attributes.to_string()
        else:
            child = ActivityDashboard(window, lambda *_: False)
            child.show_rows([ActivityRow('p_one', 't_one', 'Project', 'Agent', status, 30, None, True)])
            child.show_all()
            column = child._view.get_column(2)
            row = child._store.get_iter_first()
            renderer = column.get_cells()[0]
            def foreground():
                column.cell_set_cell_data(child._store, row, False, False)
                attributes = renderer.get_property('attributes')
                return attributes is not None and 'foreground' in attributes.to_string()
            assert child._view.get_style_context().has_class('aterm-list')
            assert child._view.get_style_context().has_class('aterm-ui-text')

        manager.track(window)
        window.show_all()
        assert wait_until(window.get_mapped, iterate=iterate_gtk)
        assert wait_until(foreground, iterate=iterate_gtk)
        settings.set_property('gtk-theme-name', theme)
        assert wait_until(lambda: not foreground(), iterate=iterate_gtk)
        settings.set_property('gtk-theme-name', 'Adwaita')
        assert wait_until(foreground, iterate=iterate_gtk)
    finally:
        if child is not None:
            child.destroy()
        window.destroy()
        settings.set_property('gtk-theme-name', original)
