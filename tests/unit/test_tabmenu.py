import pytest

from aterm import tabmenu
from aterm.filepaths import (
    directory,
    file_name,
    file_uri,
    format_info,
    format_size,
    relative_path,
)


# ---- path helpers ---------------------------------------------------------


def test_file_name_ignores_a_trailing_separator():
    assert file_name("/a/b/c.py") == "c.py"
    assert file_name("/a/b/dir/") == "dir"
    assert file_name("c.py") == "c.py"


def test_directory_is_absolute():
    assert directory("/a/b/c.py") == "/a/b"
    assert directory("c.py") == __import__("os").path.abspath("c.py").rsplit("/", 1)[0]


def test_relative_path_inside_and_outside_the_project():
    assert relative_path("/p/src/app.py", "/p") == "src/app.py"
    assert relative_path("/p/app.py", "/p") == "app.py"
    assert relative_path("/other/app.py", "/p") == "../other/app.py"


def test_file_uri_escapes_spaces():
    uri = file_uri("/p/with space/a.py")
    assert uri == "file:///p/with%20space/a.py"


def test_format_size_switches_units():
    assert format_size(512) == "512 B"
    assert format_size(1536) == "1.5 KiB"


def test_format_info_reports_every_field():
    text = format_info(
        absolute="/p/src/app.py",
        relative="src/app.py",
        size=1536,
        modified=0,
        mode=0o100644,
        editable=True,
        is_link=True,
        link_target="/p/real.py",
    )
    for expected in ("/p/src/app.py", "src/app.py", "1.5 KiB", "-rw-r--r--", "yes", "/p/real.py"):
        assert expected in text


# ---- menu specification ---------------------------------------------------


def _actions(**overrides):
    defaults = dict(
        editable=True, dirty=False, exists=True, line_numbers=False, has_other_tabs=True
    )
    defaults.update(overrides)
    return {action.id: action for action in tabmenu.actions_for(**defaults)}


def test_menu_lists_the_agreed_actions_in_order():
    ids = [a.id for a in tabmenu.actions_for(
        editable=True, dirty=False, exists=True, line_numbers=False, has_other_tabs=True
    )]
    assert ids == [
        tabmenu.COPY_FILE_NAME,
        tabmenu.COPY_RELATIVE,
        tabmenu.COPY_ABSOLUTE,
        tabmenu.COPY_DIRECTORY,
        tabmenu.COPY_URI,
        tabmenu.COPY_TEXT,
        tabmenu.SAVE,
        tabmenu.SAVE_AS,
        tabmenu.RELOAD,
        tabmenu.DISCARD_RELOAD,
        tabmenu.REVEAL,
        tabmenu.OPEN_EXTERNAL,
        tabmenu.OPEN_TERMINAL,
        tabmenu.FILE_INFO,
        tabmenu.LINE_NUMBERS,
        tabmenu.WRAP_LINES,
        tabmenu.CLOSE_TAB,
        tabmenu.CLOSE_OTHERS,
    ]


def test_path_actions_reuse_the_viewer_labels_and_compute_only_path_copy_values():
    path = "/project/name with space/#file.txt"
    actions = tabmenu.copy_path_actions()

    assert list(actions) == list(_actions().values())[:5]
    assert [tabmenu.copy_path_value(action.id, path, "/project") for action in actions] == [
        "#file.txt",
        "name with space/#file.txt",
        path,
        "/project/name with space",
        "file:///project/name%20with%20space/%23file.txt",
    ]
    assert tabmenu.copy_path_value(tabmenu.COPY_TEXT, path, "/project") is None


def test_save_and_save_as_need_an_editable_file():
    clean = _actions()
    assert clean[tabmenu.SAVE].enabled is False
    assert clean[tabmenu.SAVE_AS].enabled is True

    dirty = _actions(dirty=True)
    assert dirty[tabmenu.SAVE].enabled is True

    read_only = _actions(editable=False, dirty=False)
    assert read_only[tabmenu.SAVE].enabled is False
    assert read_only[tabmenu.SAVE_AS].enabled is False


def test_reload_is_disabled_while_dirty_and_discard_is_the_way_back():
    dirty = _actions(dirty=True)
    assert dirty[tabmenu.RELOAD].enabled is False
    assert dirty[tabmenu.DISCARD_RELOAD].enabled is True

    clean = _actions()
    assert clean[tabmenu.RELOAD].enabled is True
    assert clean[tabmenu.DISCARD_RELOAD].enabled is False


def test_a_deleted_file_disables_the_actions_that_need_it():
    gone = _actions(exists=False)
    assert gone[tabmenu.REVEAL].enabled is False
    assert gone[tabmenu.OPEN_EXTERNAL].enabled is False
    assert gone[tabmenu.SAVE].enabled is False


def test_external_editor_is_disabled_while_dirty_to_avoid_racing_edits():
    assert _actions(dirty=True)[tabmenu.OPEN_EXTERNAL].enabled is False
    assert _actions(dirty=False)[tabmenu.OPEN_EXTERNAL].enabled is True


def test_close_others_is_disabled_with_a_single_tab():
    assert _actions(has_other_tabs=False)[tabmenu.CLOSE_OTHERS].enabled is False


def test_line_numbers_is_a_checkable_toggle_reflecting_the_tab():
    action = _actions(line_numbers=True)[tabmenu.LINE_NUMBERS]
    assert action.checkable is True
    assert action.checked is True
    assert _actions(line_numbers=False)[tabmenu.LINE_NUMBERS].checked is False
