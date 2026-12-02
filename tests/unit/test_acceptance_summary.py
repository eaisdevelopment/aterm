"""Acceptance rows must name reachable revisions and current covered code."""

import json
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "acceptance" / "summarise.py"


def _git(repo, *args):
    return subprocess.check_output(
        ["git", "-C", str(repo), *args], text=True, stderr=subprocess.PIPE,
        timeout=10,
    ).strip()


def _commit(repo, filename, text):
    path = repo / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    _git(repo, "add", filename)
    _git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "commit", "-qm", f"Update {filename}")
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def evidence_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    base = _commit(repo, "terminal.py", "before\n")
    row = {
        "id": "D1",
        "result": "pass",
        "commit": base,
        "version": "0.3.0",
        "display": "Wayland",
        "input": "physical keyboard",
        "artifact": "recording.webm",
        "paths": ["terminal.py"],
    }
    return repo, row


def _summarise(repo, rows, release="HEAD", *options):
    evidence = repo / "evidence.json"
    evidence.write_text(json.dumps(rows), encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(evidence), "--repo", str(repo),
         "--release", release, *options],
        capture_output=True, text=True, timeout=10,
    )


def test_changes_outside_the_covered_paths_keep_the_row_current(evidence_repo):
    repo, row = evidence_repo
    _commit(repo, "notes.md", "release notes\n")
    result = _summarise(repo, [row])
    assert result.returncode == 0
    assert "## Verified (1)" in result.stdout
    assert "## Stale (0)" in result.stdout


def test_a_covered_change_makes_the_row_stale(evidence_repo):
    repo, row = evidence_repo
    newer = _commit(repo, "terminal.py", "after\n")
    result = _summarise(repo, [row])
    assert result.returncode == 1
    assert "## Stale (1)" in result.stdout
    assert newer[:12] in result.stdout


def test_a_non_ancestor_commit_cannot_cover_a_release(evidence_repo):
    repo, row = evidence_repo
    _git(repo, "switch", "-c", "other")
    row["commit"] = _commit(repo, "terminal.py", "outside main\n")
    result = _summarise(repo, [row], release="main")
    assert result.returncode == 1
    assert "outside the release history" in result.stdout


def test_a_row_without_a_commit_fails(evidence_repo):
    repo, row = evidence_repo
    del row["commit"]
    result = _summarise(repo, [row])
    assert result.returncode == 2
    assert "missing a value for commit" in result.stderr


def test_coverage_cannot_reference_an_untracked_path(evidence_repo):
    repo, row = evidence_repo
    row["paths"] = ["missing.py"]
    result = _summarise(repo, [row])
    assert result.returncode == 2
    assert "no covered path" in result.stderr


def test_duplicate_evidence_for_the_same_row_and_display_fails(evidence_repo):
    repo, row = evidence_repo
    result = _summarise(repo, [row, {**row, "result": "fail"}])
    assert result.returncode == 2
    assert "duplicate evidence for D1 on Wayland" in result.stderr


@pytest.mark.parametrize("feature_rows", [[], ["009/SC-001", "015/Opt in and restart"]])
def test_gate_checks_both_displays_and_exact_candidate_metadata(evidence_repo, feature_rows):
    repo, example = evidence_repo
    required = [f"{letter}1" for letter in "ABCDEF"]
    _commit(
        repo, "docs/specification/ATerm_MVP_Specification.md",
        "\n".join(f"| {row_id} | Procedure |" for row_id in required),
    )
    _commit(repo, "tests/acceptance/comprehension.md", "## C-01 — Question\n")
    if feature_rows:
        _commit(repo, "tests/acceptance/release-rows.json", json.dumps(feature_rows))
    candidate = _commit(repo, "aterm/__init__.py", '__version__ = "0.3.0"\n')
    rows = [
        {**example, "id": row_id, "display": display, "commit": candidate}
        for row_id in [*required, "C-01", *feature_rows] for display in ("X11", "Wayland")
    ]

    result = _summarise(repo, rows, candidate, "--gate")
    assert result.returncode == 0, result.stderr
    assert f"## Verified ({14 + 2 * len(feature_rows)})" in result.stdout

    rows[0]["commit"] = example["commit"]
    rows[1]["version"] = "0.2.2"
    rows[2]["result"] = "assumed"
    rows = [r for r in rows if r["display"] != "Wayland" or r["id"] not in ["C-01", *feature_rows]]
    result = _summarise(repo, rows, candidate, "--gate")
    assert result.returncode == 1
    assert "A1 · X11 · needs a pass on this revision and version" in result.stdout
    assert "A1 · Wayland · needs a pass on this revision and version" in result.stdout
    assert "B1 · X11 · assumed" in result.stdout
    assert "C-01 · Wayland · missing" in result.stdout
    for row_id in feature_rows:
        assert f"{row_id} · Wayland · missing" in result.stdout
