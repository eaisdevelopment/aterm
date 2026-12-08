"""Release trust, atomic launcher failure boundaries and side-by-side retry behavior."""

from io import BytesIO
import gzip
import hashlib
from pathlib import Path
import tarfile
import time

import pytest

from aterm import updates


REVISION = "a" * 40
ROOT = Path(__file__).resolve().parents[2]


def release_data(version="1.4.0"):
    tag = "v" + version
    return {"tag_name": tag, "draft": False, "prerelease": False, "assets": [
        {"name": n, "browser_download_url": f"{updates.DOWNLOADS}/{tag}/{n}"}
        for n in (f"aterm-{version}.tar.gz", "SHA256SUMS")
    ]}


@pytest.fixture(autouse=True)
def installed_package_baseline(monkeypatch):
    """Synthetic update checks start at 1.3.0 regardless of this checkout's release."""
    monkeypatch.setattr(updates, "__version__", "1.3.0")


@pytest.fixture
def release_source(tmp_path, monkeypatch):
    """Real installer and desktop template, synthetic release transport only."""
    # This fixture is also imported by GUI test modules, outside the autouse scope.
    monkeypatch.setattr(updates, "__version__", "1.3.0")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(updates, "runtime_version", lambda: "v1.3.0")
    data = release_data()
    payload = tmp_path / "aterm-1.4.0"
    (payload / "bin").mkdir(parents=True)
    (payload / "aterm").mkdir()
    (payload / "packaging").mkdir()
    (payload / "_version.txt").write_text("1.4.0\n" + REVISION + "\n")
    (payload / "bin/aterm").write_text("#!/bin/sh\nexit 0\n")
    (payload / "bin/aterm").chmod(0o755)
    (payload / "bin/install-desktop").write_bytes((ROOT / "bin/install-desktop").read_bytes())
    (payload / "packaging/aterm.desktop.in").write_bytes((ROOT / "packaging/aterm.desktop.in").read_bytes())
    (payload / "aterm/app.py").write_text("# synthetic source package\n")
    record = {"data": data, "payload": payload, "overrides": {}}

    def archive():
        if "blob" in record:
            return record["blob"]
        stream = BytesIO()
        with tarfile.open(fileobj=stream, mode="w:gz") as tar:
            tar.add(payload, arcname=payload.name)
        record["blob"] = stream.getvalue()
        return record["blob"]

    record["archive"] = archive

    def json_response(url, _deadline):
        if url.endswith("/releases/latest"):
            return record["data"]
        if "/git/ref/tags/" in url:
            return {"object": {"type": "tag", "sha": "b" * 40}}
        if "/git/tags/" in url:
            return {"object": {"type": "commit", "sha": REVISION}}
        raise AssertionError(url)

    def download(url, output, maximum, deadline):
        assert url.startswith(updates.DOWNLOADS + "/v1.4.0/")
        blob = archive()
        if url.endswith("SHA256SUMS"):
            content = (hashlib.sha256(blob).hexdigest() + "  aterm-1.4.0.tar.gz\n").encode()
        else:
            content = blob
        content = record["overrides"].get(url.rsplit("/", 1)[-1], content)
        assert len(content) <= maximum
        output.write(content)
        return hashlib.sha256(content).hexdigest()

    monkeypatch.setattr(updates, "_json", json_response)
    monkeypatch.setattr(updates, "_download", download)
    return record


def offer():
    current, release = updates.check_for_update()
    assert current == "v1.3.0"
    assert release is not None
    return release


@pytest.mark.parametrize("current,remote,available", [
    ("v1.3.0", "1.3.0", False), ("1.4.0", "1.3.0", False),
    ("1.9.0", "1.10.0", True), ("v1.3.0-12-gab123-dirty", "1.3.0", False),
    ("1.3.0", "2.0.0", True),
])
def test_numeric_versions_do_not_offer_same_or_older_releases(monkeypatch, current, remote, available):
    monkeypatch.setattr(updates, "runtime_version", lambda: current)
    monkeypatch.setattr(updates, "_json", lambda *_: release_data(remote))
    assert (updates.check_for_update()[1] is not None) == available


