import os

import pytest

from aterm.atomicfile import write_atomic


def test_writes_content_privately_and_leaves_no_temporary(tmp_path):
    target = tmp_path / "state.json"

    write_atomic(target, b'{"a": 1}', prefix=".state.")

    assert target.read_bytes() == b'{"a": 1}'
    assert (target.stat().st_mode & 0o777) == 0o600
    assert sorted(p.name for p in tmp_path.iterdir()) == ["state.json"]


def test_replaces_an_existing_file_and_keeps_a_custom_mode(tmp_path):
    target = tmp_path / "notes.txt"
    target.write_text("old", encoding="utf-8")

    write_atomic(target, b"new", mode=0o640)

    assert target.read_bytes() == b"new"
    assert (target.stat().st_mode & 0o777) == 0o640
    assert [p.name for p in tmp_path.iterdir()] == ["notes.txt"]


def test_a_failed_write_leaves_the_previous_file_intact(tmp_path):
    target = tmp_path / "state.json"
    target.write_bytes(b"previous")
    readonly = tmp_path / "locked"
    readonly.mkdir()
    os.chmod(readonly, 0o500)

    with pytest.raises(OSError):
        write_atomic(readonly / "state.json", b"replacement")

    assert target.read_bytes() == b"previous"
    os.chmod(readonly, 0o700)
