"""Persist interface-only choices without touching session or terminal settings."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import threading

from aterm.atomicfile import write_atomic

TEXT_SCALES = (80, 90, 100, 110, 125, 150, 175, 200)
MAX_BYTES = 65536
_LOCK = threading.Lock()


class PreferencesError(ValueError):
    """Settings are unavailable, unsupported, or changed outside this writer."""


@dataclass(frozen=True)
class InterfacePreferences:
    text_scale: int = 100

    def __post_init__(self) -> None:
        if type(self.text_scale) is not int or self.text_scale not in TEXT_SCALES:
            raise PreferencesError("Unsupported interface text size")


@dataclass(frozen=True)
class PreferenceSnapshot:
    preferences: InterfacePreferences
    original: bytes | None


def preferences_path(config_path: Path) -> Path:
    return config_path.with_name("interface.json")


def _read(path: Path) -> bytes | None:
    try:
        with path.open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise PreferencesError("Could not read interface settings") from error
    if len(data) > MAX_BYTES:
        raise PreferencesError("Interface settings exceed the supported size")
    return data


def load_preferences(path: Path) -> PreferenceSnapshot:
    """Read only this version's fields; refuse to erase future settings on save."""
    data = _read(path)
    if data is None:
        return PreferenceSnapshot(InterfacePreferences(), None)
    try:
        value = json.loads(data)
    except (ValueError, UnicodeError, RecursionError) as error:
        raise PreferencesError("Interface settings are not valid JSON") from error
    if (not isinstance(value, dict) or type(value.get("version")) is not int
            or value["version"] != 1 or set(value) != {"version", "text_scale"}):
        raise PreferencesError("Interface settings contain unsupported fields or a newer version")
    return PreferenceSnapshot(InterfacePreferences(value["text_scale"]), data)


def save_preferences(path: Path, previous: PreferenceSnapshot,
                     preferences: InterfacePreferences) -> PreferenceSnapshot:
    """Compare and atomically replace one immutable choice; failed writes preserve it."""
    payload = (json.dumps({"version": 1, "text_scale": preferences.text_scale}, indent=2)
               + "\n").encode("utf-8")
    def unchanged() -> None:
        if _read(path) != previous.original:
            raise PreferencesError("Interface settings changed elsewhere; reopen ATerm before saving")
    with _LOCK:
        unchanged()
        try:
            write_atomic(path, payload, mode=0o600, before_replace=unchanged)
        except OSError as error:
            raise PreferencesError("Could not save interface settings") from error
    return PreferenceSnapshot(preferences, payload)
