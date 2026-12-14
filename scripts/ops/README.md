# Operations scripts

Routine repository work goes through these scripts, not through hand-typed git
or `gh` commands. If something routine is missing, add a script here first (in
its own PR), then use it.

| Script | What it does |
|---|---|
| `pr-status.sh` | Open PRs with head → base, mergeability and CI |
| `inspect-ci.sh PR SHA OUTPUT` | Read exact-head check metadata and save failed GitHub job logs to a new private local directory; does not rerun jobs or send logs to a reviewer service |
| `merge-prs.sh N...` | Merge PRs in order; stop at the first that is not MERGEABLE with all CI green and a `qa/acodex` PASS on its head; retarget PRs stacked on a merged branch to main |
| `qa-pass.sh PR SHA REPORT` | Record acodex's PASS as the `qa/acodex` status on the exact head acodex tested; refused if the PR moved since |
| `protect-main.sh` | Make GitHub require `test`, `launch`, `wayland` and `qa/acodex` on main, including for admins |
| `retarget-pr.sh N BASE` | Change a PR's base through the REST API (`gh pr edit --base` fails here) |
| `describe-pr.sh N TITLE BODY_FILE` | Update a PR's concrete title/body through REST, preserving body-file newlines |
| `trial-merge.sh [--test] BRANCH...` | Merge branches onto origin/main in a throwaway worktree, report conflicts, and optionally run the suite as CI does |
| `integrate-worktree.sh WT BRANCH...` | Merge explicit remote pins into a clean isolated integrate/ or release/ worktree; preserve conflicts for resolution, never push or change main/tags |
| `watch-remote.sh [MIN]` | Wait until a branch or the PR list changes on origin |
| `new-worktree.sh BRANCH [BASE]` | Start a branch in its own worktree from origin/main; refuses a branch that already exists on origin |
| `open-worktree.sh BRANCH` | Check out an existing remote branch in its own worktree (for rebases and fix-ups) |
| `ship-branch.sh WT SUBJECT [BODY]` | Commit a worktree, push, and open the PR if none is open; refuses main. `OPS_PR_DRAFT=1` opens a draft; `OPS_PR_BASE` chooses a stack base. |
| `wait-main-ci.sh [MIN]` | Wait for the CI run on origin/main's commit; exit 0 only on success |
| `rebase-branch.sh WT [ONTO]` | Rebase a worktree's branch onto origin/main and push with lease; aborts and lists files on conflict |
| `close-pr.sh N REASON` | Close a PR with a comment and delete its branch |
| `release.sh VERSION EVIDENCE.json CHECKLIST.md` | Verify the exact main candidate, wait for the tag workflow, attach the completed evidence, and publish the draft |
| `move-stable.sh VERSION` | Point `stable` at a published release after the owner's sign-off |
| `prepare-release.sh --candidate VERSION OUTPUT` | Prepare the exact current source archive, version marker, release notes and checksum for review without creating a tag or release |
| `export-replay-bundle.sh WORKTREE FULL_SHA OUTPUT` | Export a clean exact HEAD and release tags with full history into a new private directory for disposable acceptance; no fetch, refs or publication |
| `test_guard.py` | Run a trusted test argv in a verified bounded service outside the invoking pane; see [limits and evidence](test-guard.md) |
| `incident_evidence.py --pid PID --unit UNIT` | Read bounded allowlisted evidence for explicitly known local targets; leaves historical pane/victim attribution unknown |

The Bash coordination helpers source `_lib.sh`: they fail fast, address `eaisdevelopment/aterm`
(override with `OPS_REPO`), and never switch the shared main checkout's branch.

For terminal ownership and recovery changes, use the [JevMCP review pilot](../../docs/jevmcp.md).

Prepare the complete review candidate before requesting publication:

```sh
scripts/ops/prepare-release.sh --candidate 1.3.0 /absolute/private/output-directory
```

This verifies the declared version and changelog at HEAD and adds the version/full
commit marker to an archive with safe permissions and reproducible timestamps.
The candidate command creates local artifacts only. The tag workflow uses the
same exporter after the owner approves publication.
The output must be a new private directory under an existing canonical parent,
without symlinked, foreign-owned or group/world-writable ancestors (root-owned
sticky `/tmp` and `/var/tmp` are accepted). Existing exports are refused rather than overwritten.
Archive and notes are built privately before publication; `SHA256SUMS` appears
last, so a failed build cannot replace a previous good artifact set.

Run substantial local tests through the [bounded guard](test-guard.md), with
private displays and D-Bus sessions inside its argv. The guard supplies private
config, tmux and telemetry runtime roots. Use a disposable container for service
lifecycle tests. Explicitly spawned sibling units require their own limits;
do not nest the older scope runner and assume its scope inherits service limits.

After the release PR merges, complete the [release checklist](../../docs/release-checklist.md)
and obtain owner approval. Run `release.sh X.Y.Z EVIDENCE.json CHECKLIST.md`.
The tag workflow validates the version and changelog, runs the tests, smoke
and mutation checks, and creates the draft with a source archive, pinned Debian
package and `SHA256SUMS`. The command verifies both download checksums, attaches the evidence,
and publishes the draft. The same command can resume an interrupted release
on the same revision. If the tag workflow failed, resolve the failure and
rerun it in GitHub Actions before retrying publication.

If the owner explicitly directs publication with known unperformed acceptance
rows, pass an additional `OWNER_DECISION.json` to `release.sh`. It must contain
`format: 1`, the full exact `release` commit, `version`, the recorded
`owner_decision`, and an explicit `exceptions` list of `{id, display, reason}`.
Only existing required `not-run` rows at that exact revision/version can be
excepted. Failed or stale evidence, missing rows, wildcard exceptions and
duplicates remain refused. The report retains the original not-run results,
names every exception, and the decision is attached to the release. Scripts
must not invent owner approval. Without this optional file the strict release
gate is unchanged.

After the owner approves moving the rollback checkpoint, run
`move-stable.sh X.Y.Z`. The [acceptance guide](../../tests/acceptance/README.md)
describes the evidence file and the CI check.
