"""Compare real 1.0/candidate close controllers inside the private replay fixture.

Only the root-marked, capped Docker UID may launch work. Each product imports
in a fresh process and each workload lives in its own verified replay scope.
Confirmation/widget callbacks are adapters; tmux, procfs, controller work,
pidfds and scope cleanup are real. This is not evidence of physical dialog use.
"""

from __future__ import annotations

import argparse
from concurrent.futures import Future
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import select
import shlex
import signal
import stat
import subprocess
import sys
import tempfile
import time
import traceback
from types import SimpleNamespace
import uuid


BASELINE = "b6ab9d17711b4870f40b42bfc5917b231e114e01"
HERE = Path(__file__).resolve()
MODES = {"success": 0, "failure": 7, "cancel": 143, "timeout": 143}


def helpers():
    """Import adjacent candidate guard code, never anything from a provider HOME."""
    sys.path.insert(0, str(HERE.parent / "core_replay"))
    import common
    import safety
    return common, safety


def private_directory(path: Path, *, create: bool = False) -> None:
    if not path.is_absolute() or path.resolve() != path:
        raise ValueError("literal canonical private path required")
    if create:
        path.mkdir(mode=0o700)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("owned 0700 directory required")


def write_json(path: Path, value: object) -> None:
    data = (json.dumps(value, sort_keys=True) + "\n").encode()
    if len(data) > 131072:
        raise ValueError("bounded fixture record required")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def wait_for(predicate, seconds: float = 8):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.03)
    raise TimeoutError("private fixture readiness deadline exceeded")


@dataclass
class Pinned:
    """An open pidfd and matching birth/cgroup fence, never a bare kill PID."""

    pid: int
    start: int
    group: str
    fd: int

    @classmethod
    def open(cls, pid: int, group: str) -> Pinned:
        _common, safety = helpers()
        before = safety.process_identity(pid)
        if before[1] != group:
            raise ValueError("synthetic process escaped its verified scope")
        fd = os.pidfd_open(pid)
        try:
            if safety.process_identity(pid) != before:
                raise ValueError("process identity changed while pinning")
            return cls(pid, before[0], group, fd)
        except BaseException:
            os.close(fd)
            raise

    def exited(self) -> bool:
        return bool(select.select([self.fd], [], [], 0)[0])

    def evidence(self) -> dict:
        return {"pid": self.pid, "start_ticks": self.start, "cgroup": self.group}

    def reap(self) -> None:
        if self.exited():
            return
        _common, safety = helpers()
        try:
            identity = safety.process_identity(self.pid)
        except (ProcessLookupError, FileNotFoundError):
            if self.exited():
                return
            raise
        if identity != (self.start, self.group):
            if self.exited():
                return
            raise ValueError("refusing changed process identity during cleanup")
        try:
            signal.pidfd_send_signal(self.fd, signal.SIGKILL)
        except ProcessLookupError:
            if self.exited():
                return
            raise
        if not select.select([self.fd], [], [], 2)[0]:
            raise TimeoutError("owned synthetic process did not exit")

    def close(self) -> None:
        os.close(self.fd)


def tmux(environment: dict, *arguments: str) -> str:
    return subprocess.check_output(["/usr/bin/tmux", "-L", "aterm", *arguments], env=environment,
                                   text=True, stderr=subprocess.PIPE, timeout=5).strip()


def pane(environment: dict, session: str) -> dict:
    values = tmux(environment, "display-message", "-p", "-t", "=" + session + ":",
                  "#{pid}|#{session_id}|#{session_created}|#{pane_id}|#{pane_pid}").split("|")
    if len(values) != 5:
        raise ValueError("incomplete private pane identity")
    return {"server": int(values[0]), "session": values[1], "created": int(values[2]),
            "pane": values[3], "pid": int(values[4])}


