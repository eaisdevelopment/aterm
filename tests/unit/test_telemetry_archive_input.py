"""Archive preflight reads private bytes; no extraction or Docker operation."""

import hashlib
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
