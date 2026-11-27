import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Vte", "2.91")

import aterm.app
import aterm.__main__ as entry


def test_main_returns_bootstrap_failure_without_loading_the_gui(monkeypatch):
    monkeypatch.setattr(entry, "bootstrap_environment", lambda: 1)
    assert entry.main(["aterm"]) == 1


def test_main_delegates_to_app_after_bootstrap(monkeypatch):
    monkeypatch.setattr(entry, "bootstrap_environment", lambda: 0)
    seen = {}

    def fake_main(argv):
        seen["argv"] = argv
        return 7

    monkeypatch.setattr(aterm.app, "main", fake_main)
    assert entry.main(["aterm", "--flag"]) == 7
    assert seen["argv"] == ["aterm", "--flag"]