@pytest.mark.parametrize("change", [
    {"draft": True}, {"prerelease": True}, {"tag_name": "v2.0.0-rc1"},
    {"tag_name": "../../file"}, {"assets": []}, {"assets": "bad"},
])
def test_unstable_or_incomplete_releases_are_refused(monkeypatch, change):
    data = release_data() | change
    monkeypatch.setattr(updates, "runtime_version", lambda: "1.3.0")
    monkeypatch.setattr(updates, "_json", lambda *_: data)
    with pytest.raises(updates.UpdateError):
        updates.check_for_update()


def test_metadata_cannot_substitute_a_foreign_archive_or_duplicate_asset(monkeypatch):
    data = release_data()
    monkeypatch.setattr(updates, "runtime_version", lambda: "1.3.0")
    monkeypatch.setattr(updates, "_json", lambda *_: data)
    data["assets"][0]["browser_download_url"] = "https://example.org/update.tar.gz"
    with pytest.raises(updates.UpdateError):
        updates.check_for_update()
    data["assets"] = release_data()["assets"] * 2
    with pytest.raises(updates.UpdateError):
        updates.check_for_update()


def test_install_uses_verified_export_and_real_desktop_installer(release_source, tmp_path):
    previous = tmp_path / "old-release"
    previous.mkdir()
    (previous / "canary").write_text("retain old source")
    target = updates.install_update(offer())
    assert target == tmp_path / "data/aterm/v1.4.0"
    assert (target / "_version.txt").read_text() == "1.4.0\n" + REVISION + "\n"
    entry = tmp_path / "data/applications/io.github.aterm.Aterm.desktop"
    assert str(target / "bin/aterm") in entry.read_text()
    assert (previous / "canary").read_text() == "retain old source"
    assert not list(target.parent.glob(".aterm-update-*"))
    assert updates.install_update(offer()) == target


def test_bad_checksum_cannot_touch_the_current_launcher(release_source, tmp_path):
    entry = tmp_path / "data/applications/io.github.aterm.Aterm.desktop"
    entry.parent.mkdir(parents=True)
    entry.write_text("previous launcher")
    release_source["overrides"]["SHA256SUMS"] = ("0" * 64 + "  aterm-1.4.0.tar.gz\n").encode()
    with pytest.raises(updates.UpdateError, match="checksum"):
        updates.install_update(offer())
    assert entry.read_text() == "previous launcher"
    assert not (tmp_path / "data/aterm/v1.4.0").exists()


def test_owned_legacy_release_directory_becomes_private_without_changing_old_exports(
        release_source, tmp_path):
    exports = tmp_path / "data/aterm"
    old = exports / "v1.2.0"
    old.mkdir(parents=True)
    exports.chmod(0o775)
    (old / "canary").write_text("retained old release")
    old_mode = old.stat().st_mode
    assert updates.install_update(offer()).is_dir()
    assert exports.stat().st_mode & 0o777 == 0o700
    assert old.stat().st_mode == old_mode
    assert (old / "canary").read_text() == "retained old release"


@pytest.mark.parametrize("kind", ["symlink", "world-writable"])
def test_unsafe_release_directory_is_refused_without_permission_changes(
        release_source, tmp_path, kind):
    exports = tmp_path / "data/aterm"
    exports.parent.mkdir()
    foreign = tmp_path / "other"
    foreign.mkdir()
    foreign.chmod(0o775)
    if kind == "symlink":
        exports.symlink_to(foreign, target_is_directory=True)
    else:
        exports.mkdir()
        exports.chmod(0o777)
    old_mode = exports.stat().st_mode
    with pytest.raises(updates.UpdateError, match="not safely owned"):
        updates.install_update(offer())
    assert exports.stat().st_mode == old_mode
    assert foreign.stat().st_mode & 0o777 == 0o775
    assert not list(foreign.iterdir())


def test_changed_existing_export_and_symlink_destination_are_never_overwritten(release_source, tmp_path):
    destination = tmp_path / "data/aterm/v1.4.0"
    destination.mkdir(parents=True)
    (destination / "keep").write_text("operator file")
    with pytest.raises(updates.UpdateError, match="not overwritten"):
        updates.install_update(offer())
    assert (destination / "keep").read_text() == "operator file"
    (destination / "keep").unlink()
    destination.rmdir()
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    destination.symlink_to(foreign, target_is_directory=True)
    with pytest.raises(updates.UpdateError):
        updates.install_update(offer())
    assert destination.is_symlink() and not list(foreign.iterdir())