def tree(root_pid: int, group: str) -> list[Pinned]:
    """Walk only descendants of the synthetic pane, bounded to 32 known nodes."""
    _common, safety = helpers()
    pending, pinned, seen = [root_pid], [], set()
    try:
        while pending:
            pid = pending.pop()
            if pid in seen or len(seen) >= 32:
                raise ValueError("unexpected synthetic process tree")
            seen.add(pid)
            item = Pinned.open(pid, group)
            pinned.append(item)
            text = safety.read_file(Path(f"/proc/{pid}/task/{pid}/children"), 4096)
            children = [int(value) for value in text.split()]
            if len(children) > 16 or safety.process_identity(pid) != (item.start, item.group):
                raise ValueError("unstable synthetic ancestry")
            for child in children:
                raw = safety.read_file(Path(f"/proc/{child}/stat"), 16384)
                fields = raw.rsplit(") ", 1)[1].split()
                if int(fields[1]) != pid:
                    raise ValueError("synthetic child changed parent")
            pending.extend(children)
        return pinned
    except BaseException:
        for item in pinned:
            item.close()
        raise


def fixture_environment(root: Path) -> dict[str, str]:
    environment = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1",
                   "ATERM_NO_SCOPE": "1", "SHELL": "/bin/sh"}
    for variable, name in (("HOME", "home"), ("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"),
                           ("XDG_STATE_HOME", "state"), ("XDG_CACHE_HOME", "cache"),
                           ("XDG_RUNTIME_DIR", "runtime"), ("TMUX_TMPDIR", "tmux")):
        path = root / name
        private_directory(path, create=True)
        environment[variable] = str(path)
    environment["ATERM_TELEMETRY_RUNTIME"] = environment["XDG_RUNTIME_DIR"]
    return environment


def validate_baseline(candidate: Path, baseline: Path) -> dict:
    """Verify all baseline package bytes against the pinned Git tree, not a label."""
    common, _safety = helpers()
    if not baseline.is_absolute() or baseline.resolve() != baseline:
        raise ValueError("canonical pinned baseline export required")
    for directory in (baseline, *baseline.parents):
        info = directory.lstat()
        sticky = directory in (Path("/tmp"), Path("/var/tmp")) and info.st_uid == 0 and info.st_mode & stat.S_ISVTX
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, os.getuid())
                or (info.st_mode & 0o022 and not sticky)):
            raise ValueError("unsafe baseline source ancestry")
    _common, safety = helpers()
    marker = safety.read_file(baseline / "_version.txt", 256).splitlines()
    if marker != ["1.0.0", BASELINE]:
        raise ValueError("wrong baseline export marker")
    entries = common.git(candidate, "ls-tree", "-r", BASELINE, "--", "aterm").splitlines()
    expected, digests = set(), {}
    for entry in entries:
        header, relative = entry.split("\t", 1)
        mode, kind, oid = header.split()
        if kind != "blob" or mode not in ("100644", "100755"):
            raise ValueError("baseline package must contain only regular Git blobs")
        path = baseline / relative
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, os.getuid())
                or info.st_mode & 0o022 or info.st_size > 2 * 1024**2 or path.resolve() != path):
            raise ValueError("unsafe baseline package file")
        data = path.read_bytes()
        actual = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if actual != oid:
            raise ValueError("baseline package bytes differ from pinned 1.0.0")
        expected.add(relative)
        digests[relative] = oid
    actual_files = set()
    for directory, folders, files in os.walk(baseline / "aterm", followlinks=False):
        details = Path(directory).lstat()
        if (not stat.S_ISDIR(details.st_mode) or details.st_uid not in (0, os.getuid()) or details.st_mode & 0o022):
            raise ValueError("unsafe baseline package directory")
        for name in folders:
            if (Path(directory) / name).is_symlink():
                raise ValueError("symlink baseline package directory")
        actual_files.update(str((Path(directory) / name).relative_to(baseline)) for name in files)
    if not expected or actual_files != expected:
        raise ValueError("baseline package inventory differs from pinned tree")
    return {"revision": BASELINE, "version": "1.0.0", "package_blobs": digests}


def import_product(source: Path, version: str) -> None:
    sys.path.insert(0, str(source))
    import aterm
    if Path(aterm.__file__).resolve() != source / "aterm/__init__.py" or aterm.__version__ != version:
        raise ValueError("product import is outside the verified export")


