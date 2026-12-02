"""Report pinned acceptance evidence and detect stale release rows."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys


RESULTS = ("pass", "fail", "assumed", "not-run")
FIELDS = ("id", "result", "commit", "version", "display", "input", "artifact")
DISPLAYS = ("X11", "Wayland")
MVP_SPEC = "docs/specification/ATerm_MVP_Specification.md"
COMPREHENSION = "tests/acceptance/comprehension.md"
EXTRA_RELEASE_ROWS = "tests/acceptance/release-rows.json"


@dataclass(frozen=True)
class Evidence:
    row_id: str
    result: str
    commit: str
    version: str
    display: str
    input_mechanism: str
    artifact: str
    paths: tuple[str, ...]


def read_evidence(path: Path) -> list[Evidence]:
    """Require a revision, capture metadata and covered paths for each row."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        raise ValueError("evidence must be a non-empty list of acceptance rows")
    rows = []
    keys = set()
    for index, entry in enumerate(data, start=1):
        if not isinstance(entry, dict):
            raise ValueError(f"row {index} must be a JSON object")
        for field in FIELDS:
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise ValueError(f"row {index} is missing a value for {field}")
        if entry["result"] not in RESULTS:
            raise ValueError(f"row {index} has an unknown result {entry['result']!r}")
        if not re.fullmatch(r"[0-9a-fA-F]{7,40}", entry["commit"]):
            raise ValueError(f"row {index} must pin a Git commit SHA")
        key = (entry["id"], entry["display"])
        if key in keys:
            raise ValueError(f"duplicate evidence for {key[0]} on {key[1]}")
        keys.add(key)
        paths = entry.get("paths")
        if not isinstance(paths, list) or not paths:
            raise ValueError(f"row {index} needs paths that its check covers")
        for path_value in paths:
            if not isinstance(path_value, str) or not path_value or path_value.startswith(":"):
                raise ValueError(f"row {index} has an invalid covered path")
            covered = PurePosixPath(path_value)
            if covered.is_absolute() or ".." in covered.parts:
                raise ValueError(f"row {index} needs covered paths relative to the repository")
        rows.append(Evidence(*(entry[field] for field in FIELDS), tuple(paths)))
    return rows


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, timeout=15,
    )


def _commit(repo: Path, ref: str) -> str:
    result = _git(repo, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
    if result.returncode:
        raise ValueError(f"cannot resolve Git commit {ref!r}")
    return result.stdout.strip()


def stale_reasons(repo: Path, rows: list[Evidence], release: str) -> list[tuple[Evidence, str]]:
    """Find evidence outside the release ancestry or affected by later changes."""
    target = _commit(repo, release)
    stale = []
    for row in rows:
        origin = _commit(repo, row.commit)
        ancestry = _git(repo, "merge-base", "--is-ancestor", origin, target)
        if ancestry.returncode == 1:
            stale.append((row, "commit is outside the release history"))
            continue
        ancestry.check_returncode()
        for path in row.paths:
            if _git(repo, "cat-file", "-e", f"{origin}:{path}").returncode:
                raise ValueError(f"{row.row_id} has no covered path {path!r} at {row.commit}")
        updates = _git(
            repo, "--literal-pathspecs", "rev-list", "-1", "--full-history",
            f"{origin}..{target}", "--", *row.paths,
        )
        updates.check_returncode()
        if updates.stdout.strip():
            stale.append((row, f"covered paths changed at {updates.stdout.strip()[:12]}"))
    return stale


def _source(repo: Path, target: str, path: str) -> str:
    result = _git(repo, "show", f"{target}:{path}")
    if result.returncode:
        raise ValueError(f"cannot read {path} at the release candidate")
    return result.stdout


def additional_release_rows(repo: Path, target: str) -> list[str]:
    """Read the extra acceptance IDs recorded at this candidate."""
    entry = _git(repo, "ls-tree", target, "--", EXTRA_RELEASE_ROWS)
    entry.check_returncode()
    if not entry.stdout:
        return []
    rows = json.loads(_source(repo, target, EXTRA_RELEASE_ROWS))
    if not isinstance(rows, list) or not all(
        isinstance(row, str) and row and row == row.strip() for row in rows
    ):
        raise ValueError("extra release rows must be a list of non-empty acceptance IDs")
    if len(rows) != len(set(rows)):
        raise ValueError("extra release rows contain a duplicate acceptance ID")
    return rows


def release_gaps(repo: Path, rows: list[Evidence], release: str) -> list[str]:
    """Require the baseline and feature acceptance matrix on the candidate itself."""
    target = _commit(repo, release)
    spec = _source(repo, target, MVP_SPEC)
    comprehension = _source(repo, target, COMPREHENSION)
    init = _source(repo, target, "aterm/__init__.py")
    required = re.findall(r"^\|\s*([A-F][0-9]+)\s*\|", spec, re.M)
    questions = re.findall(r"^## (C-[0-9]+)\b", comprehension, re.M)
    version = re.search(r'^__version__ = "([^"]+)"$', init, re.M)
    if {row_id[0] for row_id in required} != set("ABCDEF") or not questions or not version:
        raise ValueError("cannot identify the required release matrix and version")
    by_key = {(row.row_id, row.display): row for row in rows}
    gaps = []
    feature_rows = additional_release_rows(repo, target)
    for row_id in dict.fromkeys([*required, *questions, *feature_rows]):
        for display in DISPLAYS:
            row = by_key.get((row_id, display))
            if row is None:
                gaps.append(f"{row_id} · {display} · missing")
            elif row.result != "pass":
                gaps.append(f"{row_id} · {display} · {row.result}")
            elif row.version != version[1] or _commit(repo, row.commit) != target:
                gaps.append(f"{row_id} · {display} · needs a pass on this revision and version")
    return gaps


def render(rows: list[Evidence], stale: list[tuple[Evidence, str]], release: str) -> str:
    """Generate a Markdown report directly from the evidence."""
    lines = ["# Acceptance evidence", "", f"Release candidate `{release}`", ""]
    excluded = {row for row, _ in stale}
    headings = (
        ("Verified", "pass"),
        ("Failed", "fail"),
        ("Assumed", "assumed"),
        ("Not performed", "not-run"),
    )
    for heading, result in headings:
        matching = [row for row in rows if row.result == result and row not in excluded]
        lines.extend([f"## {heading} ({len(matching)})", ""])
        for row in matching:
            lines.append(
                f"- {row.row_id} · {row.version} · {row.display} · "
                f"{row.input_mechanism} · `{row.commit}` · {row.artifact}"
            )
        lines.append("")
    lines.extend([f"## Stale ({len(stale)})", ""])
    for row, reason in stale:
        lines.append(f"- {row.row_id} · {row.display} · `{row.commit}` · {reason}")
    return "\n".join(lines)


def main() -> int:
    """Print the report and fail if pinned evidence cannot cover the release."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path, help="JSON acceptance evidence")
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="Git worktree")
    parser.add_argument("--release", required=True, help="release tag or candidate commit")
    parser.add_argument("--gate", action="store_true", help="require the release acceptance matrix")
    args = parser.parse_args()
    try:
        rows = read_evidence(args.evidence)
        stale = stale_reasons(args.repo, rows, args.release)
        gaps = release_gaps(args.repo, rows, args.release) if args.gate else []
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"Cannot verify acceptance evidence: {error}", file=sys.stderr)
        return 2
    print(render(rows, stale, args.release))
    if gaps:
        print(f"\n## Remaining release requirements ({len(gaps)})\n")
        for gap in gaps:
            print(f"- {gap}")
    return int(bool(stale or gaps) or any(row.result == "fail" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
