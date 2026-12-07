"""The restart waiter observes only its parent and never terminates a session."""

from pathlib import Path
import os
import subprocess
import sys

import pytest

from aterm import update_restart
from tests.waiting import wait_until


def test_restart_waits_for_the_exact_parent_birth_to_disappear(monkeypatch):
    identities = iter(["123", "123", "456"])
    monkeypatch.setattr(update_restart, "process_identity", lambda pid: next(identities))
    sleeps = []
    monkeypatch.setattr(update_restart.time, "sleep", sleeps.append)
    calls = []
    monkeypatch.setattr(update_restart.os, "execv", lambda *args: calls.append(args))
    assert update_restart.restart_after_exit(50, "123", Path("/new release"))
    assert sleeps == [0.05, 0.05]
    assert calls == [("/new release/bin/aterm", ["/new release/bin/aterm"])]


def test_restart_timeout_does_not_start_a_second_gui(monkeypatch):
    monkeypatch.setattr(update_restart, "process_identity", lambda pid: "123")
    monkeypatch.setattr(update_restart.os, "execv", lambda *_: pytest.fail("old app still running"))
    assert not update_restart.restart_after_exit(50, "123", Path("/new"), seconds=0)


def test_unknown_parent_metadata_is_not_evidence_that_it_exited(monkeypatch):
    monkeypatch.setattr(update_restart, "process_identity", lambda pid: (_ for _ in ()).throw(PermissionError()))
    monkeypatch.setattr(update_restart.os, "execv", lambda *_: pytest.fail("unverified parent"))
    with pytest.raises(PermissionError):
        update_restart.restart_after_exit(50, "123", Path("/new"))


def test_real_waiter_runs_the_new_launcher_only_after_its_parent_finishes(tmp_path):
    root = tmp_path / "new release"
    (root / "bin").mkdir(parents=True)
    launcher = root / "bin/aterm"
    launcher.write_text("#!/usr/bin/python3\nfrom pathlib import Path\nimport os\n"
                        "Path(os.environ['NEW_RECORD']).write_text(str(Path(os.environ['OLD_RECORD']).exists()))\n")
    launcher.chmod(0o755)
    old, new = tmp_path / "old-exit", tmp_path / "new-start"
    environment = dict(os.environ, OLD_RECORD=str(old), NEW_RECORD=str(new))
    code = ("from aterm.update_restart import schedule_restart;from pathlib import Path;import time,os;"
            f"schedule_restart(Path({str(root)!r}));time.sleep(0.2);"
            "Path(os.environ['OLD_RECORD']).write_text('old GUI done')")
    parent = subprocess.Popen([sys.executable, "-c", code], env=environment)
    assert parent.wait(timeout=10) == 0
    assert wait_until(new.exists, timeout=5)
    assert new.read_text() == "True"
