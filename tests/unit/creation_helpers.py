"""Drive real creation callbacks with private storage and a controlled worker."""

from concurrent.futures import Future

from aterm.config import load_config, save_config
from aterm.model import AppState, Group, Project
from aterm.sessions import SessionService
from aterm.state import StateStore
from aterm.terminal_creation import TerminalCreation


class CreationFixture:
    def __init__(self, tmp_path, tmux_path="/usr/bin/true"):
        self.config_path = tmp_path / "aterm" / "config.json"
        self.project = Project("p_1", "One", str(tmp_path))
        self.store = StateStore(
            AppState(
                groups=[Group("g_1", "A", [self.project])],
                selected_project_id=self.project.id,
            )
        )
        self.pending = []
        self.errors = []
        self.attached = []
        self.unknown = []
        self.persist(self.store.layout)
        self.controller = TerminalCreation(
            self.store,
            SessionService(),
            persist=lambda layout: self.persist(layout),
            tmux_path=lambda: tmux_path,
            submit=lambda *job: self.pending.append(job),
            closing=lambda: False,
            begin=self.store.claim_operation,
            error=lambda title, detail: self.errors.append((title, detail)),
            attach=lambda _project, terminal, **_: self.attached.append(terminal.id),
            show_unknown=lambda _project, terminal, **_: self.unknown.append(terminal.id),
            refresh_layout=lambda: None,
            sync_control=lambda: None,
        )

    def persist(self, layout):
        save_config(self.config_path, layout)

    def complete(self, *, value=None, error=None):
        _work, done, *args = self.pending.pop(0)
        future = Future()
        if error is None:
            future.set_result(value)
        else:
            future.set_exception(error)
        done(future, *args)

    def saved_ids(self):
        return [
            terminal.id
            for group in load_config(self.config_path).groups
            for project in group.projects
            for terminal in project.terminals
        ]
