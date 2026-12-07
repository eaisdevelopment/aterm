"""Exercise the actual application hook methods without importing or launching GTK."""

import ast
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "aterm/app.py"


def application_methods():
    module = ast.parse(APP.read_text())
    application = next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == "AtermApplication")
    return {node.name: node for node in application.body if isinstance(node, ast.FunctionDef)}


@pytest.fixture
def hooks():
    events = []
    class Publisher:
        def __init__(self, runtime, submit, version):
            self.runtime, self.submit, self.version = runtime, submit, version
            self.publishes = 0
            events.append("publisher-created")
        def publish(self):
            self.publishes += 1
            events.append("publish")
        def close(self):
            events.append("publisher-close")
    callbacks = []
    glib = SimpleNamespace(SOURCE_REMOVE=False, SOURCE_CONTINUE=True)
    def timeout(seconds, callback):
        callbacks.append((seconds, callback))
        return 43
    glib.timeout_add_seconds = timeout
    glib.source_remove = lambda source: events.append(("remove-source", source))
    namespace = {"os": os, "Path": Path, "RegistrationPublisher": Publisher, "GLib": glib,
                 "__version__": "baseline-fixture"}
    selected = application_methods()
    code = ast.Module(body=[selected[name] for name in ("_start_telemetry_registration", "_on_window_destroyed")], type_ignores=[])
    exec(compile(code, str(APP), "exec"), namespace)
    submit = lambda callback: events.append("unexpected-submit")
    app = SimpleNamespace(window=object(), _closing=False, _telemetry_heartbeat=None, _telemetry_publisher=None,
                          work=SimpleNamespace(file_runner=SimpleNamespace(submit_callable=submit),
                                               close=lambda: events.append("work-close")),
                          activity=SimpleNamespace(shutdown=lambda: events.append("activity-shutdown")),
                          workspace=SimpleNamespace(tabs=lambda: []))
    return namespace, app, callbacks, events


@pytest.mark.parametrize("override,fallback,expected", [
    ("/private/explicit", "/private/xdg", Path("/private/explicit")),
    (None, "/private/xdg", Path("/private/xdg")), (None, None, None),
])
def test_start_uses_optional_runtime_and_existing_file_executor(hooks, monkeypatch, override, fallback, expected):
    methods, app, callbacks, events = hooks
    for key, value in (("ATERM_TELEMETRY_RUNTIME", override), ("XDG_RUNTIME_DIR", fallback)):
        monkeypatch.delenv(key, raising=False)
        if value is not None:
            monkeypatch.setenv(key, value)
    methods["_start_telemetry_registration"](app)
    publisher = app._telemetry_publisher
    assert publisher.runtime == expected
    assert publisher.submit is app.work.file_runner.submit_callable
    assert publisher.version == "baseline-fixture" and publisher.publishes == 1
    assert callbacks[0][0] == 5 and app._telemetry_heartbeat == 43
    assert callbacks[0][1]() is True
    assert publisher.publishes == 2
    assert "unexpected-submit" not in events


@pytest.mark.parametrize("closing", [False, True])
def test_heartbeat_stops_when_window_is_gone_or_closing(hooks, monkeypatch, closing):
    methods, app, callbacks, _ = hooks
    monkeypatch.delenv("ATERM_TELEMETRY_RUNTIME", raising=False)
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    methods["_start_telemetry_registration"](app)
    app._closing = closing
    if not closing:
        app.window = None
    assert callbacks[0][1]() is False
    assert app._telemetry_heartbeat is None
    assert app._telemetry_publisher.publishes == 1


def test_shutdown_closes_registration_before_the_existing_executor(hooks, monkeypatch):
    methods, app, _, events = hooks
    monkeypatch.delenv("ATERM_TELEMETRY_RUNTIME", raising=False)
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    methods["_start_telemetry_registration"](app)
    events.clear()
    methods["_on_window_destroyed"](app)
    assert events == [("remove-source", 43), "publisher-close", "activity-shutdown", "work-close"]
    assert app._telemetry_publisher is None and app._telemetry_heartbeat is None
    assert app.window is None and app._closing


def test_activation_starts_registration_only_after_showing_the_new_window():
    activation = application_methods()["do_activate"]
    calls = [node.func.attr for node in ast.walk(activation) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
    assert calls.count("_start_telemetry_registration") == 1
    assert calls.index("show_all") < calls.index("_start_telemetry_registration") < calls.index("_restore_open_files")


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
