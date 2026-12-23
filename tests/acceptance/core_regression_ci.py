"""Own one capped, disposable systemd Ubuntu container for full core regression.

No builds/pulls, host installs, profile mounts or host-manager commands. Inputs
are frozen before Docker is contacted. Cleanup and evidence copying address
only the positively labelled exact container ID created by this invocation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET


LABEL = "io.aterm.core-regression"
FIXTURE = "/opt/aterm-core-regression"
EVIDENCE = "/opt/aterm-core-evidence"
BOOT = 'test "$(cat /proc/self/cgroup)" = "0::/"; mount -o remount,rw /sys/fs/cgroup; exec /sbin/init'
EXACT_SHA = re.compile(r"[0-9a-f]{40}\Z")
EXACT_IMAGE = re.compile(r"sha256:[0-9a-f]{64}\Z")
CID = re.compile(r"[0-9a-f]{64}\Z")
REQUIRED_STEPS = {"actual_display", "entrypoint_alive_only", "mapped_window", "pytest",
                  "schema_compatibility", "session_smoke", "lint", "mutation"}


class FixtureError(RuntimeError):
    """The private fixture could not prove its identity, bounds or result."""


def literal_path(path: Path) -> Path:
    if not path.is_absolute() or ".." in path.parts:
        raise FixtureError("paths must be literal absolute paths")
    cursor = Path("/")
    for name in path.parts[1:]:
        cursor /= name
        if cursor.is_symlink():
            raise FixtureError("symlink input/output paths are unsupported")
    return path


def freeze(source: Path, destination: Path, maximum: int = 512 * 1024 * 1024) -> str:
    literal_path(source)
    descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= maximum:
            raise FixtureError("input must be a bounded nonempty regular file")
        digest = hashlib.sha256()
        with destination.open("xb") as output:
            os.chmod(destination, 0o600)
            count = 0
            while chunk := os.read(descriptor, 1024 * 1024):
                count += len(chunk)
                if count > maximum:
                    raise FixtureError("input grew beyond its bound")
                digest.update(chunk)
                output.write(chunk)
        after = os.fstat(descriptor)
        if (count != before.st_size or (before.st_size, before.st_mtime_ns, before.st_ctime_ns)
                != (after.st_size, after.st_mtime_ns, after.st_ctime_ns)):
            raise FixtureError("input changed while being frozen")
        return digest.hexdigest()
    finally:
        os.close(descriptor)


def create_command(image: str, cidfile: Path, nonce: str) -> list[str]:
    return ["docker", "create", "--cidfile", str(cidfile), "--pull=never", "--network=bridge",
            "--label", LABEL + "=" + nonce, "--user=0:0", "--memory=2g", "--memory-swap=2g", "--cpus=2",
            "--pids-limit=512", "--cgroupns=private", "--cap-add=SYS_ADMIN",
            "--security-opt=seccomp=unconfined", "--security-opt=apparmor=unconfined",
            "--tmpfs=/run", "--tmpfs=/run/lock", "--entrypoint=/bin/bash", image, "-euc", BOOT]


def service_command(phase: str, nonce: str, revision: str) -> list[str]:
    if phase not in ("prepare", "root"):
        raise FixtureError("unknown fixture phase")
    seconds = 600 if phase == "prepare" else 900
    return ["systemd-run", "--system", "--wait", "--pipe", "--collect", "--no-ask-password",
            "--expand-environment=no", "--unit=aterm-core-" + phase + "-" + nonce + ".service",
            "--property=Type=exec", "--property=MemoryMax=1792M", "--property=MemorySwapMax=0",
            "--property=TasksMax=448", "--property=RuntimeMaxSec=" + str(seconds),
            "--property=TimeoutStopSec=5", "--property=KillMode=control-group",
            "--property=OOMPolicy=kill", "--property=SendSIGKILL=yes",
            "--setenv=PYTHONDONTWRITEBYTECODE=1", "--", "/usr/bin/python3", "-I",
            FIXTURE + "/core_regression_live.py", "--" + phase, "--nonce", nonce,
            "--revision", revision]


def validate_container(details: dict, cid: str, nonce: str, image: str) -> None:
    validate_identity(details, cid, nonce, image)
    host = details.get("HostConfig", {})
    if (host.get("Memory") != 2 * 1024**3 or host.get("MemorySwap") != 2 * 1024**3
            or host.get("NanoCpus") != 2 * 10**9 or host.get("PidsLimit") != 512
            or host.get("CgroupnsMode") != "private" or host.get("Privileged")
            or host.get("Binds") or host.get("NetworkMode") != "bridge"
            or any(item.get("Type") != "tmpfs" for item in details.get("Mounts", []))):
        raise FixtureError("container identity, mount boundary or resource caps differ")


def validate_identity(details: dict, cid: str, nonce: str, image: str) -> None:
    if (not CID.fullmatch(cid) or details.get("Id") != cid or details.get("Image") != image
            or details.get("Config", {}).get("Labels", {}).get(LABEL) != nonce):
        raise FixtureError("exact container ownership is unverified")


def private_output_parent(path: Path) -> None:
    for parent in (path.parent, *path.parent.parents):
        info = parent.lstat()
        sticky_temporary = (parent in (Path("/tmp"), Path("/var/tmp")) and info.st_uid == 0
                            and info.st_mode & stat.S_ISVTX)
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, os.getuid())
                or (info.st_mode & 0o022 and not sticky_temporary)):
            raise FixtureError("output parents must be owned and protected against replacement")


def read_cid(path: Path) -> str:
    if path.is_symlink():
        raise FixtureError("unsafe CID file")
    with path.open("r") as stream:
        value = stream.read(66).strip()
    if not CID.fullmatch(value):
        raise FixtureError("missing exact container ID")
    return value


def validate_summary(summary: dict, nonce: str, revision: str, evidence: Path) -> bool:
    if (not isinstance(summary, dict) or summary.get("passed") is not True
            or summary.get("nonce") != nonce or summary.get("revision") != revision
            or not isinstance(summary.get("displays"), dict)
            or set(summary["displays"]) != {"x11", "wayland"}):
        return False
    for backend, expected in (("x11", "GdkX11Display"), ("wayland", "GdkWaylandDisplay")):
        record = summary["displays"][backend]
        if (not isinstance(record, dict) or record.get("passed") is not True
                or record.get("worker_returncode") != 0 or record.get("actual_display") != expected
                or not isinstance(record.get("steps"), dict) or set(record["steps"]) != REQUIRED_STEPS
                or not all(isinstance(step, dict) and step.get("passed") is True for step in record["steps"].values())):
            return False
        path = literal_path(evidence / backend / "pytest.xml")
        if not 0 < path.stat().st_size <= 32 * 1024**2:
            return False
        report = ET.parse(path)
        suites = report.findall(".//testsuite")
        if (not report.findall(".//testcase") or report.findall(".//skipped")
                or report.findall(".//failure") or report.findall(".//error")):
            return False
        if (not suites or any(not suite.get("tests", "").isdigit() for suite in suites)
                or sum(int(suite.get("tests")) for suite in suites) != len(report.findall(".//testcase"))
                or any(suite.get(key, "0") != "0" for suite in suites for key in ("skipped", "failures", "errors"))):
            return False
        name = "test_clipboard_shortcuts_with_a_real_vte_and_tmux_pane"
        required = {f"{name}[tmux-mouse-off]", f"{name}[tmux-mouse-on]"}
        if not required <= {case.get("name") for case in report.findall(".//testcase")}:
            return False
        mutation = literal_path(evidence / backend / "mutation.log")
        if not 0 < mutation.stat().st_size <= 1024 * 1024:
            return False
        if "7/7 documented mutations caught" not in mutation.read_text():
            return False
    return True


def execute(args: argparse.Namespace) -> int:
    if not EXACT_IMAGE.fullmatch(args.image) or not EXACT_SHA.fullmatch(args.revision):
        raise FixtureError("image must be a full sha256 ID and revision a full Git SHA")
    bundle, output = literal_path(args.bundle), literal_path(args.output)
    if output.exists() or not output.parent.is_dir():
        raise FixtureError("output must be a new directory under an existing parent")
    private_output_parent(output)
    output.mkdir(mode=0o700)
    docker_config = output / "docker-config"
    docker_config.mkdir(mode=0o700)
    client_environment = {"PATH": "/usr/bin:/bin", "LANG": "C", "HOME": str(output),
                          "DOCKER_CONFIG": str(docker_config), "DOCKER_HOST": "unix:///var/run/docker.sock"}
    nonce = uuid.uuid4().hex
    cidfile = output / "container-id"
    cid = None
    result = {"version": 1, "nonce": nonce, "revision": args.revision, "image": args.image,
              "passed": False, "evidence_copied": False, "container_removed": False,
              "error": None}
    log = (output / "controller.log").open("xb")
    interrupted = [False]
    previous = {}

    def cancel(_number: int, _frame: object) -> None:
        interrupted[0] = True
        raise FixtureError("fixture interrupted")

    def command(argv: list[str], timeout: float = 30, *, capture: bool = False,
                check: bool = True) -> subprocess.CompletedProcess:
        # Only fixed fixture commands and known private test data reach this log.
        log.write((json.dumps({"command": argv}) + "\n").encode())
        log.flush()
        completed = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if capture else log,
                                   stderr=log, timeout=timeout, env=client_environment)
        if check and completed.returncode:
            raise FixtureError("fixture command failed; see controller.log")
        return completed

    def inspect_owned(*, boundary: bool = True) -> dict:
        if cid is None:
            raise FixtureError("no owned container")
        details = json.loads(command(["docker", "inspect", cid], capture=True).stdout)
        if not isinstance(details, list) or len(details) != 1:
            raise FixtureError("ambiguous container inspect result")
        (validate_container if boundary else validate_identity)(details[0], cid, nonce, args.image)
        return details[0]

    try:
        result["bundle_sha256"] = freeze(bundle, output / "input.bundle")
        live = Path(__file__).with_name("core_regression_live.py").absolute()
        result["live_probe_sha256"] = freeze(live, output / "core_regression_live.py", 1024 * 1024)
        result["controller_sha256"] = freeze(Path(__file__).absolute(), output / "core_regression_ci.py", 1024 * 1024)
        marker = {"version": 1, "nonce": nonce, "revision": args.revision, "uid": 12345,
                  "kind": "core-full-regression", "bundle_sha256": result["bundle_sha256"]}
        (output / "fixture.json").write_text(json.dumps(marker) + "\n")
        image = json.loads(command(["docker", "image", "inspect", args.image], capture=True).stdout)
        if not isinstance(image, list) or len(image) != 1 or image[0].get("Id") != args.image:
            raise FixtureError("the exact existing image is unavailable")
        for number in (signal.SIGINT, signal.SIGTERM):
            previous[number] = signal.signal(number, cancel)
        command(create_command(args.image, cidfile, nonce))
        cid = read_cid(cidfile)
        result["container_id"] = cid
        inspect_owned()
        command(["docker", "start", cid])
        deadline = time.monotonic() + 40
        while True:
            ready = command(["docker", "exec", cid, "systemctl", "is-active", "--quiet", "multi-user.target"],
                            timeout=3, check=False)
            if ready.returncode == 0:
                break
            if time.monotonic() >= deadline:
                raise FixtureError("private systemd did not become ready")
            time.sleep(0.25)
        command(["docker", "exec", cid, "mkdir", FIXTURE])
        for source, name in (("input.bundle", "input.bundle"), ("fixture.json", "fixture.json"),
                             ("core_regression_live.py", "core_regression_live.py")):
            command(["docker", "cp", str(output / source), cid + ":" + FIXTURE + "/" + name])
        # Docker's copy preserves host ownership on this daemon. Establish the
        # immutable root-owned fixture boundary before asking a worker to trust it.
        command(["docker", "exec", cid, "chown", "0:0", FIXTURE + "/input.bundle",
                 FIXTURE + "/fixture.json", FIXTURE + "/core_regression_live.py"])
        command(["docker", "exec", cid, "chmod", "0444", FIXTURE + "/fixture.json", FIXTURE + "/core_regression_live.py"])
        command(["docker", "exec", cid, *service_command("prepare", nonce, args.revision)], timeout=650)
        details = inspect_owned()
        networks = details.get("NetworkSettings", {}).get("Networks", {})
        if set(networks) != {"bridge"}:
            raise FixtureError("unexpected fixture network before disconnect")
        command(["docker", "network", "disconnect", "bridge", cid])
        if inspect_owned().get("NetworkSettings", {}).get("Networks"):
            raise FixtureError("fixture still has an external Docker network")
        completed = command(["docker", "exec", cid, *service_command("root", nonce, args.revision)],
                            timeout=960, check=False)
        result["fixture_returncode"] = completed.returncode
        result["passed"] = completed.returncode == 0
    except (OSError, ValueError, FixtureError, subprocess.SubprocessError) as error:
        # Never emit inherited environment, global process listings or owner data.
        result["error"] = type(error).__name__
    finally:
        # Do not interrupt preservation/cleanup a second time; every client has a timeout.
        for number in previous:
            signal.signal(number, signal.SIG_IGN)
        try:
            if cid is None and cidfile.exists():
                cid = read_cid(cidfile)
                result["container_id"] = cid
            if cid is not None:
                inspect_owned(boundary=False)
                try:
                    copied = output / "container"
                    copied.mkdir(mode=0o700)
                    transfer = command(["docker", "cp", cid + ":" + EVIDENCE + "/.", str(copied)],
                                       timeout=45, check=False)
                    result["evidence_copied"] = transfer.returncode == 0
                finally:
                    # Evidence-transfer failure must not skip exact-CID cleanup.
                    inspect_owned(boundary=False)
                    removed = command(["docker", "rm", "--force", cid], timeout=30, check=False)
                    result["container_removed"] = removed.returncode == 0
        except (OSError, ValueError, FixtureError, subprocess.SubprocessError):
            result["cleanup_error"] = "exact fixture cleanup or evidence preservation unavailable"
        finally:
            for number, handler in previous.items():
                signal.signal(number, handler)
            log.close()
        result["passed"] = bool(result["passed"] and result["evidence_copied"] and result["container_removed"])
        if result["passed"]:
            try:
                summary_path = output / "container" / "summary.json"
                if summary_path.is_symlink() or summary_path.stat().st_size > 1024 * 1024:
                    raise FixtureError("unsafe fixture summary")
                summary = json.loads(summary_path.read_bytes())
                result["passed"] = validate_summary(summary, nonce, args.revision, output / "container")
            except (OSError, ValueError, ET.ParseError, FixtureError):
                result["passed"] = False
        (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"passed": result["passed"], "output": str(output), "container_id": cid}), flush=True)
    return 0 if result["passed"] else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        return execute(args)
    except (OSError, ValueError, FixtureError):
        print("Core regression refused: invalid private fixture inputs.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
