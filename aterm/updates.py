"""Check official releases and install verified exports without replacing live code."""

from __future__ import annotations

import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import signal
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
from dataclasses import dataclass
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from aterm import __version__
from aterm.version import runtime_version

API = "https://api.github.com/repos/eaisdevelopment/aterm"
DOWNLOADS = "https://github.com/eaisdevelopment/aterm/releases/download"
VERSION = re.compile(r"v?([0-9]{1,6})\.([0-9]{1,6})\.([0-9]{1,6})(?:-[0-9]+-g[0-9a-f]+)?(?:-dirty)?\Z")
TAG = re.compile(r"v[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}\Z")
REVISION = re.compile(r"[0-9a-f]{40}\Z")
MAX_ARCHIVE = 32 * 1024 * 1024
MAX_EXPANDED = 128 * 1024 * 1024
MAX_MEMBERS = 6000
TRUSTED_HOSTS = frozenset({"api.github.com", "github.com", "release-assets.githubusercontent.com",
                           "objects.githubusercontent.com"})


class UpdateError(Exception):
    """An update could not be verified or installed; the current app stays usable."""


@dataclass(frozen=True)
class Release:
    """One stable official release with the two assets needed to install it."""

    tag: str
    archive_url: str
    checksum_url: str

    @property
    def version(self) -> str:
        return self.tag[1:]

    @property
    def archive_name(self) -> str:
        return f"aterm-{self.version}.tar.gz"


def version_numbers(value: str) -> tuple[int, int, int] | None:
    match = VERSION.fullmatch(value)
    return tuple(int(part) for part in match.groups()) if match else None


def _trusted_url(url: str) -> None:
    parts = urlsplit(url)
    if (parts.scheme != "https" or parts.hostname not in TRUSTED_HOSTS or parts.username
            or parts.password or parts.port not in (None, 443)):
        raise UpdateError("The release server returned an unexpected download address.")


