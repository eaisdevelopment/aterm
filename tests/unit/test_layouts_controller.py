"""Test layout persistence and prompts with the production controllers."""

from concurrent.futures import Future
from pathlib import Path
from unittest.mock import Mock

import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import Gtk

from aterm import dialogs, layouts_controller as layouts_module
from aterm.config import ConfigError, load_config, save_config
from aterm.layouts_controller import LayoutsController
from aterm.model import AppState, Group, MAX_OUTSIDE_LAYOUT, OutsideTerminal, Project, Terminal
from aterm.sets import list_sets, save_set
from aterm.state import StateStore
from aterm.viewer_controller import ViewerController
from aterm.workspace import Workspace
from aterm.tmux import Discovery


@pytest.fixture
def workspace():
    result = Gtk.init_check()
    if not (result[0] if isinstance(result, tuple) else result):
        pytest.skip("no display available")
    widget = Workspace()
    try:
        yield widget
    finally:
        widget.reset()
        widget.destroy()


class FakeTab:
    def __init__(self):
        self.widget = Gtk.Label(label="tab")
        self.destroyed = 0

    def grab_focus(self):
        return None

    def destroy(self):
        self.destroyed += 1

    def disconnect_handlers(self):
        return None


def _state(project_name="One", project_id="p_1", path="/tmp/one"):
    return AppState(
        groups=[
            Group(
                id="g_1",
                name="Group",
                projects=[
                    Project(id=project_id, name=project_name, path=path)
                ],
            )
        ]
    )


def _complete(work, on_done, *args):
    future = Future()
    try:
        future.set_result(work())
    except Exception as exc:
        future.set_exception(exc)
    on_done(future, *args)


class LayoutFixture:
    """Drive layout operations with real storage and optional GTK tabs."""

    def __init__(self, tmp_path, state=None, *, workspace=None, tmux_path=None, submit=_complete):
        self.config_path = tmp_path / "aterm" / "config.json"
        self.store = StateStore(state or _state())
        self.installed = []
        save_config(self.config_path, self.state)

        if workspace is None:
            workspace = Mock(spec=Workspace)
            workspace.tab_for.return_value = None
            workspace.viewer_entries.return_value = ()
            workspace.reset.side_effect = self.store.bump_generation
        else:
            workspace.set_on_reset(self.store.bump_generation)
        self.workspace = workspace
        self.viewers = ViewerController(
            workspace,
            state=lambda: self.state,
            window=lambda: None,
            submit=_complete,
            open_terminal_at=lambda _directory: None,
            is_closing=lambda: False,
        )
        self.layouts = LayoutsController(
            self.store,
            workspace,
            self.viewers,
            config_path=lambda: self.config_path,
            window=lambda: None,
            busy=lambda: False,
            closing=lambda: False,
            begin_lifecycle=self.store.claim_operation,
            end_lifecycle=self.store.release_operation,
            submit=submit,
            tmux_path=lambda: tmux_path,
            install_layout=self.install,
        )

    @property
    def state(self):
        return self.store.layout

    def install(self, state):
        assert load_config(self.config_path) == state
        self.installed.append(state)
        self.store.replace_layout(state)


def test_save_current_set_writes_a_named_set(tmp_path):
    fixture = LayoutFixture(tmp_path)

    assert fixture.layouts.save("Work") is True

    assert [item.name for item in list_sets(fixture.config_path)] == ["Work"]


def test_load_named_set_replaces_metadata_and_resets_tabs(tmp_path, monkeypatch, workspace):
    fixture = LayoutFixture(tmp_path, workspace=workspace)
    project = fixture.state.groups[0].projects[0]
    old_tab = FakeTab()
    fixture.workspace.add_terminal(
        project,
        Terminal(id="t_old", name="Old"),
        old_tab,
        on_close=lambda *_: None,
    )
    other = _state("New", "p_2", "/tmp/two")
    saved = save_set(fixture.config_path, "Other", other)

    monkeypatch.setattr(
        layouts_module,
        "run_metadata",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("loading a set must not call tmux")
        ),
    )

    assert fixture.layouts.load(saved.id) is True

    assert old_tab.destroyed == 1
    assert [
        project.name for group in fixture.state.groups for project in group.projects
    ] == ["New"]
    assert fixture.state.selected_project_id is None
    assert fixture.installed == [fixture.state]
    persisted = load_config(fixture.config_path)
    assert [
        project.name
        for group in persisted.groups
        for project in group.projects
    ] == ["New"]


