import os
from concurrent.futures import Future

import gi

gi.require_version("Gtk", "3.0")

import pytest
from gi.repository import GLib, Gtk

import aterm.app as app_module
import aterm.layouts_controller as layouts_module
from aterm.app import create_application
from aterm.config import ConfigError, load_config, save_config
from aterm.model import AppState, Group, MAX_OUTSIDE_LAYOUT, OutsideTerminal, Project, Terminal, find_project
from aterm.recovery import RecoveryRow
from aterm.sets import list_sets, save_set
from aterm.tmux import Discovery, SessionIdentity


def _display_available() -> bool:
    result = Gtk.init_check()
    return bool(result[0]) if isinstance(result, tuple) else bool(result)


pytestmark = pytest.mark.skipif(not _display_available(), reason="no display available")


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


def _app(tmp_path, state=None):
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    app.state = state or _state()
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    app._start_reconciliation = lambda: None
    return app


def test_save_current_set_writes_a_named_set(tmp_path):
    app = _app(tmp_path)

    assert app.layouts.save("Work") is True

    assert [item.name for item in list_sets(app.config_path)] == ["Work"]


def test_load_named_set_replaces_metadata_and_resets_tabs(tmp_path, monkeypatch):
    app = _app(tmp_path)
    project = app.state.groups[0].projects[0]
    old_tab = FakeTab()
    app.workspace.add_terminal(
        project,
        Terminal(id="t_old", name="Old"),
        old_tab,
        on_close=lambda *_: None,
    )
    other = _state("New", "p_2", "/tmp/two")
    saved = save_set(app.config_path, "Other", other)

    reconciled = []
    app._start_reconciliation = lambda: reconciled.append(True)
    monkeypatch.setattr(
        app_module,
        "run_metadata",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("loading a set must not call tmux")
        ),
    )

    assert app.layouts.load(saved.id) is True

    assert old_tab.destroyed == 1
    assert [
        project.name for group in app.state.groups for project in group.projects
    ] == ["New"]
    assert app.state.selected_project_id is None
    assert reconciled == [True]
    persisted = load_config(app.config_path)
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
    app = _app(tmp_path, state)
    current = save_set(app.config_path, "Current", state)
    other = save_set(app.config_path, "Other", AppState())

    assert app.layouts.load(other.id)
    assert app.state.groups == []
    assert load_config(app.config_path).outside_layout == [
        retained, OutsideTerminal(terminal, project.id, project.name),
    ]

    assert app.layouts.load(current.id)
    result = load_config(app.config_path)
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
    app = _app(tmp_path, state)
    other = save_set(app.config_path, "Other", AppState())
    app.tmux_path = "/test/tmux"
    _inline(app, monkeypatch)
    monkeypatch.setattr(layouts_module, "discover_sessions", lambda path: discovery)
    monkeypatch.setattr(app_module.dialogs, "ask_load_layout", lambda *args: "load")

    app.layouts.request_load(other.id, "Other")

    loaded = load_config(app.config_path)
    assert loaded.groups == []
    assert bool(loaded.outside_layout) is (not discovery.definitely_ended(terminal.session_name))
    assert app._lifecycle_op is None


def test_a_stale_load_discovery_cannot_replace_the_current_layout(tmp_path, monkeypatch):
    app = _app(tmp_path)
    saved = save_set(app.config_path, "Other", AppState())
    app.tmux_path = "/test/tmux"
    pending = []
    monkeypatch.setattr(app_module.dialogs, "ask_load_layout", lambda *args: "load")
    monkeypatch.setattr(app, "_run_background", lambda worker, callback, *args: pending.append((callback, args)))
    app.layouts.request_load(saved.id, "Other")
    callback, args = pending.pop()
    app._bump_generation()
    earlier = Future()
    earlier.set_result(Discovery(False, {}))

    callback(earlier, *args)

    assert app.state.groups[0].projects[0].id == "p_1"
    assert load_config(app.config_path) == app.state
    assert app._lifecycle_op is None


