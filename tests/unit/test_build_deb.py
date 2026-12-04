"""The package builder includes only files from its pinned release revision."""

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _command(*args: str | Path, cwd: Path) -> str:
    return subprocess.check_output(args, cwd=cwd, text=True, timeout=20).strip()


@pytest.fixture
def tagged_source(tmp_path):
    if not shutil.which("git") or not shutil.which("dpkg-deb"):
        pytest.skip("git and dpkg-deb are needed for the local package test")
    source = tmp_path / "source"
    source.mkdir()
    shutil.copytree(REPO / "packaging", source / "packaging")
    (source / "aterm").mkdir()
    (source / "aterm/__init__.py").write_text('__version__ = "1.2.3"\n')
    shutil.copyfile(REPO / "LICENSE", source / "LICENSE")
    (source / "CHANGELOG.md").write_text("Pilot fixture\n")
    _command("git", "init", "-q", cwd=source)
    _command("git", "add", ".", cwd=source)
    _command(
        "git", "-c", "user.name=Package Test", "-c", "user.email=test@example.invalid",
        "commit", "-qm", "Tag package source", cwd=source,
    )
    revision = _command("git", "rev-parse", "HEAD", cwd=source)
    _command("git", "tag", "v1.2.3", cwd=source)
    _command("git", "tag", "v1.2.4", cwd=source)
    return source, revision


def test_package_uses_the_pin_and_contains_a_system_desktop_entry(tagged_source, tmp_path):
    source, revision = tagged_source
    (source / "aterm/__init__.py").write_text('__version__ = "9.9.9"\n')
    (source / "aterm/local.py").write_text("LOCAL = True\n")
    output = tmp_path / "output"

    _command(source / "packaging/build-deb", "v1.2.3", revision, output, cwd=tmp_path)
    package = output / "aterm_1.2.3_all.deb"
    assert _command("dpkg-deb", "-f", package, "Version", cwd=tmp_path) == "1.2.3"
    first_build = package.read_bytes()
    _command(source / "packaging/build-deb", "v1.2.3", revision, output, cwd=tmp_path)
    assert package.read_bytes() == first_build

    root = tmp_path / "extracted"
    _command("dpkg-deb", "-x", package, root, cwd=tmp_path)
    payload = root / "usr/lib/aterm"
    assert (payload / "aterm/__init__.py").read_text() == '__version__ = "1.2.3"\n'
    assert not (payload / "aterm/local.py").exists()
    assert (payload / "_version.txt").read_text() == f"1.2.3\n{revision}\n"
    assert (root / "usr/share/doc/aterm/source-revision").read_text() == f"v1.2.3 {revision}\n"
    desktop = root / "usr/share/applications/io.github.aterm.Aterm.desktop"
    assert "Exec=/usr/bin/aterm\n" in desktop.read_text()
    assert "Icon=aterm\n" in desktop.read_text()
    icon = Path("/usr/share/icons/hicolor/48x48/apps/aterm.png")
    assert (payload / "packaging/icons/aterm-48.png").readlink() == icon
    assert (root / icon.relative_to("/")).read_bytes() == (
        REPO / "packaging/icons/aterm-48.png"
    ).read_bytes()


@pytest.mark.parametrize(
    ("tag", "override_pin", "reason"),
    [
        ("v1.2.3", "a" * 40, "does not point to"),
        ("v1.2.4", None, "disagrees with ATerm's declared version"),
    ],
)
def test_builder_rejects_conflicting_version_inputs(tagged_source, tmp_path, tag, override_pin, reason):
    source, revision = tagged_source
    output = tmp_path / "output"
    result = subprocess.run(
        [source / "packaging/build-deb", tag, override_pin or revision, output],
        capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 1
    assert reason in result.stderr
    assert not output.exists()
