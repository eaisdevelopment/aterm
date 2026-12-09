"""WM-06: alphabetical presentation preserves durable manual order and identities."""

import json

import pytest

from aterm.config import load_config, migrate_config_data, save_config, serialize_config, validate_config_data
from aterm.model import AppState, Group, Project, Terminal, place_project, projects_in_display_order
from aterm.sets import load_set, save_set


def state():
    return AppState([Group('g_work', 'Work', [
        Project('p_z', 'Zulu', '/tmp/zulu', [Terminal('t_z', 'Build')]),
        Project('p_a', 'alpha', '/tmp/alpha'),
        Project('p_b', 'Beta', '/tmp/beta'),
    ]), Group('g_other', 'Other', [Project('p_c', 'C', '/tmp/c')])],
        selected_project_id='p_a', project_order='manual')


def test_alphabetical_view_is_a_copy_and_manual_view_keeps_saved_order():
    layout = state()
    group = layout.groups[0]
    assert [p.id for p in projects_in_display_order(group, 'alphabetical')] == ['p_a', 'p_b', 'p_z']
    assert [p.id for p in projects_in_display_order(group, 'manual')] == ['p_z', 'p_a', 'p_b']
    assert [p.id for p in group.projects] == ['p_z', 'p_a', 'p_b']
    assert layout.selected_project_id == 'p_a'


def test_drag_position_uses_ids_within_group_without_replacing_entities():
    layout = state()
    original = layout.groups[0].projects[0]
    terminal = original.terminals[0]
    assert place_project(layout, 'p_z', 'p_b', before=False)
    assert layout.groups[0].projects[-1] is original
    assert original.terminals[0] is terminal and terminal.session_name == 'aterm_t_z'
    assert original.path == '/tmp/zulu' and layout.selected_project_id == 'p_a'
    assert not place_project(layout, 'p_z', 'p_c', before=True)
    assert not place_project(layout, 'p_z', 'p_z', before=True)
    layout.project_order = 'alphabetical'
    assert not place_project(layout, 'p_z', 'p_b', before=True)


@pytest.mark.parametrize('mode', [None, True, 123, 'descending', [], {}])
def test_unsupported_modes_do_not_become_silent_defaults(mode):
    with pytest.raises(ValueError, match='project_order'):
        validate_config_data({'groups': [], 'project_order': mode})


def test_config_and_named_layout_round_trip_mode_and_manual_order(tmp_path):
    path = tmp_path / 'config.json'
    original = state()
    save_config(path, original)
    saved = save_set(path, 'Work', original)
    for restored in (load_config(path), load_set(path, saved.id)[1]):
        assert restored.project_order == 'manual'
        assert [p.id for p in restored.groups[0].projects] == ['p_z', 'p_a', 'p_b']
        assert restored.groups[0].projects[0].terminals[0].session_name == 'aterm_t_z'


def test_v4_migration_preserves_original_bytes_and_defaults_to_previous_view(tmp_path):
    path = tmp_path / 'config.json'
    data = serialize_config(state())
    data.pop('project_order')
    data['version'] = 4
    before = json.dumps(data, indent=3).encode()
    path.write_bytes(before)
    loaded = load_config(path)
    assert loaded.project_order == 'alphabetical'
    assert path.read_bytes() == before
    assert [p.id for p in loaded.groups[0].projects] == ['p_z', 'p_a', 'p_b']
    save_config(path, loaded)
    assert path.with_name('config.json.pre-v5').read_bytes() == before
    assert json.loads(path.read_bytes())['version'] == 5
    data, crossed = migrate_config_data({'version': 4, 'groups': []})
    assert crossed == [4] and data == {'version': 5, 'groups': [], 'project_order': 'alphabetical'}