def test_failed_ownership_cleanup_can_retry(tmp_path, monkeypatch):
    state = _state()
    state.outside_layout = [
        OutsideTerminal(Terminal("t_outside", "Outside"), "p_other", "Other"),
    ]
    app = _app(tmp_path, state)
    original = app.config_path.read_bytes()
    discovery = Future()
    discovery.set_result(Discovery(False, {}))
    monkeypatch.setattr(app, "_reconcile", lambda result: None)
    attempts = []

    def fail_first(path, proposed):
        attempts.append(path)
        if len(attempts) == 1:
            raise ConfigError(path, "Cannot write")
        save_config(path, proposed)

    monkeypatch.setattr(app_module, "save_config", fail_first)
    app._finish_discovery(discovery, app._lifecycle_generation)
    assert len(app.state.outside_layout) == 1
    assert app.config_path.read_bytes() == original
    app._finish_discovery(discovery, app._lifecycle_generation)
    assert app.state.outside_layout == []
    assert load_config(app.config_path).outside_layout == []


def test_layout_load_over_capacity_keeps_current_tabs_and_disk_state(tmp_path, monkeypatch):
    state = _state()
    project = state.groups[0].projects[0]
    terminal = Terminal("t_visible", "Visible")
    project.terminals.append(terminal)
    state.outside_layout = [
        OutsideTerminal(Terminal(f"t_{i}", "Retained"), "p_original", "Original")
        for i in range(MAX_OUTSIDE_LAYOUT)
    ]
    app = _app(tmp_path, state)
    tab = FakeTab()
    app.workspace.add_terminal(project, terminal, tab, on_close=lambda *_: None)
    target = save_set(app.config_path, "Empty", AppState())
    original = app.config_path.read_bytes()
    errors = []
    monkeypatch.setattr(app_module.dialogs, "show_error", lambda *args: errors.append(args[-1]))

    assert not app.layouts.load(target.id)

    assert errors and "257 records (limit 256)" in errors[0]
    assert app.workspace.tab_for(project.id, terminal.id) is tab
    assert tab.destroyed == 0
    assert app.state is state
    assert app.config_path.read_bytes() == original


@pytest.mark.parametrize("discovery", [
    Discovery(True, {"aterm_t_unverified": False}),
    Discovery(True, {}, complete=False),
    Discovery(False, {}, error="unavailable"),
])
def test_saved_layout_is_only_a_hint_for_sessions_without_ownership(tmp_path, monkeypatch, discovery):
    app = _app(tmp_path)
    target = _state("Archived", "p_archived", "/tmp/archived")
    target.groups[0].projects[0].terminals.append(Terminal("t_unverified", "Saved hint"))
    saved = save_set(app.config_path, "Archive", target)
    notices = []
    monkeypatch.setattr(app_module.dialogs, "show_info", lambda *args: notices.append(args[-1]))

    assert app.layouts.load(saved.id, discovery=discovery)

    assert app.state.groups[0].projects[0].terminals == []
    assert load_config(app.config_path).outside_layout == []
    assert notices and "Recover Terminals" in notices[0]


@pytest.mark.parametrize("change", ["dismissed", "layout replaced", "session replaced"])
def test_recovery_discards_stale_or_dismissed_verification(tmp_path, monkeypatch, change):
    state = _state()
    entry = OutsideTerminal(Terminal("t_outside", "Outside"), "p_1", "One")
    state.outside_layout.append(entry)
    app = _app(tmp_path, state)
    app.window = Gtk.Window()
    app.tmux_path = "/test/tmux"
    pending = []
    monkeypatch.setattr(
        app, "_run_background", lambda worker, callback, *args: pending.append((callback, args))
    )
    monkeypatch.setattr(app_module.dialogs, "show_info", lambda *_args: None)
    original = app.config_path.read_bytes()
    name = entry.terminal.session_name
    identity = SessionIdentity(name, 10, 11, "$0")
    try:
        app.show_terminal_recovery()
        pending.pop()
        dialog = app._recovery_dialog
        app._begin_recovery(RecoveryRow(name, "Outside", "Live", identity, "p_1"), "p_1")
        callback, args = pending.pop()
        if change == "dismissed":
            dialog.destroy()
        elif change == "layout replaced":
            app._bump_generation()
        future = Future()
        future.set_result(change != "session replaced")
        callback(future, *args)
        assert app.config_path.read_bytes() == original
        assert app.state.outside_layout == [entry]
        assert not app.state.groups[0].projects[0].terminals
        assert app._lifecycle_op is None
    finally:
        app.window.destroy()


