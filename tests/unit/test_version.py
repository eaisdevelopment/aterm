from aterm import __version__
from aterm.version import runtime_version


def test_export_reports_its_pinned_version_without_looking_at_parent_git(tmp_path, monkeypatch):
    (tmp_path / ".git").mkdir()
    (tmp_path / "_version.txt").write_text("1.2.3\nsynthetic-revision\n", encoding="ascii")

    def unexpected_git(*_, **__):
        raise AssertionError("pinned exports must not run Git")

    monkeypatch.setattr("aterm.version.subprocess.run", unexpected_git)
    assert runtime_version(tmp_path) == "1.2.3"
    assert runtime_version(tmp_path / "different-export") == __version__


def test_invalid_marker_falls_back_to_the_package_version(tmp_path):
    (tmp_path / "_version.txt").write_bytes(b"\xff\xfe")
    assert runtime_version(tmp_path) == __version__
