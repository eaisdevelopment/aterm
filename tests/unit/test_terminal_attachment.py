"""An attachment observation can update only the current tab and layout."""

from copy import deepcopy

from attachment_helpers import AttachmentFixture, FakeTab

from aterm.tmux import Discovery


def test_live_session_after_client_exit_shows_detached_and_reattaches():
    fixture = AttachmentFixture()
    fixture.controller.exited(fixture.terminal.id, 7, fixture.tab)
    assert len(fixture.jobs) == 1
    assert fixture.ended == [fixture.terminal.id]

    fixture.complete(Discovery(True, {fixture.terminal.session_name: False}))

    assert fixture.tab.status == "detached"
    assert "exit 7" in fixture.tab.message
    fixture.tab.retry()
    assert fixture.tab.reattached == 1


def test_absent_session_after_client_exit_shows_ended():
    fixture = AttachmentFixture()
    fixture.check()
    fixture.complete(Discovery(True, {}))

    assert fixture.tab.status == "ended"
    assert "not recovered" in fixture.tab.message.lower()


def test_dead_pane_is_ended_even_when_has_session_would_succeed():
    fixture = AttachmentFixture()
    fixture.check()
    fixture.complete(Discovery(True, {fixture.terminal.session_name: True}))

    assert fixture.tab.status == "ended"


def test_retry_after_an_unreachable_session_checks_and_reattaches_once():
    fixture = AttachmentFixture()
    fixture.check()
    fixture.complete(Discovery(False, {}, "Permission denied"))

    assert fixture.tab.status == "unknown"
    assert fixture.tab.retry is not None
    fixture.tab.retry()
    assert len(fixture.jobs) == 1

    fixture.complete(Discovery(True, {fixture.terminal.session_name: False}))
    assert fixture.tab.reattached == 1
    assert fixture.verified == [fixture.terminal.id]


def test_stale_state_check_does_not_touch_a_replaced_tab():
    fixture = AttachmentFixture()
    fixture.check()
    replacement = FakeTab()
    fixture.workspace.tab_for.return_value = replacement

    fixture.complete(Discovery(True, {fixture.terminal.session_name: False}))

    assert fixture.tab.status == "terminal"
    assert replacement.status == "terminal"


def test_newer_retry_wins_over_an_old_discovery_for_the_same_tab():
    fixture = AttachmentFixture()
    fixture.check()
    old = fixture.jobs.pop()
    fixture.check(retry=True)
    fixture.complete(Discovery(True, {fixture.terminal.session_name: False}))
    fixture.complete(Discovery(False, {}, "late result"), job=old)

    assert fixture.tab.status == "terminal"
    assert fixture.tab.reattached == 1


def test_waiting_check_cannot_adjust_the_same_tab_after_layout_replacement():
    fixture = AttachmentFixture()
    fixture.check()
    fixture.store.bump_generation()
    fixture.store.replace_layout(deepcopy(fixture.store.layout))

    fixture.complete(Discovery(True, {}))

    assert fixture.tab.status == "terminal"
    assert not fixture.verified


def test_attach_is_idempotent_when_a_tab_already_exists():
    fixture = AttachmentFixture()

    fixture.controller.attach(fixture.project, fixture.terminal)

    assert fixture.added == []


def test_explicit_detach_invalidates_an_older_state_check_and_retry_verifies_again():
    fixture = AttachmentFixture()
    fixture.check()
    older = fixture.jobs.pop()
    assert fixture.controller.detach(fixture.terminal.id)
    assert fixture.tab.status == 'detached' and fixture.ended == [fixture.terminal.id]
    fixture.complete(Discovery(True, {}), job=older)
    assert fixture.tab.status == 'detached' and not fixture.verified
    fixture.tab.retry()
    assert len(fixture.jobs) == 1
    fixture.complete(Discovery(True, {fixture.terminal.session_name: False}))
    assert fixture.tab.reattached == 1


def test_detach_refuses_a_terminal_during_another_lifecycle_operation():
    fixture = AttachmentFixture()
    fixture.store.claim_operation('closing a terminal')
    assert not fixture.controller.detach(fixture.terminal.id)
    assert fixture.tab.status == 'terminal' and not fixture.ended
