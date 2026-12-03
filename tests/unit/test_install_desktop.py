import os
import re
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

from tests.waiting import wait_until

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "bin" / "install-desktop"


def _tool(directory: Path, name: str, log: Path, exit_code: int = 0) -> None:
    path = directory / name
    path.write_text(
        "#!/bin/sh\nprintf '%%s\\n' \"$@\" >> %s\nexit %d\n"
        % (str(log), exit_code),
        encoding="utf-8",
    )
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _env(tmp_path: Path, path: Path, log: Path | None = None) -> dict:
    env = {
        "HOME": str(tmp_path),
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "PATH": str(path),
    }
    if log is not None:
        env["INSTALL_LOG"] = str(log)
    return env


def _run(tmp_path: Path, path: Path, log: Path | None = None):
    return subprocess.run(
        [str(SCRIPT)],
        env=_env(tmp_path, path, log),
        capture_output=True,
        text=True,
        timeout=20,
    )


def _installed(tmp_path: Path) -> Path:
    return tmp_path / "data" / "applications" / "io.github.aterm.Aterm.desktop"


def test_entry_is_named_after_the_application_id(tmp_path):
    """Wayland matches windows to desktop files by app id."""
    emptybin = tmp_path / "empty"
    emptybin.mkdir()

    result = _run(tmp_path, emptybin)

    assert result.returncode == 0, result.stderr
    entry = _installed(tmp_path)
    assert entry.exists()
    assert "StartupWMClass=io.github.aterm.Aterm" in entry.read_text(encoding="utf-8")


def test_installed_name_is_the_real_application_id(tmp_path):
    app_id = re.search(
        r'^APP_ID\s*=\s*"([^"]+)"',
        (REPO / "aterm" / "app.py").read_text(encoding="utf-8"),
        re.MULTILINE,
    ).group(1)
    emptybin = tmp_path / "empty"
    emptybin.mkdir()

    result = _run(tmp_path, emptybin)

    assert result.returncode == 0, result.stderr
    assert _installed(tmp_path).name == f"{app_id}.desktop"


def test_installer_renders_repo_path_and_runs_desktop_tools(tmp_path):
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    log = tmp_path / "calls.log"
    _tool(fakebin, "desktop-file-validate", log)
    _tool(fakebin, "update-desktop-database", log)

    result = _run(tmp_path, fakebin, log)

    assert result.returncode == 0, result.stderr
    entry = _installed(tmp_path).read_text(encoding="utf-8")
    assert "@REPO@" not in entry
    assert "Exec=%s/bin/aterm" % REPO in entry
    calls = log.read_text(encoding="utf-8").splitlines()
    validated = Path(calls[0])
    target = _installed(tmp_path)
    assert validated.name == target.name
    assert validated.parent.parent == target.parent
    assert validated != target
    assert str(target.parent) in calls


def test_entry_and_installed_icons_share_one_icon_name(tmp_path):
    emptybin = tmp_path / "empty"
    emptybin.mkdir()

    result = _run(tmp_path, emptybin)

    assert result.returncode == 0, result.stderr
    entry = _installed(tmp_path).read_text(encoding="utf-8")
    assert "Icon=aterm\n" in entry
    hicolor = tmp_path / "data" / "icons" / "hicolor"
    installed = sorted(hicolor.glob("*/apps/aterm.png"))
    assert installed, "no icon was installed into the hicolor theme"
    sizes = {path.parent.parent.name for path in installed}
    assert {"16x16", "48x48", "256x256", "512x512"} <= sizes
    for path in installed:
        source = REPO / "packaging" / "icons" / ("aterm-%s.png" % path.parent.parent.name.split("x")[0])
        assert path.read_bytes() == source.read_bytes()


def test_icon_cache_is_refreshed_when_the_tool_exists(tmp_path):
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    log = tmp_path / "calls.log"
    _tool(fakebin, "gtk-update-icon-cache", log)

    result = _run(tmp_path, fakebin, log)

    assert result.returncode == 0, result.stderr
    calls = log.read_text(encoding="utf-8").splitlines()
    assert str(tmp_path / "data" / "icons" / "hicolor") in calls


def test_validation_failure_leaves_no_desktop_entry(tmp_path):
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    log = tmp_path / "calls.log"
    _tool(fakebin, "desktop-file-validate", log, exit_code=1)

    result = _run(tmp_path, fakebin, log)

    assert result.returncode != 0
    assert not _installed(tmp_path).exists()
    assert result.stderr


def test_missing_tools_still_install(tmp_path):
    emptybin = tmp_path / "empty"
    emptybin.mkdir()

    result = _run(tmp_path, emptybin)

    assert result.returncode == 0, result.stderr
    assert _installed(tmp_path).exists()


def test_reinstall_replaces_the_entry(tmp_path):
    emptybin = tmp_path / "empty"
    emptybin.mkdir()
    target = _installed(tmp_path)
    target.parent.mkdir(parents=True)
    target.write_text("stale", encoding="utf-8")

    result = _run(tmp_path, emptybin)

    assert result.returncode == 0, result.stderr
    assert "stale" not in target.read_text(encoding="utf-8")


