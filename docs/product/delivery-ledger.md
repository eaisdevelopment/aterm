# ATerm delivery ledger

## Unpublished 1.5.0 workspace/readability candidate

The owner goal authorizes D29, D23–D28, D30–D32, interface-only D6 and D7 package
preparation, plus the separately approved UI readability implementation.
The source and local package candidate is implemented and exercised; it is not
published or installed on the owner profile. [Exact source/package hashes,
per-item evidence and remaining gates](plan/workspace-readability-candidate-review.md)
replace the stale “unassigned” status for this work. D7 public distribution,
independent/human acceptance, protected integration and exact-candidate release
approval remain open. No stable move is authorized.

Supervisor/resources already ship in 1.4.0 under specification 018. D19 automatic
warning input and D8 in-place project-folder changes remain deferred. The older
scope statement below records the omission from 1.3.2, not missing current 1.4.0
functionality.

**Historical scope — 8 December 2026:** [Owner correction](plan/owner-scope-correction-2026-12-08.md) requires the still-missing Supervisor and resource panels (BL-D14/BL-D18). Automatic warnings and project-folder changes (BL-D19/BL-D8) are explicitly deferred. Earlier release closeouts below describe historical delivery, not completion of these panels.

## ATerm 1.3.0 — core release

Published at **2026-12-07T16:38:17Z**, release ID `472593272`. All six assets
were downloaded without authentication and matched the frozen checksums. The
authorized About description and 1.2 installation addition were read back
exactly; all five 1.2 assets remain unchanged. The tag-triggered package, tests,
launch, native Wayland, mutation and draft jobs passed. `stable` remains
`b6ab9d17711b4870f40b42bfc5917b231e114e01`.

