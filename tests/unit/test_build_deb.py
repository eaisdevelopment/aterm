"""The package builder includes only files from its pinned release revision."""

import io
import os
import shutil
import subprocess
import tarfile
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
    pinned_launcher = (source / "packaging/debian/aterm").read_bytes()
    (source / "aterm/__init__.py").write_text('__version__ = "9.9.9"\n')
    (source / "aterm/local.py").write_text("LOCAL = True\n")
    (source / "packaging/debian/aterm").write_bytes(b"#!/bin/sh\necho LOCAL CHECKOUT\n")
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
    assert (root / "usr/bin/aterm").read_bytes() == pinned_launcher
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


def test_package_permissions_and_bytes_do_not_depend_on_the_builders_umask(tagged_source, tmp_path):
    source, revision = tagged_source
    packages = []
    for mask in (0o022, 0o077):
        output = tmp_path / f"output-{mask:o}"
        previous = os.umask(mask)
        try:
            _command(source / "packaging/build-deb", "v1.2.3", revision, output, cwd=tmp_path)
        finally:
            os.umask(previous)
        package = output / "aterm_1.2.3_all.deb"
        packages.append(package.read_bytes())
        # The caller's private output directory is not installed or widened.
        assert output.stat().st_mode & 0o777 == 0o777 & ~mask
        payload = subprocess.check_output(["dpkg-deb", "--fsys-tarfile", package], timeout=20)
        with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
            members = archive.getmembers()
            assert all(member.uid == member.gid == 0 for member in members)
            assert all(member.mode == 0o755 for member in members if member.isdir())
            assert next(member for member in members if member.name == "./usr/bin/aterm").mode == 0o755
    assert packages[0] == packages[1]


def test_candidate_build_needs_no_tag_and_matches_the_later_release(tagged_source, tmp_path):
    source, revision = tagged_source
    _command("git", "tag", "-d", "v1.2.3", cwd=source)
    output = tmp_path / "candidate"
    _command(source / "packaging/build-deb", "--candidate", "v1.2.3", revision, output, cwd=tmp_path)
    candidate = (output / "aterm_1.2.3_all.deb").read_bytes()
    assert not _command("git", "tag", "--list", "v1.2.3", cwd=source)
    _command("git", "tag", "v1.2.3", revision, cwd=source)
    _command(source / "packaging/build-deb", "v1.2.3", revision, tmp_path / "release", cwd=tmp_path)
    assert (tmp_path / "release/aterm_1.2.3_all.deb").read_bytes() == candidate


@pytest.mark.parametrize("candidate", [False, True])
@pytest.mark.parametrize(
    ("tag", "override_pin", "reason"),
    [
        ("v1.2.3", "a" * 40, "does not point to"),
        ("v1.2.4", None, "disagrees with ATerm's declared version"),
    ],
)
def test_builder_rejects_conflicting_version_inputs(tagged_source, tmp_path, tag, override_pin, reason, candidate):
    source, revision = tagged_source
    output = tmp_path / "output"
    result = subprocess.run(
        [source / "packaging/build-deb", *(["--candidate"] if candidate else []), tag, override_pin or revision, output],
        capture_output=True, text=True, timeout=20,
    )
    assert result.returncode == 1
    assert reason in result.stderr
    assert not output.exists()
