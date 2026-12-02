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
        updates = _git(
            repo, "--literal-pathspecs", "rev-list", "-1", "--full-history",
            f"{origin}..{target}", "--", *row.paths,
        )
        updates.check_returncode()
        if updates.stdout.strip():
            stale.append((row, f"covered paths changed at {updates.stdout.strip()[:12]}"))
    return stale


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
    args = parser.parse_args()
    try:
        rows = read_evidence(args.evidence)
        stale = stale_reasons(args.repo, rows, args.release)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f"Cannot verify acceptance evidence: {error}", file=sys.stderr)
        return 2
    print(render(rows, stale, args.release))
    return int(bool(stale) or any(row.result == "fail" for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