Product source is `25e49e1ddbd3dba304d7df7c7c689a2bb0cf46db`, annotated tag
`v1.3.0`. The source integration merged through the protected main checks in
[PR #180](https://github.com/eaisdevelopment/aterm/pull/180). Documentation-only
closeout commits follow separately and do not move the source tag.

This release adds independent optional **TEL-01–TEL-03 local application
telemetry for Supervisor consumers** and bounded BACKSTAFF test/incident tools.
Ordinary terminal/editor/layout use needs no service or provider account. The
Unix API reports app health, verified attributable resources, freshness,
observed session/pane events and restart gaps; it rejects another UID before
request bytes and submits no terminal input. The full Supervisor panel, host
resource UI and automatic prompts remain deferred.

AgentMonitor/provider account, balance/quota, billing/reporting/forecasting,
related alerts/linkage and browser companion work is deferred to a separate,
unassigned release. This supersedes the historical proposed AgentMonitor 1.3
assignment recorded below without erasing that history or its source/evidence.
BL-D23 Files-tree creation and BL-D24 cross-project Copy/Paste are also future
unassigned backlog requests, not implemented here. All 40 historical backlog
entries plus these two additions remain recorded; unrelated PR closures,
public `.deb` distribution and moving `stable` remain separate decisions.

Fresh final-source hosted CI passed all three jobs, including 1,540 tests per
display with no skips; the rebuilt source archive passed 16 actual mapped
installed upgrade/restart/rollback phases across X11/native Wayland and pinned
1.2.0/1.0.0, four reached installer fault/retries, Unix/TEL lifecycle and bounded
cleanup. Same pane/foreground births survived with zero foreground input. GUI
restart correctly creates a new attached client. Wider 70-job, ten functional
computer-use and two 300-second results retain their actual 7ef source SHA and
are inherited through independently verified byte-identical runtime trees.
Fresh supplementary overhead windows at final source were only 20 seconds.

The original strict catalogue remains **156 Pass / 16 Not run / 0 Fail**;
ten original human-study and six authenticated-agent pairs were not performed
by those methods. Separate owner-directed computer use completed ten functional
UI checks. No human study/signature, empirical agent result or fully green
strict gate is claimed. The owner approved publication with these boundaries;
no deferred sign-in setup or repeated owner UI testing is requested.

[Release](https://github.com/eaisdevelopment/aterm/releases/tag/v1.3.0) ·
[Acceptance report](https://github.com/eaisdevelopment/aterm/releases/download/v1.3.0/acceptance-report.md) ·
[Checksums](https://github.com/eaisdevelopment/aterm/releases/download/v1.3.0/SHA256SUMS) ·
[Source provenance and closeout](plan/core-release-1.3.0-closeout.md) ·
[Active delivery results](plan/non-provider-delivery.md)

## ATerm 1.2.0

The owner approved publication and the recorded X11 and native Wayland
comprehension findings on 5 December 2026. ATerm 1.2.0 was published at
2026-12-05T07:56:58Z on
`0c25ee9b20a51b90a9846e04091edb89e7cfd514`. All 172 acceptance results passed
on the release revision. The tagged tests, launch, native Wayland and mutation
jobs passed. Downloaded source, checksum, acceptance report and checklist
matched the verified release. Installed rollback to 1.1.0 and 1.0.0 kept the
original visible and outside-layout panes and foreground processes.

[Release](https://github.com/eaisdevelopment/aterm/releases/tag/v1.2.0) ·
[Acceptance report](https://github.com/eaisdevelopment/aterm/releases/download/v1.2.0/acceptance-report.md) ·
[Release checklist](https://github.com/eaisdevelopment/aterm/releases/download/v1.2.0/release-checklist.md) ·
[Tag workflow](https://github.com/eaisdevelopment/aterm/actions/runs/47496323392)

| Item | Shipped behavior |
| --- | --- |
| BL-A3 | Project-name type-ahead selects the intended project and retains navigator focus. |
| BL-D3 | Viewer find next/previous, go-to-line and line/column readout operate on the open buffer. |
| BL-D12 | Viewer Wrap Lines preserves the text and saved bytes. |
| BL-D11 | All Terminals shows current-layout states and opens existing tabs. |
| BL-P1 | Literal terminal-history search provides next, previous and return to live. |
| BL-P2 | Startup recovery previews a validated copy and preserves the damaged bytes. |
| BL-D7 | Release-pinned Debian pilot builder source is included. Package asset publication remains a separate decision. |

The owner explicitly moved Supervisor and the resource monitor to a later
release. AgentMonitor retains its proposed 1.3 assignment. The stable rollback
checkpoint still points to 1.0.0 under its existing approval.

## ATerm 1.1.0

The owner approved the X11 and native Wayland walkthrough and publication on
4 December 2026 at 18:34:49 UTC. ATerm 1.1.0 was published at 18:38:53 UTC on
`a8ecac3825bb209022d6933287a23c14d3b9b82e`. All 160 acceptance results passed.
The installed upgrade and rollback to 1.0.0 preserved the original visible and
hidden tmux panes. The source archive, checksum and acceptance assets were
downloaded and verified after publication.
[Release](https://github.com/eaisdevelopment/aterm/releases/tag/v1.1.0) ·
[Signed acceptance report](https://github.com/eaisdevelopment/aterm/releases/download/v1.1.0/acceptance-report.md) ·
[Release checklist](https://github.com/eaisdevelopment/aterm/releases/download/v1.1.0/release-checklist.md) ·
[Exact tag workflow](https://github.com/eaisdevelopment/aterm/actions/runs/47399434310)

| Item | Verified behavior |
| --- | --- |
| BL-A4 | Exact 1.0.0 reproduced a surviving PTY wrapper and child after Close Terminal and acceptance-harness leaks on cancellation and timeout. |
| BL-D13 | The Files pane copies five path forms for the clicked file or folder. |
| BL-D15 | Projects sort alphabetically within each group. Duplicate names preserve correct project targeting. |
| BL-D16 | Close cleans up verified processes and reports uncertainty. Quit and Detach preserve panes. Acceptance scopes emptied after success, failure, cancellation and timeout. |
| BL-D17 | Drag reorders terminal and file tabs within a project. The live pane and tab order survive a normal restart. |
| BL-D20 | Restart restores the file tabs by project and preserves Save, Discard and Cancel behavior. |
| BL-D21 | Short names use the available tab space and the full name is available when space is constrained. |
| BL-D22 | The context menu renames the clicked terminal, including an inactive tab. |

[Workspace continuity and safe teardown specification](../../specs/016-workspace-continuity/spec.md)

The separate rollback checkpoint decision is pending. The verified remote
`stable` ref points to 1.0.0 at `b6ab9d17711b4870f40b42bfc5917b231e114e01`.

## Earlier releases

[ATerm 1.0.0](https://github.com/eaisdevelopment/aterm/releases/tag/v1.0.0)
is published at `b6ab9d1`. The owner signed the walkthrough and approved
publication on 4 December 2026. All 148 required results passed on X11
and native Wayland. The owner separately approved
`stable` at 1.0.0. The rollback checkpoint and the peeled release tag
both resolve to `b6ab9d17711b4870f40b42bfc5917b231e114e01`.
[Signed acceptance report](https://github.com/eaisdevelopment/aterm/releases/download/v1.0.0/acceptance-report.md)
[Exact tag workflow](https://github.com/eaisdevelopment/aterm/actions/runs/47351057961)

The [roadmap](plan/product_plan.html) holds the complete scope, acceptance
criteria and gates. The [backlog](backlog.md) records parked and deferred
work. Milestone criterion numbers below follow the roadmap's order.

## H0 · Stabilize daily use (0.2.1 + 0.2.2)

| Task | Deliverable | Depends on | Evidence or next action |
| --- | --- | --- | --- |
| STB-05 | Grid launch target: '+' is insensitive in the group grid until a project is chosen, and names its target | — | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| STB-07 | Ambiguous tmux outcomes never delete a record or kill a session | QLT-01 | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| STB-17 | Reconciliation skips in-flight creations, and closing an Ended tab re-checks has-session | STB-07, QLT-01 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| STB-08 | A server ATerm starts gets its options in the same invocation | QLT-02 | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| STB-10 | Layout load names the live terminals it hides and defaults to 'Save Current Layout and Load' (D-03) | STB-07 | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| STB-14 | Bulk close is truthful: one frozen target set, processes per session, failures named | — | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| STB-11 | Undo residual: clear undo and redo on reload, and re-run the undo row | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| ARC-51 | Pre-upgrade config copy and a tested rollback to v0.1.0 (D-01) | QLT-01 | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| UX-50 | One vocabulary: Layout, Terminal, Session (D-02) | — | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| QLT-01 | Test isolation fixture for config and tmux | — | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| QLT-02 | Minimal live-tmux gate against a real private server, skipping visibly | QLT-01 | Shipped. [0.2.1 changelog](../../CHANGELOG.md#021--2026-11-30) |
| DOC-02 | Correct stale history evidence and the team-plan D1 CHANGELOG text | STB-08 | The interaction contract and verification report document tmux copy mode, the 10,000-line limit for new panes and the smaller limit in existing panes. [History documentation commit](https://github.com/eaisdevelopment/aterm/commit/20c1a13) |
| RSH-01 | Real-app probes: wheel over agents and Ctrl+Shift+V delivery | — | Probe recorded. [Evidence](../../tests/acceptance/rsh01-probes.md) |
| QLT-50 | Four comprehension rows, release-blocking from 0.2.1 (D-08) | STB-05, STB-14, UX-50 | The four questions are release-blocking under D-08. The 0.2.2 record traces all four on X11 and native Wayland. [Comprehension protocol](../../tests/acceptance/comprehension.md), [#59](https://github.com/eaisdevelopment/aterm/pull/59) |
| REL-01 | Ship 0.2.1 with pinned evidence and move stable to 0.2.1 after sign-off (D-01) | STB-05, STB-07, STB-08, STB-10, STB-14, ARC-51, UX-50, QLT-01, QLT-02, QLT-50, DOC-02 | Published [v0.2.1](https://github.com/eaisdevelopment/aterm/releases/tag/v0.2.1). |
| QLT-03 | Invariant guard tests and a mutation-sensitivity script | QLT-01 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| STB-06 | Size-capped reads with a byte-bounded undo, a separate tmux executor and one ps snapshot (D-14) | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| ARC-50 | Lifecycle operation token and generation counter on every async completion | STB-14 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| SEC-11 | SEC-01 residual: verify the pane's start path after creation | QLT-02, STB-07 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| SEC-12 | Sessions stop inheriting ATerm's PYTHONPATH | QLT-02 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| STB-09 | Save As for deleted files, unreadable layout files isolated, conflict copy names Save As | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| STB-02 | UI-01 residual: type-ahead test and grab_focus guards, including mapped-only focus (CRIT-08) | QLT-01 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| STB-04 | Degraded startup residual: non-modal discovery error and a missing-tmux dialog | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| DOC-01 | Operator documentation: isolation, recovery, trust model, server loss, worktree recipe | ARC-51 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| QLT-52 | One needs_display marker replacing the duplicated _display_available copies (0.2.2 or continuous, never a gate) | QLT-01 | The shared marker work from [#27](https://github.com/eaisdevelopment/aterm/pull/27) and [#95](https://github.com/eaisdevelopment/aterm/pull/95) is staged on top of the 0.4.0 draft. The test-only branch resolves overlap with newer monitor, reconnect and size-limit tests, and applies the shared marker to dialog and clipboard tests. Exact head `0fe9e23` passed 414 headless with 397 skips and all 811 on X11 and native Weston, including the live clipboard test. Hosted CI used the identical tree, passed 811 tests and six compatibility cases per display, and passed launch. [0.4.0 follow-up](https://github.com/eaisdevelopment/aterm/pull/142) [0.4 CI](https://github.com/eaisdevelopment/aterm/actions/runs/47060106839). The 1.0 test-only follow-up `cab45dc` carries the marker through the controller split and guards a Save As regression test that aborted when GTK had no display. It passed 533 headless with 299 skips. Hosted CI used the identical tree and passed 832 tests and seven schema compatibility cases on each display, plus launch. The updated head `1d91ab2` waits for the Files viewport to be scrollable, checks that the target row reached the viewport, and retains the exact anchor assertion. The test failed when the seeded implementation restored only the numeric offset. Hosted X11, native Wayland and launch all passed. [1.0 follow-up](https://github.com/eaisdevelopment/aterm/pull/143) [Updated CI](https://github.com/eaisdevelopment/aterm/actions/runs/47080716456) |
| REL-08 | 0.2.2 follow-up patch gate | REL-01, STB-11, QLT-03, STB-06, ARC-50, SEC-11, STB-17, STB-04, DOC-01, QLT-53, PRF-07 | Published [v0.2.2](https://github.com/eaisdevelopment/aterm/releases/tag/v0.2.2). Owner approved the stable checkpoint. |
| SEC-13 | This VTE does not act on OSC 52: turn the probe behind team-plan D1's mouse-off into a test before mouse mode or a tmux-buffer bridge is reconsidered | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| QLT-53 | When the host cannot watch open files, the viewer says so and the reload tests skip with the real cause | QLT-01 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| PRF-07 | Measure open, first keystroke, reload and save at 1, 10 and 50 MiB, before and after the size cap | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H0.1 | 0.2.1 audit reproductions | Tag `8e294a1` contains the dirty-layout and failed-write identity fixes. Tagged tests exercise cancel or failed save during layout load, save-first, name and process details for omitted live terminals, failed rename rollback, and disabled grid creation. A retrospective run on the exact tag passed 54 focused tests on X11 and 54 on native Wayland. The tagged omission filter lists live and detached tabs. Explicit unverified rows in the load warning are present in the staged 0.4.0 ownership path. [Tag tests](https://github.com/eaisdevelopment/aterm/tree/v0.2.1/tests/unit), [ownership draft](https://github.com/eaisdevelopment/aterm/pull/96) |
| H0.2 | Bulk-close targeting and admission | The approved close list and apply step share a frozen target set. The admission guard covers process lookup, confirmation and kill results. [#9](https://github.com/eaisdevelopment/aterm/pull/9) |
| H0.3 | Creation timeout recovery | Unknown and Retry preserve the record after ambiguous creation. A definite miss is required before removal. [#5](https://github.com/eaisdevelopment/aterm/pull/5) |
| H0.4 | Quit and SIGKILL survival | Released 0.2.2 acceptance records normal close, SIGKILL and same-pane restart. [#59](https://github.com/eaisdevelopment/aterm/pull/59) |
| H0.5 | Fresh-server options | The dedicated server sets escape time, status and history options before the first session. [#4](https://github.com/eaisdevelopment/aterm/pull/4) |
| H0.6 | Rollback and documentation | The one-time pre-v2 copy and strict v0.1.0 recovery are covered by the ARC-51 tests. [#10](https://github.com/eaisdevelopment/aterm/pull/10), [rollback instructions](../releases/v0.2.1.md) |
| H0.7 | CI and mapped-window smoke | Both exact tags passed hosted tests and launch, with the mapped-window probe and package lint in the tagged workflow. [0.2.1 CI](https://github.com/eaisdevelopment/aterm/actions/runs/46598626896), [0.2.2 CI](https://github.com/eaisdevelopment/aterm/actions/runs/46890939463) |
| H0.8 | Named and comprehension rows | The named technical rows on `8e294a1` were exercised on both displays, with partial evidence for D6. Ctrl+S refused to overwrite the `0444` file and preserved the mode, bytes and pending edit. X11 passed 473 tests. Wayland initially passed 471 with two failures and passed 472 on rerun. The registered GUI reproduced the uneven Projects/Files split, and the sidebar change shipped in 0.2.2 corrected it. Six real project clicks per display sent each key only to the selected pane on both tags. The 0.2.1 replay verified the technical behavior for C-01 through C-04 on both displays. On 2026-12-04 the owner accepted the exact-tag replay and documented the missing original walkthrough sign-off as a historical exception. [Retrospective evidence](../../tests/acceptance/v0.2.1-retrospective.md) |
| H0.9 | Release notes, tag and stable | v0.2.1 tags `8e294a1` with package version 0.2.1, the SEC-01 changelog entry, and the rollback note. Its README still describes a Sets toolbar button. The guide draft corrects that route to the File menu. On 2026-12-04 the owner accepted the missing written 0.2.1 checkpoint sign-off as a historical exception. The owner previously chose 0.2.2 as `stable`. [Release PR](https://github.com/eaisdevelopment/aterm/pull/11), [Guide draft](https://github.com/eaisdevelopment/aterm/pull/114) |
| H0.10 | History documentation | DOC-02 records the tmux history limit and describes which panes retain their earlier limit. [Interaction contract](../../specs/001-aterm-mvp/contracts/terminal-interaction.md), [verification report](../verification-report.md) |
| H0.11 | RSH-01 and spec 009 priority | Probe recorded. [Evidence](../../tests/acceptance/rsh01-probes.md) |
| H0.12 | 0.2.2 gate and full acceptance | Published after owner approval. Tag `cbaef45` matches the tested release tree `877f10d` and its own X11 CI passed. The release record lists the full technical rerun on both displays, including the E8 save smoke and F3 visual captures. The 647-pass Wayland pytest run reproduced one synthetic focus failure and the actual GUI click reached the intended pane. An exact-tag D6 rerun also passed on both displays. The file exceeded the 1 MiB edit limit, opened read-only, and supplied bytes that reached the intended terminal through the system clipboard. Terminal-to-terminal transfer passed as well. C-01–C-04 have technical traces. On 2026-12-04 the owner accepted the recorded technical walkthrough and F3 evidence and documented the missing individually signed rows as a historical exception. [Release record](https://github.com/eaisdevelopment/aterm/pull/59), [Tag CI](https://github.com/eaisdevelopment/aterm/actions/runs/46890939463) |

## H1 · Find and resume (0.3.0)

| Task | Deliverable | Depends on | Evidence or next action |
| --- | --- | --- | --- |
| FEAT-015 | Agent activity dashboard (spec 015) | — | Integrated first in [#62](https://github.com/eaisdevelopment/aterm/pull/62). History browsing preserves the activity clock under the fixes in [#90](https://github.com/eaisdevelopment/aterm/pull/90) and [#93](https://github.com/eaisdevelopment/aterm/pull/93). The exact 0.3.0 release candidate passed dashboard and Slave driver acceptance on both displays. |
| ARC-01 | Config schema residual: migration chain with backup, unknown-field rule and rollback test | QLT-01, ARC-51 | The migration chain proposed in [#61](https://github.com/eaisdevelopment/aterm/pull/61) landed with schema v3 in [#63](https://github.com/eaisdevelopment/aterm/pull/63). [#74](https://github.com/eaisdevelopment/aterm/pull/74) guards writes with unknown fields and identifies a validated backup on startup errors. The 0.3.0 candidate passed upgrade, rollback and same-pane checks from v0.1.0, v0.2.0 and v0.2.2 on both displays. The superseded PR #61 is closed and its branch is retained. |
| STB-12 | Save safety residual: File Info lines, ownership check and unwritable-directory message | — | The File Info and save-safety work from [#38](https://github.com/eaisdevelopment/aterm/pull/38) landed in [#65](https://github.com/eaisdevelopment/aterm/pull/65). The atomic-save follow-up passed 61 focused tests and live checks on both displays, including retention of unsaved edits and disk bytes when a save is refused. The superseded PR #38 is closed and its branch is retained. [#92](https://github.com/eaisdevelopment/aterm/pull/92) |
| ARC-05 | Persistence hygiene residual: write-target resolver, umask, tightening the config dir, dead code | — | Merged at `f94c10d`. Config and layout writes use their named paths. The viewer follows a link opened or chosen by the operator. The owner-controlled config directory tightened from 0755 to 0700 in an isolated launch. The focused X11 run passed 111 tests. [#68](https://github.com/eaisdevelopment/aterm/pull/68) |
| QLT-04 | Smoke test residual: seeded attach, SIGKILL with the same pane PID, and relaunch-reattach; broader live suite | QLT-02 | Merged at `6131242`. SIGKILL and reattachment passed on X11, native Wayland and [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46925628303). The test and standalone launcher isolation landed through [#54](https://github.com/eaisdevelopment/aterm/pull/54) and [#57](https://github.com/eaisdevelopment/aterm/pull/57). The superseded [#55](https://github.com/eaisdevelopment/aterm/pull/55) is closed and its branch is retained. [Smoke PR #64](https://github.com/eaisdevelopment/aterm/pull/64) |
| QLT-05 | Fatal criticals, deterministic waits and shared fixtures (pyflakes linter done) | QLT-01 | Merged at `00d9010`. Both CI jobs passed, with GTK criticals fatal in the suite. Isolated X11 and native Wayland dashboard and restart checks also passed. [#69](https://github.com/eaisdevelopment/aterm/pull/69) |
| QLT-06 | Per-row pinned evidence fields and a generated verification report | — | Release verifier and CI in [#67](https://github.com/eaisdevelopment/aterm/pull/67). |
| QLT-51 | Measurement track at 12, 24 and 48 sessions, baseline vs candidate | QLT-01 | The private scale measurement covers 12, 24 and 48 attached sessions, idle and streaming. It records startup, project switching, RSS and CPU. Current candidate `6c28a64` and v0.2.1 each completed all six workloads on X11 and native Wayland. All terminals attached in every run. [Current candidate and baseline](../../tests/acceptance/scale-results.md#merged-030-release-candidate), [#88](https://github.com/eaisdevelopment/aterm/pull/88) |
| PRF-01 | Keystroke cost independent of file size, against the snapshot undo | STB-11, STB-06 | Merged at `cd4e0d4`. The focused viewer suite passed and the 20,000- and 200,000-line measurements record the coalesced edit behavior. [Measurements](../../tests/acceptance/prf01-results.md), [#70](https://github.com/eaisdevelopment/aterm/pull/70) |
| PRF-02 | Linear, batched file-tree fill with a row cap | — | Merged at `c1258b5`. The 10,000-entry mapped directory probe found the cap and Show All on X11 and native Wayland. Structural tests enforce batches up to 500 rows and discard stale fills. [#85](https://github.com/eaisdevelopment/aterm/pull/85) |
| PRF-03 | Grid reflow only on shape change, with a visible focus ring and label on the active tile | — | Merged at `78dcd05`. Thirty same-shape allocations caused zero cell unrealize events. The E9 run identified the focused grid cell, reflowed it and delivered an actual key to the same pane on both displays. [#86](https://github.com/eaisdevelopment/aterm/pull/86) |
| UX-12 | Terminal state on tab labels, navigator rows and the window title (attention tier 1) | ARC-02 | Merged at `701996b`. State labels and dashboard checks passed on X11 and native Wayland. The owner comprehension row remains a release-candidate check. [#80](https://github.com/eaisdevelopment/aterm/pull/80) |
| UX-13 | Project identity: refuse duplicate paths and disambiguate same-name projects | — | Merged at `879747d`. Duplicate path handling and name disambiguation passed targeted X11 and native Wayland checks. [#78](https://github.com/eaisdevelopment/aterm/pull/78) |
| ARC-02 | Id-keyed StateStore with in-place rollback and TerminalState events | ARC-50, ARC-01, QLT-02 | Merged at `e8d16b3`. Rollback, lifecycle and identity checks passed. Isolated dashboard tests and restart passed on X11 and native Wayland. [#72](https://github.com/eaisdevelopment/aterm/pull/72) |
| ARC-04 | Display-free SessionService | ARC-02, STB-06, STB-07 | Merged at `1edd872`. The branch passed 57 focused checks and SIGKILL with the same pane and PID on X11 and native Wayland. [#76](https://github.com/eaisdevelopment/aterm/pull/76) |
| FEAT-01 | Chord policy with its named exception, the D8 real-keyboard row and F10 cleared inside a VTE (D-05) | — | Merged at `e1ec460`. F10 reached focused VTE and stayed a GTK menu key elsewhere on X11 and native Wayland. D8 remains in the release-candidate checks. [#79](https://github.com/eaisdevelopment/aterm/pull/79) |
| FEAT-02 | Cross-project switcher 'Go to Terminal...' on Ctrl+Shift+P (D-05) | FEAT-01, ARC-02, UX-13 | The spec 008 implementation is integrated into exact 0.4.0 candidate `043f83ee`. All 60 targets and all 60 Escape restorations passed on X11 and native Wayland. The linked owner observations are pending. [#147](https://github.com/eaisdevelopment/aterm/pull/147) |
| FEAT-03 | Spec 009 history route: Shift+PgUp first, then the wheel (D-06) | RSH-01, STB-08, QLT-02, FEAT-01, SEC-13 | [Spec 009](../../specs/009-tmux-history/spec.md) and the keyboard route merged in [#81](https://github.com/eaisdevelopment/aterm/pull/81) and [#82](https://github.com/eaisdevelopment/aterm/pull/82). The wheel route merged at `1c26522` after 55 focused tests plus 50 X11 and 64 native Wayland checks, including Vim, htop, clipboard and the activity clock. [#83](https://github.com/eaisdevelopment/aterm/pull/83) The 2026-12-03 recheck reproduced intermittent activity timestamp advances during or after wheel history on exact candidate `4755e73` on both displays. The quiet fixture received no foreground input. One native Wayland frame trace shows the observer comparing a transient history frame with the returning live frame. The fix merged in #134 and keeps the prior live baseline until the returning view settles. It passed 40 quiet command-driven returns per display, detected new program output, and passed the ordinary physical-wheel checks with vim and htop. The exact PR head passed 756 tests on each display. The slower TUI startup is covered by #132, included in #134. [#134](https://github.com/eaisdevelopment/aterm/pull/134) |
| QLT-09 | Acceptance table amendments beyond the comprehension rows: daily-loop rows and an Orca row (D-08) | QLT-50, QLT-06 | G-01 passed on exact 0.3.0 `3ba5662` and 0.4.0 draft `193e809`, with 12 streaming panes and 24 distinct keys correctly routed per run on X11 and native Wayland. G-02 save-first restored all panes on both revisions. Plain load on 0.3.0 preserved the omitted processes outside the only saved layout. On 0.4.0, Show here recovered all six from the private server on each display and the next key reached only its intended pane. The first recovered X11 tab needed explicit selection in the probe. For G-03, the tested Tab chords stayed in VTE and the navigator keys worked once the probe focused the list. The first G-04 probe missed three Wayland utterances and could credit a frame title or terminal tab to a project control. A separate GTK process kept the app's event loop active during the exact `193e809` recheck. After the initial terminal focus settled, Orca 46.1 passed eight control-specific utterances and 23 technical checks on each display, including both project rows and launch buttons, Ended, Detached, and keyboard Reattach to the original pane and process. The Wayland application ran natively in nested GNOME and Orca used the outer X display for keyboard integration. Audible playback and full keyboard-only operator acceptance remain open. [Updated proposal and probe](https://github.com/eaisdevelopment/aterm/pull/108) |
| RSH-02 | BEL check (code-free) before the attention decision (D-04) | — | Recorded agent versions and settings, BEL counts from a replayed terminal workload, tmux flags across attach and native Wayland urgency. Claude's opt-in completion was unverified at the usage limit. The owner decided D-04(a) and (b) on 2026-12-02. [Evidence](../../tests/acceptance/rsh02-bel.md) |
| DOC-50 | Draft spec 010 'Terminal ownership and recovery' for the owner (D-07) | ARC-01 | [Spec 010](../../specs/010-terminal-ownership/spec.md), plan and tasks cover the FR-4 amendment, schema bump and same-pane acceptance. Spec Kit analysis mapped 13 requirements and acceptance criteria to nine tasks. The owner approved D-07(b) on 2026-12-02. [#75](https://github.com/eaisdevelopment/aterm/pull/75) |
| UX-11 | Clipboard contract changes: Ctrl+Shift+C copies; stale-selection clearing only if approved (D-12) | RSH-01, FEAT-01 | The owner separately parked D-12(a) and (b) for 1.0 on 2026-12-04. Reopen (a) after a dated accidental interrupt and (b) after a dated failed interrupt with a scrolled-away selection. RSH-01 verified the existing image-paste route and closed the trigger for D-12(c). [Probe](../../tests/acceptance/rsh01-probes.md) |
| REL-03 | 0.3.0 release gate | REL-01, REL-08, ARC-01, STB-12, ARC-05, QLT-04, QLT-05, QLT-06, ARC-02, ARC-04, UX-12, PRF-01, DOC-50, RSH-02 | Published on 2026-12-04 from `6c28a64` with 118 verified results. The preceding candidate `3ba5662` passed hosted CI and 110 of 118 acceptance results on X11 and native Wayland. The previous `c44c35f` recheck found a blank reattach baseline followed by a timestamp advance on first paint. The correction in #135 passed the complete 758-test suite per display and the exact-candidate recheck, including physical keyboard and wheel, Claude and Codex input, activity, rollback and pane survival. The release verifier lists only C-01–C-04 for each display. The isolated walkthrough setup passed 13 checks on X11 and 14 on native Wayland, including both intended sessions listed in the confirmation and the omitted pane preserved. The private operator recorder passed 20 X11 and 21 native Wayland setup checks on the same candidate. It records the operator's verbatim answer and screen cue for review, pins the draft record to the backend and revision, preserves the first observation, and keeps that draft separate from signed release evidence. It opens both C-04 views before recording that row and keeps the layout-changing C-03 scenario last. The original desktop C-01 screenshot showed a printable key reaching Cedar. In the isolated recheck, the exact candidate held project-list focus for 85 seconds on X11 and native Wayland, and retained it after switching away and back. The printable key sent zero bytes to either pane in both cases. A click on the Cedar project sent the next key only to its terminal. The X11 click check passed after explicitly raising the target window after closing the auxiliary window. The complete technical replays passed 41 X11 and 55 native Wayland checks. The live screenshots leave the intervening focus changes unobserved and the owner row open. A private run of the current release command used the hosted CI result for `3ba5662` and stopped at the eight owner observations before creating a tag. The capture checks require a matching revision and a signed observation for each row and display. Two private archive builds produced identical bytes with SHA256 `9fb2716d451543f89a47ce9cdaf3657f1d2a5253d0bac7d3b94a2d0372853eb7`. The archive launched from the installed desktop entry, showed 0.3.0 in About and reattached to the original pane after GUI SIGKILL on both displays. A path containing spaces failed through the 0.3.0 desktop entry on X11. Starting the same extracted build directly by absolute path succeeded and reported 0.3.0. The upgrade notes specify the working paths. The owner accepted the walkthrough findings and authorized publication. The owner separately approved moving `stable` to 0.3.0 on 2026-12-04. Both tags resolve to `6c28a64`. [0.3.0 release](https://github.com/eaisdevelopment/aterm/releases/tag/v0.3.0), [History fix #134](https://github.com/eaisdevelopment/aterm/pull/134), [reattach fix #135](https://github.com/eaisdevelopment/aterm/pull/135), [main CI](https://github.com/eaisdevelopment/aterm/actions/runs/47035573429) |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H1.1 | Remaining Phase C/D work | Phase C/D residual work is merged and evidenced above. The exact candidate passed rollback, save safety, undo after reload and GUI crash survival on both display backends. |
| H1.2 | D-07(a) and move-only extraction | D-07(a) is recorded. StateStore and SessionService merged with rollback and same-pane evidence. [#72](https://github.com/eaisdevelopment/aterm/pull/72), [#76](https://github.com/eaisdevelopment/aterm/pull/76) |
| H1.3 | Consistent terminal state | The same state feeds tabs, the navigator and the window title. Exact technical checks and screen captures cover Detached and Ended. The owner accepted the recorded walkthrough findings on 2026-12-04. [#80](https://github.com/eaisdevelopment/aterm/pull/80) |
| H1.4 | Approved terminal switcher and D8 | The owner confirmed the switcher and delegated release assignment on 2026-12-04. It is integrated in the 0.4.0 candidate `043f83ee`. On each display all 60 targets opened in two non-text keystrokes, all 60 Escape checks restored the exact prior widget, and Ctrl+P reached the terminal. Ctrl+Shift+P, Return and Escape from the switcher sent zero bytes to the terminal. The owner approved the linked spec 008 observations for the published 0.4.0 release. [#147](https://github.com/eaisdevelopment/aterm/pull/147) · [Exact 0.4.0 CI](https://github.com/eaisdevelopment/aterm/actions/runs/47316873486) |
| H1.5 | Spec 009 history route | Both history routes pass on the exact candidate, including clipboard, Vim and htop, and the activity clock during rapid browsing. [#82](https://github.com/eaisdevelopment/aterm/pull/82), [#83](https://github.com/eaisdevelopment/aterm/pull/83), [#93](https://github.com/eaisdevelopment/aterm/pull/93) |
| H1.6 | Spec 010 proposal | DOC-50 and Spec Kit coverage verified. The owner approved D-07(b) for 0.4.0 on 2026-12-02. [Spec 010 merged](https://github.com/eaisdevelopment/aterm/pull/75) at `2e36e20`. |
| H1.7 | BEL check and D-04 decision | BEL research recorded. The owner deferred Bell and approved persistent manual marks. [Evidence](../../tests/acceptance/rsh02-bel.md) |
| H1.8 | 0.3.0 release gates and measurements | Published revision `6c28a64` passed 118 acceptance results on X11 and native Wayland. Codex verified C-01 through C-04 at the owner's direction and the owner accepted the findings on 2026-12-04. The owner approved the `stable` checkpoint at 0.3.0 on 2026-12-04. The paired measurements compare `6c28a64` with v0.2.1 at 12, 24 and 48 attached sessions on both displays, with idle and streaming results reported separately. [Measurements](../../tests/acceptance/scale-results.md#merged-030-release-candidate) |

### REL-03 recheck after the navigator focus fix

The first owner walkthrough showed a key reaching Cedar. Its setup had left a deferred terminal-focus request pending when it focused the project list. The next run waits for that request to finish before it focuses the list. Separate checks reproduced two issues in ATerm. Clicking a selected project did not focus its terminal, and a click in blank space could affect later selection. [PR #146](https://github.com/eaisdevelopment/aterm/pull/146) fixes both and shows **Keyboard focus** in the Projects heading when the tree receives keys.

On the merged candidate `6c28a64`, each isolated display passed 17 physical-key and pointer checks. With Cedar highlighted, no pane received the test key. Clicking the selected Cedar row or activating it with Enter sent the next key only to Cedar. The pull request passed 760 pytest tests per display and the merged candidate passed hosted CI. [Main CI](https://github.com/eaisdevelopment/aterm/actions/runs/47098920212)

The unsigned 0.3.0 matrix verified 110 of 118 results at `6c28a64`. The first lifecycle run accepted a tmux server PID with empty pane and process fields as a scope for SIGKILL. The corrected probe logged those incomplete identities and waited for the actual pane. Three runs on each display reattached to the same newly created pane after SIGKILL. The archive launched from the installed desktop entry, showed 0.3.0 in About and reattached to the same tmux pane after GUI SIGKILL on each display. Before sign-off the release verifier stopped at C-01 through C-04 on X11 and native Wayland.

A private run of the unmodified 0.3.0 publication command verified the
successful main CI result for `6c28a64` and reached the release verifier.
It stopped at the eight missing comprehension observations before the
tag or publication steps. The private remote's refs were identical before
and after the run.

At the owner's direction, Codex reviewed ten screenshots and the associated
key and tmux traces for C-01 through C-04. All four designs communicated the
intended state on X11 and native Wayland. A second live run confirmed Quit
on each private server. Only Atlas and Boreal ended, and Cedar retained its
original pane and process. The release record has all eight reviewer
findings. On 2026-12-04 the owner approved 0.3.0. The complete matrix passed
the release gate with 118 verified results and zero failures, assumptions,
missing results or stale results. The annotated tag points to `6c28a64`,
and the public release notes match that commit's changelog.
[ATerm 0.3.0](https://github.com/eaisdevelopment/aterm/releases/tag/v0.3.0)

The source archive downloaded from the release matched the contents and
permissions of all 300 files in the Git export. After publication, draft
`c534c27` passed six compatibility cases on each display with the official
predecessor tags and the strict release pin checks. The upgrade from
`v0.3.0` and rollback to it kept the original pane and process on both
displays. The schema-4 restart kept the visible and retained panes.
[0.4.0 integration draft](https://github.com/eaisdevelopment/aterm/pull/139)

### Verification before closing superseded 0.3.0 PRs

On the pinned candidate `3ba5662`, 49 config migration, save safety and
test isolation tests passed on X11 and 49 passed on native Weston. The
original ARC-01 chain and rollback cases, the STB-12 save refusals, and the
private pytest and standalone launcher checks are covered by their merged
replacements. The mouse-reporting fixture sends escape sequences to its
current terminal and starts neither ATerm nor tmux. GitHub confirmed the
three original branch refs still point to their reviewed heads after closure.

## H2 · Improve the monitoring workspace (0.4.0)

| Task | Deliverable | Depends on | Evidence or next action |
| --- | --- | --- | --- |
| FEAT-09 | Spec 010: outside-layout records and the recovery surface (D-07) | DOC-50, ARC-01, ARC-04, STB-07, STB-10 | Draft at `c9e13ae`. CI, 197 focused tests and live recovery passed. Exact H2 release acceptance remains open. [#96](https://github.com/eaisdevelopment/aterm/pull/96) |
| FEAT-08 | Spec 007 attention list with jump-to-next, sources chosen by D-04 after the BEL check | UX-12, FEAT-01, RSH-02 | D-04(b) approves persistent manual marks. The implementation at `29e40c3` passed 117 focused tests, 79 live X11 checks and 83 live native Wayland checks. Exact release acceptance and the RSH-04 operator trial remain open. [Spec #97](https://github.com/eaisdevelopment/aterm/pull/97), [implementation #98](https://github.com/eaisdevelopment/aterm/pull/98) |
| FEAT-07 | Spec 007 Bell source: bell badges labeled 'Bell' (D-04) | FEAT-08, RSH-02 | Owner-deferred on 2026-12-02 under D-04(a), including the Bell source for jump-to-next. Reopen after a daily-use trial shows a benefit. |
| RSH-04 | Attention operator trial | FEAT-08 | Owner parked for 1.0 on 2026-12-04. Reopen with dated follow-up times and stale marks from normal use, with dates and participant count and kind. Bell observations remain unmeasured while the Bell source is deferred. |
| RSH-03 | Switcher return-pattern trial | FEAT-02 | Owner parked for 1.0 on 2026-12-04. Reopen with at least five working days of dated returns by terminal. Use the result to decide if recency or pins warrant a separate proposal. |
| FEAT-10 | Ended-terminal cleanup, explicit 'New terminal here' and an honest reconnect summary (D-11) | STB-07, UX-12 | Proposed spec 012 preserves the C6/C7 behavior and gives cleanup and fresh-terminal creation their own decisions. Exact candidate `4755e73` passed C6/C7 on both displays. The cleanup proposal requires proof of the previous socket for a missing endpoint and uses exact session checks after confirmation. A dated record of Ended tabs manually closed after reboot remains needed for D-11(b). [#130](https://github.com/eaisdevelopment/aterm/pull/130) |
| FEAT-04 | Restore the last selected project and tab only, no cwd (D-10) | ARC-02 | Spec 011 proposes remembering the active project and terminal using a two-ID sidecar. A viewer selection returns to its project's workspace. Private tests on exact 0.3.0 candidate `4755e73` confirmed the current startup view on X11 and native Wayland and preserved the original pane and process. D-10 approval and implementation remain open. [#129](https://github.com/eaisdevelopment/aterm/pull/129) |
| FEAT-16 | Grid maximise and restore per tile (D-11) | PRF-03 | Exact 0.4.0 draft `193e809` has Back to tabs and passed live E9 focus, reflow and same-pane checks on both displays. Per-tile maximise is open. Recommend holding D-11(a) until a dated owner log shows the need. A spec 005 amendment would require zero VTE unrealize events, preserved focus and pane identity, and a real TUI resize. [0.4.0 draft](https://github.com/eaisdevelopment/aterm/pull/139) |
| FEAT-21 | On-demand 'Copy diagnostics' summary, no log (D-11) | ARC-04 | The staged About dialog shows version information. Spec 013 proposes a read-only clipboard summary with an allowlist, explicit unavailable fields and privacy canaries. On `193e809`, shell metadata identified a socket mismatch behind a false Ended label on both displays. Recommend holding implementation pending a dated operator recovery report and D-11(c). [Spec 013](https://github.com/eaisdevelopment/aterm/pull/141) |
| FEAT-50 | 'Open project folder' through the default handler (D-11) | — | Exact draft `193e809` retains the file tab's Reveal in File Manager. A project-level action would need the spec 006 FR-8 amendment and would send the project folder URI to the existing Gio launcher. Recommend deferring under D-11(d) until dated file-manager handoff trips are recorded. [0.4.0 draft](https://github.com/eaisdevelopment/aterm/pull/139) |
| FEAT-05 | Terminal-tab menu with Rename, Copy session name, Detach and Close (D-11) | UX-14 | Exact draft `193e809` offers tab rename and close separately, monitoring and marks in the context menu, and detach through the tmux prefix. The proposed spec 006 menu would put Rename, Copy session name, per-client Detach and Close on mouse and keyboard routes. Recommend deferring under D-11(e) until a dated detach need is recorded or the D-06 prefix decision reopens. [0.4.0 draft](https://github.com/eaisdevelopment/aterm/pull/139) |
| UX-14 | HIG and keyboard pass on existing chrome | — | Draft at `96384b8`. Navigator and file-tab popups use native GTK bindings and anchor to the current row or tab. Dialog mnemonics, destructive styling and inline rename validation passed. GTK can suppress hover text in a grabbed menu, so disabled actions also show their reasons in the label. Hosted X11 CI and launch passed. Both displays passed 112 focused tests, with 34 live X11 and 42 native Wayland keyboard checks. Local integration trial `7e97364` passed the same live keyboard routes. [#103](https://github.com/eaisdevelopment/aterm/pull/103), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46979396296) |
| UX-51 | Empty state with Add Project and plain recovery guidance | ARC-01 | Draft at `9caa968`. The empty-state action opens the existing chooser. The invalid-config dialog validates the recovery copies, reports their counts and leaves the original files and permissions intact. Confirmed loss retains the attachment diagnostic and requires an explicit new-terminal action. Hosted CI passed 785 X11 tests and launch. Native Wayland and X11 passed 109 focused tests each and 21 and 20 integrated startup checks respectively. [#102](https://github.com/eaisdevelopment/aterm/pull/102), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46976148623) |
| UX-16 | Accessibility: contextual names, state in accessible descriptions, announcements | UX-12 | Draft at `8cf2355`. Hosted X11 passed 790 tests and launch. A private X11 run with accessibility enabled passed 104 focused tests. Independent accessibility listeners received the reconnect summary, read-only and hard-link refusals, and the deleted-file save error on X11 and native Wayland. Native Wayland at 200% scaling verified contextual controls, long and duplicate names, and a 512 × 384 logical-pixel layout. The combined trial `cbe1110` passed the same native Wayland probe. Follow-up `a04627e` exposes state on GTK's page-tab accessible. Orca spoke Ended and Detached in the same utterance as the tab name on X11 and native Wayland under Sway, passing 20 and 25 checks respectively. The combined trial `7599f6d` confirmed both states and same-pane reattachment in nested GNOME Wayland, with 23 of 24 checks passing. The startup title assertion timed out. Orca spoke the ATerm frame after project selection. Both Wayland speech probes used a private outer X display for Orca's keyboard setup. The exact `193e809` follow-up heard the initial frame, both project rows and launch controls, both terminal states and Reattach on X11 and native GTK Wayland. The startup focus trace showed a premature probe attempt competing with the deferred VTE handoff. Waiting for that handoff and checking each utterance against the focused control produced eight passing speech checks and 23 technical checks per display. The combined trial passed 70 focused tests per display plus 52 live ownership checks on X11 and 57 on native Wayland. The host reached its inotify quota in broad local runs. The single watch test passed on both displays in isolation. The combined Wayland idle-focus test passed after a full focused rerun. D-08 still tracks formal Orca acceptance. [#104](https://github.com/eaisdevelopment/aterm/pull/104), [Baseline CI](https://github.com/eaisdevelopment/aterm/actions/runs/46982648144), [Follow-up CI](https://github.com/eaisdevelopment/aterm/actions/runs/46999254433) |
| STB-13 | Viewer edge cases, plus the STB-03 residual on show_all | STB-06 | Draft at `098dc20`. The descriptor identity survives worker handoff and detects replacement before Save. Open and reload share the bounded reader. Continuous writes, cursor retention, failed-viewer recovery, and reactivation passed on X11 and native Wayland. Exact hosted CI passed 759 tests per display and launch. Integrated viewer preflight passed 31 X11 and 38 Wayland checks. [#101](https://github.com/eaisdevelopment/aterm/pull/101), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46973685080) |
| STB-15 | Start the tmux server in its own systemd user scope | STB-08 | Shipped in v0.2.2. The exact 0.4.0 draft `193e809` opened two terminals with the real Add Terminal action on X11 and native Wayland in a private application bus. Both shared a server in `aterm.slice`. Stopping the test GUI scope left the same server, sessions, panes and processes. A new GUI scope reopened both panes with identical configuration bytes. The run passed 23 X11 and 25 native Wayland checks and confirmed cleanup. The original scope test failed on the real user bus because it read the unscoped server's pane PID. The corrected test-only trial passed both targeted assertions on that bus and all 13 checks under both an isolated bus with the manager and the isolated fallback. The packaged 1.0 rehearsal also preserved its pane when its private caller scope stopped. [Test fix #138](https://github.com/eaisdevelopment/aterm/pull/138) [#58](https://github.com/eaisdevelopment/aterm/pull/58) |
| STB-16 | Record the server socket in window.json and warn on a TMUX_TMPDIR mismatch (D-14) | STB-07 | Reproduced on X11 and native Wayland at `bbf1549`, exact 0.4.0 draft `193e809`, and packaged 1.0 rehearsal `04363d6`. On the exact 0.4.0 draft, sixteen assertions per display confirmed that changing the private socket root made a still-running terminal appear Ended, config bytes stayed the same, the alternate root stayed empty and restoring the original root reopened the same pane and process. The owner decision on recording the socket and warning with both paths is pending. [0.4.0 draft](https://github.com/eaisdevelopment/aterm/pull/139) [1.0 re-audit](https://github.com/eaisdevelopment/aterm/pull/133) |
| PRF-05 | Lazy attach for projects not yet shown, only if measurements justify it | ARC-04, QLT-51 | Measured 24 pairs on X11 and native Wayland at integration trial `cbe1110`. The 24-terminal X11 streaming case gained 576 ms at startup. Native Wayland startup gains varied and first visits were slower in all 24 pairs across both displays. The probe preserved the same panes and kept watched hidden terminals attached. Recommend retaining eager attachment for 0.4.0. Owner disposition pending. [Measurements](../../tests/acceptance/scale-results.md#prf-05-attachment-timing-experiment) |
| QLT-07 | Headless Wayland CI job and a real-VTE clipboard test | QLT-01 | Integrated by #139. Native Weston and launch passed on `main`, including live VTE clipboard and same-pane recovery after SIGKILL. Branch protection now requires the Wayland job. [#99](https://github.com/eaisdevelopment/aterm/pull/99) [Main CI](https://github.com/eaisdevelopment/aterm/actions/runs/47316147147) |
| REL-05 | Written release checklist and a tag-driven release workflow | QLT-04, QLT-06 | Draft at `803b333`. A hosted tag rehearsal in a private GitHub copy passed 754 tests per display, same-pane launch recovery and all seven mutations. The valid tag produced one draft with a byte-identical source archive and checksum. A second run preserved both asset IDs. Tag/version and changelog mismatches stopped at packaging. The local rehearsal also verified interrupted upload recovery and the published-release guard for `stable`. The completed 0.4.0 checklist remains open. [#100](https://github.com/eaisdevelopment/aterm/pull/100) |
| REL-04 | 0.4.0 release gate | REL-03, QLT-07, REL-05, STB-13, STB-15, UX-14, UX-16, UX-51 | The 0.4.0-only integration trial `79e37f0` combines the staged H2 drafts and the accessibility follow-up, with the later controller refactors outside this trial. The complete suites passed 804 tests on X11 and 804 on native Weston, with zero skips. The test-only fixes separate explicit reloads from file-watch delivery and wait for focus on a mapped GTK workspace. The same application tree passed 285 live checks on X11 and 319 on native Wayland across ownership, marks, keyboard, viewer, startup and activity. The accessibility listener received reconnect and save announcements on both displays, and the native Wayland 200% scaling probe fit into 512 × 384 logical pixels. Five historical upgrade and rollback scenarios plus one current-profile restart per display preserved the original tmux pane and process. All seven invariant mutations were caught. The refreshed release rehearsal `193e809` starts from the exact 0.3.0 candidate `3ba5662`. The local ref `verify/H2-release-0.4.0` pins the version, changelog and release notes. A private tag produced byte-identical archives on both builds and the archive verified against SHA256 `5c477ee8a124f43a00cc6a0fc20da12e894ea0296d48603c9f419c0008878f0e`. The clean revision passed all 809 tests on X11 and 809 on native Weston with zero skips. Each display passed the live launch and same-pane recovery after GUI SIGKILL, five historical upgrade and rollback cases, one schema-4 restart, and all ten spec 007 and 010 acceptance rows. The restart retained both marks and both live panes. The first rehearsal overlapped with the in-place mutation run. Only the fresh checkout's rerun counts for acceptance. The pinned verifier now accepts 130 of 138 rows, including the inherited release matrix and a real-agent compatibility run on both displays. On the first inherited run htop missed its readiness limit in one X11 wheel probe and one native Wayland program probe. The unchanged app passed both instrumented reruns. Native Wayland captured the htop table arriving in tmux and VTE together after 16.0 seconds. The 0.3.0 comparison also exceeded the old 15-second wait. The eight comprehension rows, official integration and owner sign-off remain open. [Fixture follow-up #131](https://github.com/eaisdevelopment/aterm/pull/131) Draft #139 stages the approved scope at the exact `193e809` rehearsal head, based on the pinned 0.3.0 candidate. GitHub tested an identical tree. Hosted X11 and native Weston each passed 809 tests and six compatibility cases. Launch and exact-head QA passed. [Integration draft #139](https://github.com/eaisdevelopment/aterm/pull/139) [Hosted checks](https://github.com/eaisdevelopment/aterm/actions/runs/47056979672) |
| UX-52 | Reorder groups and projects by dragging, and make the menu items that already do it discoverable | ARC-02 | Proposed spec 014 covers drag destinations, keyboard menu access, open workspace preservation, and no-op and failed-write checks. D-11(f) approval precedes implementation. [#111](https://github.com/eaisdevelopment/aterm/pull/111) |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H2.1 | D-07(b) ownership and recovery | Exact candidate `043f83ee` verified all five spec 010 rows per display. It recovered terminals created after the saved layout with their original panes and processes. Unverified sessions stayed outside bulk-close targets. Show Here and Adopt saved ownership before attachment and neither created nor killed a session. [#96](https://github.com/eaisdevelopment/aterm/pull/96) · [0.4.0 integration](https://github.com/eaisdevelopment/aterm/pull/139) |
| H2.2 | Approved attention sources and D8 | Exact candidate `043f83ee` verified all five spec 007 rows per display, including explicit marking and clearing, group counts, navigation, restart and the no-terminal-text guard. D-04(b) approves persistent manual marks. D-04(a) defers Bell. The separate proposed Ctrl+Shift+A chord still requires approval and D8 evidence. [#98](https://github.com/eaisdevelopment/aterm/pull/98) |
| H2.3 | Attention trial | The owner parked RSH-04 for 1.0 on 2026-12-04. Reopen under the dated ordinary-use criteria in the RSH-04 task record. |
| H2.4 | Keyboard and accessibility checks | On `043f83ee`, both displays verified keyboard-only terminal switching and return to the same streaming pane. Orca announced both project rows and launch controls, both state labels and Reattach. Native Wayland spoke the frame after Projects navigation. Earlier native Wayland checks covered long and duplicate names and the 512 × 384 logical-pixel layout at 200% scaling. The broader D-08 G-04 proposal remains a separate decision. [Keyboard implementation](https://github.com/eaisdevelopment/aterm/pull/103) · [Accessibility implementation](https://github.com/eaisdevelopment/aterm/pull/104) |
| H2.5 | Required Weston CI | Verified on 2026-12-04. Native `wayland` passed on `main` at `87f51f9`. GitHub now requires `test`, `launch`, `wayland` and `qa/acodex` on `main`, including for administrators. The subsequent State label correction passed all required checks before merging. [Main CI](https://github.com/eaisdevelopment/aterm/actions/runs/47316147147) [#149](https://github.com/eaisdevelopment/aterm/pull/149) |
| H2.6 | 0.4.0 release gates | The owner approved publication and the four walkthrough observations on both displays. Exact tag `043f83ee` passed all 148 results with no missing, failed, assumed or stale entries. The tag workflow passed packaging, X11 and native Wayland suites, launch, rollback and the invariant mutations. The published notes, checksum and all five assets matched the verified originals. The owner separately approved `stable` at 0.4.0 and the remote ref was verified. [Published 0.4.0](https://github.com/eaisdevelopment/aterm/releases/tag/v0.4.0) · [Exact tag CI](https://github.com/eaisdevelopment/aterm/actions/runs/47339448184) |

## H3 · Discovery-driven work and contract freeze (0.5 to 1.0)

| Task | Deliverable | Depends on | Evidence or next action |
| --- | --- | --- | --- |
| ARC-06 | Finish the controller split: viewer and layout controllers | ARC-04 | Viewer extraction is drafted at `766b46c` with green hosted X11, native Wayland and launch checks. The combined trial `92f8bf2` reduced `app.py` from 3,359 to 3,050 lines and full-application unit-test modules from 32 to 30. Live checks passed for viewer saves, reloads and same-pane behavior on both displays, Wayland keyboard navigation and save announcements. Broader local runs hit the host watch limit, which also affected the baseline capability probe. Isolated retries passed all four watch checks on each display. Saved layout extraction is drafted at `a2b90e7`. The 58 focused X11 tests and seven invariant mutations passed. In combined trial `fb276c1`, `app.py` is 2,781 lines. Live ownership and recovery passed 52 checks on X11 and 57 on native Wayland, including same-pane recovery, failed writes, and survival outside the loaded layout. Persistent marks passed 79 checks on X11 and 83 on native Wayland. The focused integration suite passed 82 tests on each display. Hosted X11, native Wayland and launch checks passed on the saved-layout draft. The GitHub merge tree matched the draft, and QA passed on the exact head. Follow-up `d0ea07e` moved saved-layout tests onto the controller and retained an end-to-end File menu test. All 37 affected test functions were retained. The combined trial `76a771a` has 28 full-application unit-test modules, down from 30 before the follow-up. It passed 96 focused tests on X11 and on native Wayland. Thirteen controller tests passed without a display, with five tests skipped that need real tabs. The new tests detected each seeded dirty-viewer and workspace-reset regression. Hosted X11, native Wayland, launch and exact-head QA passed again. The current-layout editor draft at `765d2f7` moved project, group and terminal metadata edits with their persistence and rollback logic. Three more test modules run without constructing ATerm, which brings the combined count from 28 to 25. The exact head passed 81 focused tests per display, 760 hosted tests on each display, launch and exact-head QA. Six directory validation tests passed without a display. The stale-request and Add Project button tests each caught a seeded regression. The combined trial `59c487b` cut `app.py` from 2,799 to 2,594 lines. It passed 103 focused tests per display, 34 X11 and 42 native Wayland keyboard checks, and 52 X11 and 57 native Wayland ownership checks. Recovery created a destination project, retained both panes after failed writes and reattached the original panes after successful writes. The terminal creation draft at `3e357b2` moved persistence and worker completion to a controller. Its follow-up probe carries the layout generation, which prevents a late miss from deleting the same identifier in a replacement layout. The regression test failed when that guard was removed. Five more test modules stopped constructing ATerm, for 20 total in the combined trial. The draft passed 106 focused tests and 763 hosted tests per display, 32 headless tests, launch and exact-head QA. Combined trial `5de7165` reduced `app.py` to 2,396 lines and passed 124 focused tests per display. On X11 and native Wayland it also passed eight crash and relaunch cycles each, plus the layout-write and stopped-server faults. The reconciliation draft at `3beef6c` took session discovery, survival-option checks and tab reconciliation out of the shell. The draft passed 90 focused and 763 hosted tests per display, 26 headless tests, launch and exact-head QA. Combined trial `ddf3a90` retained ownership cleanup, reason-specific Ended text and reconnect announcements. It passed 141 focused tests on each display, 52 X11 and 57 native Wayland ownership checks, and four native Wayland crash and relaunch cycles with both faults. It also restored the recovery hint error import missed during an earlier integration trial. A regression test verified that the dialog listed the exact session identity without a saved name. Seeded regressions reproduced both the missing-import failure and stale safety completion. The combined checkout has 19 full-application unit-test modules and `app.py` is 2,279 lines. Bulk quit draft `fb4d6d2` took confirmation and exact-target close out of the shell. It releases the operation slot if tmux is unavailable and rejects results for a replaced layout. The missing-tmux and stale-result tests caught both seeded regressions. The draft passed 93 focused and 764 hosted tests per display, 33 headless tests, launch and exact-head QA. Combined trial `b19f58d` passed 144 focused tests on each display and 52 X11 and 57 native Wayland ownership checks. It verified that bulk quit closed the confirmed sessions and kept panes outside the current layout running. Two more unit-test modules stopped constructing ATerm, for 17 total, and `app.py` is 2,161 lines. Single-terminal close draft `c4d2bd4` took the process preview, exact close and terminal record removal out of the shell. The controller retains records on unresolved tmux results and revalidates the layout after the GTK confirmation. Seeded permission, connection and stale-confirmation failures were reproduced by the new tests. The draft passed 99 focused and 769 hosted tests per display, 35 headless tests, launch and exact-head QA. Combined trial `29efb9e` passed 151 focused tests on each display and 19 X11 and 26 native Wayland live close checks. Real key input exercised cancellation, a stale Ended tab's same-pane reattachment, removal of an ended record and exact live close next to a longer matching session name. The rollback tests now run against the controllers and their workspace. The combined count fell to 16 full-application test modules and `app.py` to 1,930 lines. Viewer-open draft `975d2c1` invalidates reads from a replaced layout even when the new layout reuses the same project ID and requests the same path. The focused test reproduced the stale tab when the guard was removed. The draft passed 123 focused and 768 hosted tests per display, launch and exact-head QA. Combined trial `9002446` passed 143 focused tests per display, 36 X11 and 44 native Wayland live viewer checks. File action tests use the viewer controller directly, and the application test drives project selection and Refresh Files through their widgets. The combined count fell to 15 full-application unit-test modules. Terminal attachment draft `0d8a1f0` moved tab attachment, exit checks and Retry out of the shell. Retry checks tmux then reattaches a verified live session on the same click. Only the latest result for the current layout and tab can update it. The draft passed 101 focused and 766 hosted tests per display, 38 headless tests, launch and exact-head QA. Both seeded stale-result regressions were caught. The combined trial `6330ab6` passed 128 focused tests on each display and the Activity Dashboard and Slave driver acceptance with 69 X11 and 78 native Wayland checks. Its production-identical predecessor `5d2b105` passed 15 X11 and 17 native Wayland live attachment checks and 52 X11 and 57 native Wayland live ownership checks. Retry reached the original pane, and confirmed server loss showed Ended while keeping the record. The combined count fell to 13 full-application unit-test modules and `app.py` to 1,779 lines. The full-application test module limit and private access criterion remain open. The activity controller draft at `085f6a8` passed exact-head QA and 767 hosted tests per display. The focused run passed 44 tests per display. Live dashboard and idle prompting passed 69 X11 and 78 native Wayland checks. An isolated mutation confirmed that a delayed pane check can otherwise send a prompt in a newer quiet period. The combined H2 trial at `1b75e6e` passed 90 focused tests per display and 52 X11 and 57 native Wayland ownership checks. The test-only follow-up `bc1fe33` passed all 11 switching tests per display. The trial reduced `app.py` from 1,779 to 1,542 lines and full-application unit-test modules from 13 to 12. Window geometry draft `498f383` passed exact-head QA and 768 hosted tests per display. Isolated close and reopen restored 810 × 570 on X11 and native Wayland. Xfwm also restored the X11 position and the normal size after a maximized restart. The no-display run passed 12 tests and skipped four display cases. The combined trial `070ebd8` passed 78 focused tests per display and 69 X11 and 78 native Wayland activity checks with same-pane restart. The combined test follow-ups at `e554818` leave the production sources identical and bring the shell to 1,466 lines and 11 full-application unit-test modules. The background worker draft at `5ee6f68` passed exact-head QA, 768 hosted tests and 87 focused tests per display, plus 14 display-free tests. With both file workers blocked, live X11 and native Wayland each created a terminal. The pane and process survived closing ATerm during another read. The shared-pool mutation failed at the expected starvation check. Combined H2 trial `8e533f8` passed 107 tests per display, 69 X11 and 78 Wayland activity checks, 52 and 57 ownership checks, and 79 and 83 mark checks. That trial includes a synchronous recovery edit that takes records as arguments, which fixed the existing callback invariant failure in the combined tree. The integrated shell is now 1,450 lines with 10 full-application unit-test modules. Lifecycle callback draft `1a5a517` passed exact-head QA, 759 hosted tests and 93 focused checks per display, and 52 display-free checks. The live layout replacement kept the exact pane and process after the old discovery returned and after normal Quit on both displays. Removing the generation guards triggered the stale-discovery and reused-terminal-ID regressions. The combined trial at `b329ace` passed 120 checks on each display. The same production code at `8aef98a` passed 52 X11 and 57 native Wayland ownership checks and four crash cycles plus both the failed-write and stopped-server faults on each display. This slice leaves 1,425 application-shell lines and seven full-application unit-test modules. Terminal overview draft `4eb4dca` passed exact-head QA, 761 hosted tests per display, and 82 focused checks per display. Its architecture checks enforce six full-application unit-test modules and public application interfaces. A temporary seventh module with a private attribute access failed both checks. Combined trial `bbf1549` has six such modules and 1,387 application-shell lines. It passed 107 focused tests per display, 69 X11 and 78 native Wayland activity checks, 52 and 57 ownership checks, and 79 and 83 mark checks. The architecture criteria passed on the draft and combined trial. The full combined suite passed 821 tests on X11, with the live clipboard test passing in a separate run. After giving the About test a mapped parent window, the full combined native Wayland suite passed all 822 tests at `f68b44f`. Recovery draft `2daa0a4` moved the recovery dialog, session identity verification, and save-before-attach flow into a controller. Exact draft tests passed 34 focused checks per display, 52 live X11 and 57 live native Wayland recovery checks, 781 hosted X11 tests, launch and QA. The combined trial `b0aef2e` integrated the latest 0.3.0 candidate and passed all 830 tests on each display with no skips. It also passed 52 live X11 and 57 live native Wayland recovery checks, plus 79 X11 and 83 native Wayland mark checks. The shell is 1,189 lines and six unit-test modules construct the full application. Marks draft `50f00b6` moved mark persistence, navigation and dialog lifetime out of the shell. It passed 786 hosted X11 tests, launch and exact-head QA. The draft and combined trial `e92c397` each passed 92 live checks on X11 and 97 on native Wayland. They verified failed-write rollback, dismissal of the mark list when the layout changes, the original recovered pane and zero operator input from mark actions. The combined shell is 1,119 lines and six unit-test modules build the full application. Both architecture guards passed. The first broad run timed out on X11 and reported seven failures on native Wayland. Focused reruns passed 82 checks on X11 and 45 on native Wayland, including all seven Wayland failures. A fresh complete rerun passed all 830 tests on each display. Roadmap integration remains pending. [Marks controller draft](https://github.com/eaisdevelopment/aterm/pull/137), [Marks controller CI](https://github.com/eaisdevelopment/aterm/actions/runs/47043457584), [Recovery draft](https://github.com/eaisdevelopment/aterm/pull/136), [Recovery CI](https://github.com/eaisdevelopment/aterm/actions/runs/47038096441), [Viewer draft](https://github.com/eaisdevelopment/aterm/pull/106), [Viewer CI](https://github.com/eaisdevelopment/aterm/actions/runs/46990949519), [Layouts draft](https://github.com/eaisdevelopment/aterm/pull/107), [Layouts CI](https://github.com/eaisdevelopment/aterm/actions/runs/46992542244), [Standalone tests CI](https://github.com/eaisdevelopment/aterm/actions/runs/46993630033) , [Layout editor draft](https://github.com/eaisdevelopment/aterm/pull/117), [Layout editor CI](https://github.com/eaisdevelopment/aterm/actions/runs/47012959869) , [Terminal creation draft](https://github.com/eaisdevelopment/aterm/pull/118), [Terminal creation CI](https://github.com/eaisdevelopment/aterm/actions/runs/47014357240) , [Reconciliation draft](https://github.com/eaisdevelopment/aterm/pull/119), [Reconciliation CI](https://github.com/eaisdevelopment/aterm/actions/runs/47015268270) , [Bulk close draft](https://github.com/eaisdevelopment/aterm/pull/120), [Bulk close CI](https://github.com/eaisdevelopment/aterm/actions/runs/47016324848) , [Single-terminal close draft](https://github.com/eaisdevelopment/aterm/pull/121), [Single-terminal close CI](https://github.com/eaisdevelopment/aterm/actions/runs/47017381132) , [Viewer-open draft](https://github.com/eaisdevelopment/aterm/pull/122), [Viewer-open CI](https://github.com/eaisdevelopment/aterm/actions/runs/47018509018) , [Attachment draft](https://github.com/eaisdevelopment/aterm/pull/123), [Attachment CI](https://github.com/eaisdevelopment/aterm/actions/runs/47019631999), [Activity draft](https://github.com/eaisdevelopment/aterm/pull/124), [Activity CI](https://github.com/eaisdevelopment/aterm/actions/runs/47021402876), [Window geometry draft](https://github.com/eaisdevelopment/aterm/pull/125), [Window geometry CI](https://github.com/eaisdevelopment/aterm/actions/runs/47023393076), [Worker draft](https://github.com/eaisdevelopment/aterm/pull/126), [Worker CI](https://github.com/eaisdevelopment/aterm/actions/runs/47024237991), [Lifecycle callback draft](https://github.com/eaisdevelopment/aterm/pull/127), [Lifecycle callback CI](https://github.com/eaisdevelopment/aterm/actions/runs/47025963522), [Overview draft](https://github.com/eaisdevelopment/aterm/pull/128), [Overview CI](https://github.com/eaisdevelopment/aterm/actions/runs/47027384501) |
| PRF-06 | Line numbers drawn in the view's left border window | PRF-01 | Draft `7cd759a` passed exact-head QA, 752 hosted X11 tests and launch. The 24 focused tests and nine integrated GUI checks passed per display. GTK placed visible numbers in the viewer's left border and matched the different ASCII, CJK and emoji line heights before and after scrolling a 12,001-line file. Visible-row work was equal with 200 and 100,000 lines at the same viewport size. Combined trial `9036826` passed 23 tests and nine live checks on each display. The broader local viewer test hit `inotify_add_watch` ENOSPC on this head and unchanged `4755e73`. [#115](https://github.com/eaisdevelopment/aterm/pull/115), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/47008412941) |
| PRF-04 | Growing files: append fast path, fair debounce, size threshold | STB-06 | Draft `57ad6f3` passed exact-head QA, 48 focused tests per display, 766 hosted tests per display and launch. The worker proves the prefix before inserting the tail. The viewport and selection survive an append, rewrites replace the buffer, and the actual byte count enforces the 1 MiB editing limit. Native GTK background layout initially delayed a completed read on a mapped 15 MiB log. With the dispatch fix, combined trial `19e8f93` applied the live append in 178 ms on X11 and 205 ms on native Wayland with the same scroll position. It passed 51 focused tests per display and 36 X11 / 44 native Wayland viewer checks. An isolated mutation confirmed the rewrite test catches a missing prefix comparison. The 15 MiB benchmark separates bounded read and GTK buffer work from monitor delivery and drawing. Median append times were 43–115 ms versus 991–2,333 ms on the STB-13 baseline. [#116](https://github.com/eaisdevelopment/aterm/pull/116), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/47011337094) |
| UX-15 | File tree keeps expansion, selection and scroll across refresh and project switches | PRF-02 | Draft at `28d6547` passed exact-head QA, 756 hosted X11 tests and launch. The focused suite passed 42 tests on X11 and 42 on native Wayland. The integrated run passed 30 X11 and 35 native Wayland checks, including E7. The 4,000-directory fixture read only the root on first visit and exactly the root, `a` and `a/b` on refresh and return. Both projects recovered their selection and the top visible row. The Wayland probe used a keyboard switch for the final return. The scroll test caught a seeded regression that restored the previous numeric offset after an earlier row was added. Combined trial `14b8e72` passed 45 tests per display and the same integrated checks. [#112](https://github.com/eaisdevelopment/aterm/pull/112), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/47004389104) |
| QLT-08 | Nightly soak and fault injection in isolation (informs, never gates) | QLT-02, QLT-04 | The exact 1.0 draft `aa40a9a` passed 200 cycles on hosted X11 and 200 on local native Weston, with 50 at each creation crash point. Both runs passed the layout write failure and SIGSTOP/SIGCONT of the private tmux server. They recorded zero lost records, sessions without records, lost edits, ownership losses or wrong targets. The hosted run used manual dispatch in a private repository and uploaded its complete log. The scheduled job reaches the default branch with 1.0. A seeded dropped record failed immediately in the earlier draft trial. [Soak implementation #113](https://github.com/eaisdevelopment/aterm/pull/113), [1.0 draft](https://github.com/eaisdevelopment/aterm/pull/140) |
| REL-02 | Pinned daily-driver install and a true version string | QLT-03 | Draft `b944863` exports an exact local release tag into XDG data and points the desktop entry at it. GIO launched the real `v0.2.2` export after the checkout launcher and version were edited on X11 and native Wayland. About reported 0.2.2. The same runs verified About on a private tag built from the new installer. Two concurrent installations reused the same export and completed cache publication. The checkout had no version marker. A GTK thread spy recorded one Git description on a worker after two About opens. The exact draft passed 40 focused tests per display, all seven invariant mutations, and hosted tests and launch. Combined trial `102cea8` passed 78 focused tests on each display. An exact desktop rehearsal switched `46ff4cb` → `193e809` → `46ff4cb` on X11 and native Wayland with spaces, a percent sign and an equals sign in the installed path. About showed the pinned release each time despite edits to the checkout. Quit kept the same two panes and processes, and both releases reopened the same configuration and saved layout bytes, marks and outside-layout record. The guide follow-up `30b7b57` is based on the 1.0 integration draft. It distinguishes this same-schema rollback from restoring an earlier profile, and its backup command copies a symlinked profile into a regular directory and reports the destination only after success. The isolated desktop rerun on X11 and native Wayland preserved both panes and marks, and the backup copy matched the active profile bytes. Two private tag builds produced archive SHA-256 `4faef2527178260cf63452c84d5b757d5d90eaa01e435b0b19819d17e956b9b5` with the guides and tag-pinned release links. The hosted merge tree matched the draft. X11 and native Weston passed 830 tests and seven compatibility cases each, and launch passed. Replay the guide follow-up on the final 1.0 candidate. [Guide follow-up](https://github.com/eaisdevelopment/aterm/pull/144) [Guide CI](https://github.com/eaisdevelopment/aterm/actions/runs/47072459698) [#110](https://github.com/eaisdevelopment/aterm/pull/110), [CI](https://github.com/eaisdevelopment/aterm/actions/runs/47001645669) |
| RSH-05 | Operator interviews on editor handoff and return patterns | RSH-03 | Owner parked for 1.0 on 2026-12-04. Reopen when there is a documented editor handoff or return problem to measure and an observable baseline. |
| REL-07 | 1.0: contract freeze, upgrade and rollback tests, user guide, support policy | ARC-06, REL-04, REL-05 | Published at `b6ab9d1` after signed exact-revision acceptance. See H3.1 through H3.4 and the publication evidence below. [ATerm 1.0.0](https://github.com/eaisdevelopment/aterm/releases/tag/v1.0.0) Compatibility draft `3e22c58` pins the exact 0.3.0 walkthrough candidate `3ba5662` as the schema-3 source. Hosted CI passed 754 tests and six compatibility cases per display, including reopening a newer build's saved data under the older schema-3 build. The schema-4 integration trial `7c41e2a` passed five historical upgrades and rollbacks and a schema-4 restart on X11 and native Wayland. Each case preserved the original tmux session, pane and process. An isolated tag rehearsal confirmed that the matching annotated tag reads the same source and a superseded tag is refused. The combined trial `e92c397` then passed seven compatibility cases on each display. Five older sources, from v0.1.0 through the exact 0.3.0 candidate, upgraded and rolled back through the original migration bytes. The staged H2 schema-4 writer at `79e37f0` and the combined 1.0 writer each saved and reopened the same profile. Both marks, the outside-layout record, the unchanged named layout and both live pane identities survived. A same-build schema-4 restart also passed. The committed worker at `f18415b` repeated both schema-4 cases on X11 and native Weston. Its hosted merge tree matched the draft and ran 754 tests plus six schema-3-target compatibility cases on each display. [Updated CI](https://github.com/eaisdevelopment/aterm/actions/runs/47046891224) The support, user guide and contract draft `23fab57` proposes Ubuntu 24.04 on X11 and native Wayland. The 0.4.0 release pin, exact 1.0 recheck and owner sign-off remain open. [Guide draft](https://github.com/eaisdevelopment/aterm/pull/114), [Compatibility CI #105](https://github.com/eaisdevelopment/aterm/pull/105), [Hosted run](https://github.com/eaisdevelopment/aterm/actions/runs/47036627680) Draft #140 stages 1.0.0 on the exact #139 branch. Head `46ff4cb` keeps the packaged rehearsal's application tree and adds a pull-request-only path for the pinned 0.4 rehearsal. Tag-triggered checks require the historical tags at their pinned commits. Nine source selection cases passed. Both local displays passed the two schema-4 writer and restart cases at the new head. Hosted CI tested an identical tree, passing 830 tests and seven compatibility cases per display, launch and exact-head QA. [Stacked draft #140](https://github.com/eaisdevelopment/aterm/pull/140) [Hosted checks](https://github.com/eaisdevelopment/aterm/actions/runs/47057406758) |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H3.1 | Contract freeze and rollback fixtures | The owner approved the compatibility contract, user guide, and Ubuntu 24.04 X11 and native Wayland support policy. The exact 1.0.0 tag ran seven local compatibility cases per display. Each older schema rollback reattached to its original pane. Both schema-4 releases wrote and reopened the same profile with the same visible and retained panes. The pinned desktop installation launched the tagged export and About showed 1.0.0 on both displays. [Compatibility contract](https://github.com/eaisdevelopment/aterm/blob/v1.0.0/docs/stability.md) · [Tag workflow](https://github.com/eaisdevelopment/aterm/actions/runs/47351057961) |
| H3.2 | Controller split | The controller split shipped in exact 1.0.0 revision `b6ab9d1`. ViewerController owns viewer opening, saving, Save As, file info, conflict handling and dirty confirmation. LayoutsController owns saved-layout actions. The architecture checks enforce public application test boundaries and six full-application test modules. The original 13 invariant checks and all seven seeded mutations were verified. [Controller integration](https://github.com/eaisdevelopment/aterm/pull/140) · [1.0.0 tag tests](https://github.com/eaisdevelopment/aterm/actions/runs/47351057961) |
| H3.3 | Discovery decisions | On 2026-12-04 the owner separately parked RSH-03, RSH-04 and RSH-05 for 1.0. The individual task rows record the evidence needed to reopen each study. D-09(b) supplies the discovery fallback. |
| H3.4 | 1.0 re-audit, release gates and sign-off | The re-audit preserves all 33 original High and Medium IDs and severities. None exceeded the 30-day gate on 2026-12-04. QLT-08 passed 200 forced-exit recovery cycles per display. The owner signed the four walkthrough observations on both displays and approved publishing `b6ab9d1`. The exact tag passed all 148 results. The published notes and five assets were downloaded and verified. The owner separately approved moving `stable` to 1.0.0 and the remote ref was verified. [Re-audit](https://github.com/eaisdevelopment/aterm/blob/v1.0.0/docs/releases/1.0-re-audit.md) · [Published release](https://github.com/eaisdevelopment/aterm/releases/tag/v1.0.0) |

### Releasing the next candidate after a predecessor publishes

Private rehearsal `46ff4cb` passed seven tagged compatibility cases on X11 and
native Weston. The extracted archive kept the same pane and process after GUI
SIGKILL on both displays. Two builds produced SHA-256
`140a70294e5a40bec28a054f4b587ddbf1d190dc49bc40cb5468a6fce04babaa`.
The verifier refused a missing `v0.3.0` or `v0.4.0` tag and refused a simulated
0.4.0 merge with the old commit pin. Updating the pin let both schema-4
writers and the same-build restart pass on both displays. [1.0 integration draft](https://github.com/eaisdevelopment/aterm/pull/140)

1. Fetch the published annotated tags and resolve each to its commit with
   `git rev-parse 'refs/tags/vX.Y.Z^{commit}'`. The 0.4.0 verifier uses the
   published `v0.3.0` commit. The 1.0.0 verifier uses both `v0.3.0` and `v0.4.0`.
2. Update the matching entries in
   [`tests/acceptance/schema_compatibility.py`](https://github.com/eaisdevelopment/aterm/blob/46ff4cb08cf49e80e2fbbc621dc1863c6df3c7db/tests/acceptance/schema_compatibility.py)
   to the published commits before merging the next release. GitHub's merge
   can keep the tested file tree and still assign a different commit to the
   release. The tag-triggered compatibility check requires the published
   commit for each predecessor.
3. After the update, run compatibility on X11 and native Wayland against the
   final candidate and record the source and target commits. Finish the
   candidate's release checklist and owner walkthrough before publishing.

### Joint 0.4 and 1.0 rehearsal

The private `2978bc0` stack combines the reviewed GTK test markers, 1.0
operator guides, and current re-audit. It uses `0fe9e23` as the rehearsed
0.4 predecessor. The integration carries the markers through the controller
split and keeps the retired test modules out of 1.0. The first Wayland
suite timed out while setting the Files fixture's initial scroll position.
The corrected fixture still caught the seeded numeric-offset regression.

On the corrected stack, X11 and native Weston each passed 832 tests and seven
tagged compatibility cases. Headless passed 533 with 299 skips. All seven
invariant mutations were detected. The private 0.4 and 1.0 archives each
reproduced byte-for-byte and kept the same pane and process after GUI SIGKILL
on both displays. The 1.0 archive checksum is
`a987a18fc3ac0bcae39ed096743ba7c3b1547307df9164862f81f28a36e03430`.
A Git bundle restored the complete rehearsal into an empty repository.
The STB-15 test-only follow-up from [#138](https://github.com/eaisdevelopment/aterm/pull/138)
is incorporated in the successor rehearsals, 0.4.0 `a5d335a` and 1.0.0
`f06dfef`. The previous 1.0 test failed on a real user bus when it used the
unscoped server's pane PID. The corrected tests checked the exact server PID
with the real manager and with the fallback. Each version passed 23 X11 and
25 native Wayland checks with the real systemd manager. A disposable GUI
scope stopped and restarted without changing either live pane, its process,
or the profile bytes. All twelve generated scopes were inactive after cleanup.
The full suites passed 811 tests per display on 0.4.0 and 832 per display on
1.0.0. Tagged compatibility passed six and seven cases per display
respectively. Both archives were byte-identical over two builds and reopened
the same pane after GUI SIGKILL. The updated bundle restored both rehearsal
branches into an empty repository.

Draft #139 was based on the pinned 0.3.0 candidate and initially pointed
to the exact 0.4.0 scope rehearsal. Draft #140 is stacked on #139. Its
documentation follow-up `4183627` distinguishes the 64-character persisted
terminal ID from the 94-character discovery suffix and shows how to clone
the Git checkout needed for a pinned desktop install. The 1.0 application
tree matches the rehearsal. The schema boundary checks passed for visible
and outside-layout records. The documented clone and installer worked
against a private tag, and its checksummed archive included all three
guides linked from the packaged release notes.
[0.4.0 scope rehearsal checks](https://github.com/eaisdevelopment/aterm/actions/runs/47084634128)
[1.0.0 guide follow-up checks](https://github.com/eaisdevelopment/aterm/actions/runs/47086877227)

### Hosted tag workflow on the 0.4.0 and 1.0 drafts

The private GitHub tag rehearsal used `a5d335a` for 0.4.0 and `4183627`
for 1.0.0, with the pinned predecessor tags. On X11 and native Wayland,
0.4.0 passed 811 tests and six compatibility cases per display. The 1.0
draft passed 832 tests and seven cases per display. Each launch job
reattached to the same pane and process after GUI SIGKILL. Both runs
caught all seven invariant mutations. The Actions artifacts and private
draft assets matched the local archives and checksums byte for byte.
The draft notes matched the locally extracted changelog sections.

GitHub's workflow-specific endpoint returned HTTP 404 during the first
workflow registration. REL-05 follow-up #145 queries repository runs for
the exact tag, commit, event and workflow path. It waited through empty
and unrelated results in the local release simulation. The same query
found both real private tag runs and returned no match for a wrong
commit. [Release workflow follow-up](https://github.com/eaisdevelopment/aterm/pull/145)

The reviewed follow-up is now in both drafts. The 0.4.0 head is `1e64b0b`;
the 1.0 head `aa40a9a` pins that exact 0.4.0 commit for schema-4
compatibility. The application files match the earlier hosted rehearsals.
Both exact revisions produced source archives with valid checksums.
Private tag-mode compatibility passed six cases on each display for
0.4.0 and seven for 1.0, including schema-4 writes in both directions
and reattachment to the original panes.
The official releases still require the published predecessor pins and
their own acceptance and owner sign-offs.
[0.4.0 draft](https://github.com/eaisdevelopment/aterm/pull/139)
[0.4.0 hosted checks](https://github.com/eaisdevelopment/aterm/actions/runs/47089439276)
[1.0.0 draft](https://github.com/eaisdevelopment/aterm/pull/140)
[1.0.0 hosted checks](https://github.com/eaisdevelopment/aterm/actions/runs/47089439520)

### H2 and H3 drafts after the 0.3.0 navigator fix

Both drafts now contain the focus correction tested for REL-03. The 0.4.0 draft pins schema 3 to `6c28a64`. Its pull request checks can use that candidate before publication. The tag-triggered checks reject an absent or mismatched `v0.3.0`. The stacked 1.0 draft uses `c534c27` for the schema-4 rehearsal. Its tag-triggered checks require both matching predecessor tags. Private clones confirmed rejection of missing and wrong tags and acceptance of the correct annotated tags. The official 0.4.0 merge still needs to be pinned before the 1.0 tag.

| Draft | Exact draft head | Hosted verification |
| --- | --- | --- |
| [0.4.0 #139](https://github.com/eaisdevelopment/aterm/pull/139) | `c534c27` | 813 tests and six compatibility cases on X11 and native Weston, plus launch and exact-head QA. The isolated application passed 131 ownership and mark checks on X11 and 140 on native Wayland. Recovery returned to the original panes and viewing or jumping left marks in place. [Hosted checks](https://github.com/eaisdevelopment/aterm/actions/runs/47101487087) |
| [1.0.0 #140](https://github.com/eaisdevelopment/aterm/pull/140) | `254c7a4` | 834 tests and seven compatibility cases on each display, plus launch and exact-head QA. Both schema-4 versions reopened the profile after saving and retained the same visible and outside-layout panes. The first integration run caught direct calls to private GTK application handlers in two tests. The corrected tests exercise the connected signals or navigator methods and the interface guard passes. [Hosted checks](https://github.com/eaisdevelopment/aterm/actions/runs/47101552096) |

### Full technical acceptance on the refreshed 0.4.0 draft

Draft `c534c27` passed 130 of 138 results on X11 and native Wayland.
This includes the inherited A–F rows, live application and agent keys,
the Activity Dashboard, and all 20 results for specs 007 and 010. The
first Wayland run missed one Claude F10 delivery and the scrollback entry
check. Both passed in isolated reruns on the same application revision.
Six compatibility cases per display passed with the strict tag checks
using a private annotated 0.3.0 tag at `6c28a64`. Eight owner observations
remain for the official candidate.

The private release archive built twice with SHA-256
`d95be9c0ef50811da713535cbe0f130a233a619537c84908962865cfec7b7d8a`. The installed desktop entry opened 0.4.0 and the extracted
application reattached to the original pane after GUI SIGKILL on both displays.

Orca 46.1 passed eight control-specific utterance checks and 23 technical
checks on each display, including keyboard Reattach to the original
pane. Native GTK Wayland ran in nested GNOME. Orca uses a per-user
process check, so running the two private probes simultaneously stopped
both before speech initialization. The verified runs were sequential
and used private Speech Dispatcher with ALSA null output. Audible playback,
full keyboard-only operator acceptance and the separate D-08 decision
for G-04 remain open.

### Terminal switcher on the 0.4.0 draft

The integration head `7077aa4` has the same tree as the tested switcher
head `c847ae6`. On X11 and native Wayland, the live GTK keyboard driver
selected all 60 targets using two non-text keys each. Escape restored the
previous focused widget in all 60 checks on each display. The D8 checks
confirmed exact Ctrl+P passthrough and no PTY input from opening or
closing the dialog. Hosted X11, launch and native Wayland passed. The first
Wayland run timed out in a file-viewer test in files unchanged by the
switcher. The rerun passed at the same head. [Switcher PR](https://github.com/eaisdevelopment/aterm/pull/147)
[Hosted checks](https://github.com/eaisdevelopment/aterm/actions/runs/47311336789)

On the 0.4.0 integration draft, all eight refreshed local preflight
groups passed on each display. They covered recovery, manual marks,
keyboard controls, viewer reload, startup, the Activity Dashboard,
accessible controls and six configuration cases. The mark run was
repeated after restoring its missing fixture. Live Claude and Codex
received and answered their own prompts on both displays. All seven
invariant mutations were caught. The private archive reproduced
byte-for-byte and reopened the same pane after GUI SIGKILL on both
displays. The four comprehension scenarios have screenshots and
technical observations for each display. Owner sign-off follows the
official candidate run. [0.4.0 draft checks](https://github.com/eaisdevelopment/aterm/actions/runs/47312198135)

### 0.4.0 release candidate and 1.0 contract follow-up

The integration reached `main` in #139. The release verifier now requires
148 exact-revision results, including all five spec 008 rows on both
displays. The isolated Wayland screenshot exposed shortened State labels
at the default switcher width. The correction verified complete Attached
and Detached labels on both displays. Release candidate
`043f83ee1b61db05b8abb528f63acce640ea10ac` passed all 138 technical
results with no failures or stale entries. The four comprehension
observations on each display and the linked spec 008 row received owner
sign-off. The signed release gate verified all 148 results. [Release gate #148](https://github.com/eaisdevelopment/aterm/pull/148)
[State label correction #149](https://github.com/eaisdevelopment/aterm/pull/149)
[Exact candidate CI](https://github.com/eaisdevelopment/aterm/actions/runs/47316873486)

GitHub published the approved tag on 4 December 2026 at 13:02:26 UTC.
The archive downloaded from GitHub matched the isolated tag build byte
for byte. The archive SHA-256 is
`faed5d66160ffc587009b06ba57b9d7bff0af08f43f6f44619d7584dcb329595`.
The attached status report, acceptance matrix, checklist, checksum and
source archive were independently downloaded and verified.
[Published release](https://github.com/eaisdevelopment/aterm/releases/tag/v0.4.0)
[Tag workflow](https://github.com/eaisdevelopment/aterm/actions/runs/47339448184)

The 1.0 draft now pins the published 0.4.0 release in `6c4527b`. The
review passed seven compatibility cases per display. Both releases saved
the same schema-4 profile and retained the original visible and
outside-layout panes. The verifier rejected missing and mismatched 0.4.0
tags in a private clone. The final 1.0 candidate still needs its own
release gate. [Compatibility review](https://github.com/eaisdevelopment/aterm/pull/151)

The 1.0 draft `57ad655` includes both corrections. Its user guide and
stability contract document Ctrl+Shift+P, plain Ctrl+P, and the keyboard
focus behavior. The re-audit records the D-05(1) resolution. The
compatibility check still pins the 0.4.0 rehearsal until the official tag
is published. [1.0 draft](https://github.com/eaisdevelopment/aterm/pull/140)
[Hosted checks](https://github.com/eaisdevelopment/aterm/actions/runs/47316986190)

The private 1.0 rehearsal `7b3e0d2` pins the exact 0.4.0 release candidate
`043f83ee`. Seven compatibility cases passed on each display, including
writes by both schema-4 versions and return to the same panes. Missing and
mismatched predecessor tags were rejected. The rehearsal matrix has 138
verified technical rows, zero failed or stale rows and ten owner-dependent
rows. It includes the twenty spec 007 and 010 results and all technical
spec 008 results. Two archives matched byte-for-byte, the extracted GUI
reattached after SIGKILL and the pinned desktop launcher showed 1.0.0 on
both displays. STB-16 still reproduced when the private socket changed to
an empty one. Returning to the original socket recovered the original
pane and profile. Record the D-14(b) disposition and repeat the required
gates at the official 1.0 candidate after publishing 0.4.0.

The re-audit update merged into the 1.0 draft at `04dc11a`. It preserves all
33 original High and Medium IDs and severities, references the current
predecessor rehearsal, and leaves the unresolved owner dispositions open.
X11, native Wayland and launch CI passed at that draft revision. The
`7b3e0d2` live checks verified incremental appends to a 15 MiB file
(PRF-04), aligned gutter numbers in a 12,001-line file (PRF-06), and
restoration of Files pane expansion, selection and scroll position
(UX-15) on both displays. The remaining contract and release checks use
the final revision pinned to the published 0.4.0 tag.
[Re-audit update](https://github.com/eaisdevelopment/aterm/pull/150)
[Exact 1.0 draft CI](https://github.com/eaisdevelopment/aterm/actions/runs/47322275563)

### Switcher controller rehearsal

The 1.0 draft `6ee55de` carries the switcher through the controller
split and pins the updated 0.4.0 draft as its rehearsal predecessor.
The live driver passed all 60 selections and all 60 Escape focus
restorations per display. Seven configuration cases passed per display,
including writes by both schema-4 versions. The official 0.4.0 tag still
has to be pinned before the 1.0 release. [1.0 draft checks](https://github.com/eaisdevelopment/aterm/actions/runs/47313109373)

### QLT-08 and packaging on the refreshed 1.0 draft

On `254c7a4`, private X11 and native Weston each completed 200 forced
recovery cycles, with 50 at each creation checkpoint. Both runs preserved
all records, edits, ownership and pane targets through a failed layout write
and a stopped tmux server. The first Wayland harness stopped before the first
cycle because it lacked a keyboard seat. The verified run used the Weston
test seat. The earlier hosted run at `aa40a9a` verifies the workflow and
artifact upload.

Two builds from a tag in a private clone produced the same archive with
SHA-256 `4f355efb13ba40a6598db10f94bd7ffd42d035e363c3468686a1f4eec8ac9fd5`. The extracted app reattached to the original pane
after GUI SIGKILL on each display. The pinned desktop entry launched 1.0.0
from a path containing spaces and a percent sign, even after changing the
installer checkout. The invariant guards caught all seven seeded mutations
in a separate archive copy.

### Guide and support instructions in the 1.0 integration draft

Draft `ae4d3bf` incorporates the restart, keyboard focus and tmux socket
instructions from the guide review. Only the user guide and troubleshooting
pages changed since `254c7a4`. Two archives built from the same private tag
had SHA-256 `d4760922b1b7d610b1ab54810a2adfce323f24e45b0b6d58e9daecd5b5b746af`.
All 17 relative links and anchors in the packaged documentation resolved.
On X11 and native Wayland, the pinned desktop entry installed the exact
guide, opened 1.0.0 from a path containing spaces and a percent sign, and
used the tagged export after the checkout launcher was changed. The
extracted archive reopened the same tmux server, pane and process after a
forced GUI exit. Hosted CI tested an identical tree and passed 834 tests on
each display and the launch job. Exact-head QA passed for the draft.
[Integration PR](https://github.com/eaisdevelopment/aterm/pull/140)
[Hosted checks](https://github.com/eaisdevelopment/aterm/actions/runs/47132100928)

### Full technical acceptance on the refreshed 1.0 draft

Draft `254c7a4` passed 130 of 138 results across X11 and native Wayland.
The rerun covers the inherited A–F rows, real input through VTE, Claude and
Codex, scrollback, the Activity Dashboard and the 20 results for specs 007
and 010. Each display passed seven compatibility cases in the private clone
with annotated predecessor tags at `6c28a64` and `c534c27`. Both schema-4
writers reopened the saved profile with the original visible and retained
tmux panes. The release verifier requires the eight owner comprehension
observations. The official 1.0 candidate will need its own exact-revision run
after the 0.4.0 tag is published and pinned.

### H3.4 re-audit on the refreshed 1.0 draft

The re-audit maps all 33 high and medium Claude findings, five earlier
verified defects and four Codex reproductions. The exact `254c7a4` draft
passed 316 targeted tests, six live audit probes and eight Orca utterance
checks on each display. The real systemd user manager confirmed that
stopping the private caller preserved ATerm's dedicated server and pane.
The socket mismatch reproduced the Ended state on both displays, with
unchanged configuration bytes and successful same-pane reattachment when
the original socket was restored. D-14(b) and the release review still
require their recorded dispositions. [Re-audit draft](https://github.com/eaisdevelopment/aterm/pull/133)

### QLT-09 repeat on the updated drafts

The daily-use fixture sent 24 different keys to the intended terminals in
each run with 12 streaming panes. The exact 0.3.0 candidate `6c28a64` kept
every pane through both layout routes on X11 and native Wayland. Save
Current Layout and Load let ATerm restore all 12 tabs. Load Without Saving
kept the processes running and left six associations outside the only saved
layout. The upgrade guide records how to keep a layout that still lists them.
The 0.4.0 draft `c534c27` retained all six omitted records, reattached each
one to its original pane through Show Here, and routed one distinct key to
each recovered terminal on both displays.

An additional keyboard-only run on `c534c27` opened and closed Recover
Terminals through View without input reaching the terminal. On both
displays it also expanded the project group, entered the terminal,
detached through tmux and used Tab and Return to reattach to the original
pane and process. With the terminal focused, Tab, Shift+Tab, Ctrl+Tab,
Ctrl+Shift+Tab, F10, F6 and Alt+V all reached the terminal program and
left focus there. The newer switcher run verified keyboard-only jumps across
projects on both displays. The official G-03 observation remains open.

### Published ATerm 1.0.0

Published on 2026-12-04 at 14:12:43 UTC. The annotated tag resolves to
`b6ab9d17711b4870f40b42bfc5917b231e114e01`. The release notes and all five
release assets matched the verified originals. Two independent archive
builds matched byte for byte. Extracted-archive runs reattached to the same
server, pane and process after GUI SIGKILL on both displays.

The two initial native Wayland acceptance failures passed on separate
reruns of the unchanged application. The resize fixture used a smaller
window and measured the resulting PTY resize. The viewer append check
passed in a fresh private display. The supplemental Orca check heard
all eight expected items on X11 and seven on native Wayland, where the
initial window announcement was missed. Both displays announced
Detached and Reattach and reattached to the same pane.

Source archive SHA-256
`27dae32dea53bd606f3aaa43eabe722eb18d2d719800aba32c9e3db80977f47f`.
[Published release](https://github.com/eaisdevelopment/aterm/releases/tag/v1.0.0)
[Signed acceptance report](https://github.com/eaisdevelopment/aterm/releases/download/v1.0.0/acceptance-report.md)
[Tag workflow](https://github.com/eaisdevelopment/aterm/actions/runs/47351057961)

## Roadmap proposal IDs

The task rows contain the dependencies and acceptance evidence. These
proposal IDs lead to the corresponding tasks and recorded decisions.

| Proposal | Task or contract | Disposition |
| --- | --- | --- |
| FP-01 | FEAT-02, spec 008 | D-05(1) approved and integrated into the exact 0.4.0 candidate. Owner release observations pending. |
| FP-02 | FEAT-01, D8 | D-05(2) approved the chord policy. D-06(a) approved the history exception. |
| FP-03 | FEAT-08, spec 007 | D-04(b) approved persistent manual marks. Integrated into the exact 0.4.0 candidate. |
| FP-04 | FEAT-07, spec 007 | D-04(a) deferred the Bell source and Bell-based jump-to-next. |
| FP-06 | FEAT-03, spec 009 | D-06(a) approved the keyboard and wheel history routes. Shipped in 0.3.0. |
| FP-07 | DOC-50, spec 010 | D-07(b) approved ownership and recovery. Integrated into the exact 0.4.0 candidate. |
| FP-08 | FEAT-04, spec 011 | D-10 remains open. Await a dated lost-place example or owner disposition. |
| FP-09 | FEAT-10, spec 012 | D-11(b) awaits separate dispositions for confirmed Ended cleanup and fresh terminal creation. |
| FP-10 | FEAT-16, spec 005 | D-11(a) awaits evidence or owner disposition for grid maximisation. |
| FP-11 | FEAT-21, spec 013 | D-11(c) awaits evidence or owner disposition for Copy diagnostics. |
| FP-12 | FEAT-50, spec 006 | D-11(d) awaits evidence or owner disposition for opening a project folder. |
| FP-13 | FEAT-05, spec 006 | D-11(e) awaits evidence or owner disposition for the terminal-tab menu and Detach. |
| FP-15 | UX-11, clipboard contract | The owner parked D-12(a) for 1.0. Reopen after a dated accidental interrupt. |

## Owner decisions

| Decision | Recorded state or next action |
| --- | --- |
| D-01 | (a), (b) and (c) decided 2026-11-30 (owner answers first_release and rollback). (d) The owner accepted the missing historical 0.2.1 checkpoint approval as an exception on 2026-12-04. Owner separately approved the 0.2.2 stable checkpoint on 2026-12-02. Publication of 0.3.0 was approved on 2026-12-04. The owner separately approved moving stable to 0.3.0 on 2026-12-04, and the remote ref was verified. The owner approved publishing 0.4.0 and separately moving stable to it on 2026-12-04. The remote checkpoint and release tag both resolve to `043f83ee`. The owner approved the exact 1.0.0 walkthrough and publication on 2026-12-04, then separately approved moving `stable` to 1.0.0. The remote checkpoint resolves to the published tag commit. |
| D-02 | Decided 2026-11-30; ships copy-only in 0.2.1 (UX-50). |
| D-03 | Decided 2026-11-30; ships in 0.2.1 (STB-10). Two sub-questions (unknown-liveness presentation; gate scoring of Load Without Saving) open for the owner before the 0.2.1 release run. |
| D-04 | Owner decision, 2026-12-02. (a) Defer Bell badges and BEL-based jump-to-next until a daily-use trial shows they help. (b) Approve manual Marked flags and jump-to-next for 0.4.0. Viewing leaves the mark in place until the operator clears it. (c) Desktop alerts remain deferred until the Bell source ships. (d) The owner approved opt-in text-recency and Enter timing under spec 015 on 2026-12-02. [BEL evidence](../../tests/acceptance/rsh02-bel.md) |
| D-05 | (2) decided 2026-11-30. The owner confirmed (1) on 2026-12-04 and delegated the release assignment. Spec 008 and Ctrl+Shift+P are integrated into the 0.4.0 draft. D8 verified on X11 and native Wayland that the shortcut opens the switcher with zero PTY bytes and plain Ctrl+P still delivers one `0x10` byte. [#147](https://github.com/eaisdevelopment/aterm/pull/147) |
| D-06 | (a) Approved 2026-11-30. [Spec 009](../../specs/009-tmux-history/spec.md) covers the H1 keyboard and wheel routes after the RSH-01 result. [Constitution II](../../.specify/memory/constitution.md#ii-tmux-owns-terminal-lifetime-the-gui-only-attaches) uses the next minor version, 2.4.0. [MVP §5.3](../specification/ATerm_MVP_Specification.md#53-interactive-behaviour) covers bounded tmux history. (b) Ctrl+B remains the prefix under the existing parked decision. |
| D-07 | (a) The owner approved keeping outside-layout records on 2026-11-30. (b) The owner approved spec 010 for 0.4.0 on 2026-12-02, including the recovery surface under constitution principle I, the spec 002 FR-4 amendment, the schema version bump and the limit of 256 outside-layout records. [Spec 010](../../specs/010-terminal-ownership/spec.md) |
| D-08(a) | The four comprehension checks were decided 2026-11-30 and remain release-blocking. G-01 routed all 24 keys in the 12-pane fixture. G-02 verified both layout routes. G-03 verified keyboard-only switching, input and return to the original pane on both displays at `043f83ee`. G-04 awaits complete operator evidence. Adding any of these proposed rows to a release gate still requires its own owner decision. [#108](https://github.com/eaisdevelopment/aterm/pull/108) |
| D-08(b) | The proposed exact-candidate platform evidence requirement awaits the owner. Exact 0.3.0 `3ba5662` passed the OSC 52 and mouse-reporting clipboard checks, eight focused clipboard and file-watch tests per display, and mapped-window reattachment to the same pane after GUI SIGKILL. The revised probe `7ee42e6` passed 66 checks on X11 and 80 on native Wayland. The initial Wayland `htop` timeout traced to its first frame arriving at 21.5 seconds in both tmux and VTE. A synchronous test poll on X11 also delayed the wheel callback beyond the application's 750 ms expiry. Moving the test poll off the GTK thread restored the same-pane return to live output with zero foreground input. That rehearsal had 110 technical results. The later signed gate for released `6c28a64` included the eight owner observations. [Platform proposal and probe](https://github.com/eaisdevelopment/aterm/pull/109) |
| D-09 | (a), (b) and (c) decided 2026-11-30. On 2026-12-04 the owner approved (d). The owner holds product and release approval. Codex handles engineering acceptance and native Wayland QA. Reopened research uses the owner’s daily-use evidence unless the owner names outside operators. |
| D-10 | Spec 011 is proposed for 0.4.0. Owner decision requested on 2026-12-03. [#129](https://github.com/eaisdevelopment/aterm/pull/129) |
| D-11 | Decide each proposal separately. The (a), (d) and (e) recommendations above await dated operator evidence. Spec 012 for (b) has two parts and awaits a dated count of Ended tabs closed manually after reboot. Spec 013 for (c) has a dated engineering reproduction and awaits a recovery report from use. Spec 014 for (f) is ready for review and cites the dated owner request for drag reordering. [Spec 012](https://github.com/eaisdevelopment/aterm/pull/130), [spec 013](https://github.com/eaisdevelopment/aterm/pull/141), [spec 014](https://github.com/eaisdevelopment/aterm/pull/111) |
| D-12 | On 2026-12-04 the owner parked (a) and (b) separately for 1.0. Reopen (a) after a dated accidental interrupt and (b) after a dated failed interrupt with a scrolled-away selection. RSH-01 supplied the image-paste evidence for (c). |
| D-13 | (a) decided 2026-11-30. Under (b) on 2026-12-04 the owner parked COMP-01 for 1.0. Reopen BL-D4 after the Open Project Folder workflow has its own decision and evidence. |
| D-14 | (a1), (a2) and (c) before the 0.2.2 tag; (b) by the March 2027 backstop Evidence for (b) now reproduces the false Ended state on X11 and native Wayland. The owner parked the proposed last-verified socket field and warning under D-14(b) for 1.0 on 2026-12-04. |
| ARC-05 | Owner approval on 2026-12-02. Config and saved layout writes replace the named file entry. The viewer follows the target of a link the operator explicitly opens or chooses for Save As. This supersedes the roadmap's shared symlink resolver for persistence. |

## Follow-on workflow work

After the ATerm 1.0 delivery goal, integrate [JevMCP](https://github.com/eaisdevelopment/jevmcp) into the PDLC and SDLC runbooks. Set project scope and adopt it in task review, spec drift, code audit and CI triage.

After the ATerm 1.0 delivery goal, investigate the reported loss of **Terminal 2** in **Backstaff**. Determine when the terminal disappeared, whether its tmux session survived, and what affected its ATerm association. The owner reported the loss on 2026-12-03. The cause has yet to be verified.
