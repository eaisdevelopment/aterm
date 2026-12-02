#!/usr/bin/env python3
"""Show that the invariant guards bite: seed a violation, expect a failure.

Each mutation edits a source file, runs tests/unit/test_invariants.py, and
asserts that the suite fails. The file is restored whatever happens, so a
crash cannot leave the tree mutated. Exit status 0 means every documented
mutation was caught.

    python3 scripts/mutation_check.py [--verbose]
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (file, original text, replacement, the rule that must catch it)
MUTATIONS = [
    (
        "aterm/tmux.py",
        'argv = [tmux_path, "-L", TMUX_SERVER, "-f", "/dev/null", "start-server"]',
        'argv = [tmux_path, "-f", "/dev/null", "start-server"]',
        "every argv names the dedicated server",
    ),
    (
        "aterm/tmux.py",
        '"kill-session", "-t", "=" + session_name]',
        '"kill-session", "-t", session_name]',
        "destructive targets are exact",
    ),
    (
        "aterm/tmux.py",
        '"destroy-unattached",\n        "off",',
        '"destroy-unattached",\n        "on",',
        "no destroy-unattached on",
    ),
    (
        "aterm/layouts_controller.py",
        'if not self.viewers.confirm_dirty():\n            self._end_lifecycle("loading a layout")',
        'if False:\n            self._end_lifecycle("loading a layout")',
        "every reset is guarded by the dirty-viewer prompt",
    ),
]

# An empty "original" appends the replacement instead of replacing text. Used
# for a rule whose violation is the presence of a new construct - a pane target
# without the colon - rather than the alteration of an existing line.
MUTATIONS += [
    (
        "aterm/tmux.py",
        "",
        '\n\ndef _probe_argv(tmux_path, session_name):\n'
        '    return [tmux_path, "-L", TMUX_SERVER, "-t", session_name,'
        ' "#{pane_pid}"]\n',
        "pane targets carry the trailing colon",
    ),
    (
        "aterm/tmux.py",
        '"list-panes",',
        '"capture-pane",',
        "no capture-pane polling",
    ),
    (
        "aterm/tmux.py",
        '"-f", "/dev/null", "start-server"]',
        '"-f", "/dev/null", "kill-server"]',
        "no kill-server in the application",
    ),
]


def run_guard() -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "tests/unit/test_invariants.py"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()

    clean = run_guard()
    if clean.returncode != 0:
        print("the guards do not pass on a clean tree; fix that first")
        print(clean.stdout[-2000:])
        return 1

    caught = 0
    for path, original, replacement, label in MUTATIONS:
        target = ROOT / path
        text = target.read_text(encoding="utf-8")
        if original == "":
            mutated = text + replacement
        elif original in text:
            mutated = text.replace(original, replacement, 1)
        else:
            print(f"SKIP {path}: the anchor for {label or 'the guard'} is gone")
            continue
        target.write_text(mutated, encoding="utf-8")
        try:
            result = run_guard()
        finally:
            target.write_text(text, encoding="utf-8")
        if result.returncode == 0:
            print(f"MISSED {path}: {label or 'mutation'} did not turn the guards red")
        else:
            caught += 1
            print(f"caught {path}: {label or 'unguarded reset'}")
            if args.verbose:
                print(result.stdout[-600:])

    total = len(MUTATIONS)
    print(f"\n{caught}/{total} documented mutations caught")
    return 0 if caught == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