def test_load_failure_leaves_the_current_layout_untouched(
    tmp_path, monkeypatch
):
    app = _app(tmp_path)
    project = app.state.groups[0].projects[0]
    tab = FakeTab()
    app.workspace.add_terminal(
        project,
        Terminal(id="t_old", name="Old"),
        tab,
        on_close=lambda *_: None,
    )
    saved = save_set(app.config_path, "Other", _state("New", "p_2", "/tmp/two"))
    errors = []
    monkeypatch.setattr(
        app_module.dialogs,
        "show_error",
        lambda *args, **kwargs: errors.append(args),
    )

    def fail_save(*args, **kwargs):
        raise ConfigError(app.config_path, "disk full")

    monkeypatch.setattr(layouts_module, "save_config", fail_save)

    assert app.layouts.load(saved.id) is False

    assert errors
    assert tab.destroyed == 0
    assert app.state.groups[0].projects[0].name == "One"


def test_delete_named_set(tmp_path):
    app = _app(tmp_path)
    saved = save_set(app.config_path, "Work", app.state)

    assert app.layouts.delete(saved.id) is True
    assert list_sets(app.config_path) == []


def test_missing_set_reports_an_error(tmp_path, monkeypatch):
    app = _app(tmp_path)
    errors = []
    monkeypatch.setattr(
        app_module.dialogs,
        "show_error",
        lambda *args, **kwargs: errors.append(args),
    )

    assert app.layouts.load("set_0000000000000000") is False
    assert errors


# ---- PERS-01: loading a set must not discard unsaved edits -------------

def _pump(milliseconds=600):
    loop = GLib.MainLoop()
    GLib.timeout_add(milliseconds, loop.quit)
    loop.run()


def _app_with_editors(tmp_path):
    """Two projects, one dirty editor in each: selected first, background second."""
    app = create_application()
    app.config_path = tmp_path / "aterm" / "config.json"
    directories = {}
    for project_id, name in (("p_1", "One"), ("p_2", "Two")):
        directory = tmp_path / name.lower()
        directory.mkdir()
        directories[project_id] = directory
    app.state = AppState(
        groups=[
            Group(
                id="g_1",
                name="G",
                projects=[
                    Project(id=pid, name=name, path=str(directories[pid]))
                    for pid, name in (("p_1", "One"), ("p_2", "Two"))
                ],
            )
        ]
    )
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    app._start_reconciliation = lambda: None
    app.on_project_selected("p_1")

    tabs = {}
    for project_id in ("p_1", "p_2"):
        path = os.path.join(str(directories[project_id]), "notes.txt")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("saved\n")
        app.viewers.open_in_project(find_project(app.state, project_id), path)
    _pump()
    for project_id in ("p_1", "p_2"):
        path = os.path.join(str(directories[project_id]), "notes.txt")
        key = os.path.abspath(path)
        tab = app.workspace.tab_for_viewer(project_id, key)
        buffer = tab.text_view.get_buffer()
        buffer.insert(buffer.get_end_iter(), "unsaved\n")
        assert tab.is_dirty() is True
        tabs[project_id] = (key, tab, path)
    return app, directories, tabs


