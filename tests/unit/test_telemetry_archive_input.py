"""Archive preflight reads private bytes; no extraction or Docker operation."""

import hashlib
import gzip
import importlib.util
import io
from pathlib import Path
import tarfile

import pytest


SPEC = importlib.util.spec_from_file_location('telemetry_archive_input',
    Path(__file__).parents[1] / 'acceptance/archive_input.py')
archive_input = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(archive_input)


def archive(path, entries, compressed=False):
    with tarfile.open(path, 'w:gz' if compressed else 'w') as packed:
        for name, value in entries:
            item = tarfile.TarInfo(name)
            if value is None:
                item.type = tarfile.SYMTYPE
                item.linkname = '/foreign-canary'
                packed.addfile(item)
            else:
                item.size = len(value)
                packed.addfile(item, io.BytesIO(value))


@pytest.mark.parametrize('prefix,compressed', [('', False), ('aterm-1.3.0/', True)])
def test_flat_and_public_assets_bind_exact_version_commit_and_bytes(tmp_path, prefix, compressed):
    path = tmp_path / 'source.tar'
    archive(path, [(prefix + 'aterm/__init__.py', b'public source'),
                   (prefix + '_version.txt', b'1.3.0\n' + b'a' * 40 + b'\n')], compressed)
    result = archive_input.inspect_archive(path)
    assert result['strip_components'] == bool(prefix)
    assert result['version'] == '1.3.0' and result['commit'] == 'a' * 40
    assert result['archive_sha256'] == hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize('extra', [('../escape', b'x'), ('/absolute', b'x'),
                                 ('aterm/link', None), ('aterm//alias', b'x'),
                                 ('_version.txt', b'1.3.0\n' + b'a' * 40 + b'\n')])
def test_unsafe_or_duplicate_entries_are_rejected_before_extraction(tmp_path, extra):
    path = tmp_path / 'source.tar'
    archive(path, [('_version.txt', b'1.3.0\n' + b'a' * 40 + b'\n'), extra])
    with pytest.raises(ValueError):
        archive_input.inspect_archive(path)
    assert list(tmp_path.iterdir()) == [path]


def test_prefixed_asset_cannot_mix_roots_or_claim_another_version(tmp_path):
    path = tmp_path / 'source.tar'
    archive(path, [('aterm-1.2.0/_version.txt', b'1.3.0\n' + b'a' * 40 + b'\n'),
                   ('outside/file', b'x')])
    with pytest.raises(ValueError, match='prefix'):
        archive_input.inspect_archive(path)


def test_missing_or_unpinned_marker_is_rejected(tmp_path):
    path = tmp_path / 'source.tar'
    archive(path, [('_version.txt', b'1.3.0\nmain\n')])
    with pytest.raises(ValueError, match='exact version'):
        archive_input.inspect_archive(path)


def test_compressed_extension_metadata_is_bounded_before_tarfile_parses_it(tmp_path, monkeypatch):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode='w') as packed:
        extension = tarfile.TarInfo('././@LongLink')
        extension.type = tarfile.GNUTYPE_LONGNAME
        extension.size = 8192
        packed.addfile(extension, io.BytesIO(b'x' * 8191 + b'\0'))
        item = tarfile.TarInfo('member')
        packed.addfile(item, io.BytesIO())
    path = tmp_path / 'metadata.tar.gz'
    path.write_bytes(gzip.compress(raw.getvalue()))
    monkeypatch.setattr(archive_input, 'MAX_EXPANDED_BYTES', 2048)
    with pytest.raises(ValueError, match='expanded archive stream'):
        archive_input.inspect_archive(path)


def test_snapshot_hash_remains_bound_when_original_is_replaced(tmp_path):
    path, frozen = tmp_path / 'source.tar', tmp_path / 'snapshot.tar'
    archive(path, [('_version.txt', b'1.3.0\n' + b'a' * 40 + b'\n')])
    original = path.read_bytes()
    receipt = archive_input.inspect_archive(path, frozen)
    archive(path, [('_version.txt', b'1.3.0\n' + b'b' * 40 + b'\n')])
    assert frozen.read_bytes() == original != path.read_bytes()
    assert hashlib.sha256(frozen.read_bytes()).hexdigest() == receipt['archive_sha256']
    assert frozen.stat().st_mode & 0o777 == 0o400


def test_snapshot_never_overwrites_a_foreign_path(tmp_path):
    path, frozen = tmp_path / 'source.tar', tmp_path / 'snapshot.tar'
    archive(path, [('_version.txt', b'1.3.0\n' + b'a' * 40 + b'\n')])
    frozen.write_bytes(b'canary')
    with pytest.raises(FileExistsError):
        archive_input.inspect_archive(path, frozen)
    assert frozen.read_bytes() == b'canary'
