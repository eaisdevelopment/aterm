"""Future history settings preserve unknown/stale data and precede pane creation."""

import pytest

from aterm import tmux_preferences as preferences
from aterm.tmux import CommandResult, create_session_argv, discover_sessions
from aterm.tmux_preferences import creation_history_limit, load_tmux_preferences, save_tmux_preferences


def test_setting_round_trip_private_mode_and_stale_writer_refusal(tmp_path):
    config = tmp_path / 'config.json'
    initial = load_tmux_preferences(config)
    assert initial.history_limit == 10000 and creation_history_limit(config) is None
    saved = save_tmux_preferences(config, initial, 321)
    assert creation_history_limit(config) == 321
    assert load_tmux_preferences(config) == saved
    path = preferences.tmux_preferences_path(config)
    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(ValueError, match='changed elsewhere'):
        save_tmux_preferences(config, initial, 10)
    assert load_tmux_preferences(config).history_limit == 321


@pytest.mark.parametrize('value', [-1, True, 2**31, '100', 3.1])
def test_invalid_limit_cannot_be_saved_or_used_for_creation(tmp_path, value):
    config = tmp_path / 'config.json'
    with pytest.raises(ValueError):
        save_tmux_preferences(config, load_tmux_preferences(config), value)
    with pytest.raises(ValueError):
        create_session_argv('/usr/bin/tmux', 'aterm_t_one', str(tmp_path), history_limit=value)
    assert not preferences.tmux_preferences_path(config).exists()


@pytest.mark.parametrize('payload', [b'unknown', b'{"version":2,"history_limit":20}',
    b'{"version":1,"history_limit":20,"new":1}', b'{"version":1,"version":1,"history_limit":20}'])
def test_unsupported_settings_are_preserved(tmp_path, payload):
    config = tmp_path / 'config.json'
    path = preferences.tmux_preferences_path(config)
    path.write_bytes(payload)
    with pytest.raises(ValueError):
        load_tmux_preferences(config)
    assert path.read_bytes() == payload


def test_history_is_applied_before_new_session_and_empty_discovery_is_definitive(tmp_path):
    argv = create_session_argv('/usr/bin/tmux', 'aterm_t_one', str(tmp_path), history_limit=321)
    index = argv.index('history-limit')
    assert argv[index + 1] == '321' and index < argv.index('new-session')
    discovery = discover_sessions('/usr/bin/tmux', lambda _args: CommandResult(0, '', ''))
    assert discovery.server_present and discovery.complete and discovery.definitely_ended('aterm_t_gone')


def test_new_pane_limit_changes_without_resizing_existing_history(live_server, tmp_path):
    live_server.new_session('aterm_t_old', str(tmp_path))
    old_pid = live_server.pane_pid('aterm_t_old')
    result = live_server.raw(create_session_argv(live_server.tmux, 'aterm_t_new', str(tmp_path), history_limit=321))
    assert result.returncode == 0
    try:
        for name, expected in [('aterm_t_old', '10000'), ('aterm_t_new', '321')]:
            answer = live_server.run('display-message', '-p', '-t', '=' + name + ':', '#{history_limit}')
            assert answer.returncode == 0 and answer.stdout.strip() == expected
        assert live_server.pane_pid('aterm_t_old') == old_pid
    finally:
        live_server.run('kill-session', '-t', '=aterm_t_new')