def test_loading_a_set_prompts_for_every_unsaved_edit(tmp_path, monkeypatch):
    app, _directories, tabs = _app_with_editors(tmp_path)
    saved = save_set(app.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    asked = []
    # Discard the first (selected project), cancel the second (background
    # project): cancelling at any point must abandon the whole load.
    answers = iter(["discard", "cancel"])
    monkeypatch.setattr(
        app_module.dialogs,
        "ask_save_changes",
        lambda window, name: asked.append(name) or next(answers),
    )

    assert app.layouts.load(saved.id) is False

    # Both the selected project and the background project are protected.
    assert asked == ["notes.txt", "notes.txt"]
    for _key, tab, _path in tabs.values():
        assert tab.text() == "saved\nunsaved\n"
        assert tab.is_dirty() is True
    assert [
        project.name for group in app.state.groups for project in group.projects
    ] == ["One", "Two"]
    assert [
        project.name
        for group in load_config(app.config_path).groups
        for project in group.projects
    ] == ["One", "Two"]


def test_discarding_every_edit_lets_the_set_load(tmp_path, monkeypatch):
    app, _directories, tabs = _app_with_editors(tmp_path)
    saved = save_set(app.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    asked = []
    monkeypatch.setattr(
        app_module.dialogs,
        "ask_save_changes",
        lambda window, name: asked.append(name) or "discard",
    )

    assert app.layouts.load(saved.id) is True

    assert asked == ["notes.txt", "notes.txt"]

    assert [
        project.name for group in app.state.groups for project in group.projects
    ] == ["New"]
    for key, _tab, path in tabs.values():
        # Discard means the buffer is gone and the file on disk is untouched.
        assert app.workspace.tab_for_viewer("p_1", key) is None
        assert app.workspace.tab_for_viewer("p_2", key) is None
        with open(path, encoding="utf-8") as handle:
            assert handle.read() == "saved\n"


def test_a_failed_save_keeps_the_current_layout(tmp_path, monkeypatch):
    app, _directories, tabs = _app_with_editors(tmp_path)
    saved = save_set(app.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    # Deleting the file makes the real save path raise SaveError.
    os.unlink(tabs["p_2"][2])
    monkeypatch.setattr(
        app_module.dialogs, "ask_save_changes", lambda *args, **kwargs: "save"
    )
    errors = []
    monkeypatch.setattr(
        app_module.dialogs,
        "show_error",
        lambda *args, **kwargs: errors.append(args),
    )

    assert app.layouts.load(saved.id) is False

    assert errors
    assert app.workspace.tab_for_viewer("p_2", tabs["p_2"][0]) is tabs["p_2"][1]
    assert [
        project.name
        for group in load_config(app.config_path).groups
        for project in group.projects
    ] == ["One", "Two"]


def _inline(app, monkeypatch):
    """Run the process query immediately, as the dialog path expects."""

    class _Done:
        def __init__(self, value=None, error=None):
            self._value, self._error = value, error

        def result(self):
            if self._error:
                raise self._error
            return self._value

    def runner(work, done, *args):
        try:
            value = work()
        except Exception as exc:  # noqa: BLE001 - the app handles it
            done(_Done(error=exc), *args)
            return
        done(_Done(value=value), *args)

    monkeypatch.setattr(app, "_run_background", runner)
    # The query itself is exercised separately; here it returns no processes.
    monkeypatch.setattr(app.layouts, "_query_many_processes", lambda names: {})


class _LiveTab:
    """A terminal tab whose session is running."""

    def __init__(self):
        self.widget = Gtk.Label(label="live")

    def state(self):
        return "terminal"

    def grab_focus(self):
        return None

    def destroy(self):
        return None

    def disconnect_handlers(self):
        return None


def test_the_load_confirmation_names_the_live_terminals_it_will_hide(
    tmp_path, monkeypatch
):
    """PERS-02: a layout load can leave a running agent with no tab."""
    app = _app(tmp_path)
    project = app.state.groups[0].projects[0]
    terminal = Terminal(id="t_1", name="T1")
    project.terminals.append(terminal)
    app.workspace.add_terminal(
        project, terminal, _LiveTab(), on_close=lambda *_: None
    )
    saved = save_set(app.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    _inline(app, monkeypatch)
    seen = []
    monkeypatch.setattr(
        app_module.dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append((title, detail)) or None,
    )

    app.layouts.request_load(saved.id, "Other")

    assert seen
    title, detail = seen[0]
    assert "1 live terminal" in detail
    assert "keep running" in detail


def test_the_load_confirmation_labels_unverified_terminals(tmp_path, monkeypatch):
    app = _app(tmp_path)
    project = app.state.groups[0].projects[0]
    project.terminals.append(Terminal("t_unknown", "Unverified terminal"))
    saved = save_set(app.config_path, "Empty", AppState())
    seen = []
    monkeypatch.setattr(
        app_module.dialogs, "ask_load_layout", lambda _window, _title, detail, _save: seen.append(detail),
    )

    app.layouts.request_load(saved.id, "Empty")

    assert seen and "1 unverified terminal" in seen[0]
    assert "Group > One > Unverified terminal: session unverified" in seen[0]


class _LiveTab:
    def __init__(self):
        self.widget = Gtk.Label(label="live")

    def state(self):
        return "terminal"

    def grab_focus(self):
        return None

    def destroy(self):
        return None

    def disconnect_handlers(self):
        return None


def _app_with_live_terminal(tmp_path):
    app = _app(tmp_path)
    project = app.state.groups[0].projects[0]
    terminal = Terminal(id="t_1", name="Planner")
    project.terminals.append(terminal)
    app.workspace.add_terminal(
        project, terminal, _LiveTab(), on_close=lambda *_: None
    )
    return app, project, terminal


def test_the_load_dialog_names_hidden_terminals_by_group_project_and_terminal(
    tmp_path, monkeypatch
):
    """STB-10: a count is not a name; the operator has to recognise the target."""
    app, _project, _terminal = _app_with_live_terminal(tmp_path)
    _inline(app, monkeypatch)
    saved = save_set(app.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        app_module.dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append((title, detail, save_first)),
    )

    app.layouts.request_load(saved.id, "Other")

    assert seen, "the dialog must be asked"
    _title, detail, _save_first = seen[0]
    assert "Group > One > Planner" in detail


def test_the_wording_does_not_claim_the_terminal_is_lost(tmp_path, monkeypatch):
    app, _project, _terminal = _app_with_live_terminal(tmp_path)
    _inline(app, monkeypatch)
    saved = save_set(app.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        app_module.dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append(detail),
    )

    app.layouts.request_load(saved.id, "Other")

    detail = seen[0]
    assert "will not show them again" not in detail
    assert "keep running" in detail


def test_save_first_is_the_default_when_a_hidden_terminal_is_in_no_layout(
    tmp_path, monkeypatch
):
    app, _project, _terminal = _app_with_live_terminal(tmp_path)
    _inline(app, monkeypatch)
    saved = save_set(app.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        app_module.dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append(save_first),
    )

    app.layouts.request_load(saved.id, "Other")

    assert seen == [True]


def test_plain_load_is_the_default_when_every_hidden_terminal_is_saved_elsewhere(
    tmp_path, monkeypatch
):
    app, project, terminal = _app_with_live_terminal(tmp_path)
    _inline(app, monkeypatch)
    # A layout that contains this terminal exists, so nothing is at risk.
    save_set(app.config_path, "With planner", app.state)
    saved = save_set(app.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        app_module.dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append(save_first),
    )

    app.layouts.request_load(saved.id, "Other")

    assert seen == [False]


def test_the_dialog_names_each_hidden_terminal_with_its_processes(tmp_path, monkeypatch):
    """STB-10: "group > project > terminal" plus what is running in it."""
    app, project, terminal = _app_with_live_terminal(tmp_path)
    _inline(app, monkeypatch)
    monkeypatch.setattr(
        app.layouts,
        "_query_many_processes",
        lambda names: {terminal.session_name: ["claude", "node"]},
    )
    saved = save_set(app.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        app_module.dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append(detail),
    )

    app.layouts.request_load(saved.id, "Other")

    assert "Group > One > Planner: claude, node" in seen[0]


def test_a_failed_process_lookup_is_shown_as_unavailable(tmp_path, monkeypatch):
    app, project, terminal = _app_with_live_terminal(tmp_path)
    _inline(app, monkeypatch)
    monkeypatch.setattr(app.layouts, "_query_many_processes", lambda names: {})
    saved = save_set(app.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    seen = []
    monkeypatch.setattr(
        app_module.dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: seen.append(detail),
    )

    app.layouts.request_load(saved.id, "Other")

    assert "process list unavailable" in seen[0]


def test_load_without_saving_never_opens_the_save_prompt(tmp_path, monkeypatch):
    """acodex: the secondary button said Load Layout and still opened Save."""
    app, _project, _terminal = _app_with_live_terminal(tmp_path)
    _inline(app, monkeypatch)
    saved = save_set(app.config_path, "Other", _state("New", "p_9", "/tmp/nine"))
    monkeypatch.setattr(
        app_module.dialogs,
        "ask_load_layout",
        lambda window, title, detail, save_first: "load",
    )
    saves = []
    monkeypatch.setattr(
        app.layouts, "_save_layout_before_load", lambda: saves.append(True) or True
    )
    loaded = []
    monkeypatch.setattr(
        app.layouts, "load", lambda set_id: loaded.append(set_id) or True
    )

    app.layouts.request_load(saved.id, "Other")

    assert saves == [], "choosing Load must not save first"
    assert loaded == [saved.id]
