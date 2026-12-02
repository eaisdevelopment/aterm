# Operations scripts

Routine repository work goes through these scripts, not through hand-typed git
or `gh` commands. If something routine is missing, add a script here first (in
its own PR), then use it.

| Script | What it does |
|---|---|
| `pr-status.sh` | Open PRs with head → base, mergeability and CI |
| `merge-prs.sh N...` | Merge PRs in order; stop at the first that is not MERGEABLE with all CI green and a `qa/acodex` PASS on its head; retarget PRs stacked on a merged branch to main |
| `qa-pass.sh PR SHA REPORT` | Record acodex's PASS as the `qa/acodex` status on the exact head acodex tested; refused if the PR moved since |
| `protect-main.sh` | Make GitHub require `test`, `launch` and `qa/acodex` on main, admins included, so no session can merge untested work |
| `retarget-pr.sh N BASE` | Change a PR's base through the REST API (`gh pr edit --base` fails here) |
| `trial-merge.sh [--test] BRANCH...` | Merge branches onto origin/main in a throwaway worktree, report conflicts, and optionally run the suite as CI does |
| `watch-remote.sh [MIN]` | Wait until a branch or the PR list changes on origin |
| `new-worktree.sh BRANCH [BASE]` | Start a branch in its own worktree from origin/main; refuses a branch that already exists on origin |
| `open-worktree.sh BRANCH` | Check out an existing remote branch in its own worktree (for rebases and fix-ups) |
| `ship-branch.sh WT SUBJECT [BODY]` | Commit a worktree, push, and open the PR if none is open; refuses main |
| `wait-main-ci.sh [MIN]` | Wait for the CI run on origin/main's commit; exit 0 only on success |
| `rebase-branch.sh WT [ONTO]` | Rebase a worktree's branch onto origin/main and push with lease; aborts and lists files on conflict |
| `close-pr.sh N REASON` | Close a PR with a comment and delete its branch |
| `release.sh VERSION EVIDENCE.json` | Check version, changelog, CI and acceptance evidence on the exact revision on main, then tag and publish the GitHub release |
| `move-stable.sh VERSION` | Point `stable` at a released tag, after the owner's sign-off |

All scripts source `_lib.sh`: they fail fast, address `eaisdevelopment/aterm`
(override with `OPS_REPO`), and never switch the shared main checkout's branch.

After the release PR merges, `release.sh X.Y.Z EVIDENCE.json` tags and publishes.
The owner signs off the comprehension rows before `move-stable.sh X.Y.Z` moves
`stable`. The [acceptance guide](../../tests/acceptance/README.md) describes the
evidence file and the CI check.
