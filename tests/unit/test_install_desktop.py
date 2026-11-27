import re
import stat
import subprocess
from pathlib import Path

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
    assert str(_installed(tmp_path)) in calls
    assert str(_installed(tmp_path).parent) in calls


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
