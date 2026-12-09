"""The architecture invariants, checked against the source rather than by hand.

These tests read ``aterm/`` as text and as an AST. They are display-free, so
they run everywhere, and they fail on the mistakes the invariants exist to
prevent: a tmux call on the wrong server, a prefix-matched destructive target,
a session that can be killed from a widget module, a reset that skips the
dirty-viewer guard (QLT-03, absorbing STB-01).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / "aterm"

# The command boundaries, read-only telemetry and update/version workers may import subprocess.
# Widget code schedules work through those boundaries so GTK stays responsive.
SUBPROCESS_ALLOWED = {"tmux.py", "files.py", "deps.py", "config.py", "viewer.py", "version.py",
                      "telemetry_collector.py", "resource_monitor.py", "updates.py", "update_restart.py"}


def _sources():
    return sorted(PACKAGE.glob("*.py"))


def _text(path):
    return path.read_text(encoding="utf-8")


def test_every_tmux_argv_names_the_dedicated_server():
    """No argv builder may reach the user's default tmux server."""
    text = _text(PACKAGE / "tmux.py")
    offenders = []
    for match in re.finditer(r"^def (\w*argv\w*)\((.*?)(?=^def |\Z)", text, re.S | re.M):
        name, body = match.group(1), match.group(2)
        if "tmux_path" not in match.group(0).split("\n")[0]:
            continue  # process_table_argv is ps, not tmux
        if '"-L"' not in body or "TMUX_SERVER" not in body:
            offenders.append(name)
    assert offenders == [], offenders


def _function_body(name: str) -> str:
    """The source of one top-level function, without its neighbours."""
    text = _text(PACKAGE / "tmux.py")
    match = re.search(rf"^def {name}\(.*?(?=^def |\Z)", text, re.S | re.M)
    assert match, name
    return match.group(0)


def test_destructive_and_pane_targets_are_exact():
    """kill-session and list-panes must name a session, never a prefix.

    Each function is read on its own: a regex spanning two neighbours would
    find the '=' in the next function and pass while this one lost it.
    """
    for name in ("kill_session_argv", "has_session_argv", "attach_session_argv",
                 "list_panes_argv"):
        assert '"=" + session_name' in _function_body(name), name


def test_destroy_unattached_stays_off():
    """The survival option must never be turned on."""
    body = _function_body("safety_options_argv")
    match = re.search(r'"destroy-unattached",\s*"([a-z]+)"', body)
    assert match, "the survival options no longer mention destroy-unattached"
    assert match.group(1) == "off", match.group(1)


def test_no_capture_pane_polling():
    """A terminal is attached, never polled for its output (CLAUDE.md)."""
    offenders = [
        path.name for path in _sources() if "capture-pane" in _text(path)
    ]
    assert offenders == [], offenders


def test_server_stop_is_confined_to_the_guarded_management_boundary():
    """WM-01 permits explicit verified management, never ordinary shutdown or widgets."""
    offenders = [
        path.name for path in _sources() if "kill-server" in _text(path)
    ]
    assert offenders == ['server_control.py'], offenders
    tree = ast.parse(_text(PACKAGE / 'server_control.py'))
    boundaries = [node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)
                  and any(isinstance(value, ast.Constant) and isinstance(value.value, str)
                          and 'kill-server' in value.value for value in ast.walk(node))]
    assert boundaries == ['_guarded_stop_command'], boundaries


def test_pane_targets_carry_the_trailing_colon():
    """A pane target without ':' can prefix-match the session name."""
    text = _text(PACKAGE / "tmux.py")
    offenders = []
    lines = text.splitlines()
    for number, line in enumerate(lines):
        if '"-t"' not in line:
            continue
        target = "\n".join(lines[number:number + 2])
        if '"=" + session_name' not in target and '":"' not in target:
            offenders.append(f"tmux.py:{number + 1}")
    assert offenders == [], offenders


def test_no_shell_true():
    offenders = [
        path.name for path in _sources() if "shell=True" in _text(path)
    ]
    assert offenders == [], offenders


def test_widget_modules_do_not_import_subprocess():
    offenders = [
        path.name
        for path in _sources()
        if path.name not in SUBPROCESS_ALLOWED
        and re.search(r"^\s*(import subprocess|from subprocess import)", _text(path), re.M)
    ]
    assert offenders == [], offenders


def test_terminal_creation_persists_before_it_runs_anything():
    """verify -> persist -> create -> attach; the order is the invariant."""
    source = _text(PACKAGE / "terminal_creation.py")
    body = source[source.index("    def start("):]
    body = body[: body.index("\n    def ", 10)]
    persist = body.index("register_terminal(")
    background = body.index("self._submit(")
    assert persist < background, "the identity must be persisted before the worker starts"


def _callers(name: str):
    """Yield (path, line number) for every call to ``name`` in the package."""
    for path in _sources():
        for number, line in enumerate(_text(path).splitlines(), 1):
            if re.search(rf"\b{name}\(", line):
                yield path, number


def test_every_reset_is_guarded_by_the_dirty_viewer_prompt():
    """STB-01: a new reset() caller must not bypass Save/Discard/Cancel."""
    offenders = []
    for path, number in _callers("self.workspace.reset"):
        window = "\n".join(_text(path).splitlines()[max(0, number - 30):number])
        if "self.viewers.confirm_dirty(" not in window:
            offenders.append(f"{path.name}:{number}")
    assert offenders == [], offenders


def test_every_viewer_destruction_is_guarded():
    """Closing a dirty viewer asks first; remove_viewer must not be reached raw."""
    offenders = []
    for path, number in _callers("self.workspace.remove_viewer"):
        window = "\n".join(_text(path).splitlines()[max(0, number - 40):number])
        guarded = (
            "self.viewers.confirm_dirty(" in window
            or "ask_save_changes" in window
            or "discard_edits" in window
        )
        if not guarded:
            offenders.append(f"{path.name}:{number}")
    assert offenders == [], offenders


def test_gui_tests_use_public_application_interfaces():
    """Keep GTK shell tests at the public application boundary (ARC-06)."""
    private = re.compile(
        r"\bapp\s*\.\s*_[a-zA-Z]\w*"
        r"|\b(?:getattr|setattr|delattr)\(\s*app\s*,\s*['\"]_[a-zA-Z]"
    )
    offenders = []
    for path in sorted((ROOT / "tests").rglob("*.py")):
        source = _text(path)
        for match in private.finditer(source):
            line = source.count("\n", 0, match.start()) + 1
            offenders.append(f"{path.relative_to(ROOT)}:{line}")
    assert not offenders, "\n".join(offenders)


def test_full_application_is_built_in_at_most_six_unit_test_modules():
    constructors = {"create_application", "AtermApplication"}
    modules = []
    for path in sorted((ROOT / "tests" / "unit").glob("test_*.py")):
        calls = (
            ast.unparse(node.func).rsplit(".", 1)[-1]
            for node in ast.walk(ast.parse(_text(path)))
            if isinstance(node, ast.Call)
        )
        if any(name in constructors for name in calls):
            modules.append(path.name)
    assert len(modules) <= 6, modules