def payload(root: Path, token: str, *, leaf: bool, nonce: str, sha: str, scope: str | None) -> None:
    """Known synthetic hangup-resistant processes, with no daemonization or input."""
    common, safety = helpers()
    common.fixture_guard(nonce, sha, scope=scope)
    if not re.fullmatch(r"[0-9a-f]{32}", token):
        raise ValueError("literal synthetic nonce required")
    private_directory(root)
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    if leaf:
        started, group = safety.process_identity(os.getpid())
        write_json(root / (token + ".leaf.json"), {"token": token, "pid": os.getpid(),
                                                  "start_ticks": started, "cgroup": group,
                                                  "inherited_scope_matches": os.environ.get("ATERM_ACCEPTANCE_SCOPE") == scope})
    else:
        subprocess.Popen(["/usr/bin/python3", str(HERE), "payload", "--root", str(root),
                          "--token", token, "--nonce", nonce, "--sha", sha,
                          *(("--scope", scope) if scope else ()), "--leaf"], stdin=subprocess.DEVNULL)
    # Finite even if the parent and its verified service both disappear.
    time.sleep(900)


def launch_tree(root: Path, environment: dict, session: str, wrapped: bool, group: str) -> tuple[dict, list[Pinned]]:
    token = uuid.uuid4().hex
    unit = Path(group).name
    command = ["/usr/bin/python3", str(HERE), "payload", "--root", str(root), "--token", token,
               "--nonce", environment["ATERM_COMPARISON_NONCE"], "--sha", environment["ATERM_COMPARISON_SHA"],
               *(("--scope", unit) if unit.endswith(".scope") else ())]
    if wrapped:
        command = ["/usr/bin/script", "-qef", "-c", shlex.join(command), "/dev/null"]
    tmux(environment, "-f", "/dev/null", "new-session", "-d", "-s", session, *command)
    common, _safety = helpers()
    ready = root / (token + ".leaf.json")
    wait_for(ready.is_file)
    leaf = common.load_json(ready, 4096)
    if leaf["token"] != token or leaf["cgroup"] != group:
        raise ValueError("synthetic leaf identity differs")
    print(json.dumps({"comparison_guard_context": 1, "session": session,
                      "explicit_scope": unit if unit.endswith(".scope") else None,
                      "inherited_scope_matches": leaf["inherited_scope_matches"]}), flush=True)
    identity = pane(environment, session)
    pinned = tree(identity["pid"], group)
    if not any(item.pid == leaf["pid"] and item.start == leaf["start_ticks"] for item in pinned):
        for item in pinned:
            item.close()
        raise ValueError("registered leaf is not in the pane's pinned ancestry")
    return identity, pinned


def close_controller(source: Path, root: Path, environment: dict, session: str) -> dict:
    """Call actual TerminalClose.start; adapt presentation only, never process work."""
    from aterm import dialogs
    from aterm.config import save_config
    from aterm.model import AppState, Group, Project, Terminal
    from aterm.state import StateStore
    from aterm.terminal_close import TerminalClose
    terminal = Terminal(session.removeprefix("aterm_"), "Synthetic close target")
    if terminal.session_name != session:
        raise ValueError("model session name differs from synthetic target")
    project = Project("p_comparison", "Private comparison", str(root), [terminal])
    store = StateStore(AppState([Group("g_comparison", "Private fixture", [project])]))
    config = Path(environment["XDG_CONFIG_HOME"]) / "aterm/config.json"
    config.parent.mkdir(mode=0o700)
    save_config(config, store.layout)
    confirmations, warnings = [], []
    def confirm(_window, _name, target, processes, *, live):
        confirmations.append({"session": target, "live": live, "process_count": len(processes)})
        return True
    dialogs.confirm_close = confirm
    dialogs.show_error = lambda _window, title, _detail: warnings.append(title)
    def submit(work, done, *arguments):
        result = Future()
        try:
            result.set_result(work())
        except Exception as error:
            result.set_exception(error)
        done(result, *arguments)
    workspace = SimpleNamespace(tab_for=lambda *_: None, remove_terminal=lambda *_a, **_k: None,
                                refresh_grid=lambda: None, focus_epoch=0)
    controller = TerminalClose(store, workspace, persist=lambda state: save_config(config, state),
        window=lambda: None, tmux_path=lambda: "/usr/bin/tmux", closing=lambda: False,
        begin=store.claim_operation, attach=lambda *_a, **_k: None, refresh_overview=lambda: None,
        submit=submit)
    controller.start(terminal.id)
    if len(confirmations) != 1 or not confirmations[0]["live"] or store.terminal(terminal.id) is not None:
        raise AssertionError("actual product controller did not confirm and remove the exact record")
    if any(title != "Processes may still be running" for title in warnings):
        raise AssertionError("actual product controller reported a close failure")
    return {"public_api": "aterm.terminal_close.TerminalClose.start", "module": str(source / "aterm/terminal_close.py"),
            "confirmation": confirmations, "uncertain_survivor_warning": bool(warnings),
            "presentation": "programmatic confirmation and widget adapter; no physical GTK claim"}


