"""Launch the real GTK app at one recovery-soak checkpoint."""

from __future__ import annotations

import errno
import json
import os
from pathlib import Path
import sys
from threading import Event

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk  # noqa: E402

from isolation import require_isolated_environment
from session_smoke import tmux_output
from session_soak import (
    ANCHOR, CHECKPOINTS, DECOY, recorded, report, require, sessions,
)

from aterm import app as app_module, config, dialogs
from aterm.files import COL_PATH
from aterm.model import AppState, Group, Project, find_project, iter_projects
from aterm.sets import save_set
from aterm.tmux import TMUX_SERVER, resolve_tmux_path
from tests.waiting import iterate_gtk, wait_until

PROJECT_ID = "p_soak"
ALTERNATE_ID = "p_soak_alternate"


def wait_for(predicate, message: str) -> None:
    require(wait_until(predicate, timeout=15, iterate=iterate_gtk), message)


def attached(app, project, terminal) -> bool:
    tab = app.workspace.tab_for(project.id, terminal.id)
    return tab is not None and tab._attached


def wait_for_clients(tmux: list[str], expected: set[str]) -> None:
    def present() -> bool:
        rows = tmux_output([*tmux, "list-clients", "-F", "#{session_name}"])
        return sorted(rows.splitlines()) == sorted(expected)

    wait_for(present, f"expected live clients for {sorted(expected)}")


def checkpoint(phase: str, name: str) -> None:
    report(phase=phase, session=name, pid=os.getpid())
    Event().wait()  # The supervisor kills this GUI process at the checkpoint.


def create_and_crash(app, phase: str, tmux: list[str]) -> None:
    project = find_project(app.state, PROJECT_ID)
    require(project is not None, "creation checkpoint has no project")
    app.navigator.select_project(project.id)
    require(app.add_terminal_button.get_sensitive(), "new terminal button is unavailable")
    save = app_module.save_config
    create = app.sessions.create

    def save_at_checkpoint(path, layout):
        candidate = project.terminals[-1].session_name
        if phase == "before-save":
            checkpoint(phase, candidate)
        save(path, layout)
        checkpoint(phase, candidate)

    def create_at_checkpoint(path, name, directory, **kwargs):
        create(path, name, directory, **kwargs)
        checkpoint(phase, name)

    if phase in CHECKPOINTS[:2]:
        app_module.save_config = save_at_checkpoint
    elif phase == "after-create":
        app.sessions.create = create_at_checkpoint
    app.add_terminal_button.clicked()
    if phase == "after-attach":
        wait_for(lambda: len(project.terminals) == 2 and
                 attached(app, project, project.terminals[-1]), "new terminal failed to attach")
        candidate = project.terminals[-1].session_name
        wait_for_clients(tmux, {ANCHOR.session_name, candidate})
        checkpoint(phase, candidate)
    wait_for(lambda: False, f"creation did not reach {phase}")


def menu_child(container, label: str):
    return next(child for child in container.get_children()
                if isinstance(child, Gtk.MenuItem) and child.get_label() == label)


def request_layout(app, name: str) -> None:
    file_menu = menu_child(app.menu_bar, "File").get_submenu()
    load = menu_child(file_menu, "Load Layout").get_submenu()
    menu_child(load, name).activate()


def saved_layouts(path: Path) -> tuple[Path, Path]:
    original = config.load_config(path)
    project = find_project(original, PROJECT_ID)
    alternate = Path(project.path).with_name("alternate")
    alternate.mkdir()
    return (
        save_set(path, "Original", original).path,
        save_set(path, "Alternate", AppState(groups=[
            Group("g_soak_alternate", "Alternate", [
                Project(ALTERNATE_ID, "Alternate", str(alternate)),
            ]),
        ])).path,
    )


