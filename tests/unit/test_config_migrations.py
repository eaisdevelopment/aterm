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
    calls = []
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(
        config_module, "MIGRATIONS", {
            1: lambda data: calls.append(1) or data,
            2: lambda data: calls.append(2) or data,
        },
    )
    try:
        data, crossed = migrate_config_data({"groups": []}, target_version=3)
    finally:
        monkeypatch.undo()

    assert calls == [1, 2]
    assert crossed == [1, 2]
    assert data == {"groups": []}


def test_a_missing_step_is_an_error_not_a_half_read():
    with pytest.raises(ValueError) as info:
        migrate_config_data({"groups": []}, target_version=3)

    assert "no migration from version 2" in str(info.value)


def test_a_newer_schema_is_refused_and_nothing_is_written(tmp_path):
    path = _write(tmp_path / "aterm" / "config.json", {"version": 99, "groups": []})
    before = path.read_bytes()

    with pytest.raises(ConfigError) as info:
        load_config(path)

    assert "version 99" in str(info.value)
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


def test_a_current_config_gets_no_pre_migration_copy(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    save_config(path, _state())

    assert not (path.parent / ("config.json" + pre_migration_suffix(1))).exists()


def test_unknown_fields_are_ignored_on_load_and_dropped_on_save(tmp_path):
    """The forward-compatibility rule, stated once and pinned."""
    data = _v1_config()
    data["from_the_future"] = {"nested": True}
    data["groups"][0]["extra"] = "x"
    path = _write(tmp_path / "aterm" / "config.json", data)

    state = load_config(path)
    save_config(path, state)

    written = json.loads(path.read_text(encoding="utf-8"))
    assert "from_the_future" not in written
    assert "extra" not in written["groups"][0]
    assert written["version"] == CONFIG_VERSION