def worker(args: argparse.Namespace) -> int:
    common, _safety = helpers()
    proof = common.fixture_guard(args.nonce, args.sha, scope=os.environ["ATERM_ACCEPTANCE_SCOPE"])
    private_directory(args.root)
    import_product(args.source, args.version)
    environment = dict(os.environ)
    pinned = []
    server = None
    try:
        adjacent, neighbors = launch_tree(args.root, environment, "aterm_t_adjacent", False, proof["cgroup"])
        pinned.extend(neighbors)
        server = Pinned.open(adjacent["server"], proof["cgroup"])
        targets = []
        for style in ((args.style,) if args.kind == "product" else ("direct", "wrapped")):
            identity, processes = launch_tree(args.root, environment, "aterm_t_" + style, style == "wrapped", proof["cgroup"])
            targets.append((style, identity, processes))
            pinned.extend(processes)
        if args.kind == "harness":
            write_json(args.root / "ready.json", {"revision": args.product_sha, "version": args.version,
                "scope": proof, "processes": [item.evidence() for item in [server, *pinned]],
                "common_new_harness": True, "product_close_invoked": False})
            wait_for((args.root / "finish").is_file, 30)
            return MODES[args.mode]
        style, identity, processes = targets[0]
        result = close_controller(args.source, args.root, environment, "aterm_t_" + style)
        wait_for(lambda: not tmux(environment, "list-sessions", "-F", "#{session_name}").splitlines().count("aterm_t_" + style))
        time.sleep(0.5)
        survivors = [item.evidence() for item in processes if not item.exited()]
        preserved = pane(environment, "aterm_t_adjacent") == adjacent and all(not item.exited() for item in neighbors)
        record = {"check": "016.SC005.product-close", "pass": preserved and (args.product_sha == BASELINE or not survivors),
            "revision": args.product_sha, "version": args.version, "style": style, "pane_before": identity,
            "processes_before": [item.evidence() for item in processes], "survivors_after_product_close": survivors,
            "survivor_ownership": "harness-proven synthetic ancestry; baseline differences retained",
            "adjacent_preserved": preserved, "scope": proof, **result}
        write_json(args.root / "product.json", record)
        print(json.dumps(record), flush=True)
        if not record["pass"]:
            raise AssertionError("candidate attributable survivors or damaged adjacent process")
        return 0
    finally:
        # Harness modes intentionally leave children to the scope's real cleanup.
        if args.kind == "product":
            if server is not None and not server.exited():
                if pane(environment, "aterm_t_adjacent")["server"] != server.pid:
                    raise ValueError("refusing changed private server")
                tmux(environment, "kill-server")
            for item in reversed(pinned):
                item.reap()
            if server is not None:
                server.reap()
        for item in [*pinned, *([server] if server else [])]:
            item.close()


def outcome(mode: str, returncode: int, timed_out: bool, cleanup: dict, survivors: list) -> bool:
    """No label alone can turn an unexpected exit or uncertain cleanup into pass."""
    return (mode in MODES and returncode == MODES[mode] and timed_out == (mode == "timeout")
            and cleanup.get("verified") is True and cleanup.get("empty") is True
            and cleanup.get("scope_failed") is False and not survivors)


def scope_command(args: argparse.Namespace, case: Path, source: Path, version: str,
                  product_sha: str, kind: str, variant: str) -> list[str]:
    return ["/usr/bin/python3", str(HERE.parent / "core_replay/scope.py"), "--nonce", args.nonce,
        "--sha", args.sha, "--attempt", case.name, "--permit", str(case / "permit.json"), "--",
        # tmux's optional user-bus integration must not move synthetic panes
        # out of this verified scope. Guard queries pin the manager separately.
        "/usr/bin/dbus-run-session", "--config-file=" + str(HERE.parent / "isolated-session.conf"), "--",
        "/usr/bin/python3", str(HERE), "worker", "--nonce", args.nonce, "--sha", args.sha,
        "--source", str(source), "--version", version, "--product-sha", product_sha,
        "--root", str(case), "--kind", kind, "--" + ("style" if kind == "product" else "mode"), variant]


