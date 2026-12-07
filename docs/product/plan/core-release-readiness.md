# Core telemetry release readiness

**Historical development register.** Final source is
`25e49e1ddbd3dba304d7df7c7c689a2bb0cf46db`; use the
[non-provider delivery results](non-provider-delivery.md) and
[release closeout](core-release-1.3.0-closeout.md) for final A0–A7 status,
source provenance and publication. The checkpoint-specific Not run rows below
remain historical records, not the current release state.

This register records development evidence after the owner's 7 December 2026
provider-monitoring deferral. Provider sign-in does not gate the independent
core + TEL + BACKSTAFF release. This deferral does not waive retained terminal
key-routing cases involving actual CLI agents. No release is published by this
register. At the development evidence checkpoints below, the final candidate
was not yet frozen. The eventual source marker and candidate-specific acceptance
assets identify the frozen SHA and its actual final gate results.

## Source and final gates

- Published v1.2.0 baseline: `0c25ee9b20a51b90a9846e04091edb89e7cfd514`.
- Retained v1.0.0 rollback baseline: `b6ab9d17711b4870f40b42bfc5917b231e114e01`.
- Receiving main: `7afdd9745e10dc152cf2d77f07c33cbe4b8f68be`.
- Independent telemetry extraction: `b7df3c81c45d43917d320796d59bf1a5b5b96912`,
  integrated as `aa424654849c7d2df45303b754fefe2952e2b653`.
- Documentation source checkpoint and latest completed foundational replay:
  `8e878f09e00318cef537c48bb58ff669bf0ee12e`, package version `1.3.0`.
  This is a development checkpoint, not the frozen final candidate.
- Distribution under preparation: source export and desktop entry, plus the
  independent optional telemetry installer. Public `.deb`, release/tag,
  `stable`, and remote closeout actions remain separate owner decisions.

| Gate | Result at documentation checkpoint | Development evidence / remaining action |
| --- | --- | --- |
| A0 clean independent candidate | Not run | Extraction review and focused checks exist. Freeze the actual final source/export, review it independently, and record matching artifact hashes. |
| A1 normal app with telemetry absent/disabled/offline | Not run | 02df full regression and 8e878 foundational replay passed on both displays. Complete the retained scenario matrix and repeat required checks on the frozen candidate. |
| A2 actual authorized Unix telemetry and recovery | Not run | Earlier installed fixtures exercised real telemetry, foreign-UID refusal, offline/reconnect and zero foreground input. Repeat the applicable TEL gates and required sustained observations on final source. Supervisor telemetry does not establish provider/account linkage. |
| A3 installer safety and preserved live identities | Not run | 5ada and 3ed installed cycles and ef71 corrected reached-failpoint receipts are below. Final-source safety, failure/retry and actual manager checks remain. |
| A4 whole-app upgrade/restart/rollback | Not run | 5ada and 3ed each completed 16 mapped phases: two displays × baselines 1.2.0/1.0.0 × four phases. Repeat on final source and satisfy the remaining scenario-specific conditions. |
| A5 BACKSTAFF safeguards | Not run | ef71 recorded actual success, child failure and deadline cleanup under kernel bounds, with the parent sentinel alive. Repeat on final source; an allocating OOM probe remains Not run. |
| A6 artifacts/docs/backlog/PR closeout | Not run | Prior 40 backlog dispositions and 45 PR records remain development records. Final artifacts, checksums, acceptance bundle, documentation and closeout review are unfinished. |
| A7 owner publication decision and verification | Not run | Present the concrete frozen candidate and results for the owner's decision. No publication, stable move, PR closure or remote action is authorized by this document. |

A component pass never sets one of these final rows to Pass. The
[remaining delivery plan](non-provider-delivery.md) and
[coverage audit](core-acceptance-gap-audit.md) retain the obligations: 74 inherited
IDs plus 12 newer IDs on each display, **172 scenario/display rows**. Pytest,
schema, lint, mutation and static spec review supplement those rows.

## Saved evidence and isolation

