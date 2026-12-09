"""WM-02/03: explicit project writes preserve sources and collision targets."""

import os
from pathlib import Path
import threading
from types import SimpleNamespace

import pytest

from aterm import file_operations as operations
from aterm.file_operations import child_name, copy_into, create_child


@pytest.mark.parametrize("name", ["", " ", ".", "..", "a/b", "bad\x00name", "a\nb"])
def test_invalid_child_names_never_create_entries(tmp_path, name):
    with pytest.raises(ValueError):
        create_child(str(tmp_path), name, folder=False)
    assert list(tmp_path.iterdir()) == []


def test_creation_preserves_spaces_unicode_and_existing_content(tmp_path):
    name = " Ω report .txt "
    assert child_name(name) == name
    result = create_child(str(tmp_path), name, folder=False)
    assert Path(result).read_bytes() == b""
    Path(result).write_bytes(b"keep")
    for folder in (False, True):
        with pytest.raises(FileExistsError):
            create_child(str(tmp_path), name, folder=folder)
    assert Path(result).read_bytes() == b"keep"
    directory = Path(create_child(str(tmp_path), "new folder", folder=True))
    assert directory.is_dir() and list(directory.iterdir()) == []


def test_creation_refuses_missing_or_symlinked_parent(tmp_path):
    with pytest.raises(FileNotFoundError):
        create_child(str(tmp_path / "missing"), "file", folder=False)
    actual = tmp_path / "actual"
    actual.mkdir()
    link = tmp_path / "link"
    link.symlink_to(actual, target_is_directory=True)
    with pytest.raises(OSError):
        create_child(str(link), "file", folder=False)
    assert not list(actual.iterdir())


def test_copy_nested_directory_keeps_sources_and_empty_files(tmp_path):
    source = tmp_path / "first" / "Ω folder"
    (source / "nested").mkdir(parents=True)
    (source / "nested" / "binary").write_bytes(bytes(range(256)))
    (source / "empty").touch()
    destination = tmp_path / "second"
    destination.mkdir()
    result = Path(copy_into(str(source), str(destination)))
    assert result == destination / source.name
    assert (result / "nested" / "binary").read_bytes() == bytes(range(256))
    assert (result / "empty").stat().st_size == 0
    assert (source / "nested" / "binary").read_bytes() == bytes(range(256))
    assert sorted(p.name for p in destination.iterdir()) == [source.name]


def test_file_copy_and_collision_never_replace_existing_destination(tmp_path):
    source = tmp_path / "bytes"
    source.write_bytes(b"all bytes\x00\xff")
    destination = tmp_path / "dest"
    destination.mkdir()
    copied = Path(copy_into(str(source), str(destination)))
    assert copied.read_bytes() == source.read_bytes()
    copied.write_bytes(b"existing")
    with pytest.raises(FileExistsError):
        copy_into(str(source), str(destination))
    assert copied.read_bytes() == b"existing"


