"""STB-09: Save As survives a deleted file, and one bad layout cannot empty the menu."""

from __future__ import annotations

import json

import pytest

from gui_helpers import build_test_window

from aterm.sets import SetError, list_sets, save_set
from aterm.tabmenu import SAVE_AS, actions_for
from aterm.model import AppState, Group, Project


def _state(name="One"):
    return AppState(groups=[Group(id="g_1", name="G", projects=[Project(id="p_1", name=name, path="/tmp/one")])])


def _actions(editable=True, exists=False, dirty=True):
    return {
        action.id: action
        for action in actions_for(
            editable=editable,
            exists=exists,
            line_numbers=False,
            has_other_tabs=False,
            dirty=dirty,
        )
    }


def test_save_as_is_offered_for_a_deleted_file_with_unsaved_edits():
    """The deleted file's only way out is Save As, so it must be enabled."""
    actions = _actions(editable=True, exists=False, dirty=True)

    assert actions[SAVE_AS].enabled is True


def test_a_save_on_a_deleted_file_stays_disabled():
    """Save itself would recreate the file the user deleted."""
    from aterm.tabmenu import SAVE

    actions = _actions(editable=True, exists=False, dirty=True)

    assert actions[SAVE].enabled is False


def test_an_unreadable_layout_is_listed_beside_the_good_ones(tmp_path, write_non_utf8_layout):
    config = tmp_path / "aterm" / "config.json"
    config.parent.mkdir(parents=True)
    good = save_set(config, "Good", _state("Good"))
    directory = good.path.parent
    write_non_utf8_layout(directory / "set_ffffffffffffffff.json")

    listed = list_sets(config)

    names = {item.name for item in listed}
    assert "Good" in names
    assert len(listed) == 2, "an unreadable layout is still a layout the user saved"
    broken = next(item for item in listed if item.id == "set_ffffffffffffffff")
    assert broken.unreadable is True


def test_a_deeply_nested_layout_is_unreadable_not_a_crash(tmp_path):
    config = tmp_path / "aterm" / "config.json"
    config.parent.mkdir(parents=True)
    good = save_set(config, "Good", _state("Good"))
    directory = good.path.parent
    deep = "[" * 4000 + "]" * 4000
    (directory / "set_eeeeeeeeeeeeeeee.json").write_text(deep, encoding="utf-8")

    listed = list_sets(config)

    assert any(item.unreadable for item in listed)
    assert any(item.name == "Good" for item in listed)


def test_loading_a_named_unreadable_layout_raises_set_error(tmp_path, write_non_utf8_layout):
    from aterm.sets import load_set

    config = tmp_path / "aterm" / "config.json"
    config.parent.mkdir(parents=True)
    good = save_set(config, "Good", _state("Good"))
    write_non_utf8_layout(good.path.parent / "set_dddddddddddddddd.json")

    with pytest.raises(SetError):
        load_set(config, "set_dddddddddddddddd")


def test_the_conflict_text_names_the_save_as_route(tmp_path):
    from aterm.dialogs import conflict_text

    _title, detail = conflict_text(str(tmp_path / "notes.txt"))

    assert "Save As" in detail


def test_the_load_menu_shows_an_unreadable_layout_as_unreadable(
    tmp_path, monkeypatch, write_non_utf8_layout,
):
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    from aterm.app import create_application

    result = Gtk.init_check()
    if not (result[0] if isinstance(result, tuple) else result):
        pytest.skip("no display")

    config = tmp_path / "aterm" / "config.json"
    config.parent.mkdir(parents=True)
    good = save_set(config, "Good", _state("Good"))
    write_non_utf8_layout(good.path.parent / "set_ffffffffffffffff.json")

    app = create_application()
    app.config_path = config
    app.state = _state()
    window = build_test_window(app)
    try:
        labels = []

        def walk(menu):
            for child in menu.get_children():
                if isinstance(child, Gtk.MenuItem):
                    labels.append(
                        (
                            child.get_label(),
                            child.get_sensitive(),
                            child.get_tooltip_text(),
                        )
                    )
                    if child.get_submenu() is not None:
                        walk(child.get_submenu())

        walk(app.menu_bar.get_children()[0].get_submenu())
        assert any(label == "Good" and sensitive for label, sensitive, _ in labels)
        broken = [
            tip for label, sensitive, tip in labels
            if label == "set_ffffffffffffffff (unreadable)" and not sensitive
        ]
        assert broken, "the unreadable layout must be listed and insensitive"
        assert "could not be read" in (broken[0] or "")
    finally:
        window.destroy()


