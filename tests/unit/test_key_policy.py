"""List application key paths and check declared accelerators against D-05."""

import ast
import re
from pathlib import Path


KEY_EVENTS = {"key-press-event", "key-release-event"}
KEY_ROUTES = {
    ("all_terminals.py", "self.page", "key-press-event", "self._on_key_press"),
    ("app.py", "window", "key-press-event", "_route_terminal_f10"),
    ("history_find.py", "widget", "key-press-event", "self._on_key_press"),
    ("navigator.py", "self.view", "key-press-event", "self._on_key_press"),
    ("terminal.py", "vte", "key-press-event", "self._on_key_press"),
    ("terminal_switcher.py", "self._filter", "key-press-event", "self._on_filter_key"),
    ("viewer.py", "self.text_view", "key-press-event", "self._on_key_press"),
}
APP_ACCELERATOR = re.compile(r"(?:<Primary><Shift>|<Shift><Primary>)([a-z])", re.I)
APPROVED_ACCELERATORS = {("app.go-to-terminal", "<Primary><Shift>P")}


def test_keyboard_registrations_follow_the_recorded_routes():
    package = Path(__file__).resolve().parents[2] / "aterm"
    observed = set()
    accelerators = set()
    for path in sorted(package.rglob("*.py")):
        source = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(source):
            if isinstance(node, ast.FunctionDef):
                assert node.name not in {"do_key_press_event", "do_key_release_event"}, path
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            method = node.func.attr
            if method in {"connect", "connect_after"} and len(node.args) >= 2:
                signal = node.args[0]
                if isinstance(signal, ast.Constant) and signal.value in KEY_EVENTS:
                    observed.add((
                        str(path.relative_to(package)), ast.unparse(node.func.value),
                        signal.value, ast.unparse(node.args[1]),
                    ))
            if method == "set_accels_for_action":
                action = ast.literal_eval(node.args[0])
                for key in ast.literal_eval(node.args[1]):
                    match = APP_ACCELERATOR.fullmatch(key)
                    assert match and match[1].lower() not in {"e", "u"}, (path, key)
                    accelerators.add((action, key))
            if method in {"add_accel_group", "add_accelerator", "connect_by_path"}:
                raise AssertionError(f"{path.name} must register shortcuts as application actions")
    assert observed == KEY_ROUTES
    assert accelerators == APPROVED_ACCELERATORS
