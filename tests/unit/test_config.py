import json
import stat
import threading

import pytest

import aterm.config as config_module
from aterm.config import (
    ConfigError,
    load_config,
    resolve_config_path,
    save_config,
    serialize_config,
)
from aterm.model import AppState, Group, Project, Terminal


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
    assert set(raw) == {"version", "groups"}
    assert raw["version"] == 2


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