All paths below are local preserved evidence. Every result belongs to its
recorded full source SHA; none is promoted to an untested newer source.
The disposable fixtures used retained image
`sha256:450642acd06f8d24205f1c2bbba2fdfb1f4d5cd1f57c7de0f533e995b2e7d75e`,
private HOME/config/runtime/tmux/D-Bus/displays and no owner profile mounts.
No host runtime, test, manager or remote action was performed for this document
update; saved JSON, XML, logs, hashes and source were read only.

### Installed upgrade, restart and rollback

| Exact source | Preserved summary and actual log | Result and limit |
| --- | --- | --- |
| `5adae688236a0999db0951f493efa9aceb3b8d79` | `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/installed-5adae68-summary.json`; `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/installed-5adae68-1.log` | Exit 0; all 16 mapped phases. The unsuffixed `installed-5adae68.log` is an earlier attempt, not this successful log. |
| `3ed10e5bdeba193d637c5ab2d393a8ea042da3d7` | `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/installed-3ed10e5-summary.json`; `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/installed-3ed10e5.log` | Exit 0; another full 16 mapped phases, plus the original interrupted-installer observations. The fault-helper result is superseded below. |

For each baseline (published 1.2.0 and pinned 1.0.0) and each display (X11 and
native Wayland), the actual phases are `installed.baseline`,
`installed.candidate`, `installed.restart`, `installed.rollback`. Real installed
source exports and desktop entries were swapped, then the candidate restarted
and the baseline reloaded. Every phase mapped a window; the dedicated server,
session, window, pane and foreground-process PID/start identity stayed the same,
with **zero foreground PTY input bytes**. The attached client remained the same
during live installer operations while that GUI stayed open. GUI restarts create
new attachment clients; the receipts do not claim one client survived a restart.
The fixture uses headless GTK activation of installed modules. It is not proof
that a normal installed desktop launcher maps a window.

The 5ada summary/log SHA-256 values are respectively
`bdf63094ea563066d27482a7a6007a433bdb784464a401d6ba66a95d5362634b` and
`f6ee786d6c64249358bf39a4f0fbe2a664d76559104e6297f07c0b0234d953c7`.
The 3ed summary/log values are
`a1dc08bf94a70c05045f198821fa787832ce70fa0bace61696e01e7485803972` and
`244965d1dd104b6d3a56c1ce0262de91218392a92c604dabe1af8a3fa8506833`.
The pinned 1.0.0 export is
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/baseline-b6ab9d17711b.tar`, SHA-256
`ad58320b1131a13d1da79eee4b20fd1606de0a7658ccc33c04a40c679027c077`.
The summaries record exact container removal and verified absence:
`9c672e89a1b1fb6ce4cfea8419316e76f2b4f96b29cef123e55d0b0a2559e7bd`
and `a5fa736a102ae659f224e7c8b371e9d36868a439785c28c4eff01eb11b7ad925`.

### Corrected interrupted-installer and guard receipts

Exact source `ef71df60d32a8fbd2e2f460b78895172a80212b2` passed the corrected
fault gate. Its artifacts are
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/installed-ef71df6-summary.json` and
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/installed-ef71df6.log`; SHA-256 values are
`552b7e4bf45140d8bbd81a49fda476408d9dbfb7fd15abd779a8171d81ed3d9e`
and `1c86a46c94a83bfe4890a9047c8320596f9f541530c331d62845da31cecd7f5c`.
The helper correction first landed in
`15acede90b518e3723106527a4e6a8906aa1d8f5`: helper success now requires the
intended failpoint to be reached and the installer to return its expected
injected-failure code. The old helper's exit 1 could also mean an unreached
failpoint, so the 3ed observation alone is not credited as this corrected gate.

All four ef71 structured receipts (write/remove × X11/native Wayland) report
`failpoint_reached: true`, installer return 1 and helper success 0. Real durable
unit publication and first-unit removal were interrupted by caught injected
exceptions; retries succeeded, config bytes and the same pane/client survived,
and foreground PTY input remained zero. These are not SIGKILL or power-loss
recovery tests. The ef71 summary records **zero whole-application phases**;
it does not rerun or replace the 16-phase 5ada/3ed cycles.

The bounded guard receipt is
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/guard-ef71df6/result.json`: actual success 0, preserved child failure 7,
deadline failure/cleanup, owned descendants dead, invalid limits refused and
parent sentinel alive. Kernel memory/swap/task/runtime bounds and separation
were checked; no allocating OOM probe was run. The ef71 fixture exited 0 and
removed exact container
`87cb97ca8b6b4d077fee8ed7176328430bcdb253c338aabf5f4bae64a810bb37`,
with absence verified. Its short telemetry observations remain fixture data,
not final sustained-use evidence.