def test_load_carries_omitted_ownership_and_restores_a_saved_terminal(tmp_path):
    state = _state()
    project = state.groups[0].projects[0]
    terminal = Terminal("t_live", "Agent", monitor_activity=True, marked=True)
    project.terminals.append(terminal)
    retained = OutsideTerminal(Terminal("t_prior", "Earlier"), "p_prior", "Prior")
    state.outside_layout.append(retained)
    fixture = LayoutFixture(tmp_path, state)
    current = save_set(fixture.config_path, "Current", state)
    other = save_set(fixture.config_path, "Other", AppState())

    assert fixture.layouts.load(other.id)
    assert fixture.state.groups == []
    assert load_config(fixture.config_path).outside_layout == [
        retained, OutsideTerminal(terminal, project.id, project.name),
    ]

    assert fixture.layouts.load(current.id)
    result = load_config(fixture.config_path)
    assert result.groups[0].projects[0].terminals == [terminal]
    assert result.outside_layout == [retained]


@pytest.mark.parametrize("discovery", [
    Discovery(True, {"aterm_t_ended": True}),
    Discovery(True, {}, complete=False),
    Discovery(False, {}, error="timed out"),
])
def test_menu_load_prunes_only_after_complete_discovery(tmp_path, monkeypatch, discovery):
    state = _state()
    terminal = Terminal("t_ended", "Previous run")
    state.groups[0].projects[0].terminals.append(terminal)
    fixture = LayoutFixture(tmp_path, state, tmux_path="/test/tmux")
    other = save_set(fixture.config_path, "Other", AppState())
    monkeypatch.setattr(layouts_module, "discover_sessions", lambda path: discovery)
    monkeypatch.setattr(dialogs, "ask_load_layout", lambda *args: "load")

    fixture.layouts.request_load(other.id, "Other")

    loaded = load_config(fixture.config_path)
    assert loaded.groups == []
    assert bool(loaded.outside_layout) is (not discovery.definitely_ended(terminal.session_name))
    assert fixture.store.operation is None


def test_a_stale_load_discovery_cannot_replace_the_current_layout(tmp_path, monkeypatch):
    pending = []
    fixture = LayoutFixture(
        tmp_path, tmux_path="/test/tmux",
        submit=lambda worker, callback, *args: pending.append((callback, args)),
    )
    saved = save_set(fixture.config_path, "Other", AppState())
    monkeypatch.setattr(dialogs, "ask_load_layout", lambda *args: "load")
    fixture.layouts.request_load(saved.id, "Other")
    callback, args = pending.pop()
    fixture.store.bump_generation()
    earlier = Future()
    earlier.set_result(Discovery(False, {}))

    callback(earlier, *args)

    assert fixture.state.groups[0].projects[0].id == "p_1"
    assert load_config(fixture.config_path) == fixture.state
    assert fixture.store.operation is None


def test_layout_load_over_capacity_keeps_current_tabs_and_disk_state(tmp_path, monkeypatch, workspace):
    state = _state()
    project = state.groups[0].projects[0]
    terminal = Terminal("t_visible", "Visible")
    project.terminals.append(terminal)
    state.outside_layout = [
        OutsideTerminal(Terminal(f"t_{i}", "Retained"), "p_original", "Original")
        for i in range(MAX_OUTSIDE_LAYOUT)
    ]
    fixture = LayoutFixture(tmp_path, state, workspace=workspace)
    tab = FakeTab()
    fixture.workspace.add_terminal(project, terminal, tab, on_close=lambda *_: None)
    target = save_set(fixture.config_path, "Empty", AppState())
    original = fixture.config_path.read_bytes()
    errors = []
    monkeypatch.setattr(dialogs, "show_error", lambda *args: errors.append(args[-1]))

    assert not fixture.layouts.load(target.id)

    assert errors and "257 records (limit 256)" in errors[0]
    assert fixture.workspace.tab_for(project.id, terminal.id) is tab
    assert tab.destroyed == 0
    assert fixture.state is state
    assert fixture.config_path.read_bytes() == original


