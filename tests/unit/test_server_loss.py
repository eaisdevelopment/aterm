"""A proved server loss says Ended and a connection error stays Unknown (DOC-01)."""

from attachment_helpers import AttachmentFixture

from aterm.tmux import Discovery


def test_a_lost_server_ends_the_tab_with_the_attach_note():
    fixture = AttachmentFixture()
    fixture.check(note="Attachment client exited (exit 1)")
    fixture.complete(Discovery(server_present=False, sessions={}, error=None))

    assert fixture.tab.status == "ended"
    assert fixture.tab.message == (
        "ATerm could not find its tmux server. "
        "Attachment client exited (exit 1). The session has ended. "
        "Use + in the project view to start a new terminal."
    )


def test_a_discovery_error_stays_unknown_and_offers_retry():
    fixture = AttachmentFixture()
    fixture.check()
    fixture.complete(Discovery(False, {}, error="error connecting to the dedicated socket"))

    assert fixture.tab.status == "unknown"
    assert fixture.tab.retry is not None


def test_an_incomplete_discovery_cannot_mark_an_unlisted_session_ended():
    fixture = AttachmentFixture()
    fixture.check()
    fixture.complete(Discovery(True, {}, complete=False))

    assert fixture.tab.status == "unknown"
    assert fixture.tab.retry is not None
