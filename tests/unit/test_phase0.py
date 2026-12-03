"""Phase 0 data-safety fixes: config backup, geometry size, discard flag."""

import json
import os

import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

from aterm.config import load_config, save_config
from aterm.model import AppState, Group, Project
from aterm.windowstate import WindowGeometry, current_geometry
from aterm.viewer import ViewerTab


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


needs_display = pytest.mark.skipif(not _display_available(), reason="no display available")


def _state(name):
    project = Project(id="p_1", name=name, path="/tmp/p_1")
    return AppState(groups=[Group(id="g_1", name=name, projects=[project])])


# ---- P0-1: the previous configuration is kept -----------------------------


def test_the_previous_configuration_is_kept_as_a_backup(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    save_config(path, _state("first"))

    save_config(path, _state("second"))

    backup = path.with_name("config.json.bak")
    assert backup.exists(), "the previous configuration must be kept"
    assert json.loads(backup.read_text(encoding="utf-8"))["groups"][0]["name"] == "first"
    assert load_config(path).groups[0].name == "second"
    assert (backup.stat().st_mode & 0o777) == 0o600


def test_the_first_save_creates_no_backup(tmp_path):
    path = tmp_path / "aterm" / "config.json"
    save_config(path, _state("only"))
    assert not path.with_name("config.json.bak").exists()


# ---- P0-2: a maximized window remembers its normal size -------------------


def test_geometry_saves_the_normal_size_while_maximized():
    geometry = current_geometry(
        1920, 1080, normal_size=(1000, 700), maximized=True
    )
    assert geometry == WindowGeometry(1000, 700, None, None, True)


def test_geometry_uses_the_current_size_when_not_maximized():
    geometry = current_geometry(1000, 700, normal_size=(800, 600), maximized=False)
    assert geometry.width == 1000 and geometry.height == 700


# ---- P0-3: a failed discard-reload must not leave a live discard flag -----


def _dirty_tab(tmp_path):
    path = tmp_path / "f.txt"
    path.write_text("disk\n", encoding="utf-8")
    tab = ViewerTab(str(path), "disk\n")
    buffer = tab.text_view.get_buffer()
    buffer.insert(buffer.get_end_iter(), "edit\n")
    return tab, path


@needs_display
def test_a_failed_discard_reload_does_not_arm_a_later_silent_discard(tmp_path):
    tab, path = _dirty_tab(tmp_path)
    os.unlink(path)

    tab.reload(discard_edits=True)
    import time

    from gi.repository import GLib

    loop = GLib.MainLoop()
    GLib.timeout_add(300, loop.quit)
    loop.run()

    assert tab._discard_pending is False, "the flag survived a failed reload"
    tab.apply_external_text("someone else\n")
    assert tab.text().endswith("edit\n"), "pending edits were discarded silently"
    assert tab.conflict_pending is True


# ---- P2-1: disk content is only remembered when it was accepted -----------


@needs_display
def test_a_kept_buffer_does_not_record_disk_content_as_accepted(tmp_path):
    """A kept buffer must not make the next disk event look like a no-op."""
    import time

    from gi.repository import GLib

    tab, path = _dirty_tab(tmp_path)
    path.write_text("changed on disk\n", encoding="utf-8")

    tab.reload()
    loop = GLib.MainLoop()
    GLib.timeout_add(400, loop.quit)
    loop.run()

    assert tab.conflict_pending is True
    assert tab.text().endswith("edit\n")
    assert tab._saved_text != "changed on disk\n", (
        "disk content was recorded as accepted although the edits were kept"
    )
