"""Verify the real release archive can satisfy the source ownership boundary."""

import hashlib
import os
from pathlib import Path
import subprocess
import tarfile

import pytest


@pytest.mark.parametrize('candidate', [False, True])
def test_release_archive_has_safe_modes_and_a_matching_checksum(tmp_path, candidate):
    root = Path(__file__).resolve().parents[2]
    repository = tmp_path / 'repository'
    repository.mkdir()
    home = tmp_path / 'home'
    home.mkdir()
    environment = dict(os.environ, HOME=str(home), GIT_CONFIG_GLOBAL='/dev/null',
                       GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_COUNT='0')
    environment = {k: v for k, v in environment.items()
                   if not k.startswith('GIT_') or k in ('GIT_CONFIG_GLOBAL', 'GIT_CONFIG_NOSYSTEM', 'GIT_CONFIG_COUNT')}

    def git(*arguments):
        return subprocess.check_output(['git', '-C', str(repository), *arguments],
                                       env=environment, text=True, stderr=subprocess.PIPE, timeout=10)

    git('init', '-q')
    (repository / 'aterm').mkdir()
    (repository / 'aterm/__init__.py').write_text('__version__ = "9.8.7"\n')
    (repository / 'CHANGELOG.md').write_text('# Changelog\n\n## [9.8.7]\n\nSafe archive fixture.\n')
    launcher = repository / 'launcher'
    launcher.write_text('#!/bin/sh\nexit 0\n')
    launcher.chmod(0o775)
    git('add', '.')
    git('-c', 'user.name=Release fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm', 'Fixture')
    if not candidate:
        git('tag', 'v9.8.7')
    output = tmp_path / 'artifacts'
    arguments = ['--candidate', '9.8.7', str(output)] if candidate else ['v9.8.7', str(output)]
    subprocess.run(['bash', str(root / 'scripts/ops/prepare-release.sh'), *arguments],
                   cwd=repository, env=environment, check=True, capture_output=True, timeout=15)
    archive = output / 'aterm-9.8.7.tar.gz'
    digest, filename = (output / 'SHA256SUMS').read_text().split()
    assert digest == hashlib.sha256(archive.read_bytes()).hexdigest() and filename == archive.name
    with tarfile.open(archive) as entries:
        members = entries.getmembers()
        assert all(not member.mode & 0o022 for member in members)
        timestamp = int(git('show', '-s', '--format=%ct', 'HEAD').strip())
        assert all(member.mtime == timestamp for member in members)
        assert entries.getmember('aterm-9.8.7/launcher').mode & 0o111
        assert entries.extractfile('aterm-9.8.7/aterm/__init__.py').read() == b'__version__ = "9.8.7"\n'
        assert entries.extractfile('aterm-9.8.7/_version.txt').read().decode().splitlines() == ['9.8.7', git('rev-parse', 'HEAD').strip()]
    assert 'Safe archive fixture.' in (output / 'release-notes.md').read_text()
