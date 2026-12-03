"""Run the QLT-08 recovery soak with a disposable configuration and tmux server.

From the repository root on a private display, for example:

    xvfb-run -a env PYTHONPATH=. GDK_BACKEND=x11 \\
      /usr/bin/python3 tests/acceptance/session_soak.py

Each GUI gets a fresh D-Bus session. The default run kills 200 GUI instances
and relaunches after each kill. JSON lines identify the candidate, the
verified checkpoints, and the final result.
"""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import contextmanager
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import tempfile

from isolation import require_isolated_environment
from session_smoke import tmux_output

from aterm.config import load_config, resolve_config_path, save_config
from aterm.model import AppState, Group, Project, Terminal, iter_projects
from aterm.tmux import TMUX_SERVER, create_session_argv, kill_session_argv, resolve_tmux_path
from tests.waiting import wait_until

ANCHOR = Terminal("t_soak_anchor", "Soak anchor")
DECOY = Terminal("t_soak_anchor_decoy", "Unowned soak decoy")
CHECKPOINTS = ("before-save", "after-save", "after-create", "after-attach")
WORKER = Path(__file__).with_name("session_soak_worker.py")


def report(**data) -> None:
    print(json.dumps(data, sort_keys=True), flush=True)


def require(condition: object, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def sessions(tmux: list[str]) -> dict[str, str]:
    rows = tmux_output([
        *tmux, "list-panes", "-a", "-F", "#{session_name}\t#{session_id}:#{pane_id}:#{pane_pid}"
    ]).splitlines()
    identities = dict(row.split("\t", 1) for row in rows)
    require(len(identities) == len(rows), "a fixture session has more than one pane")
    return identities


def recorded(path: Path) -> set[str]:
    state = load_config(path)
    return {terminal.session_name for project in iter_projects(state)
            for terminal in project.terminals} | {
        item.terminal.session_name for item in state.outside_layout
    }


def wait_for_detach(tmux: list[str]) -> None:
    require(wait_until(lambda: not tmux_output([*tmux, "list-clients"]), timeout=5),
            "an attach client survived the end of its GUI")


@contextmanager
def stopped_server(tmux: list[str]):
    """Signal the server proven to own the socket in our disposable root."""
    local = Path(os.environ["TMUX_TMPDIR"]) / f"tmux-{os.getuid()}" / TMUX_SERVER
    socket, pid = tmux_output([
        *tmux, "display-message", "-p", "-t", f"={ANCHOR.session_name}:",
        "#{socket_path}\t#{pid}",
    ]).split("\t")
    require(Path(socket).resolve() == local.resolve(), f"refusing to signal a server at {socket}")
    descriptor = os.pidfd_open(int(pid))
    try:
        signal.pidfd_send_signal(descriptor, signal.SIGSTOP)
        try:
            yield
        finally:
            signal.pidfd_send_signal(descriptor, signal.SIGCONT)
    finally:
        os.close(descriptor)


def worker(phase: str, log: Path, live: set[str], *, crash: bool = False) -> dict:
    # Kill the Python GUI itself. Let dbus-run-session reap its daemon.
    # The response includes the GUI pid so the wrapper is never the fault target.
    with log.open("w+", encoding="utf-8") as errors:
        command = [
            "dbus-run-session", f"--config-file={WORKER.with_name('isolated-session.conf')}",
            "--", sys.executable, str(WORKER), phase, json.dumps(sorted(live)),
        ]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors, text=True,
                              start_new_session=True) as app:
            try:
                if not select.select([app.stdout], [], [], 24)[0]:
                    raise RuntimeError("GUI checkpoint timed out")
                response = json.loads(app.stdout.readline())
                require(response.get("phase") == phase, f"unexpected GUI checkpoint {response}")
                if crash:
                    pid = int(response["pid"])
                    require(os.getpgid(pid) == app.pid and pid != app.pid,
                            "GUI pid is outside the private D-Bus process group")
                    os.kill(pid, signal.SIGKILL)
                status = app.wait(timeout=8)
                require(status == (128 + signal.SIGKILL if crash else 0),
                        f"unexpected GUI wrapper exit {status}")
                return response
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
                errors.seek(0)
                raise RuntimeError(f"{phase}: {error}\n{errors.read()}") from error
            finally:
                if app.poll() is None:
                    os.killpg(app.pid, signal.SIGKILL)
                    app.wait(timeout=5)