@pytest.mark.parametrize("discovery", [
    Discovery(True, {"aterm_t_unverified": False}),
    Discovery(True, {}, complete=False),
    Discovery(False, {}, error="unavailable"),
])
def test_saved_layout_is_only_a_hint_for_sessions_without_ownership(tmp_path, monkeypatch, discovery):
    fixture = LayoutFixture(tmp_path)
    target = _state("Archived", "p_archived", "/tmp/archived")
    target.groups[0].projects[0].terminals.append(Terminal("t_unverified", "Saved hint"))
    saved = save_set(fixture.config_path, "Archive", target)
    notices = []
    monkeypatch.setattr(dialogs, "show_info", lambda *args: notices.append(args[-1]))

    assert fixture.layouts.load(saved.id, discovery=discovery)

    assert fixture.state.groups[0].projects[0].terminals == []
    assert load_config(fixture.config_path).outside_layout == []
    assert notices and "Recover Terminals" in notices[0]


def test_load_failure_leaves_the_current_layout_untouched(
    tmp_path, monkeypatch, workspace
):
    fixture = LayoutFixture(tmp_path, workspace=workspace)
    project = fixture.state.groups[0].projects[0]
    tab = FakeTab()
    fixture.workspace.add_terminal(
        project,
        Terminal(id="t_old", name="Old"),
        tab,
        on_close=lambda *_: None,
    )
    saved = save_set(fixture.config_path, "Other", _state("New", "p_2", "/tmp/two"))
    errors = []
    monkeypatch.setattr(
        dialogs,
        "show_error",
        lambda *args, **kwargs: errors.append(args),
    )

    def fail_save(*args, **kwargs):
        raise ConfigError(fixture.config_path, "disk full")

    monkeypatch.setattr(layouts_module, "save_config", fail_save)

    assert fixture.layouts.load(saved.id) is False

    assert errors
    assert tab.destroyed == 0
    assert fixture.state.groups[0].projects[0].name == "One"
    assert not fixture.installed
    assert load_config(fixture.config_path) == fixture.state
    assert fixture.store.operation is None


def test_delete_named_set(tmp_path):
    fixture = LayoutFixture(tmp_path)
    saved = save_set(fixture.config_path, "Work", fixture.state)

    assert fixture.layouts.delete(saved.id) is True
    assert list_sets(fixture.config_path) == []


def test_missing_set_reports_an_error(tmp_path, monkeypatch):
    fixture = LayoutFixture(tmp_path)
    errors = []
    monkeypatch.setattr(
        dialogs,
        "show_error",
        lambda *args, **kwargs: errors.append(args),
    )

    assert fixture.layouts.load("set_0000000000000000") is False
    assert errors


# ---- PERS-01: loading a set must not discard unsaved edits -------------

def _layouts_with_dirty_editors(tmp_path, workspace):
    """Open actual file tabs in two projects and leave unsaved changes in both."""
    projects = []
    for project_id, name in (("p_1", "One"), ("p_2", "Two")):
        directory = tmp_path / name.lower()
        directory.mkdir()
        (directory / "notes.txt").write_text("saved\n", encoding="utf-8")
        projects.append(Project(project_id, name, str(directory)))

    state = AppState([Group("g_1", "Group", projects)], selected_project_id="p_1")
    fixture = LayoutFixture(tmp_path, state, workspace=workspace)
    workspace.show_project(projects[0].id)
    tabs = {}
    for project in projects:
        path = str(Path(project.path) / "notes.txt")
        fixture.viewers.open_in_project(project, path)
        tab = workspace.tab_for_viewer(project.id, path)
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "unsaved\n")
        assert tab.is_dirty()
        tabs[project.id] = (path, tab)
    return fixture, tabs


