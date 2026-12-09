import json
import os
import stat
import subprocess
import sys
import threading

import pytest

import aterm.config as config_module
from aterm.config import (
    validate_config_data,
    ConfigError,
    load_config,
    resolve_config_path,
    save_config,
    serialize_config,
)
from aterm.model import AppState, Group, MAX_OUTSIDE_LAYOUT, OutsideTerminal, Project, Terminal


@pytest.mark.parametrize('through_link', [False, True])
def test_save_refuses_a_fifo_without_waiting_for_a_writer(tmp_path, through_link):
    """An existing non-regular config is refused without blocking or replacing it."""
    pipe = tmp_path / 'pipe'
    os.mkfifo(pipe, 0o600)
    path = tmp_path / 'config.json' if through_link else pipe
    if through_link:
        path.symlink_to(pipe)
    before = sorted(p.name for p in tmp_path.iterdir())
    script = '''
import sys
from aterm.config import ConfigError, save_config
from aterm.model import AppState
try:
    save_config(sys.argv[1], AppState())
except ConfigError as error:
    print(error)
else:
    raise SystemExit('unexpectedly replaced the FIFO')
'''
    # A separate bounded child proves the real open does not wait indefinitely;
    # subprocess.run kills and reaps it if the old blocking path is reached.
    result = subprocess.run([sys.executable, '-c', script, str(path)],
                            capture_output=True, text=True, timeout=3)
    assert result.returncode == 0, result.stderr
    assert 'not a regular file' in result.stdout
    assert stat.S_ISFIFO(pipe.stat().st_mode)
    assert path.is_symlink() == through_link
    assert sorted(p.name for p in tmp_path.iterdir()) == before


def _state() -> AppState:
    return AppState(
        groups=[
            Group(
                id="g_1",
                name="A",
                projects=[
                    Project(
                        id="p_1",
                        name="One",
                        path="/tmp/one",
                        terminals=[Terminal(id="t_1", name="Terminal 1")],
                    ),
                    Project(id="p_2", name="Two", path="/tmp/two"),
                ],
            ),
            Group(id="g_2", name="B"),
        ]
    )


def _raw_terminal(session_name="aterm_t_1"):
    return {"id": "t_1", "name": "Terminal 1", "session_name": session_name}


def _raw_config(**overrides):
    data = {
        "groups": [
            {
                "id": "g_1",
                "name": "A",
                "projects": [
                    {
                        "id": "p_1",
                        "name": "One",
                        "path": "/tmp/one",
                        "terminals": [_raw_terminal()],
                    }
                ],
            }
        ]
    }
    data.update(overrides)
    return data


def test_resolve_config_path_uses_absolute_config_home(tmp_path):
    assert resolve_config_path(str(tmp_path)) == tmp_path / "aterm" / "config.json"


def test_resolve_config_path_falls_back_for_relative_config_home(tmp_path):
    path = resolve_config_path("relative/path", home=str(tmp_path))
    assert path == tmp_path / ".config" / "aterm" / "config.json"


def test_missing_config_is_an_empty_state(tmp_path):
    state = load_config(tmp_path / "aterm" / "config.json")
    assert state.groups == []
    assert state.selected_project_id is None


