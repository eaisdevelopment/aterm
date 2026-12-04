"""Verify spec 008's 60-target switcher path with real GTK keyboard input.

Run with the private acceptance bus, config directory, tmux server and display.
Set GDK_BACKEND and supply the keyboard tool with --keys. For nested native
Wayland, use the outer-display XTEST runner that sets AD_TEST_OUTER_DISPLAY
and AD_TEST_OUTER_WINDOW. The test checks the actual GDK display type.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shlex
import subprocess

from activity_dashboard_live import check, key, until
from isolation import require_isolated_environment


def _type_filter(window, value: str, backend: str, keyboard: list[str]) -> None:
    """Send the query through the same XTEST route as the activation keys."""
    if backend == "wayland":
        injector = [
            "xdotool", "windowfocus", os.environ["AD_TEST_OUTER_WINDOW"],
        ]
        env = os.environ | {"DISPLAY": os.environ["AD_TEST_OUTER_DISPLAY"]}
    else:
        from gi.repository import GdkX11

        xid = GdkX11.X11Window.get_xid(window.get_window())
        injector = [*keyboard, "windowfocus", str(xid)]
        env = None
    subprocess.run([*injector, "type", "--", value], env=env, check=True, timeout=10)


def _fixture(root: Path):
    """Seed real collisions in names and parent-directory labels."""
    from aterm.model import AppState, Group, Project, Terminal

    groups = [Group(f"g_{index}", name) for index, name in enumerate(("First", "Second"))]
    for index in range(6):
        directory = root / f"collection-{index}" / "shared" / f"project-{index}"
        directory.mkdir(parents=True)
        name = ("Billing", "Search", "Checkout")[index % 3]
        project = Project(f"p_{index}", name, str(directory))
        project.terminals = [
            Terminal(f"t_{index}_{number}", f"Agent {number % 5}")
            for number in range(10)
        ]
        groups[index // 3].projects.append(project)
    return AppState(groups, selected_project_id="p_0")


def _focus_is(window, widget) -> bool:
    focus = window.get_focus()
    return focus is not None and (focus is widget or focus.is_ancestor(widget))


def _switcher_dialog(window):
    from gi.repository import Gtk

    from aterm.terminal_switcher import TerminalSwitcher

    return next((item for item in Gtk.Window.list_toplevels()
                 if isinstance(item, TerminalSwitcher)
                 and item.get_transient_for() is window), None)


def _open_switcher(app, backend: str, keyboard: list[str]):
    key(app.window, "ctrl+shift+p", backend, keyboard)
    check("switcher.opens-with-key", until(
        lambda: (dialog := _switcher_dialog(app.window)) is not None
        and dialog.get_mapped() and dialog.get_focus() is dialog._filter,
    ))
    return _switcher_dialog(app.window)


def _exercise(app, state, backend: str, keyboard: list[str]) -> None:
    from aterm.model import iter_projects, project_path_context

    window = app.window
    projects = {project.id: project for project in iter_projects(state)}
    navigator_order = ("p_0", "p_2", "p_1", "p_3", "p_5", "p_4")
    targets = [
        (projects[project_id], terminal)
        for project_id in navigator_order
        for terminal in projects[project_id].terminals
    ]
    check("fixture.targets-attached", until(
        lambda: all(
            (tab := app.workspace.tab_for(project.id, terminal.id)) is not None
            and tab.state() == "terminal"
            for project, terminal in targets
        ), 30,
    ), targets=len(targets))
    first = app.workspace.tab_for("p_0", "t_0_0")
    app.navigator.select_project("p_0")
    app.workspace.show_terminal("p_0", "t_0_0")
    check("focus.initial", until(lambda: _focus_is(window, first.widget)), terminal="t_0_0")

    # The first dialog shows all tabs, including full path context where
    # parents coincide and stable IDs where repeat terminal names still collide.
    path_contexts = project_path_context(state)
    expected_targets = [(project.id, terminal.id) for project, terminal in targets]
    activated = []
    max_non_text_keys = 0
    for project, terminal in targets:
        target = project.id, terminal.id
        dialog = _open_switcher(app, backend, keyboard)
        if not activated:
            check("SC-003.navigator-order", [
                (item[0], item[1]) for item in dialog._store
            ] == expected_targets)
            check("SC-003.visible-disambiguation", all(
                path_contexts[item[0]] in item[3] and item[1] in item[4]
                and item[5] == "Attached" for item in dialog._store
            ))
        query = f"{Path(project.path).name} {terminal.name.lower()} {terminal.id}"
        _type_filter(dialog, query, backend, keyboard)
        check("SC-003.filter-input", until(lambda: dialog._filter.get_text() == query),
              expected=query, actual=dialog._filter.get_text(), target=list(target))
        matches = [(item[0], item[1]) for item in dialog._store]
        check("SC-003.result-within-two-movements", target in matches[:3],
              target=list(target), first_results=matches[:4])
        non_text_keys = ["Ctrl+Shift+P"]
        for _ in range(matches.index(target)):
            key(dialog, "Down", backend, keyboard)
            non_text_keys.append("Down")
        check("SC-003.target-selected", until(lambda: dialog._selected_target() == target),
              target=list(target))
        key(dialog, "Return", backend, keyboard)
        non_text_keys.append("Enter")
        tab = app.workspace.tab_for(*target)
        checks = until(
            lambda: _switcher_dialog(app.window) is None
            and app.workspace.visible_project_id() == project.id
            and app.workspace.current_workspace_terminal(window.get_focus()) == terminal.id
            and _focus_is(window, tab.widget),
        )
        check("SC-003.target-activated", checks and len(non_text_keys) <= 4,
              target=list(target), non_text_keys=non_text_keys, count=len(non_text_keys))
        activated.append(target)
        max_non_text_keys = max(max_non_text_keys, len(non_text_keys))

        focus = window.get_focus()
        dialog = _open_switcher(app, backend, keyboard)
        key(dialog, "Escape", backend, keyboard)
        check("SC-004.escape-restores-exact-widget", until(
            lambda: _switcher_dialog(app.window) is None and window.get_focus() is focus
            and app.workspace.visible_project_id() == project.id,
        ), target=list(target))

    check("SC-003.all-targets", activated == expected_targets, count=len(activated),
          max_non_text_keys=max_non_text_keys)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", required=True, help="keyboard injector argv")
    args = parser.parse_args()
    require_isolated_environment(__file__)
    keyboard = shlex.split(args.keys)
    backend = os.environ.get("GDK_BACKEND")
    if backend not in {"x11", "wayland"} or not keyboard:
        parser.error("set GDK_BACKEND to x11 or wayland and supply an input tool")
    if backend == "wayland" and not all(
        os.environ.get(name) for name in ("AD_TEST_OUTER_DISPLAY", "AD_TEST_OUTER_WINDOW")
    ):
        parser.error("native Wayland requires the outer-display XTEST runner")

    from aterm.app import create_application
    from aterm.config import save_config
    from aterm.model import iter_projects
    from aterm.tmux import create_session_argv, kill_session_argv, resolve_tmux_path

    if backend == "x11":
        import gi

        gi.require_version("GdkX11", "3.0")

    tmux = resolve_tmux_path()
    check("tmux.available", tmux is not None)
    app = create_application(tmux)
    check("app.private-application", app.register(None) and not app.get_is_remote())
    state = _fixture(Path(os.environ["XDG_CONFIG_HOME"]))
    save_config(app.config_path, state)
    created = []
    try:
        for project in iter_projects(state):
            for terminal in project.terminals:
                subprocess.run(
                    [*create_session_argv(tmux, terminal.session_name, project.path),
                     "/bin/sleep", "300"],
                    check=True, capture_output=True, timeout=10,
                )
                created.append(terminal.session_name)
        app.do_activate()
        expected = {"x11": "GdkX11Display", "wayland": "GdkWaylandDisplay"}
        check("app.display", until(app.window.get_mapped)
              and app.window.get_display().__gtype__.name == expected[backend],
              display=backend, input="XTEST")
        _exercise(app, state, backend, keyboard)
    finally:
        if app.window is not None:
            app.window.destroy()
        for session in created:
            subprocess.run(kill_session_argv(tmux, session), capture_output=True, timeout=5)


if __name__ == "__main__":
    main()
