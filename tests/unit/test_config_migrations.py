"""The configuration migration chain, its backup, and the rollback route (ARC-01)."""

from __future__ import annotations

import json

import pytest

import aterm.config as config_module
from aterm.config import (
    CONFIG_VERSION,
    ConfigError,
    config_version_of,
    load_config,
    migrate_config_data,
    pre_migration_suffix,
    save_config,
)
from aterm.model import AppState, Group, Project


def _state(name="One"):
    return AppState(
        groups=[Group(id="g_1", name="A", projects=[
            Project(id="p_1", name=name, path="/tmp/one")
        ])]
    )


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def _v1_config(name="One"):
    return {"groups": [{"id": "g_1", "name": "A", "projects": [
        {"id": "p_1", "name": name, "path": "/tmp/one", "terminals": []}
    ]}]}


def test_a_versionless_config_is_version_one():
    assert config_version_of({"groups": []}) == 1
    assert config_version_of({"version": 2, "groups": []}) == 2


def test_the_chain_runs_in_order_and_reports_what_it_crossed():
    original = _v1_config()
    data, crossed = migrate_config_data(original, target_version=3)

    assert crossed == [1, 2]
    assert data == {**original, "version": 3}
    assert "version" not in original


def test_a_missing_step_is_an_error_not_a_half_read(monkeypatch):
    monkeypatch.delitem(config_module.MIGRATIONS, 2)
    with pytest.raises(ValueError) as info:
        migrate_config_data({"groups": []}, target_version=3)

    assert "no migration from version 2" in str(info.value)


def test_a_newer_schema_is_refused_and_nothing_is_written(tmp_path):
    path = _write(tmp_path / "aterm" / "config.json", {"version": 99, "groups": []})
    before = path.read_bytes()

    with pytest.raises(ConfigError) as info:
        load_config(path)

    assert "version 99" in str(info.value)
    with pytest.raises(ConfigError, match="version 99"):
        save_config(path, _state())
    assert path.read_bytes() == before
    assert sorted(p.name for p in path.parent.iterdir()) == ["config.json"]


def test_saving_a_v1_config_keeps_a_copy_the_old_build_can_read(tmp_path):
    """The rollback route: v0.1.0 refuses "version", the copy has none of it."""
    path = _write(tmp_path / "aterm" / "config.json", _v1_config())

    save_config(path, _state())

    copy = path.with_name("config.json" + pre_migration_suffix(1))
    assert copy.exists()
    original = json.loads(copy.read_text(encoding="utf-8"))
    assert "version" not in original, "the copy must stay readable by v0.1.0"
    assert "version" in json.loads(path.read_text(encoding="utf-8"))


def test_the_pre_migration_copy_is_written_once_and_never_overwritten(tmp_path):
    path = _write(tmp_path / "aterm" / "config.json", _v1_config())
    save_config(path, _state())
    copy = path.with_name("config.json" + pre_migration_suffix(1))
    first = copy.read_bytes()

    save_config(path, _state("Two"))

    assert copy.read_bytes() == first


@pytest.mark.parametrize('racing_entry', ['file', 'symlink'])
def test_pre_migration_copy_appearing_after_check_is_never_overwritten(
    tmp_path, monkeypatch, racing_entry,
):
    """Rollback copies remain immutable when another entry wins publication."""
    path = _write(tmp_path / 'aterm' / 'config.json', {**_v1_config(), 'version': 3})
    before = path.read_bytes()
    copy = path.with_name(path.name + pre_migration_suffix(3))
    outside = tmp_path / 'other-copy'
    outside.write_bytes(b'other rollback copy')
    write = config_module.write_atomic

    def race_copy(destination, payload, **kwargs):
        if destination == copy:
            if racing_entry == 'file':
                copy.write_bytes(b'other rollback copy')
            else:
                copy.symlink_to(outside)
        return write(destination, payload, **kwargs)

    monkeypatch.setattr(config_module, 'write_atomic', race_copy)
    with pytest.raises(ConfigError):
        save_config(path, _state('new layout'))
    assert path.read_bytes() == before
    assert copy.read_bytes() == b'other rollback copy'
    assert copy.is_symlink() == (racing_entry == 'symlink')
    assert outside.read_bytes() == b'other rollback copy'
    assert sorted(p.name for p in path.parent.iterdir()) == [path.name, copy.name]


def test_a_current_config_gets_no_pre_migration_copy(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    save_config(path, _state())

    assert not (path.parent / ("config.json" + pre_migration_suffix(1))).exists()


def test_v3_migration_saves_the_original_bytes_for_downgrade(tmp_path):
    path = _write(tmp_path / "aterm" / "config.json", {**_v1_config(), "version": 3})
    original = path.read_bytes()
    state = load_config(path)
    assert state.outside_layout == []
    assert path.read_bytes() == original

    save_config(path, state)
    copy = path.with_name("config.json.pre-v4")
    assert json.loads(path.read_text()) == {
        **_v1_config(), "version": 5, "outside_layout": [], "project_order": "alphabetical",
    }
    assert copy.read_bytes() == original
    state.groups[0].rename("New name")
    save_config(path, state)
    assert copy.read_bytes() == original


def test_unknown_outside_record_fields_protect_the_original_config(tmp_path):
    entry = {
        "id": "t_1", "session_name": "aterm_t_1", "name": "Agent",
        "project_id": "p_1", "project_name": "Project", "from_the_future": True,
    }
    path = _write(tmp_path / "config.json", {"version": 4, "groups": [], "outside_layout": [entry]})
    original = path.read_bytes()
    state = load_config(path)
    assert state.outside_layout[0].terminal.name == "Agent"

    with pytest.raises(ConfigError, match=r"outside_layout\[0\].*from_the_future"):
        save_config(path, state)

    assert path.read_bytes() == original


@pytest.mark.parametrize("record", ["root", "group", "project", "terminal"])
@pytest.mark.parametrize("version", [1, CONFIG_VERSION])
def test_unknown_fields_are_readable_but_protected_from_rewrite(
    tmp_path, record, version,
):
    data = _v1_config()
    if version != 1:
        data["version"] = version
    group = data["groups"][0]
    project = group["projects"][0]
    terminal = {"id": "t_1", "name": "Agent", "session_name": "aterm_t_1"}
    project["terminals"].append(terminal)
    records = {"root": data, "group": group, "project": project, "terminal": terminal}
    records[record]["from_the_future"] = {"nested": True}
    path = _write(tmp_path / "aterm" / "config.json", data)
    before = path.read_bytes()

    state = load_config(path)
    state.groups[0].rename("Renamed")
    with pytest.raises(ConfigError, match="unknown fields.*from_the_future"):
        save_config(path, state)

    assert path.read_bytes() == before
    assert sorted(p.name for p in path.parent.iterdir()) == ["config.json"]
