"""Bind actual child-script output to the frozen candidate and native Gdk display."""

from __future__ import annotations

import json
import os
from pathlib import Path
import runpy
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import check_checkout, digest, fixture_guard
from safety import SafetyError


def main() -> int:
    arguments = sys.argv[1:]
    if arguments[:1] == ["--"]:
        arguments = arguments[1:]
    source = Path(os.environ["ATERM_REPLAY_SOURCE"])
    sha, version = os.environ["ATERM_REPLAY_SHA"], os.environ["ATERM_REPLAY_VERSION"]
    proof = fixture_guard(os.environ["ATERM_REPLAY_NONCE"], sha, scope=os.environ["ATERM_ACCEPTANCE_SCOPE"])
    check_checkout(source, sha, version)
    sys.path[:0] = [str(source), str(source / "tests/acceptance")]
    import aterm
    if Path(aterm.__file__).resolve() != source / "aterm/__init__.py" or aterm.__version__ != version:
        raise SafetyError("actual app imports are outside the frozen candidate")
    import gi
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk
    Gdk.init([])
    display = Gdk.Display.get_default()
    backend = os.environ["GDK_BACKEND"]
    actual = display.__gtype__.name if display else "missing"
    if actual != {"x11": "GdkX11Display", "wayland": "GdkWaylandDisplay"}.get(backend):
        raise SafetyError("actual display backend differs from replay plan")
    module = arguments[:2] == ["-m", "pytest"]
    script = None if module else Path(arguments[0]).resolve(strict=True)
    print(json.dumps({"core_replay_observation": 1, "candidate": sha, "version": aterm.__version__,
                      "backend": backend, "actual_display": actual, "source": str(source),
                      "job": os.environ["ATERM_REPLAY_JOB"], "attempt": os.environ["ATERM_REPLAY_ATTEMPT"],
                      "script": "pytest" if module else str(script),
                      "script_sha256": None if module else digest(script), "scope": proof["unit"]}), flush=True)
    if module:
        sys.argv = ["pytest", *arguments[2:], "--junitxml=" + os.environ["ATERM_REPLAY_JUNIT"]]
        runpy.run_module("pytest", run_name="__main__", alter_sys=True)
    else:
        sys.argv = [str(script), *arguments[1:]]
        runpy.run_path(str(script), run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