def test_installer_failure_can_retry_without_deleting_the_completed_export(release_source, monkeypatch, tmp_path):
    run = updates._run_installer
    monkeypatch.setattr(updates, "_run_installer", lambda *_a: 1)
    with pytest.raises(updates.UpdateError, match="launcher"):
        updates.install_update(offer())
    assert (tmp_path / "data/aterm/v1.4.0/bin/aterm").exists()
    monkeypatch.setattr(updates, "_run_installer", run)
    assert updates.install_update(offer()).is_dir()


def test_installer_imports_the_new_export_instead_of_the_old_running_checkout(release_source):
    payload = release_source["payload"]
    (payload / "aterm/__init__.py").write_text("__version__ = '1.4.0'\n")
    installer = payload / "bin/install-desktop"
    installer.write_text("import aterm\nassert aterm.__version__ == '1.4.0'\n" + installer.read_text())
    assert updates.install_update(offer()).is_dir()


@pytest.mark.parametrize("kind", ["traversal", "symlink", "hardlink", "duplicate"])
def test_malicious_archive_is_refused_before_any_extraction(tmp_path, kind):
    path = "../outside" if kind == "traversal" else "aterm-1.4.0/item"
    source = tmp_path / "source.tar.gz"
    with tarfile.open(source, "w:gz") as tar:
        item = tarfile.TarInfo(path)
        if kind == "symlink":
            item.type = tarfile.SYMTYPE
            item.linkname = str(tmp_path / "outside")
        elif kind == "hardlink":
            item.type = tarfile.LNKTYPE
            item.linkname = "aterm-1.4.0/item"
        tar.addfile(item)
        if kind == "duplicate":
            tar.addfile(item)
    with pytest.raises(updates.UpdateError, match="unsafe"):
        updates._extract(source, tmp_path, "1.4.0", REVISION, time.monotonic() + 10)
    assert not (tmp_path / "outside").exists()
    assert not (tmp_path / "unpacked").exists()


def test_compressed_bomb_is_stopped_at_the_expanded_byte_limit(tmp_path, monkeypatch):
    source = tmp_path / "bomb.gz"
    source.write_bytes(gzip.compress(b"0" * 50000))
    monkeypatch.setattr(updates, "MAX_EXPANDED", 1024)
    with pytest.raises(updates.UpdateError, match="size limit"):
        updates._extract(source, tmp_path, "1.4.0", REVISION, time.monotonic() + 10)
    assert not (tmp_path / "unpacked").exists()


def test_archive_marker_must_match_the_actual_tag_commit(release_source):
    (release_source["payload"] / "_version.txt").write_text("1.4.0\n" + "c" * 40 + "\n")
    with pytest.raises(updates.UpdateError, match="source"):
        updates.install_update(offer())


def test_network_download_is_size_bounded_and_redirects_checked(monkeypatch):
    class Response(BytesIO):
        def geturl(self):
            return "https://release-assets.githubusercontent.com/asset"
    class Opener:
        def open(self, *_a, **_k):
            return Response(b"12345")
    monkeypatch.setattr(updates, "build_opener", lambda *_: Opener())
    with pytest.raises(updates.UpdateError, match="size limit"):
        updates._download(updates.API, BytesIO(), 4, time.monotonic() + 10)
    with pytest.raises(updates.UpdateError, match="unexpected"):
        updates._OfficialRedirects().redirect_request(None, None, 302, "Found", {}, "https://evil.test/x")


def test_checksum_must_have_exactly_one_match():
    line = ("a" * 64 + "  aterm-1.4.0.tar.gz\n").encode()
    assert updates._checksum(line, "aterm-1.4.0.tar.gz") == "a" * 64
    for content in (b"missing", line + line):
        with pytest.raises(updates.UpdateError):
            updates._checksum(content, "aterm-1.4.0.tar.gz")
