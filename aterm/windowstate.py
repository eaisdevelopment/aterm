"""Remember the main window's size, position and maximized state.

Stored beside the configuration as ``window.json``, written atomically. On
Wayland a client cannot place its own window, so the position is saved but only
applied where the display supports moving windows; size works everywhere.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

MIN_WIDTH = 480
MIN_HEIGHT = 320
# How much of the window must remain on screen for a saved position to be used.
VISIBLE_MARGIN = 48


@dataclass(frozen=True)
class WindowGeometry:
    width: int
    height: int
    x: int | None = None
    y: int | None = None
    maximized: bool = False


def current_geometry(
    width: int,
    height: int,
    *,
    normal_size: tuple[int, int] | None = None,
    maximized: bool = False,
    position: tuple[int, int] | None = None,
) -> WindowGeometry:
    """Build the geometry to save.

    While maximized, ``get_size()`` reports the screen-sized window, so the
    last unmaximized size is saved instead; otherwise a restore followed by an
    unmaximize would leave a window the size of the display.
    """
    if maximized and normal_size is not None:
        width, height = normal_size
    x, y = position if position is not None else (None, None)
    return WindowGeometry(width, height, x, y, maximized)


def geometry_path(config_path) -> Path:
    return Path(config_path).parent / "window.json"


def load_geometry(path) -> WindowGeometry | None:
    """Read a saved geometry; None when missing, unreadable or implausible."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    try:
        width = int(data["width"])
        height = int(data["height"])
        x = data.get("x")
        y = data.get("y")
        x = int(x) if x is not None else None
        y = int(y) if y is not None else None
        maximized = bool(data.get("maximized", False))
    except (KeyError, TypeError, ValueError):
        return None
    if width < MIN_WIDTH or height < MIN_HEIGHT:
        return None
    return WindowGeometry(width, height, x, y, maximized)


def clamp_to_screen(
    geometry: WindowGeometry, screen_width: int, screen_height: int
) -> WindowGeometry:
    """Keep a restored window on screen and no larger than the screen."""
    width = max(MIN_WIDTH, min(geometry.width, max(MIN_WIDTH, screen_width)))
    height = max(MIN_HEIGHT, min(geometry.height, max(MIN_HEIGHT, screen_height)))
    x = geometry.x
    y = geometry.y
    if x is not None:
        x = max(VISIBLE_MARGIN - width, min(x, screen_width - VISIBLE_MARGIN))
    if y is not None:
        y = max(0, min(y, screen_height - VISIBLE_MARGIN))
    return WindowGeometry(width, height, x, y, geometry.maximized)


def save_geometry(path, geometry: WindowGeometry) -> None:
    """Write the geometry atomically, readable only by its owner."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        {
            "width": int(geometry.width),
            "height": int(geometry.height),
            "x": None if geometry.x is None else int(geometry.x),
            "y": None if geometry.y is None else int(geometry.y),
            "maximized": bool(geometry.maximized),
        }
    )
    descriptor, temporary = tempfile.mkstemp(
        prefix=".window.", suffix=".tmp", dir=str(target.parent)
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o600)
        os.replace(temporary, target)
    except OSError:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