def test_round_trip_preserves_order_and_associations(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    save_config(path, _state())

    loaded = load_config(path)
    assert [g.id for g in loaded.groups] == ["g_1", "g_2"]
    assert [p.id for p in loaded.groups[0].projects] == ["p_1", "p_2"]
    terminal = loaded.groups[0].projects[0].terminals[0]
    assert terminal.name == "Terminal 1"
    assert terminal.session_name == "aterm_t_1"


def test_save_writes_private_file_with_no_temp_leftovers(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    save_config(path, _state())

    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert sorted(p.name for p in path.parent.iterdir()) == ["config.json"]
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert set(raw) == {"version", "groups", "outside_layout", "project_order"}
    assert raw["version"] == 5
    assert raw["outside_layout"] == []


def test_serialize_excludes_runtime_selection():
    state = _state()
    state.selected_project_id = "p_1"
    raw = serialize_config(state)
    assert "selected_project_id" not in raw
    assert "selected_project_id" not in json.dumps(raw)


def test_save_is_atomic_when_replace_fails(tmp_path, monkeypatch):
    path = tmp_path / "aterm" / "config.json"
    save_config(path, _state())
    original = path.read_bytes()

    def boom(*args, **kwargs):
        raise OSError("simulated replace failure")

    monkeypatch.setattr(config_module.os, "replace", boom)
    with pytest.raises(ConfigError):
        save_config(path, AppState(groups=[Group(id="g_9", name="New")]))

    assert path.read_bytes() == original
    leftovers = [p.name for p in path.parent.iterdir() if p.name != "config.json"]
    assert leftovers == []


def test_malformed_json_is_reported_and_preserved(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    path.parent.mkdir(parents=True)
    bad = b'{"groups": ['
    path.write_bytes(bad)

    with pytest.raises(ConfigError) as excinfo:
        load_config(path)

    assert str(path) in str(excinfo.value)
    assert path.read_bytes() == bad


@pytest.mark.parametrize(
    "data",
    [
        _raw_config(groups="not-a-list"),
        {"groups": [{"id": "g_1", "name": "A"}]},  # missing projects
        {"groups": [{"id": "g_1", "name": "", "projects": []}]},  # empty name
        {"groups": [{"id": "bad id", "name": "A", "projects": []}]},
        {
            "groups": [
                {
                    "id": "g_1",
                    "name": "A",
                    "projects": [
                        {"id": "p_1", "name": "One", "path": "relative", "terminals": []}
                    ],
                }
            ]
        },
    ],
)
def test_invalid_structure_is_reported_and_preserved(tmp_path, data):
    path = tmp_path / "aterm" / "config.json"
    path.parent.mkdir(parents=True)
    original = json.dumps(data).encode()
    path.write_bytes(original)

    with pytest.raises(ConfigError):
        load_config(path)

    assert path.read_bytes() == original


def test_an_unknown_field_is_ignored(tmp_path):
    """A newer build may add fields; this one must still open the file."""
    path = tmp_path / "aterm" / "config.json"
    path.parent.mkdir(parents=True)
    data = _raw_config()
    data["groups"][0]["extra"] = True
    data["future_root_key"] = {"anything": 1}
    path.write_text(json.dumps(data), encoding="utf-8")

    state = load_config(path)

    assert [group.name for group in state.groups]


def test_a_newer_configuration_version_is_refused_with_a_clear_message(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    path.parent.mkdir(parents=True)
    data = _raw_config()
    data["version"] = 99
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ConfigError) as info:
        load_config(path)

    assert "version 99" in str(info.value)


def test_duplicate_ids_are_rejected(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    path.parent.mkdir(parents=True)
    data = _raw_config()
    data["groups"].append({"id": "g_1", "name": "Duplicate", "projects": []})
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ConfigError):
        load_config(path)


def test_mismatched_session_name_is_rejected(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    path.parent.mkdir(parents=True)
    data = _raw_config()
    data["groups"][0]["projects"][0]["terminals"] = [_raw_terminal("aterm_t_other")]
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ConfigError):
        load_config(path)


def test_duplicate_terminal_ids_are_rejected(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    path.parent.mkdir(parents=True)
    data = _raw_config()
    terminal = _raw_terminal()
    data["groups"][0]["projects"][0]["terminals"] = [terminal, dict(terminal)]
    path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(ConfigError) as excinfo:
        load_config(path)
    assert "duplicate terminal id" in str(excinfo.value)


def test_concurrent_saves_are_serialized(tmp_path, monkeypatch):
    path = tmp_path / "aterm" / "config.json"
    first_serializing = threading.Event()
    release_first = threading.Event()
    real_serialize = config_module.serialize_config
    calls = {"count": 0}

    def slow_serialize(state):
        calls["count"] += 1
        if calls["count"] == 1:
            first_serializing.set()
            release_first.wait(2)
        return real_serialize(state)

    monkeypatch.setattr(config_module, "serialize_config", slow_serialize)

    first = threading.Thread(target=lambda: save_config(path, _state()))
    first.start()
    assert first_serializing.wait(2)

    second_done = threading.Event()

    def second_save():
        save_config(path, AppState(groups=[Group(id="g_9", name="New")]))
        second_done.set()

    second = threading.Thread(target=second_save)
    second.start()
    assert second_done.wait(0.2) is False

    release_first.set()
    first.join(2)
    second.join(2)
    assert second_done.is_set()


def test_save_rejects_invalid_state_before_touching_disk(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    bad = AppState(
        groups=[
            Group(id="g_1", name="A"),
            Group(id="g_1", name="B"),
        ]
    )
    with pytest.raises(ConfigError):
        save_config(path, bad)
    assert not path.exists()


def test_a_versionless_config_is_copied_once_before_it_is_rewritten(tmp_path):
    """ARC-51: v0.1.0 cannot read a versioned file, so keep the original once."""
    path = tmp_path / "aterm" / "config.json"
    path.parent.mkdir(parents=True)
    original = json.dumps(_raw_config()).encode()
    path.write_bytes(original)

    state = load_config(path)
    save_config(path, state)
    copy = path.with_name("config.json.pre-v2")

    assert copy.read_bytes() == original, "the copy must be byte-identical"
    assert json.loads(path.read_text())["version"] == 5

    # Later saves and .bak rotation must not touch it.
    state.groups[0].name = "Renamed"
    save_config(path, state)
    assert copy.read_bytes() == original


def test_the_pre_v2_copy_loads_under_v0_1_0s_strict_loader(tmp_path):
    """The rollback route has to pass the loader that refuses the v2 file."""
    path = tmp_path / "aterm" / "config.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(json.dumps(_raw_config()).encode())
    save_config(path, load_config(path))
    copy = path.with_name("config.json.pre-v2")

    restored = json.loads(copy.read_text())
    # v0.1.0's rule: the root carries "groups" and nothing else.
    assert set(restored) == {"groups"}, "v0.1.0 would refuse this file"
    assert validate_config_data(restored).groups


def test_a_v2_file_can_be_made_readable_by_v0_1_0_for_a_rollback(tmp_path):
    """The documented route for a profile 0.2.0 already rewrote."""
    path = tmp_path / "aterm" / "config.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(_raw_config(version=2)))
    data = json.loads(path.read_text())
    data.pop("version")

    assert set(data) == {"groups"}
    assert validate_config_data(data).groups is not None


def test_activity_switch_upgrades_v2_with_a_durable_rollback_copy(tmp_path):
    path = tmp_path / "config.json"
    original = json.dumps(_raw_config(version=2)).encode()
    path.write_bytes(original)

    state = load_config(path)
    terminal = state.groups[0].projects[0].terminals[0]
    assert terminal.monitor_activity is False

    terminal.monitor_activity = True
    save_config(path, state)
    assert load_config(path).groups[0].projects[0].terminals[0].monitor_activity is True
    copy = path.with_name("config.json.pre-v3")
    assert copy.read_bytes() == original

    terminal.monitor_activity = False
    save_config(path, state)
    assert load_config(path).groups[0].projects[0].terminals[0].monitor_activity is False
    assert copy.read_bytes() == original


def test_activity_switch_rejects_non_boolean_config_values(tmp_path):
    path = tmp_path / "config.json"
    data = _raw_config(version=3)
    data["groups"][0]["projects"][0]["terminals"][0]["monitor_activity"] = "false"
    path.write_text(json.dumps(data))

    with pytest.raises(ConfigError, match="monitor_activity must be a boolean"):
        load_config(path)


def test_outside_ownership_is_persisted_with_activity_preferences(tmp_path):
    path = tmp_path / "config.json"
    state = _state()
    retained = Terminal("t_outside", "Agent", monitor_activity=True, slave_driver=True, marked=True)
    state.outside_layout.append(OutsideTerminal(retained, "p_original", "Original"))

    save_config(path, state)

    assert load_config(path) == state
    assert json.loads(path.read_text())["outside_layout"] == [{
        "id": "t_outside",
        "name": "Agent",
        "session_name": "aterm_t_outside",
        "monitor_activity": True,
        "slave_driver": True,
        "marked": True,
        "project_id": "p_original",
        "project_name": "Original",
    }]


@pytest.mark.parametrize("repeat_in_visible_layout", [False, True])
def test_a_terminal_cannot_have_two_ownership_records(repeat_in_visible_layout):
    data = _raw_config(version=4)
    terminal = {**_raw_terminal(), "project_id": "p_other", "project_name": "Other"}
    if repeat_in_visible_layout:
        data["outside_layout"] = [terminal]
    else:
        data["groups"] = []
        data["outside_layout"] = [terminal, terminal.copy()]

    with pytest.raises(ValueError, match="duplicate terminal id"):
        validate_config_data(data)


def test_outside_ownership_limit_preserves_the_last_valid_config(tmp_path):
    path = tmp_path / "config.json"
    state = AppState(outside_layout=[
        OutsideTerminal(Terminal(f"t_{index}", "Terminal"), "p_original", "Original")
        for index in range(MAX_OUTSIDE_LAYOUT)
    ])
    save_config(path, state)
    original = path.read_bytes()
    assert len(load_config(path).outside_layout) == MAX_OUTSIDE_LAYOUT
    state.outside_layout.append(OutsideTerminal(Terminal("t_extra", "Extra"), "p_original", "Original"))

    with pytest.raises(ConfigError, match=r"257 records \(limit 256\)"):
        save_config(path, state)

    assert path.read_bytes() == original
    assert not path.with_suffix(".json.bak").exists()


def test_slave_driver_is_opt_in_and_persisted_per_terminal(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(_raw_config(version=3)))
    state = load_config(path)
    terminal = state.groups[0].projects[0].terminals[0]
    assert terminal.slave_driver is False

    terminal.monitor_activity = True
    terminal.slave_driver = True
    save_config(path, state)
    restored = load_config(path).groups[0].projects[0].terminals[0]
    assert restored.monitor_activity and restored.slave_driver

    data = json.loads(path.read_text())
    data["groups"][0]["projects"][0]["terminals"][0]["monitor_activity"] = False
    path.write_text(json.dumps(data))
    with pytest.raises(ConfigError, match="slave_driver requires monitor_activity"):
        load_config(path)
