# Optional bounded process comparison in the outer replay controller

`core_replay_ci.py --teardown-comparison` adds one explicit, display-independent
supporting phase. Default replay behavior is unchanged. Actual execution of
this new controller phase is **Not run** at this checkpoint; pure/recording tests
do not establish a systemd, tmux, process-close or display pass.

The phase calls the existing
[comparison CLI](core_teardown_comparison.md) without modifying its code, the
product, the replay catalog or the 172-row acceptance policy. In particular,
016/SC-005 and 016/SC-006 remain in the controller's manual/conditional set and
cannot be promoted by this phase. Process-only evidence does not establish
native display interaction, physical confirmation, asynchronous GTK scheduling,
Quit and Detach, or all remaining conditions of either release row.

## Root execution proposal

After source review, freeze the chosen full-history candidate bundle including
all pinned release tags. Run the reviewed controller by path with a new private
output directory and the exact already-retained local image ID:

```sh
/usr/bin/python3 tests/acceptance/core_replay_ci.py \
  --image sha256:450642acd06f8d24205f1c2bbba2fdfb1f4d5cd1f57c7de0f533e995b2e7d75e \
  --bundle /absolute/frozen/full-history-candidate.bundle \
  --revision FULL_CANDIDATE_SHA --version 1.3.0 \
  --output /absolute/private/new-replay-teardown-output \
  --job normal-launch --teardown-comparison
```

This is a proposed root-owned run, not a command executed by the implementation
agent. The image must already exist; the controller neither builds nor pulls.
The established preparation phase may install OS test dependencies inside its
independently capped disposable container, then disconnects the network. No
host package, profile, display, manager, tmux or provider-state mount is added.
For a cherry-picked integration, freeze and supply the resulting integration
SHA/bundle; do not reuse an old candidate label or output directory.

The optional process phase runs after the initial complete Not-run matrix is
saved and before selected display jobs. Normal-launch remains the first display
job on each backend. There is one process comparison, not one per display. A
failed optional phase fails the requested execution and retains partial evidence
beside the honest matrix; it does not fabricate per-display passes.

## Preparation and code identity

The outer controller freezes the local reviewed comparison module and its
`core_replay/common.py`, `safety.py` and `scope.py` dependencies, recording SHA-256
for each. It copies a fixed root-owned 0444 phase worker into the fixture. That
worker runs as UID/GID 12345 in the existing nonce-named **system service**,
with 1792 MiB, zero swap, 448 tasks, 900-second runtime, control-group kill and
OOM group policy. It is not launched through the inner replay scope wrapper.

Before exporting or executing anything, the worker checks all four code hashes,
then the candidate guard checks Docker/systemd/UID, exact root-owned nonce/SHA
marker, disconnected networks, actual placement and kernel/manager limits. The
clean full-history checkout/version and each reviewed code file's Git blob are
checked against the exact candidate tree.

The worker verifies `refs/tags/v1.0.0` resolves to
`b6ab9d17711b4870f40b42bfc5917b231e114e01` and exports **that commit** from the
frozen in-container clone. Git has a clean explicit environment, no global or
system configuration, no lazy fetch or prompt, and disabled fsmonitor/hooks.
Its archive has a 64 MiB file/deadline bound, checked member/count bounds and
uses the standard library's data extraction filter. The new private baseline
root receives the exact two-line 1.0.0/version marker; the package blob inventory
and marker hash are recorded before comparison. The comparison independently
checks the exported package bytes/inventory against the pinned Git tree.

The actual comparison CLI is then `exec`'d in the same verified system service.
It owns its twelve inner bounded scope attempts. Neither product is substituted
for the other, and the common new harness is not relabelled as historical 1.0
implementation. Candidate code is checked clean again at comparison completion.

## Copied evidence validation and limits

The phase and its children inherit an 8 MiB per-file output ceiling after the
separately bounded baseline export. The outer Docker client's phase log also
has an independent 8 MiB file limit; the call has its existing 960-second client
deadline. Scope and system-service runtime limits remain independent backstops.
Copied JSON is capped at 128 KiB per comparison artifact and logs at 8 MiB.
Existing exact labelled-CID evidence transfer and cleanup remain authoritative;
a copy or validation failure cannot skip container removal.

After copying evidence and removing the exact owned CID, the outer controller
independently requires:

- Candidate, version, nonce, source root, all reviewed code hashes, baseline pin,
  marker hash and package inventory agree between input and summary receipts.
- Exactly twelve distinct cases: each product's direct/wrapped public-controller
  closes plus success/failure/cancel/timeout common-harness modes. Each has its
  own attempt and generated scope, matching copied case JSON and actual log.
- Actual scope headers have the correct UID/candidate/nonce, private slice
  placement and finite kernel bounds. Cleanup has the exact matching unit and
  attempt, `verified/empty: true`, no known failure, and either success or the
  narrowly admitted absent-unit/settled-launcher result.
- Product receipts identify each version's actual `TerminalClose.start` module,
  target confirmation, pane/process identities and adjacent preservation.
  Candidate survivors fail. Baseline survivors may be retained only as members
  of the original same-scope synthetic identity set.
- Harness receipts preserve raw exits 0/7/143, actual timeout expiry separately
  from cancellation, zero remaining tracked processes, and the explicit fact
  that a common new harness, rather than a product close API, handled these
  exit-mode cases. Generic exit 0 or `summary.pass` alone is insufficient.

`result.json.teardown_comparison` records validation, all copied artifact hashes,
`scope: supporting process-only comparison`, `per_display_acceptance: false`
and `rows_promoted: false`. Source assertions—not a later host procfs probe—
establish the actual live comparisons; no container PID is inspected from the
host after removal. Existing observed identities, uncertainty warnings and
baseline differences stay in their original records. This controller does not
grant owner/comprehension/live-agent exceptions or publication approval.

## Pure validation

Under private HOME/all XDG roots, a precreated `ATERM_TEST_ISOLATED` (avoiding
the pytest session's tmux cleanup), disabled plugin autoload/user site and
explicit access to the existing installed pytest package code:

```sh
/usr/bin/timeout 90s /usr/bin/python3 -m pytest -q -p no:cacheprovider \
  tests/unit/test_core_replay_teardown_phase.py tests/unit/test_core_replay_ci.py
```

Result: **57 passed in 1.95s**. Tests use synthetic receipts, private files and a
recording Docker function; no Docker executable, manager, tmux server, GUI or
synthetic runtime worker is started. They cover the normal optional lifecycle,
phase failure, corrupted copied evidence, exact-CID cleanup and rejection of
wrong sources/pins/hashes, missing/duplicate cases, stale receipts, altered
APIs/panes, invalid bounds, failed/unknown cleanup, false timeouts and survivors.
Both changed Python sources compile without bytecode output. The existing
controller tests pass with the optional flag absent.

## Later real development result

Source `932c4ebd66707827ed2df0c2da2f710ec882c341` completed the optional
phase with twelve validated real cases and return code zero. The full result
is `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-teardown-932c4eb-1/result.json`.
Exact container `63300873d2bf1c7cc35be0f3d8d3ee5e26f2fc5bd646b2636eda6da129bc3082`
was removed and Docker absence was checked. The scope remains supporting
process-only evidence with no automatic 016-row promotion. Earlier failed
attempts and the later private-bus/pidfd corrections remain in the record.
