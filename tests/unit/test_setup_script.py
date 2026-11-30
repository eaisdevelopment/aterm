import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SETUP = REPO / "bin" / "setup"


def _run(*args):
    return subprocess.run(
        [str(SETUP), *args], capture_output=True, text=True, timeout=20
    )


def _packages(*args):
    result = _run("--list", *args)
    assert result.returncode == 0, result.stderr
    return set(result.stdout.split())


def test_the_runtime_set_covers_the_stack_the_app_needs():
    packages = _packages()
    assert {"python3-gi", "gir1.2-gtk-3.0", "gir1.2-vte-2.91", "tmux"} <= packages


def test_the_development_set_adds_the_test_dependencies():
    packages = _packages("--dev")
    assert {"python3-pytest", "python3-pil"} <= packages


def test_the_acceptance_set_includes_native_wayland_clipboard_capture():
    """wl-clipboard is what makes the physical D1-D7 evidence capture possible."""
    packages = _packages("--acceptance")
    assert "wl-clipboard" in packages
    assert "ydotool" in packages, "native Wayland input injection is required by V v2.2.0"
    assert {"xclip", "xdotool", "xvfb", "scrot"} <= packages


def test_an_unknown_option_is_rejected():
    result = _run("--nonsense")
    assert result.returncode == 2
    assert "unknown option" in result.stderr