def run(root: Path, cycles: int) -> None:
    binary = resolve_tmux_path()
    require(binary, "tmux is required")
    tmux = [binary, "-L", TMUX_SERVER]
    path = resolve_config_path()
    project = root / "project"
    project.mkdir()
    state = AppState(groups=[Group("g_soak", "Recovery soak", [
        Project("p_soak", "Recovery project", str(project), [ANCHOR]),
    ])])
    anchor = {ANCHOR.session_name}
    stages = Counter()
    save_config(path, state)
    try:
        tmux_output([*create_session_argv(binary, ANCHOR.session_name, str(project)),
                     "/usr/bin/sleep", "1800"])
        tmux_output([*tmux, "set-option", "-g", "default-shell", "/bin/sh"])
        tmux_output([*tmux, "set-option", "-g", "default-command", "/usr/bin/sleep 1800"])
        original = sessions(tmux)
        require(original.keys() == anchor, "the disposable server has an unexpected initial pane")
        output = root / "worker.log"
        report(candidate=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
               display=os.environ.get("GDK_BACKEND"), requested_cycles=cycles)
        for number in range(1, cycles + 1):
            phase = CHECKPOINTS[(number - 1) % len(CHECKPOINTS)]
            try:
                result = worker(phase, output, anchor, crash=True)
                wait_for_detach(tmux)
                candidate = result["session"]
                require(candidate not in anchor, f"creation returned existing session {candidate}")
                expected_records = anchor if phase == "before-save" else anchor | {candidate}
                before_relaunch = sessions(tmux)
                expected_live = anchor | {candidate} if phase in CHECKPOINTS[2:] else anchor
                require(recorded(path) == expected_records, f"wrong records at {phase}")
                require(before_relaunch.keys() == expected_live, f"wrong live sessions at {phase}")
                require(before_relaunch[ANCHOR.session_name] == original[ANCHOR.session_name],
                        "the original pane changed")
                worker("relaunch", output, expected_live)
                wait_for_detach(tmux)
                require(recorded(path) == expected_records, "records changed during relaunch")
                require(sessions(tmux) == before_relaunch, "a live pane changed during relaunch")
                if candidate in expected_live:
                    tmux_output(kill_session_argv(binary, candidate))
                require(sessions(tmux) == original, "cycle cleanup touched the wrong pane")
                save_config(path, state)
                stages[phase] += 1
                report(cycle=number, checkpoint=phase, lost_entries=0, recordless_sessions=0)
            except Exception:
                report(cycle=number, checkpoint=phase, passed=False, completed_cycles=sum(stages.values()))
                raise
        tmux_output(create_session_argv(binary, DECOY.session_name, str(project)))
        worker("layout-fault", output, anchor)
        wait_for_detach(tmux)
        before_stop = sessions(tmux)
        ownership = recorded(path)
        require(ownership == (before_stop.keys() - {DECOY.session_name}),
                "the layout probe did not retain exactly the owned sessions")
        require(len(ownership) == 2, "the layout probe did not create and retain a terminal")
        durable = path.read_bytes()
        with stopped_server(tmux):
            worker("unreachable", output, set())
            require(path.read_bytes() == durable, "an unreachable server changed the configuration")
        require(sessions(tmux) == before_stop, "a pane changed after SIGCONT")
        worker("relaunch", output, anchor)
        require(path.read_bytes() == durable and sessions(tmux) == before_stop,
                "ownership or a pane changed after the server recovered")
        report(checkpoints=dict(stages), completed_cycles=sum(stages.values()),
               lost_entries=0, recordless_sessions=0, lost_edits=0,
               ownership_losses=0, wrong_target_actions=0, write_fault=True,
               stopped_server=True, passed=True)
    finally:
        subprocess.run([*tmux, "kill-server"], capture_output=True, timeout=5)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycles", type=int, default=200)
    args = parser.parse_args()
    if args.cycles < len(CHECKPOINTS):
        parser.error(f"--cycles must be at least {len(CHECKPOINTS)}")
    with tempfile.TemporaryDirectory(prefix="aterm-soak-") as directory:
        root = Path(directory)
        for name, leaf in (("XDG_CONFIG_HOME", "config"), ("TMUX_TMPDIR", "tmux")):
            private = root / leaf
            private.mkdir(mode=0o700)
            os.environ[name] = str(private)
        for name in ("TMUX", "TMUX_PANE", "ENV", "BASH_ENV"):
            os.environ.pop(name, None)
        os.environ["SHELL"] = "/bin/sh"
        require_isolated_environment(__file__)
        try:
            run(root, args.cycles)
        except Exception as error:
            report(passed=False, error=str(error))
            raise


if __name__ == "__main__":
    main()
