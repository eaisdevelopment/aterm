"""Measure ATerm startup, tab switching and idle cost in private sessions."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

from isolation import require_isolated_environment

SAMPLE_SECONDS = 2
RECORD = "Scale fixture ready"
PRODUCER = """
import sys
import time

print("Scale fixture ready", flush=True)
for tick in range(240):
    time.sleep(0.5)
    if sys.argv[1] == "streaming":
        print(f"Sample line {tick}", flush=True)
"""


def process_sample(pid: int) -> tuple[int, float]:
    """Return resident KiB and cumulative CPU seconds for this process."""
    status = Path(f"/proc/{pid}/status").read_text()
    rss = next(int(row.split()[1]) for row in status.splitlines() if row.startswith("VmRSS:"))
    fields = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    ticks = int(fields[11]) + int(fields[12])
    return rss, ticks / os.sysconf("SC_CLK_TCK")


def measure(root: Path, count: int, mode: str) -> dict:
    from aterm import __version__
    from aterm.config import resolve_config_path, save_config
    from aterm.model import AppState, Group, Project, Terminal
    from aterm.tmux import create_session_argv, kill_session_argv, resolve_tmux_path

    path = resolve_tmux_path()
    if path is None:
        raise RuntimeError("tmux is required")
    tmux = [path, "-L", "aterm"]

    def query(*args: str) -> str:
        return subprocess.check_output([*tmux, *args], text=True, timeout=5).strip()

    projects = []
    created = []
    try:
        for number in range(4):
            directory = root / f"project-{number}"
            directory.mkdir()
            terminals = [
                Terminal(f"t_scale_{number}_{index}", f"Terminal {index + 1}")
                for index in range(count // 4)
            ]
            projects.append(Project(f"p_scale_{number}", f"Project {number + 1}",
                                    str(directory), terminals))
            for terminal in terminals:
                subprocess.run(
                    [*create_session_argv(path, terminal.session_name, str(directory)),
                     sys.executable, "-c", PRODUCER, mode],
                    check=True, timeout=5,
                )
                created.append(terminal.session_name)
        group = Group("g_scale", "Scale sample", projects)
        save_config(resolve_config_path(), AppState([group]))
        tmux_pid = int(query("display-message", "-p", "#{pid}"))
        start = time.monotonic()
        from aterm.app import create_application
        from gi.repository import GLib, Vte

        app = create_application(path)
        if not app.register(None) or app.get_is_remote():
            raise RuntimeError("expected an independent ATerm instance on a private bus")
        app.do_activate()
        window = app.window
        context = GLib.MainContext.default()

        def wait_for(predicate) -> None:
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                context.iteration(False)
                if predicate():
                    return
                time.sleep(0.002)
            raise RuntimeError("timed out waiting for an attached and focused terminal")

        def switch(project: Project) -> None:
            app.navigator.select_project(project.id)

            def usable() -> bool:
                terminal_id = app.workspace.current_terminal_id(project.id)
                tab = app.workspace.tab_for(project.id, terminal_id)
                vte = tab._vte if tab is not None else None
                if vte is None or not vte.get_mapped() or window.get_focus() is not vte:
                    return False
                text = vte.get_text_format(Vte.Format.TEXT) or ""
                return RECORD in text or "Sample line" in text

            wait_for(usable)

        try:
            wait_for(lambda: all(
                app.workspace.tab_for(project.id, project.terminals[0].id) is not None
                for project in projects
            ))
            switch(projects[0])
            startup = (time.monotonic() - start) * 1000
            samples = []
            for project in projects[1:] * 4:
                switched = time.monotonic()
                switch(project)
                samples.append((time.monotonic() - switched) * 1000)
            def client_count() -> int:
                return len(query("list-clients", "-F", "#{client_pid}").splitlines())

            wait_for(lambda: client_count() == count)
            gui = os.getpid()
            before = [process_sample(pid)[1] for pid in (gui, tmux_pid)]
            interval_start = time.monotonic()
            loop = GLib.MainLoop()

            def finish() -> bool:
                loop.quit()
                return GLib.SOURCE_REMOVE

            GLib.timeout_add(SAMPLE_SECONDS * 1000, finish)
            loop.run()
            elapsed = time.monotonic() - interval_start
            after = [process_sample(pid) for pid in (gui, tmux_pid)]
            return {
                "date": datetime.now(timezone.utc).date().isoformat(),
                "commit": subprocess.check_output(["git", "rev-parse", "HEAD"],
                                                   text=True, timeout=5).strip(),
                "version": __version__,
                "display": window.get_display().__gtype__.name,
                "terminals": count,
                "output": mode,
                "startup_ms": round(startup, 1),
                "median_switch_ms": round(statistics.median(samples), 1),
                "max_switch_ms": round(max(samples), 1),
                "gui_rss_kib": after[0][0],
                "tmux_rss_kib": after[1][0],
                "attached": client_count(),
                "gui_cpu_percent": round(100 * (after[0][1] - before[0]) / elapsed, 1),
                "tmux_cpu_percent": round(100 * (after[1][1] - before[1]) / elapsed, 1),
            }
        finally:
            window.destroy()
    finally:
        for session in created:
            subprocess.run(kill_session_argv(path, session), capture_output=True, timeout=5)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("terminals", type=int, choices=(12, 24, 48))
    parser.add_argument("output", choices=("idle", "streaming"))
    args = parser.parse_args()
    require_isolated_environment(__file__)
    with tempfile.TemporaryDirectory(prefix="aterm-scale-") as directory:
        print(json.dumps(measure(Path(directory), args.terminals, args.output)))


if __name__ == "__main__":
    main()
