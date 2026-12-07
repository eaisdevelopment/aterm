#!/usr/bin/python3
"""Create only a new disposable demo workspace; never reuse an operator profile."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import shlex
import sys
import tempfile

REPOSITORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY))

from aterm.config import ConfigError, save_config  # noqa: E402
from aterm.model import AppState, Group, Project  # noqa: E402

HEARTBEAT = '''"""A visible, harmless process for the GUI-restart demonstration."""
import os
import time

started = time.monotonic()
print(f"Demo worker PID {os.getpid()}. Ctrl+C stops this worker.", flush=True)
try:
    while True:
        print(f"PID={os.getpid()} elapsed={int(time.monotonic() - started)}s", flush=True)
        time.sleep(2)
except KeyboardInterrupt:
    print("Demo worker stopped.")
'''


def populate(root: Path, launcher: Path) -> Path:
    """Populate an exclusively claimed directory and print a reproducible launch script."""
    for name in ("config", "data", "cache", "tmux", "runtime", "projects"):
        (root / name).mkdir(mode=0o700)
    projects = []
    for name, purpose in (("Atlas", "A small application"), ("Beacon", "Project documentation")):
        folder = root / "projects" / name
        folder.mkdir(mode=0o700)
        (folder / "README.md").write_text(
            f"# {name}\n\n{purpose}, using disposable demonstration files.\n\n"
            "## Demo tasks\n\n- Open a terminal here.\n- Edit this file and save.\n"
            "- Find the word workspace.\n\nOne workspace, several projects.\n", encoding="utf-8")
        (folder / "notes.txt").write_text("Release review\nStatus: ready for discussion\n", encoding="utf-8")
        (folder / "heartbeat.py").write_text(HEARTBEAT, encoding="utf-8")
        projects.append(Project(id=f"p_demo_{name.lower()}", name=name, path=str(folder)))
    save_config(root / "config" / "aterm" / "config.json",
                AppState(groups=[Group(id="g_demo", name="Demo", projects=projects)]))
    argv = ["dbus-run-session", "--", "env", "-u", "TMUX", "-u", "TMUX_PANE",
            f"XDG_CONFIG_HOME={root / 'config'}", f"XDG_DATA_HOME={root / 'data'}",
            f"XDG_CACHE_HOME={root / 'cache'}", f"TMUX_TMPDIR={root / 'tmux'}",
            f"ATERM_TELEMETRY_RUNTIME={root / 'runtime'}", "ATERM_DISABLE_UPDATE_CHECK=1",
            str(launcher)]
    script = root / "start-demo.sh"
    script.write_text("#!/bin/sh\nset -eu\nexec " + shlex.join(argv) + "\n", encoding="utf-8")
    script.chmod(0o700)
    (root / "DEMO.txt").write_text(
        "Disposable ATerm demo. No real project data is included.\n\n"
        f"Start or resume: {shlex.quote(str(script))}\n"
        "In Atlas, open a terminal and run: python3 heartbeat.py\n"
        "Quit with sessions running, then use the same launcher to resume.\n"
        "Finish through File > Quit and Close All Sessions; review the demo session list.\n"
        "The directory is deliberately retained. Remove it manually only after the demo ends.\n",
        encoding="utf-8")
    return script


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, help="new directory under an existing parent; never overwritten")
    parser.add_argument("--launcher", type=Path, default=REPOSITORY / "bin" / "aterm",
                        help="ATerm launcher to demonstrate; defaults to this checkout")
    args = parser.parse_args()
    launcher = args.launcher.expanduser().resolve()
    if not launcher.is_file() or not os.access(launcher, os.X_OK):
        parser.error(f"launcher is missing or not executable: {launcher}")
    try:
        if args.directory is None:
            root = Path(tempfile.mkdtemp(prefix="aterm-demo."))
        else:
            root = args.directory.expanduser().absolute()
            root.mkdir(mode=0o700)  # Exclusive claim: existing paths are never adopted.
        script = populate(root, launcher)
    except (OSError, ValueError, ConfigError) as exc:
        print(f"Could not prepare demo: {exc}. Existing profiles were not changed.", file=sys.stderr)
        return 1
    print(f"Demo directory: {root}")
    print(f"Start or resume: {shlex.quote(str(script))}")
    print("No application, terminal, server or network request was started.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
