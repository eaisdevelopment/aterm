import subprocess
from pathlib import Path

import aterm

ROOT = Path(__file__).resolve().parents[2]


def test_package_exposes_a_version():
    assert aterm.__version__


def test_launcher_is_valid_shell_and_uses_the_system_interpreter():
    launcher = ROOT / "bin" / "aterm"
    assert launcher.is_file()

    syntax = subprocess.run(
        ["sh", "-n", str(launcher)], capture_output=True, text=True
    )
    assert syntax.returncode == 0, syntax.stderr

    text = launcher.read_text(encoding="utf-8")
    assert "readlink -f" in text
    # The launcher uses the system interpreter and no longer exports
    # PYTHONPATH; it puts the repository on sys.path for that process only.
    assert "/usr/bin/python3 -c" in text
    assert "from aterm.__main__ import main" in text


def test_desktop_entry_uses_the_launcher_without_a_shell():
    desktop = ROOT / "packaging" / "aterm.desktop.in"
    assert desktop.is_file()
    text = desktop.read_text(encoding="utf-8")
    assert "Exec=@REPO@/bin/aterm" in text
    assert "Terminal=false" in text
    assert "Categories=System;TerminalEmulator;" in text
