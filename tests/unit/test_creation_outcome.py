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