def test_a_config_nested_too_deeply_is_a_config_error_not_a_crash(tmp_path):
    """RecursionError from json.loads must not escape as a crash (STB-09)."""
    from aterm.config import ConfigError, load_config

    path = tmp_path / "aterm" / "config.json"
    path.parent.mkdir(parents=True)
    depth = 4000
    path.write_text("[" * depth + "]" * depth, encoding="utf-8")

    with pytest.raises(ConfigError):
        load_config(path)


def test_save_as_after_a_deletion_writes_the_new_file_and_follows_it(tmp_path):
    """The real path, not the menu text: save refuses, save_as rescues (STB-09)."""
    from aterm.viewer import SaveError, ViewerTab

    original = tmp_path / "notes.txt"
    original.write_text("kept\n", encoding="utf-8")
    tab = ViewerTab(str(original), "kept\n")
    try:
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "edited\n")
        original.unlink()

        with pytest.raises(SaveError):
            tab.save()

        elsewhere = tmp_path / "rescued.txt"
        tab.save_as(str(elsewhere))

        assert elsewhere.read_text(encoding="utf-8") == "kept\nedited\n"
        assert tab.path == str(elsewhere)
        assert tab.is_dirty() is False
    finally:
        tab.destroy()


def test_saving_over_an_unreadable_stem_does_not_ask_to_overwrite(
    tmp_path, monkeypatch, write_non_utf8_layout,
):
    """Only a readable layout can be overwritten; a broken file is not one."""
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    from aterm import dialogs
    from aterm.app import create_application

    result = Gtk.init_check()
    if not (result[0] if isinstance(result, tuple) else result):
        pytest.skip("no display")

    config = tmp_path / "aterm" / "config.json"
    config.parent.mkdir(parents=True)
    good = save_set(config, "Good", _state("Good"))
    write_non_utf8_layout(good.path.parent / "set_ffffffffffffffff.json")

    app = create_application()
    app.config_path = config
    app.state = _state()
    asked = []
    saved = []
    monkeypatch.setattr(
        dialogs, "ask_display_name", lambda *args, **kwargs: "set_ffffffffffffffff"
    )
    monkeypatch.setattr(
        dialogs,
        "confirm",
        lambda *args, **kwargs: asked.append(args[1]) or True,
    )
    monkeypatch.setattr(app.layouts, "save", lambda name: saved.append(name) or True)

    app.layouts.request_save()

    assert asked == [], "an unreadable file has no layout to overwrite"
    assert saved == ["set_ffffffffffffffff"]


def test_saving_over_a_readable_layout_still_asks(tmp_path, monkeypatch):
    import gi

    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    from aterm import dialogs
    from aterm.app import create_application

    result = Gtk.init_check()
    if not (result[0] if isinstance(result, tuple) else result):
        pytest.skip("no display")

    config = tmp_path / "aterm" / "config.json"
    config.parent.mkdir(parents=True)
    save_set(config, "Good", _state("Good"))

    app = create_application()
    app.config_path = config
    app.state = _state()
    asked = []
    monkeypatch.setattr(dialogs, "ask_display_name", lambda *args, **kwargs: "Good")
    monkeypatch.setattr(
        dialogs, "confirm", lambda *args, **kwargs: asked.append(args[1]) or False
    )

    app.layouts.request_save()

    assert asked and "Overwrite" in asked[0]