### Full regression on 02df

Exact source `02df78c2cf80b033de36aabd3f9313873f641c20` passed the controller:

- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/regression-02df78c/result.json`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/regression-02df78c/container/summary.json`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/regression-02df78c/container/x11/pytest.xml`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/regression-02df78c/container/wayland/pytest.xml`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/regression-02df78c/controller.log`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/regression-02df78c-hashes.json`

Each actual backend (GdkX11Display / GdkWaylandDisplay) ran **1,406 tests, zero
skips/failures/errors**. Each also passed eight historical schema pins plus the
current case, real session reconnect smoke, lint and all seven documented
mutations with source restored. Three GTK/GDK deprecation warnings per backend
were nonfatal. The normal entrypoint check was explicitly **alive-only** with
`mapped_window_proven: false`; the separate mapped-window check used API
activation. Neither establishes normal-launch mapping.

All eight steps per backend passed. Evidence was copied and exact container
`d4454977683612ceb3222cb052cdbef4679ad210616e06713f2cdd1c6a1dd34a`
was removed, with absence independently checked. The run disconnected external
network after preparation and used 1,792 MiB/448-task bounded services inside a
2 GiB/512-task container, zero swap. Later product/tooling changes require a
new final-source regression; this result is not relabelled as such.

### Actual normal launches and the unresolved earlier cleanup failure

Product source `c0ff8d4b3a6ab2fd84d60613d2954df0f210ab8a` sets the GLib program
name to the desktop application ID before application construction. In its
actual run, module and source `bin/aterm` launchers mapped on both displays;
native Wayland nodes had the exact child PID, `io.github.aterm.Aterm` app ID,
focused `xdg_shell` surface and positive geometry. X11 completed, but the
Wayland scope controller then returned 125 / `SafetyError` without a verified
cleanup receipt. This run remains failed; its cause is **unexplained**:

- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-launch-c0ff8d4-1/result.json`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-launch-c0ff8d4-1/container/replay/receipts/wayland/normal-launch/driver.log`

The next exact source, `e3195876d195c849c7854f0ca48b2d85a3120d74`, completed
the **Wayland-only** repeat with both normal launchers mapped and a successful,
verified empty scope receipt. Its recorded initial scope was active/running
with Result success; exact stop and empty cleanup then succeeded. Evidence:

- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-launch-e319587-1/result.json`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-launch-e319587-1/container/replay/receipts/wayland/normal-launch/driver.log`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-launch-e319587-1/container/replay/receipts/wayland/normal-launch/receipt.json`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-launch-e319587-1-hashes.json`
- Original working result: `/tmp/aterm-core-replay-launch-e319587-1/result.json`.

This repeat removed exact container
`98e8a3bb88a1cee5fb060f3649a26e7a0b9d411f12d15e5cd42e02da90318de4`.
It does not retroactively pass c0, prove that unit garbage collection caused
that failure, or pass the 172-row matrix (all 172 were Not run in this targeted
repeat). The later 8e878 scope change covers a logical stop/query disappearance
edge while preserving known OOM/failure rejection; that is not a demonstrated
explanation of the c0 incident.

### Completed foundational replay on 8e878

At `8e878f09e00318cef537c48bb58ff669bf0ee12e`, normal-launch, workspace,
lifecycle, clipboard and files jobs completed on X11 and native Wayland. The
actual assembled matrix has **56 Pass / 0 Fail / 116 Not run**. Normal module
and source-bin mapping is a separate passing supplement on both displays;
`release_ready` is false and the full gate was not requested. Receipts retain
candidate/version, attempted jobs, driver output and scope verification:

- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-foundation-8e878f0-2/result.json`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-foundation-8e878f0-2/container/replay/candidate-matrix.json`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-foundation-8e878f0-2/container/replay/normal-launcher.json`
- `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-foundation-8e878f0-2-hashes.json`

The result records copied evidence and removal of exact container
`4af212414ded0da4f1beee8a8262f08b19f8b4bd9478789b2aa5f6a25027d57a`;
the runtime operator separately verified Docker absence. The preceding
mistaken-SHA preparation attempt ran zero scenarios and receives no credit.
A broader 72-job attempt at the same source is running at
`/tmp/aterm-core-replay-all-8e878f0-1` at this snapshot; no result is credited here.

## Later corrective replay and process comparison

The full 72-job attempt on `8e878f09e00318cef537c48bb58ff669bf0ee12e`
completed with **145 Pass / 14 Fail / 13 Not run**. Five failed jobs account
for the failed rows; two authenticated-agent jobs remained explicitly Not run.
Its preserved result is
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-all-8e878f0-1/result.json`.
This failed attempt is not replaced by a later source's result.

Containment needed the disposable manager bus outside its nested private GUI
bus. Overview pointer checks lacked the frozen Sway-prefix variable. The grid
tooltip probe sampled coordinates before layout settled (observed width 106
to 50 pixels). Those fixture corrections retained all original conditions.
The append/reload failure remains unexplained: two later Wayland repeats
passed without a viewer product change. The new diagnostic separately checks
the fixed synthetic on-disk append, buffer contents and pending reads.

At `489b7cb9eb6feb379cd10c7e925c87f58b45434c`, normal-launch,
containment, owner-support, viewer-reload and overview jobs completed on both
displays: **14 Pass / 0 Fail / 158 Not run** in that targeted matrix. Human
answers were not supplied or promoted. Result:
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-focused-489b7cb-1/result.json`.

The subsequent `932c4ebd66707827ed2df0c2da2f710ec882c341` process comparison
passed twelve real cases against pinned 1.0.0, including direct/wrapped product
close and success/failure/cancel/deadline harness cleanup for each product.
Known baseline survivors were two/four, versus zero/zero for the candidate;
adjacent panes survived. The independent copied-evidence validator passed.
Result:
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-teardown-932c4eb-1/result.json`.
It is explicitly process-only, with no automatic per-display 016-row promotion.
The private-bus and pidfd exit-race fixes followed preserved failed attempts.
All owned disposable containers from these completed attempts were removed;
no image was built or pulled and the running owner preview was retained.

## Remaining acceptance and review limits

The foundational matrix's 116 Not run rows are historical to that subset.
The full attempt and corrective subsets above retain their own exact sources;
their pass counts must not be combined into a new candidate's score. Complete the retained
key, pointer, status, menus, layouts, recovery/ownership, marks, history and
newer-feature cases using actual receipt-aware native input, then repeat the
required final checks at the frozen source. Keep actual installed-launch
mapping distinct from the source-launch and API-activated installed proofs.
The now-observed 1.0.0 rollback cycles satisfy that version-specific component;
016/SC-006 still needs its required newer-row evidence and final candidate
combination. The later real comparison establishes the process portion of
016/SC-005; installer-fault or guard cases alone do not.

Fresh uncoached C-01–C-04 demonstrations and 008/SC-005 owner observation remain
Not run; the conditional 3–5-person/24-terminal trial needs actual participants.
Do not reuse old signed answers or invent comprehension evidence. B4, D8 and
008/SC-002 retain individual actual Claude Code/Codex and terminal-program
conditions; report unavailable/unauthenticated cases explicitly. Controlled
shell/clock activity is not an actual agent response. Provider account/login
monitoring deferral does not turn those terminal cases into passes.

The [spec 010 advisory record](core-spec010-review.md) distinguishes the full
58-claim check, manual dispositions and later mapped-attach reread. It is not
an integrated 010/SC-001–005 pass. The
[BACKSTAFF report](REL-BACKSTAFF-evidence.md) retains unknown incident
attribution where evidence cannot establish it. The
[GitHub installation addition](1.2.0-github-installation-note.md) is a prepared
draft, not a claim that the public page was edited.