def cleanup_record(path: Path, attempt: str, *, candidate: str | None = None,
                   nonce: str | None = None, version: str | None = None) -> dict:
    records = [json.loads(line) for line in path.read_text().splitlines() if line.startswith("{")]
    values = [item for item in records if item.get("core_replay_cleanup") == 1 and item.get("attempt") == attempt]
    if len(values) != 1:
        raise ValueError("missing exact attempt cleanup receipt")
    if candidate is not None:
        scopes = [item for item in records if item.get("core_replay_scope") == 1 and item.get("attempt") == attempt]
        if (len(scopes) != 1 or scopes[0].get("unit") != values[0].get("unit")
                or scopes[0].get("candidate") != candidate or scopes[0].get("nonce") != nonce
                or values[0].get("candidate") != candidate or values[0].get("nonce") != nonce
                or values[0].get("version") != version):
            raise ValueError("scope and cleanup receipt identities differ")
    return values[0]


def run(args: argparse.Namespace) -> int:
    common, safety = helpers()
    proof = common.fixture_guard(args.nonce, args.sha)
    common.check_checkout(args.candidate, args.sha, args.version)
    if HERE != args.candidate / "tests/acceptance/core_teardown_comparison_live.py":
        raise ValueError("execute comparison from the exact candidate checkout")
    baseline = validate_baseline(args.candidate, args.baseline)
    private_directory(args.output, create=True)
    # Short private runtime paths avoid tmux's AF_UNIX path length limit.
    adjacent_root = Path(tempfile.mkdtemp(prefix="ct-a-", dir="/tmp"))
    environment = fixture_environment(adjacent_root)
    environment.update(ATERM_COMPARISON_NONCE=args.nonce, ATERM_COMPARISON_SHA=args.sha)
    adjacent, neighbors = launch_tree(adjacent_root, environment, "aterm_t_adjacent", False, proof["cgroup"])
    server = Pinned.open(adjacent["server"], proof["cgroup"])
    records = []
    try:
        for source, version, revision in ((args.baseline, "1.0.0", BASELINE), (args.candidate, args.version, args.sha)):
            for kind, variants in (("product", ("direct", "wrapped")), ("harness", tuple(MODES))):
                for variant in variants:
                    case = Path(tempfile.mkdtemp(prefix="ct-", dir="/tmp"))
                    child_env = fixture_environment(case)
                    child_env.update(ATERM_COMPARISON_NONCE=args.nonce, ATERM_COMPARISON_SHA=args.sha,
                        ATERM_REPLAY_VERSION=args.version, DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/12345/bus")
                    log = args.output / (revision[:12] + "-" + kind + "-" + variant + ".log")
                    pins = []
                    timed_out = False
                    code = None
                    with log.open("xb") as stream:
                        process = subprocess.Popen(scope_command(args, case, source, version, revision, kind, variant),
                            env=child_env, cwd=args.candidate, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT)
                        try:
                            if kind == "harness":
                                ready = case / "ready.json"
                                wait_for(lambda: ready.is_file() or process.poll() is not None)
                                info = common.load_json(ready)
                                if info["revision"] != revision or info["version"] != version:
                                    raise ValueError("wrong product harness identity")
                                for value in info["processes"]:
                                    item = Pinned.open(value["pid"], info["scope"]["cgroup"])
                                    pins.append(item)
                                    if item.start != value["start_ticks"]:
                                        raise ValueError("changed ready process identity")
                                if variant == "cancel":
                                    process.terminate()
                                elif variant != "timeout":
                                    (case / "finish").touch(mode=0o600)
                                try:
                                    code = process.wait(timeout=2 if variant == "timeout" else 15)
                                except subprocess.TimeoutExpired:
                                    if variant != "timeout":
                                        raise
                                    timed_out = True
                                    process.terminate()
                                    code = process.wait(timeout=15)
                            else:
                                code = process.wait(timeout=30)
                            cleanup = cleanup_record(log, case.name, candidate=args.sha, nonce=args.nonce, version=args.version)
                            survivors = [item.evidence() for item in pins if not item.exited()]
                            preserved = pane(environment, "aterm_t_adjacent") == adjacent and all(not item.exited() for item in neighbors)
                            if kind == "product":
                                if code != 0:
                                    raise AssertionError("product worker did not complete; inspect its bounded log")
                                record = common.load_json(case / "product.json")
                                passed = (code == 0 and record["pass"] and cleanup.get("verified") is True
                                          and cleanup.get("empty") is True and cleanup.get("scope_failed") is False)
                            else:
                                record = {"mode": variant, "returncode": code, "deadline_expired": timed_out,
                                          "survivors": survivors, "common_new_harness": True,
                                          "product_close_invoked": False}
                                passed = outcome(variant, code, timed_out, cleanup, survivors)
                            record.update(revision=revision, version=version, kind=kind, cleanup=cleanup,
                                          outer_adjacent_preserved=preserved, private_state=str(case))
                            record["pass"] = bool(passed and preserved)
                            records.append(record)
                            write_json(args.output / (log.stem + ".json"), record)
                            if not passed or not preserved:
                                raise AssertionError("comparison or owned teardown verification failed")
                        except Exception as error:
                            write_json(args.output / (log.stem + ".failure.json"), {
                                "pass": False, "revision": revision, "version": version, "kind": kind,
                                "variant": variant, "failure": type(error).__name__, "private_state": str(case),
                                "worker_exit": code,
                                "tracked_live_before_final_cleanup": [item.evidence() for item in pins if not item.exited()],
                                "unobserved_survivors": "unknown; incomplete attempt is not proof of absence"})
                            raise
                        finally:
                            if process.poll() is None:
                                process.terminate()
                                try:
                                    process.wait(timeout=15)
                                except subprocess.TimeoutExpired:
                                    process.kill()
                                    process.wait(timeout=3)
                            for item in pins:
                                item.reap()
                                item.close()
        common.check_checkout(args.candidate, args.sha, args.version)
        write_json(args.output / "summary.json", {"candidate": args.sha, "version": args.version,
            "baseline": baseline, "fixture": proof, "records": records, "pass": len(records) == 12,
            "physical_dialog_input": "not tested; real close controller with presentation adapter",
            "harness_provenance": "new common bounded harness for both products; no historical harness claim"})
        return 0
    finally:
        if not server.exited():
            if safety.process_identity(server.pid) != (server.start, server.group):
                raise ValueError("adjacent server identity changed")
            tmux(environment, "kill-server")
        for item in neighbors:
            item.reap()
        if server is not None:
            server.reap()
        for item in [*neighbors, server]:
            item.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    parent = commands.add_parser("run")
    parent.add_argument("--candidate", type=Path, required=True)
    parent.add_argument("--baseline", type=Path, required=True)
    parent.add_argument("--output", type=Path, required=True)
    for item in (parent,):
        item.add_argument("--sha", required=True)
        item.add_argument("--nonce", required=True)
        item.add_argument("--version", required=True)
    child = commands.add_parser("worker")
    for name in ("nonce", "sha", "version", "product-sha"):
        child.add_argument("--" + name, required=True)
    child.add_argument("--source", type=Path, required=True)
    child.add_argument("--root", type=Path, required=True)
    child.add_argument("--kind", choices=("product", "harness"), required=True)
    child.add_argument("--style", choices=("direct", "wrapped"))
    child.add_argument("--mode", choices=tuple(MODES))
    synthetic = commands.add_parser("payload")
    synthetic.add_argument("--root", type=Path, required=True)
    synthetic.add_argument("--token", required=True)
    synthetic.add_argument("--nonce", required=True)
    synthetic.add_argument("--sha", required=True)
    synthetic.add_argument("--scope")
    synthetic.add_argument("--leaf", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.action == "run":
            return run(args)
        if args.action == "worker":
            return worker(args)
        payload(args.root, args.token, leaf=args.leaf, nonce=args.nonce, sha=args.sha, scope=args.scope)
        return 0
    except Exception as error:
        # No argv, environments, terminal contents or free-form product errors.
        sites = [{"file": Path(frame.filename).name, "function": frame.name, "line": frame.lineno}
                 for frame in traceback.extract_tb(error.__traceback__)[-4:]]
        print(json.dumps({"comparison_failed": type(error).__name__, "failure_site": sites}), file=sys.stderr)
        return 125


if __name__ == "__main__":
    raise SystemExit(main())