class _OfficialRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _trusted_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _remaining(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise UpdateError("The update request timed out. Please try again later.")
    return min(8.0, remaining)


def _download(url: str, output, maximum: int, deadline: float) -> str:
    """Stream bounded HTTPS bytes; reject redirects away from official asset hosts."""
    _trusted_url(url)
    request = Request(url, headers={"User-Agent": f"ATerm/{__version__}",
                                    "Accept": "application/vnd.github+json" if url.startswith(API)
                                    else "application/octet-stream"})
    digest = hashlib.sha256()
    count = 0
    try:
        with build_opener(_OfficialRedirects()).open(request, timeout=_remaining(deadline)) as response:
            _trusted_url(response.geturl())
            while True:
                _remaining(deadline)
                # One transport read lets the total deadline be checked even
                # while a connection is slowly delivering a partial chunk.
                chunk = response.read1(min(128 * 1024, maximum - count + 1))
                if not chunk:
                    break
                count += len(chunk)
                if count > maximum:
                    raise UpdateError("The release download exceeds its size limit.")
                output.write(chunk)
                digest.update(chunk)
    except (OSError, URLError, TimeoutError) as exc:
        raise UpdateError("Could not reach GitHub. Check your connection and try again.") from exc
    return digest.hexdigest()


def _bytes(url: str, maximum: int, deadline: float) -> bytes:
    from io import BytesIO
    output = BytesIO()
    _download(url, output, maximum, deadline)
    return output.getvalue()


def _json(url: str, deadline: float) -> dict:
    try:
        result = json.loads(_bytes(url, 512 * 1024, deadline))
    except (ValueError, UnicodeError) as exc:
        raise UpdateError("GitHub returned an unreadable release response.") from exc
    if not isinstance(result, dict):
        raise UpdateError("GitHub returned an unreadable release response.")
    return result


def check_for_update() -> tuple[str, Release | None]:
    """Run on a worker: current/newer comparison never blocks initial GTK activation."""
    current = runtime_version()
    local = max(version_numbers(current) or (0, 0, 0), version_numbers(__version__) or (0, 0, 0))
    data = _json(API + "/releases/latest", time.monotonic() + 12)
    tag = data.get("tag_name")
    if (not isinstance(tag, str) or not TAG.fullmatch(tag) or data.get("draft") is not False
            or data.get("prerelease") is not False):
        raise UpdateError("GitHub did not return a stable ATerm release.")
    if version_numbers(tag) <= local:
        return current, None
    assets = data.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("This release has no downloadable source package.")
    archive = f"aterm-{tag[1:]}.tar.gz"
    urls = {}
    for name in (archive, "SHA256SUMS"):
        matches = [a for a in assets if isinstance(a, dict) and a.get("name") == name]
        expected = f"{DOWNLOADS}/{tag}/{name}"
        if len(matches) != 1 or matches[0].get("browser_download_url") != expected:
            raise UpdateError("This release is missing its source package or checksums.")
        urls[name] = expected
    return current, Release(tag, urls[archive], urls["SHA256SUMS"])


def _revision(tag: str, deadline: float) -> str:
    data = _json(API + "/git/ref/tags/" + tag, deadline)
    for _ in range(4):
        obj = data.get("object", {})
        sha = obj.get("sha") if isinstance(obj, dict) else None
        if not isinstance(sha, str) or not REVISION.fullmatch(sha):
            break
        if obj.get("type") == "commit":
            return sha
        if obj.get("type") != "tag":
            break
        data = _json(API + "/git/tags/" + sha, deadline)
    raise UpdateError("Could not verify the source revision of this release.")


def _checksum(data: bytes, name: str) -> str:
    try:
        matches = []
        for line in data.decode("ascii").splitlines():
            match = re.fullmatch(r"([0-9a-fA-F]{64}) [ *](.+)", line)
            if match and match[2] == name:
                matches.append(match[1].lower())
        if len(matches) == 1:
            return matches[0]
    except UnicodeError:
        pass
    raise UpdateError("The release checksum is missing or ambiguous.")


def _extract(source: Path, stage: Path, version: str, revision: str, deadline: float) -> Path:
    """Reject bombs, traversal, aliases and links before extracting any archive member."""
    expanded = stage / "release.tar"
    count = 0
    with gzip.open(source, "rb") as compressed, expanded.open("xb") as output:
        while chunk := compressed.read(128 * 1024):
            _remaining(deadline)
            count += len(chunk)
            if count > MAX_EXPANDED:
                raise UpdateError("The unpacked update exceeds its size limit.")
            output.write(chunk)
    prefix = f"aterm-{version}"
    with tarfile.open(expanded, "r:") as archive:
        members = []
        seen = set()
        for member in archive:
            _remaining(deadline)
            path = PurePosixPath(member.name)
            if (len(members) >= MAX_MEMBERS or len(member.name) > 512 or path.is_absolute()
                    or not path.parts or path.parts[0] != prefix
                    or any(part in (".", "..") for part in member.name.split("/"))
                    or path in seen or not (member.isfile() or member.isdir())):
                raise UpdateError("The update archive contains an unsafe path or file type.")
            seen.add(path)
            member.mode = 0o755 if member.isdir() or member.mode & 0o111 else 0o644
            members.append(member)
        archive.extractall(stage / "unpacked", members=members, filter="data")
    payload = stage / "unpacked" / prefix
    marker = payload / "_version.txt"
    if marker.read_text(encoding="ascii") != f"{version}\n{revision}\n":
        raise UpdateError("The package source does not match the published release tag.")
    for name in ("bin/aterm", "bin/install-desktop", "packaging/aterm.desktop.in", "aterm/app.py"):
        if not (payload / name).is_file():
            raise UpdateError("The update package is incomplete.")
    if not os.access(payload / "bin/aterm", os.X_OK):
        raise UpdateError("The update package has no executable launcher.")
    return payload


def _same_export(existing: Path, payload: Path) -> bool:
    """Retry only an unchanged export; never replace an operator's existing directory."""
    if existing.is_symlink() or not existing.is_dir() or existing.stat().st_uid != os.getuid():
        return False
    expected = {p.relative_to(payload) for p in payload.rglob("*")}
    actual = set()
    pending = [existing]
    count = 0
    while pending:
        with os.scandir(pending.pop()) as entries:
            for entry in entries:
                count += 1
                if count > MAX_MEMBERS or entry.is_symlink():
                    return False
                path = Path(entry.path)
                relative = path.relative_to(existing)
                if "__pycache__" not in relative.parts:
                    actual.add(relative)
                if entry.is_dir(follow_symlinks=False):
                    pending.append(path)
    if actual != expected:
        return False
    for relative in expected:
        old, new = existing / relative, payload / relative
        if old.is_dir() != new.is_dir():
            return False
        if new.is_file():
            if (not old.is_file() or stat.S_IMODE(old.stat().st_mode) != stat.S_IMODE(new.stat().st_mode)
                    or old.stat().st_size != new.stat().st_size):
                return False
            with old.open("rb") as left, new.open("rb") as right:
                while chunk := left.read(128 * 1024):
                    if chunk != right.read(len(chunk)):
                        return False
    return True


def _run_installer(destination: Path, deadline: float) -> int:
    """Bound only our installer and its cache helpers, in a separate process group."""
    _remaining(deadline)
    process = subprocess.Popen(
        [sys.executable, str(destination / "bin/install-desktop")],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True, env=dict(os.environ, PYTHONPATH=str(destination)),
    )
    try:
        return process.wait(timeout=min(30, max(0.1, deadline - time.monotonic())))
    except subprocess.TimeoutExpired:
        # This unreaped child still owns its PID and isolated group; it cannot
        # identify the GUI's group, a terminal or an unrelated reused process.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait(timeout=3)
        raise


def install_update(release: Release) -> Path:
    """Install after a user click; keep old releases, configuration and all tmux state."""
    if (not TAG.fullmatch(release.tag)
            or release.archive_url != f"{DOWNLOADS}/{release.tag}/{release.archive_name}"
            or release.checksum_url != f"{DOWNLOADS}/{release.tag}/SHA256SUMS"):
        raise UpdateError("This is not an official ATerm release download.")
    try:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share").absolute().resolve()
        base.mkdir(parents=True, exist_ok=True)
        if base.stat().st_uid != os.getuid() or base.stat().st_mode & 0o022:
            raise UpdateError("The user data directory is not safely owned by this user.")
        exports = base / "aterm"
        exports.mkdir(mode=0o700, exist_ok=True)
        info = exports.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o002):
            raise UpdateError("The update installation directory is not safely owned by this user.")
        descriptor = os.open(exports, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as exc:
        raise UpdateError("Could not prepare the update installation directory.") from exc
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise UpdateError("Another update is being installed. Please try again shortly.") from exc
        opened = os.fstat(descriptor)
        if ((opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino)
                or opened.st_uid != os.getuid() or opened.st_mode & 0o002):
            raise UpdateError("The update installation directory changed. Please try again.")
        # Older desktop installers inherited umask 0002 and created this
        # application-owned directory as 0775. Make only this verified inode
        # private after the explicit install click; never chmod a caller root,
        # a symlink target, a foreign directory or a world-writable directory.
        if stat.S_IMODE(opened.st_mode) != 0o700:
            os.fchmod(descriptor, 0o700)
        deadline = time.monotonic() + 120
        revision = _revision(release.tag, deadline)
        expected = _checksum(_bytes(release.checksum_url, 64 * 1024, deadline), release.archive_name)
        with tempfile.TemporaryDirectory(prefix=".aterm-update-", dir=exports) as directory:
            stage = Path(directory)
            archive = stage / release.archive_name
            with archive.open("xb") as output:
                actual = _download(release.archive_url, output, MAX_ARCHIVE, deadline)
            if actual != expected:
                raise UpdateError("The download checksum does not match. Nothing was installed.")
            payload = _extract(archive, stage, release.version, revision, deadline)
            destination = exports / release.tag
            if destination.exists() or destination.is_symlink():
                if not _same_export(destination, payload):
                    raise UpdateError("Existing files for this version were changed; they were not overwritten.")
            else:
                payload.rename(destination)
            if _run_installer(destination, deadline):
                raise UpdateError("The update was downloaded, but its launcher could not be installed. Try again.")
            return destination
    except UpdateError:
        raise
    except (OSError, ValueError, UnicodeError, EOFError, tarfile.TarError, subprocess.TimeoutExpired) as exc:
        raise UpdateError("Could not install the update. Your current app and sessions are unchanged.") from exc
    finally:
        os.close(descriptor)
