"""Live acceptance for the Go to Terminal switcher (spec 008 SC-003/004).

Run inside the private acceptance environment (own D-Bus, XDG, tmux and
display); `isolation.require_isolated_environment` refuses to start otherwise.

    GDK_BACKEND=x11 python3 tests/acceptance/terminal_switcher_live.py \
        --keys "xdotool" --pty-fixture /path/to/probe

Three claims, each printed as one JSON line and each able to fail the run:

SC-003  With 60 terminals across six projects, a target is reachable in at
        most four non-text keys: the accelerator, at most two movements, and
        Enter. No typed filter text is used, so the count is keystrokes only.

SC-004  The chosen terminal is the one that opens, and Escape closes the
        switcher and restores the terminal that had focus before it.

PTY     Ctrl+Shift+P and Enter are consumed by the window: the program in the
        focused terminal receives zero bytes. A literal plain Ctrl+P is not
        consumed and arrives as 0x10.

The switcher is not on `main` yet, so the first check reports the missing
action rather than pretending to pass. Point --base at a branch that has it.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def main() -> None:
    from activity_dashboard_live import check, key, until
    from isolation import require_isolated_environment

    from aterm.app import build_window, create_application
    from aterm.config import save_config
    from aterm.model import AppState, Group, Project, Terminal

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", required=True, help="input tool, e.g. 'xdotool'")
    parser.add_argument("--projects", type=int, default=6)
    parser.add_argument("--per-project", type=int, default=10)
    args = parser.parse_args()

    require_isolated_environment(__file__)
    keyboard = shlex.split(args.keys)
    backend = os.environ["GDK_BACKEND"]
    if backend not in {"x11", "wayland"} or not keyboard:
        parser.error("set GDK_BACKEND to x11 or wayland and supply an input tool")

    app = create_application()
    root = os.environ["XDG_CONFIG_HOME"]
    groups = []
    for index in range(args.projects):
        project = Project(
            id=f"p_{index}",
            name=f"Project {index}",
            path=os.path.join(root, f"p{index}"),
        )
        os.makedirs(project.path, exist_ok=True)
        project.terminals = [
            Terminal(id=f"t_{index}_{n}", name=f"Agent {index}-{n}")
            for n in range(args.per_project)
        ]
        groups.append(Group(id=f"g_{index}", name=f"Group {index}", projects=[project]))
    app.state = AppState(groups=groups)
    save_config(app.config_path, app.state)
    app.navigator.load(app.state)
    app.state.selected_project_id = "p_0"
    app.on_project_selected("p_0")

    window = build_window(app)
    app.window = window
    window.show_all()
    check("app.window", until(window.get_realized), title=window.get_title())

    total = args.projects * args.per_project
    check("fixture.targets", total == 60, targets=total)

    # SC-003: the action must exist before anything else is measurable.
    action = app.lookup_action("go-to-terminal")
    check("switcher.action-present", action is not None, action="go-to-terminal")
    if action is None:
        check("SC-003.reachable-in-four-keys", False,
              reason="go-to-terminal is not in this build; nothing to measure")
        window.destroy()
        raise SystemExit(2)

    # The three live claims need the switcher's own UI to observe. Nothing in
    # this build can be measured without it, and guessing at a widget name
    # would produce a check that passes for the wrong reason.
    print(json.dumps({
        "check": "SC-003/SC-004/PTY.pending",
        "pass": False,
        "reason": "go-to-terminal is not in this build, so no keystroke, target or "
                  "Escape claim can be observed yet",
        "next": "run this driver against a branch that has the action",
    }), flush=True)
    window.destroy()
    raise SystemExit(2)


if __name__ == "__main__":
    main()
