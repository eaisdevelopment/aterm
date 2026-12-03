"""Exercise layout ownership, restart, recovery actions and bulk-close scope.

Run both phases with the same private D-Bus, configuration and tmux server.
The action buttons receive real key events through the selected input tool.
"""

import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess

from activity_dashboard_live import check, key, until
from isolation import require_isolated_environment
import aterm.app as app_module
from aterm.app import create_application
from aterm import dialogs
from aterm.config import ConfigError, load_config, resolve_config_path, save_config
from aterm.model import AppState, Group, OutsideTerminal, Project, Terminal, iter_projects
from aterm.recovery import RecoveryDialog
from aterm import recovery_controller
from aterm.sets import save_set
from aterm.tmux import create_session_argv, resolve_tmux_path
from tests.waiting import visible_dialog

require_isolated_environment(__file__)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("phase", choices=("load", "restart"))
parser.add_argument("directory", type=Path)
parser.add_argument("--keys", required=True)
args = parser.parse_args()
phase = args.phase
backend = os.environ["GDK_BACKEND"]
keyboard = shlex.split(args.keys)
root = args.directory
config = resolve_config_path()
tmux = resolve_tmux_path()
terminal = Terminal("t_recover", "Recovery probe", monitor_activity=True, slave_driver=True)
kept = Terminal("t_kept", "Hidden and still owned")
adopt = Terminal("t_adopt", "Saved hint")
decoy = Terminal("t_decoy", "An unverified session")
incompatible = "aterm_" + "x" * 68
record_path = root / "fixtures.json"

def query(*args, must_succeed=True):
    result = subprocess.run([tmux, "-L", "aterm", *args], text=True,
                            capture_output=True, check=must_succeed, timeout=5)
    return result.stdout.strip() if must_succeed else result

def pane_identity(name):
    return query("display-message", "-p", "-t", f"={name}:",
                 "#{session_created}:#{pane_id}:#{pane_pid}")

def attached(project_id, terminal_id):
    tab = app.workspace.tab_for(project_id, terminal_id)
    return tab is not None and tab._attached

if phase == "load":
    project = Project("p_recover", "Recovery project", str(root), [terminal])
    state = AppState([Group("g_recover", "Recovery", [project])], outside_layout=[
        OutsideTerminal(kept, "p_old", "An earlier project"),
    ])
    save_config(config, state)
    empty = save_set(config, "Empty", AppState())
    archive = save_set(config, "Archive", AppState([
        Group("g_archive", "Archive", [Project("p_archive", "Archive", str(root), [adopt])]),
    ]))
    names = [record.session_name for record in (terminal, kept, adopt, decoy)] + [incompatible]
    for name in names:
        subprocess.run(
            [*create_session_argv(tmux, name, str(root)), "/usr/bin/sleep", "150"],
            check=True, timeout=8,
        )
    identities = {name: pane_identity(name) for name in names}
    assert all(all(value.split(":")) and len(value.split(":")) == 3 for value in identities.values())
    record_path.write_text(json.dumps({"identities": identities, "empty": empty.id, "archive": archive.id}))
fixtures = json.loads(record_path.read_text())
identities = fixtures["identities"]
print(json.dumps({"candidate": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                  "phase": phase, "display": backend}), flush=True)
app = create_application(tmux)
check("app.private", app.register(None) and not app.get_is_remote())
app.do_activate()
window = app.window
check("app.visible", until(window.get_mapped))
dialogs.ask_load_layout = lambda *_args: "load"

def opened():
    app.show_terminal_recovery()
    dialog = visible_dialog(window, RecoveryDialog)
    check("recovery.visible", dialog is not None and until(dialog.get_mapped))
    check("recovery.loaded", until(lambda: not dialog._busy))
    return dialog

def select(dialog, index, name):
    dialog._pages.set_current_page(index)
    view = dialog._views[index]
    paths = [row.path for row in view.get_model() if row[0] == name]
    check("recovery.row", len(paths) == 1, session=name, section=index)
    view.get_selection().select_path(paths[0])

def activate(button, parent):
    button.grab_focus()
    key(parent, "Return", backend, keyboard)