def exercise_layout_fault(app, tmux: list[str], templates: tuple[Path, Path]) -> None:
    project = find_project(app.state, PROJECT_ID)
    app.navigator.select_project(project.id)
    app.add_terminal_button.clicked()
    wait_for(lambda: len(project.terminals) == 2 and
             attached(app, project, project.terminals[-1]), "new terminal did not attach")
    new = project.terminals[-1]
    before = sessions(tmux)
    own = {ANCHOR.session_name, new.session_name}
    require(before.keys() == own | {DECOY.session_name}, "wrong panes before layout load")
    require(recorded(app.config_path) == own, "new terminal lacks a durable record")

    document = str(Path(project.path) / "draft.txt")
    Path(document).write_text("original text\n", encoding="utf-8")
    app.refresh_file_tree()

    def visible_row():
        return next((row for row in app.file_tree.store if row[COL_PATH] == document), None)

    wait_for(visible_row, "file tree did not list the fixture document")
    view = app.file_tree.view
    view.row_activated(visible_row().path, view.get_column(0))

    def get_viewer():
        return app.workspace.tab_for_viewer(project.id, document)

    wait_for(get_viewer, "the file viewer did not open")
    viewer = get_viewer()
    edit = "work in progress before the layout load\n"
    viewer.text_view.get_buffer().set_text(edit)
    require(viewer.is_dirty(), "fixture document did not become dirty")

    config_before = app.config_path.read_bytes()
    templates_before = [path.read_bytes() for path in templates]
    prompt = []
    dialogs.ask_load_layout = lambda *_args: "load"

    def cancel(*_args):
        prompt.append(True)
        return "cancel"

    dialogs.ask_save_changes = cancel
    request_layout(app, "Alternate")
    wait_for(lambda: prompt and app._lifecycle_op is None, "layout load skipped the dirty prompt")
    require(get_viewer() is viewer and viewer.is_dirty() and viewer.text() == edit,
            "cancelling the layout change discarded the buffer")
    require(app.config_path.read_bytes() == config_before, "cancel changed the active layout")

    errors = []
    refused = []
    write = config.write_atomic

    def fail_config(path, payload, **kwargs):
        if Path(path) == app.config_path:
            refused.append(json.loads(payload))
            raise OSError(errno.EIO, "injected layout write failure")
        write(path, payload, **kwargs)

    dialogs.ask_save_changes = lambda *_args: "save"
    dialogs.show_error = lambda _parent, title, detail: errors.append((title, detail))
    config.write_atomic = fail_config
    try:
        request_layout(app, "Alternate")
        wait_for(lambda: errors and app._lifecycle_op is None, "layout write failure was not reported")
    finally:
        config.write_atomic = write
    require(len(refused) == 1 and refused[0]["groups"][0]["projects"][0]["id"] == ALTERNATE_ID
            and "injected layout write failure" in errors[0][1], "the wrong operation failed")
    require(get_viewer() is viewer and viewer.text() == edit and
            Path(document).read_text(encoding="utf-8") == edit, "the edit was lost on write failure")
    require(app.config_path.read_bytes() == config_before and sessions(tmux) == before,
            "the failed load changed the layout or a pane")

    request_layout(app, "Alternate")
    wait_for(lambda: find_project(app.state, ALTERNATE_ID) is not None,
             "alternate layout did not load after retry")
    state = config.load_config(app.config_path)
    require({entry.terminal.session_name for entry in state.outside_layout} == own,
            "the alternate layout lost ownership of an omitted terminal")
    require(app.workspace.tab_for(project.id, new.id) is None, "the omitted terminal is still visible")
    require(sessions(tmux) == before, "loading the alternate layout changed a pane")

    request_layout(app, "Original")
    wait_for(lambda: find_project(app.state, PROJECT_ID) is not None and
             attached(app, project, ANCHOR), "original layout did not reattach")
    state = config.load_config(app.config_path)
    require({entry.terminal.session_name for entry in state.outside_layout} == {new.session_name}
            and recorded(app.config_path) == own, "the newly hidden terminal lost ownership")
    require(sessions(tmux) == before and not errors[1:], "restoring the original layout changed a pane")
    require(Path(document).read_text(encoding="utf-8") == edit and
            [path.read_bytes() for path in templates] == templates_before,
            "the committed edit or a saved layout was changed")
    print("Layout fault verified: edit and both templates preserved; hidden and decoy panes unchanged.",
          file=sys.stderr)


def main() -> None:
    require_isolated_environment(__file__)
    phase, live_json = sys.argv[1:]
    expected = set(json.loads(live_json))
    path = config.resolve_config_path()
    templates = saved_layouts(path) if phase == "layout-fault" else ()
    binary = resolve_tmux_path()
    require(binary, "tmux is required")
    tmux = [binary, "-L", TMUX_SERVER]
    app = app_module.create_application(binary)
    require(app.register(None) and not app.get_is_remote(), "GUI did not get a private bus name")
    app.activate()
    try:
        wait_for(lambda: app.window is not None and app.window.get_mapped(), "GUI did not map")
        visible = [
            (project, terminal) for project in iter_projects(app.state)
            for terminal in project.terminals
        ]
        wait_for(lambda: all(app.workspace.tab_for(project.id, terminal.id)
                             for project, terminal in visible), "GUI did not restore every tab")
        if phase == "unreachable":
            wait_for(lambda: app.info_bar is not None, "stopped server did not show a degraded state")
        else:
            wait_for_clients(tmux, expected)
        if phase in CHECKPOINTS:
            create_and_crash(app, phase, tmux)
        elif phase == "layout-fault":
            exercise_layout_fault(app, tmux, templates)
        else:
            require(phase in ("relaunch", "unreachable"), f"unknown phase {phase}")
        report(phase=phase, pid=os.getpid())
    finally:
        if app.window is not None:
            app.window.destroy()


if __name__ == "__main__":
    main()