def test_validation_failure_preserves_previous_desktop_entry(tmp_path):
    fakebin = tmp_path / "bin"
    fakebin.mkdir()
    _tool(fakebin, "desktop-file-validate", tmp_path / "calls.log", exit_code=1)
    target = _installed(tmp_path)
    target.parent.mkdir(parents=True)
    target.write_text("previous desktop launcher", encoding="utf-8")

    result = _run(tmp_path, fakebin)

    assert result.returncode != 0
    assert target.read_text(encoding="utf-8") == "previous desktop launcher"


@pytest.fixture
def tagged_checkout(tmp_path):
    """Create a real local tag with an executable desktop launcher."""
    git = shutil.which("git")
    if not git:
        pytest.skip("git is needed to export a tag")
    checkout = tmp_path / "working checkout"
    (checkout / "bin").mkdir(parents=True)
    (checkout / "packaging").mkdir()
    shutil.copy2(SCRIPT, checkout / "bin" / SCRIPT.name)
    shutil.copy2(REPO / "packaging" / "aterm.desktop.in", checkout / "packaging")
    launcher = checkout / "bin" / "aterm"
    launcher.write_text('#!/bin/sh\ncat "$(dirname -- "$0")/../payload" > "$RECORD"\n')
    launcher.chmod(0o755)
    (checkout / "payload").write_text("release payload")

    def in_repo(*args):
        return subprocess.check_output(
            [git, "-C", str(checkout), *args], text=True, timeout=20
        ).strip()

    in_repo("init", "--quiet")
    in_repo("config", "user.name", "ATerm installer test")
    in_repo("config", "user.email", "aterm@example.invalid")
    in_repo("add", ".")
    in_repo("commit", "-qm", "Release")
    in_repo("tag", "v0.2.2")
    return checkout, in_repo


def _install_tag(checkout: Path, environment: dict, tag: str):
    return subprocess.run(
        [str(checkout / "bin" / SCRIPT.name), "--tag", tag],
        env=environment, text=True, capture_output=True, timeout=20,
    )


def test_tagged_desktop_launch_stays_pinned_after_checkout_edit(tmp_path, tagged_checkout):
    checkout, git = tagged_checkout
    data_home = tmp_path / "installed copy % ready"
    record = tmp_path / "launched"
    environment = _env(tmp_path, Path(os.defpath)) | {
        "XDG_DATA_HOME": str(data_home), "RECORD": str(record),
    }
    result = _install_tag(checkout, environment, "v0.2.2")
    assert result.returncode == 0, result.stderr
    export = data_home / "aterm" / "v0.2.2"
    assert (export / "_version.txt").read_text() == f"0.2.2\n{git('rev-parse', 'HEAD')}\n"
    assert not (checkout / "_version.txt").exists()
    assert not (export / ".git").exists()

    (checkout / "payload").write_text("working copy was edited")
    result = _install_tag(checkout, environment, "v0.2.2")
    assert result.returncode == 0, result.stderr
    assert (export / "payload").read_text() == "release payload"
    desktop = data_home / "applications" / "io.github.aterm.Aterm.desktop"
    gio = shutil.which("gio")
    if not gio:
        pytest.skip("gio is needed to launch the desktop entry")
    result = subprocess.run([gio, "launch", str(desktop)], env=environment,
                            text=True, capture_output=True, timeout=10)
    assert result.returncode == 0, result.stderr
    assert wait_until(
        lambda: record.exists() and record.read_text() == "release payload", timeout=5
    )


def test_installing_a_moved_tag_preserves_its_previous_export(tmp_path, tagged_checkout):
    checkout, git = tagged_checkout
    environment = _env(tmp_path, Path(os.defpath))
    result = _install_tag(checkout, environment, "v0.2.2")
    assert result.returncode == 0, result.stderr
    desktop = _installed(tmp_path)
    previous = desktop.read_bytes()

    (checkout / "payload").write_text("replacement payload")
    git("commit", "-qam", "Different release")
    git("tag", "--force", "v0.2.2")
    result = _install_tag(checkout, environment, "v0.2.2")
    assert result.returncode == 1
    assert "different tagged commit" in result.stderr
    assert desktop.read_bytes() == previous
    assert (tmp_path / "data" / "aterm" / "v0.2.2" / "payload").read_text() == "release payload"


def test_bad_tags_leave_the_current_launcher_intact(tmp_path, tagged_checkout):
    checkout, _git = tagged_checkout
    environment = _env(tmp_path, Path(os.defpath))
    result = _install_tag(checkout, environment, "v0.2.2")
    assert result.returncode == 0, result.stderr
    previous = _installed(tmp_path).read_bytes()

    for tag in ("v99.1.2", "../v0.2.2"):
        result = _install_tag(checkout, environment, tag)
        assert result.returncode == 1, result.stderr
        assert _installed(tmp_path).read_bytes() == previous
    assert [path.name for path in (tmp_path / "data" / "aterm").iterdir()] == ["v0.2.2"]