try:
    if phase == "load":
        check("fixture.visible", until(lambda: attached("p_recover", terminal.id)))
        app.layouts.request_load(fixtures["empty"], "Empty")
        check("ownership.retained", until(lambda: len(app.state.outside_layout) == 2 and not app.state.groups))
        persisted = load_config(config)
        entry = next(entry for entry in persisted.outside_layout if entry.terminal.id == terminal.id)
        check("ownership.atomic", not persisted.groups and entry.terminal == terminal and entry.project_id == "p_recover")
        check("workspace.detached", app.workspace.tab_for("p_recover", terminal.id) is None)
    else:
        check("ownership.reloaded", len(app.state.outside_layout) == 2 and not app.state.groups)
        dialog = opened()
        check("recovery.empty-layout", dialog._add_project.get_visible())
        select(dialog, 0, terminal.session_name)
        check("recovery.empty-load-disabled", not dialog._action.get_sensitive())
        add_project_calls = []
        chosen = root / "destination"
        chosen.mkdir()
        real_add_project = app.add_project_path
        def add_project():
            add_project_calls.append(True)
            real_add_project(str(chosen))
        app.on_add_project = add_project
        activate(dialog._add_project, dialog)
        check("recovery.add-project", until(lambda: app.state.groups and app.state.groups[0].projects)
              and add_project_calls == [True] and visible_dialog(window, RecoveryDialog) is None)
        # Saved metadata supplies no ownership for a live session.
        notices = []
        dialogs.show_info = lambda _parent, title, detail: notices.append((title, detail))
        app.layouts.request_load(fixtures["archive"], "Archive")
        check("ownership.archive-loaded", until(lambda: app.state.groups[0].projects[0].id == "p_archive"))
        project = app.state.groups[0].projects[0]
        durable = load_config(config)
        owned = {record.session_name for item in iter_projects(durable) for record in item.terminals}
        owned.update(item.terminal.session_name for item in durable.outside_layout)
        check("ownership.archive-not-adopted", notices and not project.terminals
              and adopt.session_name not in owned)

        trace = []
        original_verify = recovery_controller.verify_recovery_session
        original_attach = app.attachment.attach
        blocked = set()
        def verify(path, identity):
            result = original_verify(path, identity)
            trace.append(("verified", identity.name, result))
            return result
        def record_write(path, state):
            names = [record.session_name for group in state.groups for p in group.projects for record in p.terminals]
            if blocked.intersection(names):
                trace.append(("refused", sorted(blocked)))
                raise ConfigError(path, "Injected write failure")
            save_config(path, state)
            trace.append(("persisted", names))
        def attached_after_write(destination, record):
            durable = load_config(config)
            assert record.session_name in {item.session_name for group in durable.groups for p in group.projects for item in p.terminals}
            trace.append(("attached", record.session_name))
            original_attach(destination, record)
        recovery_controller.verify_recovery_session = verify
        app_module.save_config = record_write
        app.attachment.attach = attached_after_write
        dialogs.show_error = lambda *_args: None

        for index, record in enumerate((terminal, adopt)):
            dialog = opened()
            select(dialog, 1, incompatible)
            dialog._destination.set_active_id(project.id)
            check("recovery.incompatible", not dialog._action.get_sensitive())
            select(dialog, index, record.session_name)
            if record is adopt:
                hint = dialog._items[adopt.session_name]
                check("recovery.saved-name-hint", hint.name == adopt.name)
            check("recovery.intent", dialog._action.get_child().get_text() == (
                "Show here" if index == 0 else "Adopt"
            ))
            check("recovery.destination-explicit", not dialog._action.get_sensitive())
            dialog._destination.set_active_id(project.id)
            check("recovery.ready", dialog._action.get_sensitive())

            before = config.read_bytes()
            blocked.add(record.session_name)
            trace.clear()
            activate(dialog._action, dialog)
            check("recovery.failed-write", until(lambda: len(trace) == 2 and not dialog._busy))
            check("recovery.prior-association", config.read_bytes() == before and visible_dialog(window, RecoveryDialog) is dialog
                  and trace == [("verified", record.session_name, True), ("refused", [record.session_name])])
            blocked.clear()
            trace.clear()
            activate(dialog._action, dialog)
            check("recovery.success", until(lambda: attached(project.id, record.id), 8))
            check("recovery.order", [step[0] for step in trace] == ["verified", "persisted", "attached"],
                  events=trace)
            check("recovery.same-pane", pane_identity(record.session_name) == identities[record.session_name],
                  session=record.session_name, identity=identities[record.session_name])
        check("recovery.keeps-other-ownership", [item.terminal.id for item in load_config(config).outside_layout] == [kept.id])

        confirmed = []
        dialogs.confirm = lambda parent, title, detail, button: confirmed.append(detail) or True
        app.on_quit_and_close_sessions()
        check("bulk.confirmed", until(lambda: app.window is None and not window.get_mapped(), 10))
        check("bulk.scope", confirmed and kept.name not in confirmed[0] and decoy.name not in confirmed[0])
        for record in (terminal, adopt):
            check("bulk.visible-ended", query("has-session", "-t", f"={record.session_name}", must_succeed=False).returncode != 0)
        for record in (kept, decoy):
            check("bulk.unlisted-pane-survives", pane_identity(record.session_name) == identities[record.session_name])
finally:
    if window.get_mapped():
        window.destroy()
    if phase == "load":
        check("workspace.after-close-session-live", pane_identity(terminal.session_name) == identities[terminal.session_name])