def test_racing_empty_destination_directory_is_not_overwritten(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    (source / "file").touch()
    destination = tmp_path / "dest"
    destination.mkdir()
    publish = operations._publish
    identity = []
    def collide(parent, staged, name):
        os.mkdir(name, dir_fd=parent)
        identity.append(os.stat(name, dir_fd=parent).st_ino)
        publish(parent, staged, name)
    monkeypatch.setattr(operations, "_publish", collide)
    with pytest.raises(FileExistsError):
        copy_into(str(source), str(destination))
    assert (destination / source.name).stat().st_ino == identity[0]
    assert list((destination / source.name).iterdir()) == []
    assert [p.name for p in destination.iterdir()] == [source.name]


def test_self_descendant_symlink_and_fifo_sources_are_refused(tmp_path):
    source = tmp_path / "source"
    nested = source / "nested"
    nested.mkdir(parents=True)
    for target in (source, nested):
        with pytest.raises(ValueError, match="itself"):
            copy_into(str(source), str(target))
    destination = tmp_path / "dest"
    destination.mkdir()
    (source / "link").symlink_to(destination, target_is_directory=True)
    with pytest.raises(OSError):
        copy_into(str(source), str(destination))
    assert list(destination.iterdir()) == []
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    with pytest.raises(ValueError, match="regular"):
        copy_into(str(fifo), str(destination))


def test_cancel_and_copy_budget_failures_leave_no_published_tree(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.write_bytes(b"12345")
    destination = tmp_path / "dest"
    destination.mkdir()
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(InterruptedError):
        copy_into(str(source), str(destination), cancel)
    monkeypatch.setattr(operations, "MAX_COPY_BYTES", 4)
    with pytest.raises(ValueError, match="limit"):
        copy_into(str(source), str(destination))
    assert list(destination.iterdir()) == []
    assert source.read_bytes() == b"12345"


def test_publish_failure_removes_read_only_staging_without_changing_source(tmp_path, monkeypatch):
    source = tmp_path / "source"
    nested = source / "read-only"
    nested.mkdir(parents=True)
    (nested / "file").write_bytes(b"keep source")
    (nested / "file").chmod(0o444)
    nested.chmod(0o500)
    source.chmod(0o500)
    destination = tmp_path / "destination"
    destination.mkdir()
    def fail_publish(*_args):
        raise OSError("injected publish failure")
    monkeypatch.setattr(operations, "_publish", fail_publish)
    try:
        with pytest.raises(OSError, match="injected publish failure"):
            copy_into(str(source), str(destination))
        assert list(destination.iterdir()) == []
        assert (nested / "file").read_bytes() == b"keep source"
        assert source.stat().st_mode & 0o777 == 0o500
        assert nested.stat().st_mode & 0o777 == 0o500
        assert (nested / "file").stat().st_mode & 0o777 == 0o444
    finally:
        source.chmod(0o700)
        nested.chmod(0o700)


def test_staging_cleanup_unlinks_links_without_chmod_or_traversal(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.write_bytes(b"source")
    destination = tmp_path / "destination"
    destination.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir(mode=0o700)
    (outside / "keep").write_bytes(b"untouched")
    outside.chmod(0o500)
    def fail_publish(parent, staged, _name):
        stage = Path(f"/proc/self/fd/{parent}") / Path(staged).parent
        (stage / "link").symlink_to(outside, target_is_directory=True)
        raise OSError("injected publication failure")
    monkeypatch.setattr(operations, "_publish", fail_publish)
    try:
        with pytest.raises(OSError, match="injected publication failure"):
            copy_into(str(source), str(destination))
        assert list(destination.iterdir()) == []
        assert outside.stat().st_mode & 0o777 == 0o500
        assert (outside / "keep").read_bytes() == b"untouched"
        assert source.read_bytes() == b"source"
    finally:
        outside.chmod(0o700)


def test_cleanup_removes_inaccessible_staged_directory(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    (source / "file").write_bytes(b"source")
    destination = tmp_path / "destination"
    destination.mkdir()
    def fail_publish(parent, staged, _name):
        Path(f"/proc/self/fd/{parent}", staged).chmod(0o000)
        raise OSError("injected publication failure")
    monkeypatch.setattr(operations, "_publish", fail_publish)
    with pytest.raises(OSError, match="injected publication failure"):
        copy_into(str(source), str(destination))
    assert list(destination.iterdir()) == []
    assert (source / "file").read_bytes() == b"source"


def test_entry_budget_failure_removes_partial_staging_and_keeps_other_files(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    originals = {"first": b"first bytes", "second": b"second bytes"}
    for name, payload in originals.items():
        (source / name).write_bytes(payload)
    destination = tmp_path / "destination"
    destination.mkdir()
    (destination / "keep").write_bytes(b"existing destination")
    # Use a small fixture budget to cross the entry boundary with real files,
    # rather than creating 100,001 entries for this display-free check.
    monkeypatch.setattr(operations, "MAX_COPY_ENTRIES", 2)
    with pytest.raises(ValueError, match="limit"):
        copy_into(str(source), str(destination))
    assert sorted(p.name for p in destination.iterdir()) == ["keep"]
    assert (destination / "keep").read_bytes() == b"existing destination"
    assert {p.name: p.read_bytes() for p in source.iterdir()} == originals


@pytest.mark.parametrize("nested_directories, accepted", [(63, True), (65, False)])
def test_real_directory_depth_budget_keeps_sources_and_never_publishes_partial_trees(
    tmp_path, nested_directories, accepted,
):
    source = tmp_path / "source"
    source.mkdir()
    leaf = source
    for _ in range(nested_directories):
        leaf /= "nested"
        leaf.mkdir()
    (leaf / "data").write_bytes(b"deep original")
    destination = tmp_path / "destination"
    destination.mkdir()
    if accepted:
        result = Path(copy_into(str(source), str(destination)))
        assert (result / leaf.relative_to(source) / "data").read_bytes() == b"deep original"
        assert sorted(p.name for p in destination.iterdir()) == ["source"]
    else:
        with pytest.raises(ValueError, match="64 levels"):
            copy_into(str(source), str(destination))
        assert list(destination.iterdir()) == []
    assert (leaf / "data").read_bytes() == b"deep original"


@pytest.mark.parametrize("interruption", ["cancel", "deadline"])
def test_streaming_copy_stops_after_interruption_without_publishing(tmp_path, monkeypatch, interruption):
    source = tmp_path / "source"
    payload = bytes(range(256)) * 8192
    source.write_bytes(payload)
    source_identity = source.stat().st_dev, source.stat().st_ino
    destination = tmp_path / "destination"
    destination.mkdir()
    (destination / "keep").write_bytes(b"existing destination")
    cancel = threading.Event()
    clock, reads = [0.0], []
    # This is a controlled-clock unit check of the specified five-minute
    # boundary, not a claim that a five-minute wall-clock workload was run.
    monkeypatch.setattr(operations, "time", SimpleNamespace(monotonic=lambda: clock[0]))
    read = os.read

    def interrupt_after_source_read(descriptor, length):
        data = read(descriptor, length)
        info = os.fstat(descriptor)
        if (info.st_dev, info.st_ino) == source_identity:
            reads.append(len(data))
            if data and interruption == "cancel":
                cancel.set()
            elif data:
                clock[0] = 301.0
        return data

    monkeypatch.setattr(operations.os, "read", interrupt_after_source_read)
    error = InterruptedError if interruption == "cancel" else ValueError
    with pytest.raises(error, match="cancelled" if interruption == "cancel" else "5 minutes"):
        copy_into(str(source), str(destination), cancel)
    assert len(reads) == 1 and reads[0] > 0, "An interrupted copy must stop before any further read"
    assert source.read_bytes() == payload
    assert sorted(p.name for p in destination.iterdir()) == ["keep"]
    assert (destination / "keep").read_bytes() == b"existing destination"
