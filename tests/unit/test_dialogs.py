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


def test_dialog_buttons_have_distinct_mnemonics_and_destructive_styles(monkeypatch):
    from gi.repository import Gdk, Gtk

    from aterm import dialogs
    from aterm.activity_dashboard import ActivityDashboard
    from aterm.recovery import RecoveryDialog

    if not Gtk.init_check()[0]:
        pytest.skip("no display available")

    seen = []

    def buttons_in(container):
        for child in container.get_children():
            if isinstance(child, Gtk.Button):
                yield child
            elif isinstance(child, Gtk.Container):
                yield from buttons_in(child)

    def inspect(dialog):
        rows = []
        areas = [dialog.get_action_area(), dialog.get_header_bar()]
        for area in areas:
            if area is None:
                continue
            for button in buttons_in(area):
                if dialog.get_response_for_widget(button) == Gtk.ResponseType.NONE:
                    continue
                label = button.get_child()
                rows.append((
                    label.get_text(),
                    label.get_mnemonic_keyval(),
                    button.get_style_context().has_class("destructive-action"),
                ))
        seen.append(rows)
        return Gtk.ResponseType.CANCEL

    monkeypatch.setattr(Gtk.Dialog, "run", inspect)
    cases = [
        (lambda: dialogs.confirm_close(None, "Shell", "aterm_t_one"), {"Close Terminal"}),
        (lambda: dialogs.confirm(None, "Delete layout", "Detail", "_Delete Layout"), {"Delete Layout"}),
        (lambda: dialogs.ask_load_layout(None, "Layout", "Detail"), set()),
        (lambda: dialogs.ask_load_layout(None, "Layout", "Detail", save_first=True), {"Load Without Saving"}),
        (lambda: dialogs.ask_save_changes(None, "notes.txt"), {"Discard"}),
        (lambda: dialogs.ask_conflict(None, "notes.txt"), {"Reload from Disk", "Overwrite File"}),
        (lambda: dialogs.ask_display_name(None, "Rename", "Before"), set()),
        (lambda: dialogs.show_error(None, "Error", "Detail"), set()),
        (lambda: dialogs.show_info(None, "Info", "Detail"), set()),
        (lambda: dialogs.ask_save_path(None, "notes.txt"), set()),
    ]
    for show, destructive in cases:
        show()
        rows = seen[-1]
        assert rows
        keys = [key for _, key, _ in rows]
        assert Gdk.KEY_VoidSymbol not in keys, rows
        assert len(keys) == len(set(keys)), rows
        assert {label for label, _, red in rows if red} == destructive

    dashboard = ActivityDashboard(None, lambda *_: False)
    recovery = RecoveryDialog(None, lambda: None, lambda *_: None, lambda: None)
    for dialog in (dashboard, recovery):
        try:
            inspect(dialog)
            assert seen[-1] == [("Close", Gdk.KEY_c, False)]
        finally:
            dialog.destroy()


def test_rename_updates_validation_before_submission(monkeypatch):
    from gi.repository import Gtk

    from aterm import dialogs

    if not Gtk.init_check()[0]:
        pytest.skip("no display available")

    def edit_name(dialog):
        children = dialog.get_content_area().get_children()
        entry = next(child for child in children if isinstance(child, Gtk.Entry))
        error = next(child for child in children if isinstance(child, Gtk.Label))
        accept = dialog.get_widget_for_response(Gtk.ResponseType.OK)
        assert not accept.get_sensitive()
        assert error.get_visible() and error.get_text()
        entry.set_text("x" * 201)
        assert not accept.get_sensitive()
        assert "maximum 200" in error.get_text()
        entry.set_text("  Build shell  ")
        assert accept.get_sensitive()
        assert not error.get_visible()
        return Gtk.ResponseType.OK

    monkeypatch.setattr(Gtk.Dialog, "run", edit_name)
    assert dialogs.ask_display_name(None, "Rename", " ") == "Build shell"
