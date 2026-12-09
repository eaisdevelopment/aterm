"""Component setup must leave unrelated and subsequent user decisions untouched."""

import json
from types import SimpleNamespace

import gi
import pytest

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from display_marker import needs_display
from tests.acceptance.workspace_startup_fixture import activate_saved_workspace_fixture

pytestmark = needs_display
TITLE = "Recover last workspace?"


def ask(parent, *, title=TITLE, text=TITLE, saved=False, timeout=150):
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True, title=title, text=text)
    dialog.add_button("Restore Latest", Gtk.ResponseType.YES)
    if saved:
        dialog.add_button("Keep Saved Workspace", Gtk.ResponseType.APPLY)

    def cancel():
        dialog.response(Gtk.ResponseType.CANCEL)
        return GLib.SOURCE_REMOVE

    watchdog = GLib.timeout_add(timeout, cancel)
    try:
        return dialog.run()
    finally:
        if GLib.MainContext.default().find_source_by_id(watchdog) is not None:
            GLib.source_remove(watchdog)
        dialog.destroy()


@pytest.mark.parametrize("saved, expected", [(False, Gtk.ResponseType.YES),
                                           (True, Gtk.ResponseType.APPLY)])
def test_explicit_setup_chooses_saved_state_and_cannot_answer_later_dialogs(
        isolated_env, capsys, saved, expected):
    parent = Gtk.Window()
    parent.show_all()
    received = []
    before = []
    try:
        app = SimpleNamespace(do_activate=lambda: received.append(ask(parent, saved=saved, timeout=1500)))
        chosen = activate_saved_workspace_fixture(
            app, before_response=lambda dialog: before.append((dialog.get_mapped(), list(received))))
        assert chosen == int(expected)
        assert before == [(True, [])]  # Inspect before the modal decision returns.
        assert received == [expected]
        record = json.loads(capsys.readouterr().out)
        assert record["responses"] == [int(expected)] and record["native_recovery_acceptance"] is False
        assert ask(parent) == Gtk.ResponseType.CANCEL  # A later decision stays unanswered.
    finally:
        parent.destroy()


@pytest.mark.parametrize("title, text", [("Another decision", TITLE), (TITLE, "Another decision")])
def test_setup_does_not_answer_a_different_dialog_or_leave_a_timer(
        isolated_env, capsys, title, text):
    parent = Gtk.Window()
    parent.show_all()
    received = []
    before = []
    try:
        app = SimpleNamespace(do_activate=lambda: received.append(ask(parent, title=title, text=text)))
        assert activate_saved_workspace_fixture(app, before_response=before.append) is None
        assert before == []
        assert received == [Gtk.ResponseType.CANCEL]
        assert json.loads(capsys.readouterr().out)["responses"] == []
        assert ask(parent) == Gtk.ResponseType.CANCEL
    finally:
        parent.destroy()


def test_failed_checkpoint_cancels_setup_propagates_and_leaves_later_decisions(isolated_env, capsys):
    parent = Gtk.Window()
    parent.show_all()
    received = []

    def fail(_dialog):
        raise AssertionError("installed configuration bytes differ")

    try:
        app = SimpleNamespace(do_activate=lambda: received.append(ask(parent, timeout=1500)))
        with pytest.raises(AssertionError, match="installed configuration bytes differ"):
            activate_saved_workspace_fixture(app, before_response=fail)
        assert received == [Gtk.ResponseType.CANCEL]
        record = json.loads(capsys.readouterr().out)
        assert record["responses"] == [int(Gtk.ResponseType.CANCEL)]
        assert record["native_recovery_acceptance"] is False
        assert ask(parent) == Gtk.ResponseType.CANCEL
    finally:
        parent.destroy()


def test_activation_failure_propagates_and_does_not_autoanswer_a_later_dialog(isolated_env):
    def fail():
        raise ValueError("fixture activation failed")

    with pytest.raises(ValueError, match="fixture activation failed"):
        activate_saved_workspace_fixture(SimpleNamespace(do_activate=fail))
    parent = Gtk.Window()
    parent.show_all()
    try:
        assert ask(parent) == Gtk.ResponseType.CANCEL
    finally:
        parent.destroy()
