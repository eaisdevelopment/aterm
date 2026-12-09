"""Exercise spec 016 restore, tab order and dirty quit on a private display.

Run initial and restart in separate processes with the same private profile.
"""

import argparse
import json
import os
import subprocess
from pathlib import Path

import gi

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
parser.add_argument("--pointer-evidence", type=Path, help="Use XTEST and capture private display screenshots")
parser.add_argument("--saved-workspace-fixture", action="store_true",
                    help="Explicit component restart setup through dialog API, not native D30 acceptance")
args = parser.parse_args()
if args.saved_workspace_fixture and args.phase != "restart":
    parser.error("--saved-workspace-fixture requires restart")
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


def pointer_environment(window):
    if os.environ["GDK_BACKEND"] == "wayland":
        return (
            os.environ | {"DISPLAY": os.environ["AD_TEST_OUTER_DISPLAY"]},
            os.environ["AD_TEST_OUTER_WINDOW"],
        )
    gi.require_version("GdkX11", "3.0")
    from gi.repository import GdkX11

    return os.environ.copy(), str(GdkX11.X11Window.get_xid(window.get_window()))


def capture(window, name):
    if args.pointer_evidence:
        env, _ = pointer_environment(window)
        output = args.pointer_evidence / f"{os.environ['GDK_BACKEND']}-{name}.png"
        subprocess.run(["scrot", "-o", str(output)], env=env, check=True, timeout=5)


def drag_right(window, notebook, source, target):
    env, xid = pointer_environment(window)
    check("drag_source_and_target_mapped", until(lambda:
          notebook.get_tab_label(source).get_mapped()
          and notebook.get_tab_label(target).get_mapped()
          and notebook.get_tab_label(source).get_allocated_width() > 20
          and notebook.get_tab_label(target).get_allocated_width() > 20))

    def point(page, offset):
        label = notebook.get_tab_label(page)
        return label.translate_coordinates(window, offset, label.get_allocated_height() // 2)

    # Wait for the rebuilt label allocations after a preceding reorder.
    until(lambda: point(source, 0)[0] < point(target, 0)[0])
    start_x, y = point(source, notebook.get_tab_label(source).get_allocated_width() // 3)
    end_x, _ = point(target, notebook.get_tab_label(target).get_allocated_width() - 12)
    command = ["xdotool", "windowfocus", xid, "mousemove", "--window", xid,
               str(start_x), str(y), "mousedown", "1", "sleep", "0.16"]
    for step in range(1, 9):
        x = start_x + (end_x - start_x) * step // 8
        command.extend(("mousemove", "--window", xid, str(x), str(y), "sleep", "0.06"))
    command.extend(("mouseup", "1"))
    with subprocess.Popen(command, env=env) as pointer:
        check("drag_pointer", until(lambda: pointer.poll() is not None) and pointer.returncode == 0,
              input="XTEST")
    changed = until(lambda: notebook.page_num(source) > notebook.page_num(target))
    if not changed:
        capture(window, "drag-position")
    check("drag_reordered", changed, source=notebook.page_num(source), target=notebook.page_num(target),
          start=[start_x, y], end=[end_x, y])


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
expected_selection = None
startup_response = None
check("private_application", app.register() and not app.get_is_remote(),
      head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
      display=os.environ["GDK_BACKEND"])
if args.saved_workspace_fixture:
    from tests.acceptance.workspace_startup_fixture import activate_saved_workspace_fixture
    from gi.repository import Gtk
    startup_response = activate_saved_workspace_fixture(app)
    if startup_response == Gtk.ResponseType.YES:
        # Explicit Restore Latest includes the user's accepted project choice;
        # asynchronous file restoration must preserve it, not clear/select anew.
        expected_selection = json.loads((root / "selected-project").read_text())
else:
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
    first = pages[("terminal", terminal.id)]
    moved_file = pages[("file", paths[project_id][0])]
    if args.pointer_evidence:
        check("roomy_pointer_fixture", until(lambda: app.window.get_allocated_width() >= 1400),
              width=app.window.get_allocated_width())
        until(lambda: notebook.get_tab_label(first).get_allocated_width() > 40)
        drag_right(app.window, notebook, first, active)
        drag_right(app.window, notebook, moved_file, first)
    else:
        notebook.reorder_child(pages[("terminal", other.id)], 0)
        notebook.reorder_child(active, 1)
    expected_order = [
        ["terminal", other.id], ["file", paths[project_id][1]],
        ["terminal", terminal.id], ["file", paths[project_id][0]],
    ]
    actual_order = [list(ref) for ref in app.workspace.tab_order(project_id)]
    check("mixed_order", actual_order == expected_order, actual=actual_order)
    check("active_tab_preserved", notebook.get_nth_page(notebook.get_current_page()) == active)
    capture(app.window, "mixed-tab-order")
    check("terminal_order_saved", [
        item.id for item in load_config(config).groups[0].projects[0].terminals
    ] == [other.id, terminal.id])
    check("save_named_layout", app.layouts.save("Ordered layout"))
    (root / "order").write_text(json.dumps(expected_order))
    (root / "selected-project").write_text(json.dumps(app.state.selected_project_id))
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
    restored_paths = paths | {projects[0].id: list(reversed(paths[projects[0].id]))}
    check("restore_project_tabs", until(lambda: actual_tabs() == restored_paths), actual=actual_tabs())
    check("mixed_order_after_restart", until(lambda: [
        list(ref) for ref in app.workspace.tab_order(projects[0].id)
    ] == json.loads((root / "order").read_text())))
    check("no_background_focus", app.state.selected_project_id == expected_selection,
          expected=expected_selection, actual=app.state.selected_project_id,
          startup_response=startup_response)
    missing = app.workspace.tab_for_viewer(projects[0].id, paths[projects[0].id][0])
    check("missing_file_reported", missing.status_label.get_visible()
          and "does not exist" in missing.status_label.get_text()
          and not missing.text_view.get_editable())
    if args.pointer_evidence:
        app.workspace.show_viewer(projects[0].id, paths[projects[0].id][0])
        check("missing_file_visible", until(missing.status_label.get_mapped))
        capture(app.window, "restored-workspace")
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
