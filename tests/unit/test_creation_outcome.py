"""A failed creation is not proof that the session is absent (STB-07)."""

from copy import deepcopy

from creation_helpers import CreationFixture

from aterm.tmux import CommandResult, TmuxError


def _failed_creation(fixture):
    fixture.controller.start()
    created = fixture.project.terminals[0].id
    fixture.complete(error=TmuxError("tmux command timed out after 5s"))
    return created


def test_a_creation_timeout_keeps_the_record_and_requests_an_unknown_tab(tmp_path):
    fixture = CreationFixture(tmp_path)
    created = _failed_creation(fixture)

    assert fixture.pending
    assert fixture.saved_ids() == [created]
    fixture.complete(error=TmuxError("timed out again"))

    assert fixture.saved_ids() == [created]
    assert fixture.unknown == [created]


def test_an_exact_miss_removes_the_record(tmp_path):
    fixture = CreationFixture(tmp_path)
    _failed_creation(fixture)
    fixture.complete(value=CommandResult(1, "", "can't find session: aterm_t_x"))

    assert fixture.saved_ids() == []


def test_an_unreachable_server_keeps_the_record(tmp_path):
    fixture = CreationFixture(tmp_path)
    created = _failed_creation(fixture)
    fixture.complete(value=CommandResult(1, "", "no server running on the private socket"))

    assert fixture.saved_ids() == [created]
    assert fixture.unknown == [created]


def test_a_failed_creation_probe_cannot_remove_the_record_from_a_new_layout(tmp_path):
    fixture = CreationFixture(tmp_path)
    created = _failed_creation(fixture)
    replacement = deepcopy(fixture.store.layout)
    fixture.store.bump_generation()
    fixture.store.replace_layout(replacement)

    fixture.complete(value=CommandResult(1, "", "can't find session: aterm_t_x"))

    assert fixture.store.terminal(created) is not None
    assert fixture.saved_ids() == [created]
    assert not fixture.errors


def test_a_creation_failure_from_an_old_layout_is_dropped(tmp_path):
    fixture = CreationFixture(tmp_path)
    fixture.controller.start()
    created, = fixture.project.terminals
    replacement = deepcopy(fixture.store.layout)
    fixture.store.release_operation()
    fixture.store.bump_generation()
    fixture.store.replace_layout(replacement)
    fixture.persist(replacement)

    fixture.complete(error=TmuxError("creation timed out"))

    assert fixture.saved_ids() == [created.id]
    assert not fixture.pending
    assert not fixture.errors
    assert not fixture.attached
    assert not fixture.controller.is_pending(created.id)


def test_creation_refused_during_layout_load_keeps_the_load_slot(tmp_path):
    fixture = CreationFixture(tmp_path)
    assert fixture.store.claim_operation("loading a layout")

    fixture.controller.start()

    assert fixture.store.operation == "loading a layout"
    assert fixture.saved_ids() == []
    assert not fixture.pending
