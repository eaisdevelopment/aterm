"""Exercise spec 016 restore, tab order and dirty quit on a private display.

Run initial and restart in separate processes with the same private profile.
"""

import argparse
import json
import os
import subprocess
from pathlib import Path

from isolation import require_isolated_environment

require_isolated_environment(__file__)

from aterm import dialogs
from aterm.app import create_application
from aterm.config import load_config, resolve_config_path, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.sets import list_sets
from aterm.state import TerminalState
from aterm.tmux import create_session_argv, resolve_tmux_path
from tests.waiting import iterate_gtk, wait_until

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("phase", choices=("initial", "restart"))
parser.add_argument("directory", type=Path)
args = parser.parse_args()
phase, root = args.phase, args.directory.resolve(strict=True)
for variable in ("XDG_CONFIG_HOME", "TMUX_TMPDIR"):
    if root not in Path(os.environ[variable]).resolve().parents:
        parser.error(f"{variable} must be inside the private fixture directory")
config = resolve_config_path()
tmux = resolve_tmux_path()
terminal = Terminal("t_workspace", "Workspace probe")
other = Terminal("t_workspace_other", "Second probe")
projects = [
    Project(f"p_{i}", f"Workspace {i}", str(root / f"project{i}"),
            [terminal, other] if i == 0 else [])
    for i in range(2)
]
paths = {
    project.id: [str(Path(project.path) / f"file{i}.txt") for i in range(2)]
    for project in projects
}

def check(case, result, **details):
    print(json.dumps({"case": case, "pass": bool(result), **details}), flush=True)
    assert result, case

def until(predicate):
    return wait_until(predicate, timeout=8, iterate=iterate_gtk)

def pane_identity(target):
    return subprocess.check_output(
        [tmux, "-L", "aterm", "display-message", "-p", "-t", f"={target.session_name}:",
         "#{session_created}:#{pane_id}:#{pane_pid}"],
        text=True, timeout=4,
    ).strip()

if phase == "initial":
    for project in projects:
        Path(project.path).mkdir()
        for path in paths[project.id]:
            Path(path).write_text("saved file\n")
    save_config(config, AppState([Group("g_workspace", "Workspace", projects)]))
    for target in (terminal, other):
        subprocess.run(
            [*create_session_argv(tmux, target.session_name, projects[0].path),
             "/usr/bin/sleep", "95"], check=True, timeout=8,
        )
    (root / "pane").write_text(json.dumps([pane_identity(terminal), pane_identity(other)]))
elif phase == "restart":
    Path(paths[projects[0].id][0]).unlink()

app = create_application(tmux)
check("private_application", app.register() and not app.get_is_remote(),
      head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
      display=os.environ["GDK_BACKEND"])
app.do_activate()
check("window_visible", until(app.window.get_mapped))
check("same_pane", [pane_identity(terminal), pane_identity(other)] == json.loads((root / "pane").read_text()), phase=phase)

if phase == "initial":
    for project in projects:
        app.navigator.select_project(project.id)
        for path in paths[project.id]:
            app.viewers.open_file(path)
            check("open_file", until(lambda: app.workspace.tab_for_viewer(project.id, path)))
    project_id = projects[0].id
    app.navigator.select_project(project_id)
    notebook = app.workspace.notebook_for(project_id)
    check("both_terminals_attach", until(lambda: all(
        tab is not None and tab.state() == TerminalState.ATTACHED
        for tab in (app.workspace.tab_for(project_id, terminal.id),
                    app.workspace.tab_for(project_id, other.id))
    )))
    initial_order = [("terminal", terminal.id), ("terminal", other.id)]
    initial_order.extend(("file", path) for path in paths[project_id])
    app.workspace.apply_tab_order(project_id, initial_order)
    before = app.workspace.tab_order(project_id)
    check("initial_order", before == initial_order, actual=before)
    pages = dict(zip(before, [notebook.get_nth_page(i) for i in range(notebook.get_n_pages())]))
    active = pages[("file", paths[project_id][1])]
    notebook.set_current_page(notebook.page_num(active))
    notebook.reorder_child(pages[("terminal", other.id)], 0)
    notebook.reorder_child(pages[("file", paths[project_id][0])], 1)
    expected_order = [
        ["terminal", other.id], ["file", paths[project_id][0]],
        ["terminal", terminal.id], ["file", paths[project_id][1]],
    ]
    actual_order = [list(ref) for ref in app.workspace.tab_order(project_id)]
    check("mixed_order", actual_order == expected_order, actual=actual_order)
    check("active_tab_preserved", notebook.get_nth_page(notebook.get_current_page()) == active)
    check("terminal_order_saved", [
        item.id for item in load_config(config).groups[0].projects[0].terminals
    ] == [other.id, terminal.id])
    check("save_named_layout", app.layouts.save("Ordered layout"))
    (root / "order").write_text(json.dumps(expected_order))
    viewer = app.workspace.tab_for_viewer(projects[0].id, paths[projects[0].id][1])
    viewer.text_view.get_buffer().set_text("unsaved changes")
    viewer.text_view.get_buffer().set_modified(True)
    check("dirty", viewer.is_dirty())
    saved_viewer = app.workspace.tab_for_viewer(projects[1].id, paths[projects[1].id][1])
    saved_viewer.text_view.get_buffer().set_text("explicitly saved")
    saved_viewer.text_view.get_buffer().set_modified(True)
    check("save_candidate_is_dirty", saved_viewer.is_dirty())
    choices = iter(["cancel", "discard", "save"])
    dialogs.ask_save_changes = lambda *_: next(choices)
    app.on_quit()
    check("cancel_keeps_window", until(lambda: app.window is not None and app.window.get_mapped()))
    check("cancel_keeps_unsaved_text", viewer.text() == "unsaved changes")
else:
    def actual_tabs():
        by_project = {}
        for project_id, path, _viewer in app.workspace.viewer_entries():
            by_project.setdefault(project_id, []).append(path)
        return by_project
    check("restore_project_tabs", until(lambda: actual_tabs() == paths), actual=actual_tabs())
    check("mixed_order_after_restart", until(lambda: [
        list(ref) for ref in app.workspace.tab_order(projects[0].id)
    ] == json.loads((root / "order").read_text())))
    check("no_background_focus", app.state.selected_project_id is None)
    viewer = app.workspace.tab_for_viewer(projects[0].id, paths[projects[0].id][1])
    check("discarded_edit_remains_discarded", viewer.text() == "saved file\n")
    saved_viewer = app.workspace.tab_for_viewer(projects[1].id, paths[projects[1].id][1])
    check("saved_edit_returns", saved_viewer.text() == "explicitly saved")
    layout, = list_sets(config)
    check("load_named_layout", app.layouts.load(layout.id))
    expected_terminals = [("terminal", other.id), ("terminal", terminal.id)]
    check("named_layout_order", until(lambda: app.workspace.tab_order(projects[0].id) == expected_terminals))


app.on_quit()
check("normal_quit", until(lambda: app.window is None))
check("quit_preserves_pane", [pane_identity(terminal), pane_identity(other)] == json.loads((root / "pane").read_text()))
