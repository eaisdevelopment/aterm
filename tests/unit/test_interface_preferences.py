"""D6: explicit text-size preferences are durable, private and loss-preserving."""

import json

import pytest

from aterm import interface_preferences as settings


def test_desktop_default_and_each_supported_size_round_trip(tmp_path):
    path = settings.preferences_path(tmp_path / "config.json")
    snapshot = settings.load_preferences(path)
    assert snapshot.preferences.text_scale == 100
    assert not path.exists()
    for scale in (80, 90, 100, 110, 125, 150, 175, 200):
        snapshot = settings.save_preferences(path, snapshot, settings.InterfacePreferences(scale))
        assert settings.load_preferences(path).preferences.text_scale == scale
        assert path.stat().st_mode & 0o777 == 0o600
    assert path.name == "interface.json"
    assert set(json.loads(path.read_text())) == {"version", "text_scale"}


@pytest.mark.parametrize("value", [True, 0, 201, 100.0, "125", None])
def test_invalid_sizes_are_not_accepted(value):
    with pytest.raises(settings.PreferencesError):
        settings.InterfacePreferences(value)


@pytest.mark.parametrize("body", [b"{broken", b"[]", b'{"version":2,"text_scale":125}',
                                  b'{"version":1,"text_scale":125,"future":true}',
                                  b'{"version":true,"text_scale":125}', b"x" * 65537])
def test_invalid_and_future_settings_are_preserved(tmp_path, body):
    path = tmp_path / "interface.json"
    path.write_bytes(body)
    with pytest.raises(settings.PreferencesError):
        settings.load_preferences(path)
    assert path.read_bytes() == body


def test_stale_writer_cannot_replace_a_newer_choice(tmp_path):
    path = tmp_path / "interface.json"
    first = settings.load_preferences(path)
    second = settings.save_preferences(path, first, settings.InterfacePreferences(125))
    with pytest.raises(settings.PreferencesError, match="changed elsewhere"):
        settings.save_preferences(path, first, settings.InterfacePreferences(150))
    assert settings.load_preferences(path) == second


def test_failed_atomic_write_preserves_the_old_choice(tmp_path, monkeypatch):
    path = tmp_path / "interface.json"
    snapshot = settings.save_preferences(path, settings.load_preferences(path), settings.InterfacePreferences(150))
    def fail(*_args, **_kwargs):
        raise OSError("disk full")
    monkeypatch.setattr(settings, "write_atomic", fail)
    with pytest.raises(settings.PreferencesError, match="Could not save"):
        settings.save_preferences(path, snapshot, settings.InterfacePreferences(200))
    assert settings.load_preferences(path) == snapshot
