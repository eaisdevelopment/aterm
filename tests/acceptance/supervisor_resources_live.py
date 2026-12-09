"""Map the real application, start Supervisor, sample, quit and reopen privately.

Run inside the bounded test guard with a private display and D-Bus. The only
foreground program is a synthetic 32 MiB reader recording unexpected input.
No owner session or configuration is addressed.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from aterm.config import resolve_config_path, save_config
from aterm.model import AppState, Group, Project, Terminal
from aterm.tmux import create_session_argv


def metadata(name: str) -> dict:
    result = subprocess.run(
        ["/usr/bin/tmux", "-N", "-L", "aterm", "display-message", "-p", "-t", "=" + name + ":",
         "#{pane_id} #{pane_pid} #{pid}"], capture_output=True, text=True, timeout=3, check=True,
    )
    pane, pid, server = result.stdout.strip().split()
    raw = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return {"pane": pane, "pid": int(pid), "server": int(server), "start_ticks": int(raw[19])}


def stage(root: Path, output: Path, reopen: bool) -> int:
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk, GLib
    from aterm.app import create_application
    from aterm.supervisor_state import current_supervisor

    app = create_application("/usr/bin/tmux")
    deadline = time.monotonic() + 40
    requested = False
    normal_focus = None
    error = []
    result = {}

    def observe() -> bool:
        nonlocal requested, normal_focus
        try:
            if time.monotonic() > deadline:
                raise AssertionError("panel observation deadline")
            if app.window is None or not app.window.get_mapped():
                return GLib.SOURCE_CONTINUE
            normal = app.workspace.tab_for("p_probe", "t_probe")
            if normal is None or not normal._attached:
                return GLib.SOURCE_CONTINUE
            if not requested:
                app.navigator.select_project("p_probe")
                normal.grab_focus()
                normal_focus = app.window.get_focus()
                if not reopen:
                    app.supervisor.button.clicked()
                requested = True
                return GLib.SOURCE_CONTINUE
            tab = app.supervisor._tab
            sample = app.resources._sample
            if tab is None or not tab._attached or sample is None:
                return GLib.SOURCE_CONTINUE
            if not any(p.project_id == "p_probe" and p.cpu is not None for p in sample.processes):
                return GLib.SOURCE_CONTINUE
            assert app.window.get_focus() is normal_focus, "background panel stole keyboard focus"
            terminal = current_supervisor(app.state)
            assert terminal.id == tab.terminal.id
            identity = metadata(terminal.session_name)
            normal_identity = metadata("aterm_t_probe")
            assert (root / "input.bin").read_bytes() == b"", "monitoring sent foreground input"
            assert app.right_panel.get_visible()
            total_height = app.right_panel.get_allocated_height()
            top_height = app.supervisor.get_allocated_height()
            assert abs(top_height - total_height / 2) <= 8, (top_height, total_height)
            app.navigator.select_project("p_other")
            assert metadata(terminal.session_name) == identity
            app.navigator.select_project("p_probe")
            result.update(
                display=os.environ.get("GDK_BACKEND"), supervisor=identity, normal=normal_identity,
                supervisor_session=terminal.session_name, zero_foreground_input=True,
                keyboard_focus_preserved=True, project_switch_preserved=True,
                panel_height=total_height, supervisor_height=top_height,
                process_rows=len(app.resources.model), host=app.resources.host.get_text(),
                freshness=app.resources.freshness.get_text(),
                events=[event.text(diagnostic=True) for event in sample.events],
                project_indicator=app.navigator._resource_badges.get("p_probe"),
            )
            if os.environ.get("GDK_BACKEND") == "x11":
                image = Gdk.pixbuf_get_from_window(app.window.get_window(), 0, 0,
                                                 app.window.get_allocated_width(),
                                                 app.window.get_allocated_height())
                image.savev(str(output / ("reopened.png" if reopen else "panels.png")), "png", [], [])
            app.on_quit()
            return GLib.SOURCE_REMOVE
        except Exception as failure:
            error.append(repr(failure))
            if app.window:
                app.window.destroy()
            app.quit()
            return GLib.SOURCE_REMOVE

    app.connect("activate", lambda *_: GLib.timeout_add(100, observe))
    code = app.run(["aterm-panel-acceptance"])
    result["errors"] = error
    (output / ("reopened.json" if reopen else "first.json")).write_text(json.dumps(result, indent=2))
    if error:
        raise RuntimeError(error)
    return code


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--stage", choices=("first", "reopen"))
    parser.add_argument("--root", type=Path)
    args = parser.parse_args()
    if args.stage:
        return stage(args.root, args.output, args.stage == "reopen")
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="aterm-panels-live-") as directory:
        root = Path(directory)
        for variable, name in (("XDG_CONFIG_HOME", "config"), ("TMUX_TMPDIR", "tmux"),
                               ("ATERM_TELEMETRY_RUNTIME", "runtime")):
            (root / name).mkdir(mode=0o700)
            os.environ[variable] = str(root / name)
        os.environ.pop("TMUX", None)
        os.environ["ATERM_NO_SCOPE"] = "1"
        os.environ["ATERM_DISABLE_UPDATE_CHECK"] = "1"
        probe = Terminal("t_probe", "Synthetic reader")
        state = AppState([Group("g_probe", "Panel acceptance", [
            Project("p_probe", "Demo project", str(root), [probe]),
            Project("p_other", "Other project", str(root)),
        ])])
        save_config(resolve_config_path(), state)
        (root / "input.bin").write_bytes(b"")
        actor = root / "actor.py"
        actor.write_text("import os,select,sys,time,tty\n"
                         "tty.setraw(0)\nheld=bytearray(32*1024*1024)\n"
                         "print('Synthetic reader ready',flush=True)\n"
                         "end=time.monotonic()+100\n"
                         "while time.monotonic()<end:\n"
                         " if select.select([0],[],[],0.2)[0]:\n"
                         f"  with open({str(root / 'input.bin')!r},'ab') as f: f.write(os.read(0,4096))\n")
        try:
            subprocess.run(create_session_argv("/usr/bin/tmux", probe.session_name, str(root))
                           + [sys.executable, str(actor)], check=True, capture_output=True, timeout=5)
            original = metadata(probe.session_name)
            for phase in ("first", "reopen"):
                subprocess.run([sys.executable, "-m", "tests.acceptance.supervisor_resources_live", str(args.output), "--stage", phase,
                                "--root", str(root)], check=True, timeout=45)
                assert metadata(probe.session_name) == original
            first = json.loads((args.output / "first.json").read_text())
            second = json.loads((args.output / "reopened.json").read_text())
            assert first["supervisor"] == second["supervisor"]
            assert first["normal"] == second["normal"]
            assert (root / "input.bin").read_bytes() == b""
            print(json.dumps({"display": first["display"], "result": "Pass",
                              "normal_pane_preserved": True, "supervisor_pane_preserved": True,
                              "gui_restart": True, "zero_foreground_input": True}))
        finally:
            # This exact private socket root was created above by this invocation.
            subprocess.run(["/usr/bin/tmux", "-L", "aterm", "kill-server"],
                           capture_output=True, timeout=5, check=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
