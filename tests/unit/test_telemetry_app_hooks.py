"""Keep the optional service independent of GTK and provider imports."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "aterm/app.py"


def test_telemetry_has_no_provider_or_gui_import_dependency():
    allowed = {"aterm", "aterm.atomicfile", "aterm.telemetry_protocol", "aterm.telemetry_collector", "aterm.telemetry_registration"}
    for path in (ROOT / "aterm").glob("telemetry_*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("aterm"):
                assert node.module in allowed, (path.name, node.module)
            elif isinstance(node, ast.Import):
                assert all(not name.name.startswith(("gi", "agentmonitor")) for name in node.names), path.name
    app_tree = ast.parse(APP.read_text())
    for node in ast.walk(app_tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith("aterm.monitoring_"), node.module
