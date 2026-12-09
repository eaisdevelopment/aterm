"""Drive the attachment controller without a display or a tmux server."""

from concurrent.futures import Future
from unittest.mock import Mock

from aterm.model import AppState, Group, Project, Terminal
from aterm.state import StateStore
from aterm.terminal_attachment import TerminalAttachment


class FakeTab:
    def __init__(self):
        self.status = "terminal"
        self.message = None
        self.retry = None
        self.reattached = 0

    def show_unknown(self, callback, message=None):
        self.status = "unknown"
        self.retry = callback
        self.message = message

    def show_detached(self, callback, message=None):
        self.status = "detached"
        self.retry = callback
        self.message = message

    def show_ended(self, reason):
        self.status = "ended"
        self.retry = None
        self.message = reason

    def reattach(self):
        self.status = "terminal"
        self.reattached += 1

    def state(self):
        return self.status

    def detach(self, callback):
        self.show_detached(callback)


class AttachmentFixture:
    def __init__(self):
        self.terminal = Terminal("t_1", "Build")
        self.project = Project("p_1", "Work", "/tmp/work", [self.terminal])
        self.store = StateStore(AppState([Group("g_1", "Work", [self.project])]))
        self.workspace = Mock()
        self.workspace.allows_automatic_focus.return_value = True
        self.tab = FakeTab()
        self.workspace.tab_for.return_value = self.tab
        self.jobs = []
        self.ended = []
        self.verified = []
        self.added = []
        self.controller = TerminalAttachment(
            self.store, self.workspace,
            tmux_path=lambda: "/usr/bin/true",
            window=lambda: None,
            closing=lambda: False,
            submit=lambda *job: self.jobs.append(job),
            add_tab=lambda *args, **kwargs: self.added.append((args, kwargs)),
            attachment_ended=self.ended.append,
            state_verified=self.verified.append,
        )

    def check(self, *, note=None, retry=False):
        self.controller.check(self.terminal.id, self.tab, note, retry=retry)

    def complete(self, value, *, job=None):
        if job is None:
            job = self.jobs.pop(0)
        _work, done, *args = job
        future = Future()
        future.set_result(value)
        done(future, *args)
