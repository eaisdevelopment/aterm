"""Keep GTK display detection in the shared test marker."""

import ast
from pathlib import Path

from display_marker import needs_display


def test_no_module_keeps_its_own_display_check():
    offenders = []
    for path in sorted(Path(__file__).parent.glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if any(
            isinstance(node, ast.Attribute)
            and node.attr == "init_check"
            and isinstance(node.value, ast.Name)
            and node.value.id == "Gtk"
            for node in ast.walk(tree)
        ):
            offenders.append(path.name)
    assert offenders == [], offenders


def test_the_shared_marker_is_a_skip_marker():
    assert needs_display.mark.name == "skipif"
