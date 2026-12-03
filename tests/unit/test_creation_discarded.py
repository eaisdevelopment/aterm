"""A session ATerm ended itself must not keep a saved record (SEC-11)."""

from creation_helpers import CreationFixture

from aterm.sessions import TerminalDiscardedError


def test_the_only_terminal_of_a_project_is_forgotten_when_aterm_ended_it(tmp_path):
    fixture = CreationFixture(tmp_path)
    fixture.controller.start()
    fixture.complete(error=TerminalDiscardedError("started in /tmp, ended"))

    assert fixture.saved_ids() == [], "the record must go with the session"
    assert fixture.pending == [], "no probe: killing the last session stops the server"
