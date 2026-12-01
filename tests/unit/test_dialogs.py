import pytest

from aterm.dialogs import close_confirmation_text, validate_display_name


def test_close_confirmation_names_terminal_session_and_processes():
    title, detail = close_confirmation_text(
        "Terminal 1", "aterm_t_1", ["bash", "sleep 300"]
    )
    assert "Terminal 1" in title
    assert "aterm_t_1" in detail
    assert "bash" in detail and "sleep 300" in detail
    assert "not affected" in detail


def test_close_confirmation_without_processes_is_still_explicit():
    title, detail = close_confirmation_text("Build", "aterm_t_2")
    assert "Build" in title
    assert "aterm_t_2" in detail
    assert "Running processes" not in detail


def test_close_confirmation_ignores_blank_process_names():
    _, detail = close_confirmation_text("T", "aterm_t_3", ["", "  "])
    assert "Running processes" not in detail


@pytest.mark.parametrize("name", ["", "   ", "\n\t"])
def test_validate_display_name_rejects_blank(name):
    assert validate_display_name(name) is not None


def test_validate_display_name_accepts_normal_name():
    assert validate_display_name("Build shell") is None


def test_validate_display_name_rejects_too_long():
    assert validate_display_name("x" * 201) is not None


def test_ended_tab_confirmation_does_not_claim_to_end_a_live_session():
    title, detail = close_confirmation_text(
        "Terminal 1", "aterm_t_1", live=False
    )
    assert "Remove" in title
    assert "already ended" in detail
    assert "will end" not in detail
    assert "aterm_t_1" in detail
    assert "not affected" in detail


def test_save_changes_prompt_names_the_file_and_offers_three_outcomes():
    from aterm.dialogs import save_changes_text

    title, detail = save_changes_text("notes.txt")
    assert "notes.txt" in title
    assert "unsaved" in detail.lower()
    assert "Discard" in detail and "Cancel" in detail


def test_conflict_prompt_explains_each_choice():
    from aterm.dialogs import conflict_text

    title, detail = conflict_text("/tmp/project/notes.txt")
    assert "notes.txt" in title
    assert "changed" in detail.lower()
    assert "Overwrite" in detail and "Reload" in detail and "Cancel" in detail


def test_save_changes_response_mapping_is_exercised():
    from gi.repository import Gtk

    from aterm.dialogs import save_changes_choice

    assert save_changes_choice(Gtk.ResponseType.OK) == "save"
    assert save_changes_choice(Gtk.ResponseType.REJECT) == "discard"
    assert save_changes_choice(Gtk.ResponseType.CANCEL) == "cancel"
    assert save_changes_choice(Gtk.ResponseType.DELETE_EVENT) == "cancel"


def test_conflict_response_mapping_is_exercised():
    from gi.repository import Gtk

    from aterm.dialogs import conflict_choice

    assert conflict_choice(Gtk.ResponseType.OK) == "overwrite"
    assert conflict_choice(Gtk.ResponseType.REJECT) == "reload"
    assert conflict_choice(Gtk.ResponseType.CANCEL) == "cancel"
    assert conflict_choice(Gtk.ResponseType.NONE) == "cancel"


def test_load_dialog_names_the_plain_action_when_saving_first_is_offered():
    """acodex: 'Load Layout' beside 'Save Current Layout and Load' read as a
    second load, not as the way to load without saving first."""
    from aterm.dialogs import load_layout_labels

    assert load_layout_labels(True) == (
        "Load Without Saving",
        "Save Current Layout and Load",
    )
    assert load_layout_labels(False) == ("Load Layout", None)
