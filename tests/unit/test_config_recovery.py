"""Protect both files throughout preview, preservation, and replacement."""

import os
import stat

import pytest

from aterm import atomicfile, config
from aterm.config import ConfigError, ConfigRecoveryChanged, load_config
from aterm.config import preview_config_recovery, restore_config_backup


@pytest.fixture
def damaged_profile(tmp_path):
    active = tmp_path / "config.json"
    damaged = b'\xff{"groups":\n'
    active.write_bytes(damaged)
    backup = tmp_path / "config.json.bak"
    backup.write_bytes(b'{"groups": []}\n')
    return active, backup, damaged


def test_recovery_installs_exact_validated_bytes_and_preserves_original(damaged_profile):
    active, backup, damaged = damaged_profile
    incompatible = active.with_suffix(".json.pre-v2")
    incompatible.write_bytes(b'{"version": 99, "groups": []}')
    preview = preview_config_recovery(active)
    copy, = preview.backups

    assert copy.path == backup
    assert copy.version == 1
    assert copy.modified_ns == backup.stat().st_mtime_ns
    preserved = restore_config_backup(preview, copy)

    assert preserved.name.startswith("config.json.unreadable-")
    assert preserved.read_bytes() == damaged
    assert stat.S_IMODE(preserved.stat().st_mode) == 0o600
    assert active.read_bytes() == backup.read_bytes() == b'{"groups": []}\n'
    assert load_config(active) == load_config(backup)
    assert incompatible.read_bytes() == b'{"version": 99, "groups": []}'


@pytest.mark.parametrize("file_index", [0, 1], ids=["active", "backup"])
@pytest.mark.parametrize("change", ["rewrite", "replace-identical", "remove"])
def test_a_changed_file_invalidates_recovery(damaged_profile, file_index, change):
    active, _, _ = damaged_profile
    dirty_path = damaged_profile[file_index]
    preview = preview_config_recovery(active)
    if change == "rewrite":
        dirty_path.write_bytes(b'{"groups": []}\n\n')
    elif change == "replace-identical":
        replacement = active.with_name("copy")
        replacement.write_bytes(dirty_path.read_bytes())
        replacement.replace(dirty_path)
    else:
        dirty_path.unlink()
    expected = {(path.name, path.read_bytes()) for path in active.parent.iterdir()}

    with pytest.raises(ConfigRecoveryChanged):
        restore_config_backup(preview, preview.backups[0])

    assert {(path.name, path.read_bytes()) for path in active.parent.iterdir()} == expected


def test_preservation_failure_never_replaces_active_file(damaged_profile, monkeypatch):
    active, backup, damaged = damaged_profile
    preview = preview_config_recovery(active)

    def no_preservation(*_args, **_kwargs):
        raise OSError("simulated write failure")

    monkeypatch.setattr(config.tempfile, "mkstemp", no_preservation)
    with pytest.raises(ConfigError, match="could not preserve"):
        restore_config_backup(preview, preview.backups[0])

    assert active.read_bytes() == damaged
    assert set(active.parent.iterdir()) == {active, backup}


def test_failure_after_preservation_leaves_active_intact_and_can_retry(
    damaged_profile, monkeypatch,
):
    active, backup, damaged = damaged_profile
    preview = preview_config_recovery(active)

    def no_replace(_source, _target):
        raise OSError("simulated replace failure")

    with monkeypatch.context() as patch:
        patch.setattr(atomicfile.os, "replace", no_replace)
        with pytest.raises(ConfigError, match="could not restore"):
            restore_config_backup(preview, preview.backups[0])

    archives = list(active.parent.glob("config.json.unreadable-*"))
    assert len(archives) == 1
    assert archives[0].read_bytes() == active.read_bytes() == damaged
    assert not list(active.parent.glob(".config-restore.*"))

    retry = preview_config_recovery(active)
    preserved = restore_config_backup(retry, retry.backups[0])
    assert preserved != archives[0]
    assert preserved.read_bytes() == damaged
    assert active.read_bytes() == backup.read_bytes()


def test_interruption_before_replace_keeps_active_and_allows_retry(damaged_profile, monkeypatch):
    active, backup, damaged = damaged_profile
    preview = preview_config_recovery(active)

    def interrupt(_source, _target):
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(atomicfile.os, "replace", interrupt)
        with pytest.raises(KeyboardInterrupt):
            restore_config_backup(preview, preview.backups[0])

    assert active.read_bytes() == damaged
    assert not list(active.parent.glob(".config-restore.*"))
    retry = preview_config_recovery(active)
    restore_config_backup(retry, retry.backups[0])
    assert active.read_bytes() == backup.read_bytes()


@pytest.mark.parametrize("file_index", [0, 1], ids=["active", "backup"])
def test_change_during_staging_leaves_current_bytes_in_place(
    damaged_profile, monkeypatch, file_index,
):
    active, _, damaged = damaged_profile
    preview = preview_config_recovery(active)
    dirty = damaged_profile[file_index]
    chmod = os.chmod

    def update_after_staging(path, mode):
        chmod(path, mode)
        dirty.write_bytes(b"externally changed")

    monkeypatch.setattr(atomicfile.os, "chmod", update_after_staging)
    with pytest.raises(ConfigRecoveryChanged):
        restore_config_backup(preview, preview.backups[0])

    assert dirty.read_bytes() == b"externally changed"
    assert active.read_bytes() == (b"externally changed" if dirty == active else damaged)
    assert not list(active.parent.glob(".config-restore.*"))


def test_guided_recovery_replaces_the_named_entry_when_active_file_is_a_symlink(damaged_profile):
    active, backup, damaged = damaged_profile
    target = active.with_name("config-target")
    active.rename(target)
    active.symlink_to(target)

    preview = preview_config_recovery(active)
    preserved = restore_config_backup(preview, preview.backups[0])

    assert target.read_bytes() == preserved.read_bytes() == damaged
    assert not active.is_symlink()
    assert active.read_bytes() == backup.read_bytes()