def test_loading_a_set_prompts_for_every_unsaved_edit(tmp_path, monkeypatch, workspace):
    fixture, tabs = _layouts_with_dirty_editors(tmp_path, workspace)
    saved = save_set(fixture.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    asked = []
    # Discard the first (selected project), cancel the second (background
    # project): cancelling at any point must abandon the whole load.
    answers = iter(["discard", "cancel"])
    monkeypatch.setattr(
        dialogs,
        "ask_save_changes",
        lambda window, name: asked.append(name) or next(answers),
    )

    assert fixture.layouts.load(saved.id) is False

    # Both the selected project and the background project are protected.
    assert asked == ["notes.txt", "notes.txt"]
    for _path, tab in tabs.values():
        assert tab.text() == "saved\nunsaved\n"
        assert tab.is_dirty() is True
    assert [
        project.name for group in fixture.state.groups for project in group.projects
    ] == ["One", "Two"]
    assert [
        project.name
        for group in load_config(fixture.config_path).groups
        for project in group.projects
    ] == ["One", "Two"]


def test_discarding_every_edit_lets_the_set_load(tmp_path, monkeypatch, workspace):
    fixture, tabs = _layouts_with_dirty_editors(tmp_path, workspace)
    saved = save_set(fixture.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    asked = []
    monkeypatch.setattr(
        dialogs,
        "ask_save_changes",
        lambda window, name: asked.append(name) or "discard",
    )

    assert fixture.layouts.load(saved.id) is True

    assert asked == ["notes.txt", "notes.txt"]

    assert [
        project.name for group in fixture.state.groups for project in group.projects
    ] == ["New"]
    for project_id, (path, _tab) in tabs.items():
        # Discard means the buffer is gone and the file on disk is untouched.
        assert fixture.workspace.tab_for_viewer(project_id, path) is None
        with open(path, encoding="utf-8") as handle:
            assert handle.read() == "saved\n"


def test_a_failed_save_keeps_the_current_layout(tmp_path, monkeypatch, workspace):
    fixture, tabs = _layouts_with_dirty_editors(tmp_path, workspace)
    saved = save_set(fixture.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    # Deleting the file makes the real save path raise SaveError.
    path, tab = tabs["p_2"]
    Path(path).unlink()
    monkeypatch.setattr(
        dialogs, "ask_save_changes", lambda *args, **kwargs: "save"
    )
    errors = []
    monkeypatch.setattr(
        dialogs,
        "show_error",
        lambda *args, **kwargs: errors.append(args),
    )

    assert fixture.layouts.load(saved.id) is False

    assert errors
    assert fixture.workspace.tab_for_viewer("p_2", path) is tab
    assert [
        project.name
        for group in load_config(fixture.config_path).groups
        for project in group.projects
    ] == ["One", "Two"]


def test_the_load_confirmation_names_the_live_terminals_it_will_hide(
    tmp_path, monkeypatch
):
    """PERS-02: a layout load can leave a running agent with no tab."""
    fixture = LayoutFixture(tmp_path)
    project = fixture.state.groups[0].projects[0]
    terminal = Terminal(id="t_1", name="T1")
    project.terminals.append(terminal)
    fixture.workspace.tab_for.return_value = Mock(state=Mock(return_value="terminal"))
    saved = save_set(fixture.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append((title, detail)) or None,
    )

    fixture.layouts.request_load(saved.id, "Other")

    assert seen
    title, detail = seen[0]
    assert "1 live terminal" in detail
    assert "keep running" in detail


def test_the_load_confirmation_labels_unverified_terminals(tmp_path, monkeypatch):
    fixture = LayoutFixture(tmp_path)
    project = fixture.state.groups[0].projects[0]
    project.terminals.append(Terminal("t_unknown", "Unverified terminal"))
    saved = save_set(fixture.config_path, "Empty", AppState())
    seen = []
    monkeypatch.setattr(
        dialogs, "ask_load_layout", lambda _window, _title, detail, _save: seen.append(detail),
    )

    fixture.layouts.request_load(saved.id, "Empty")

    assert seen and "1 unverified terminal" in seen[0]
    assert "Group > One > Unverified terminal: session unverified" in seen[0]


def _layouts_with_live_terminal(tmp_path):
    fixture = LayoutFixture(tmp_path)
    project = fixture.state.groups[0].projects[0]
    terminal = Terminal(id="t_1", name="Planner")
    project.terminals.append(terminal)
    fixture.workspace.tab_for.return_value = Mock(state=Mock(return_value="terminal"))
    return fixture, terminal


def test_the_load_dialog_names_hidden_terminals_by_group_project_and_terminal(
    tmp_path, monkeypatch
):
    """STB-10: a count is not a name; the operator has to recognise the target."""
    fixture, _terminal = _layouts_with_live_terminal(tmp_path)
    saved = save_set(fixture.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append((title, detail, save_first)),
    )

    fixture.layouts.request_load(saved.id, "Other")

    assert seen, "the dialog must be asked"
    _title, detail, _save_first = seen[0]
    assert "Group > One > Planner" in detail


def test_the_wording_does_not_claim_the_terminal_is_lost(tmp_path, monkeypatch):
    fixture, _terminal = _layouts_with_live_terminal(tmp_path)
    saved = save_set(fixture.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append(detail),
    )

    fixture.layouts.request_load(saved.id, "Other")

    detail = seen[0]
    assert "will not show them again" not in detail
    assert "keep running" in detail


def test_save_first_is_the_default_when_a_hidden_terminal_is_in_no_layout(
    tmp_path, monkeypatch
):
    fixture, _terminal = _layouts_with_live_terminal(tmp_path)
    saved = save_set(fixture.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append(save_first),
    )

    fixture.layouts.request_load(saved.id, "Other")

    assert seen == [True]


def test_plain_load_is_the_default_when_every_hidden_terminal_is_saved_elsewhere(
    tmp_path, monkeypatch
):
    fixture, terminal = _layouts_with_live_terminal(tmp_path)
    # A layout that contains this terminal exists, so nothing is at risk.
    save_set(fixture.config_path, "With planner", fixture.state)
    saved = save_set(fixture.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append(save_first),
    )

    fixture.layouts.request_load(saved.id, "Other")

    assert seen == [False]


def test_the_dialog_names_each_hidden_terminal_with_its_processes(tmp_path, monkeypatch):
    """Show the terminal identity alongside its running processes (STB-10)."""
    fixture, terminal = _layouts_with_live_terminal(tmp_path)
    monkeypatch.setattr(
        fixture.layouts,
        "_query_many_processes",
        lambda names: {terminal.session_name: ["claude", "node"]},
    )
    saved = save_set(fixture.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append(detail),
    )

    fixture.layouts.request_load(saved.id, "Other")

    assert "Group > One > Planner: claude, node" in seen[0]


def test_a_failed_process_lookup_is_shown_as_unavailable(tmp_path, monkeypatch):
    fixture, _terminal = _layouts_with_live_terminal(tmp_path)
    monkeypatch.setattr(fixture.layouts, "_query_many_processes", lambda names: {})
    saved = save_set(fixture.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append(detail),
    )

    fixture.layouts.request_load(saved.id, "Other")

    assert "process list unavailable" in seen[0]


def test_load_without_saving_never_opens_the_save_prompt(tmp_path, monkeypatch):
    """acodex: the secondary button said Load Layout and still opened Save."""
    fixture, _terminal = _layouts_with_live_terminal(tmp_path)
    saved = save_set(fixture.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    monkeypatch.setattr(
        dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: "load",
    )
    save_prompt = Mock()
    monkeypatch.setattr(dialogs, "ask_display_name", save_prompt)

    fixture.layouts.request_load(saved.id, "Other")

    save_prompt.assert_not_called()
    assert fixture.state.groups[0].projects[0].id == "p_9"
    assert fixture.installed == [fixture.state]


def test_saving_over_an_unreadable_stem_does_not_ask_to_overwrite(
    tmp_path, monkeypatch, write_non_utf8_layout,
):
    """Only a readable layout can be overwritten; a broken file is not one."""
    fixture = LayoutFixture(tmp_path)
    good = save_set(fixture.config_path, "Good", _state("Good"))
    write_non_utf8_layout(good.path.parent / "set_ffffffffffffffff.json")

    asked = []
    monkeypatch.setattr(
        dialogs, "ask_display_name", lambda *args, **kwargs: "set_ffffffffffffffff"
    )
    monkeypatch.setattr(
        dialogs,
        "confirm",
        lambda *args, **kwargs: asked.append(args[1]) or True,
    )

    fixture.layouts.request_save()

    assert asked == [], "an unreadable file has no layout to overwrite"
    matching = [entry for entry in fixture.layouts.list_saved() if entry.name == "set_ffffffffffffffff"]
    assert sorted(entry.unreadable for entry in matching) == [False, True]


def test_saving_over_a_readable_layout_still_asks(tmp_path, monkeypatch):
    fixture = LayoutFixture(tmp_path)
    save_set(fixture.config_path, "Good", _state("Good"))

    asked = []
    monkeypatch.setattr(dialogs, "ask_display_name", lambda *args, **kwargs: "Good")
    monkeypatch.setattr(
        dialogs, "confirm", lambda *args, **kwargs: asked.append(args[1]) or False
    )

    fixture.layouts.request_save()

    assert asked and "Overwrite" in asked[0]
    assert [entry.name for entry in fixture.layouts.list_saved()] == ["Good"]
