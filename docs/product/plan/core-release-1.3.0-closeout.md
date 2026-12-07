# Core 1.3.0 closeout — prepared, not published

Updated **7 December 2026**, including the completed 15:40 UTC usage receipt.
The public-inventory read time is recorded below. This is source-independent
closeout documentation after the frozen product candidate; it does not create a new
candidate, alter the prepared acceptance assets or perform a public change.
The owner approved core UI computer-use checks. Provider/agent monitoring
remains separate and deferred; no account, sign-in, credentials or live-agent
setup is requested as a dependency of this core release.

## Exact candidate and established QA

- Frozen product: `7efbc4da7c89c6645c6f8db635a7ade2e3b80ebf`, version `1.3.0`,
  configuration schema 4. This closeout documentation is not a replacement SHA.
- Source archive:
  `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/release-assets-7efbc4d/aterm-1.3.0.tar.gz`.
- Archive SHA-256:
  `24374adf7bbec3465ed5dede1899acdc6c5722f409df8bd0a1df9c3fc1456a0b`.
- Prepared report, JSON, checklist and checksums:
  `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/release-assets-7efbc4d/acceptance-report.md`,
  `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/release-assets-7efbc4d/acceptance.json`,
  `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/release-assets-7efbc4d/release-checklist.md`, and
  `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/release-assets-7efbc4d/SHA256SUMS`.

| Established exact-source evidence | Result and boundary |
| --- | --- |
| Full X11 and native Wayland regression | 1,540 tests per backend; zero skips/failures/errors. Nine schema cases and seven caught mutations per backend with restored source, session reconnect, lint and separately identified mapped/normal-launch checks. |
| Full integrated replay | 35 completed jobs per backend; the two authenticated-agent jobs are explicitly Not run. Completed local CLI/TUI/key cases are not an empirical authenticated-agent claim. |
| Installed TEL and same-pane lifecycle | Actual Unix consumer, authorization, freshness/offline/reconnect/restart, zero foreground input; four reached durable installer faults and safe retries. Sixteen installed phases cover both displays and 1.2.0/1.0.0 baselines. GUI restarts reconnect new clients to the same live pane/process. |
| Sustained TEL and BACKSTAFF | Two actual 300-second idle/48-session measurements, finite resource bounds and separate bounded runner success/failure/deadline cleanup with the parent sentinel preserved. No host OOM recreation. |
| Retained process/installed conditions | Twelve actual process-comparison cases against pinned 1.0.0 remain process-only support. Later validated native close and combined installed/new-row/restart/1.0 rollback receipts close 016/SC-005 and SC-006 on both displays. No promotion from component labels alone. |
| Archive/source review | All 495 tracked blobs, exact version/SHA marker, 0644/0755 modes, schema/checksum and provider exclusion independently checked. |
| Current strict catalogue | **156 Pass / 16 Not run / 0 Fail / 0 stale** across 172 row/display pairs. The strict retained gate still exits **1**. `release_ready` and `published` remain false. |

The combined native/installed proof is
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/final-conditions-7efbc4d-5/validation.json`, with its actual controller
result at `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/final-conditions-7efbc4d-5/result.json`.
Earlier failed attempts remain preserved. Final process/GUI claims do not
relabel those attempts or identify an unproven product root cause.

## Completed owner-directed computer-use UI checks

The owner already authorized computer use and directed it to replace the manual
UI handback. **The core UI observation work is complete; no UI tester is blocking
it and the owner is not being asked to repeat the checks.** The separate result is
**10 functional computer-use Pass / 0 Fail**: C-01–C-04 and the six-project/
24-terminal find-and-resume observation on X11 and native Wayland. Assessment:
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/computer-use-7efbc4d-1/computer-use-assessment.json`.

The first eight observations use Puppeteer/noVNC RFB keyboard/pointer input into
the actual installed app. Their screenshots and original pane identities are in
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/computer-use-7efbc4d-1/computer-use-observations.json` and
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/computer-use-7efbc4d-1/same-pane-identities-after-ui.json`.
Corrected focus/hover preconditions and earlier failed setup observations remain
recorded rather than being relabelled as product repairs.

Completed usage evidence:
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/computer-use-7efbc4d-1/usage-observations.json` and
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/computer-use-7efbc4d-1/usage-pane-identities-after-ui.json`.
There are three timed trials per backend, **six trials total**, in six
similar-named projects and 24 terminals per backend:

| Actual action and observed destination | X11 wall time | Native Wayland wall time |
| --- | --- | --- |
| Select Team Two / Service API / team3 / Task 10 and resume with `j` | 44.370 s | 22.405 s |
| Filter Team One / team1 / Task 11, press Escape, then type `k`; original Task 10 shows `jk` | 6.480 s | 7.261 s |
| Activate Team One / Service API / team1 / Task 11 and resume with `l` | 6.946 s | 7.190 s |

Group, folder suffix and terminal were visually checked before/after. Zero
wrong-target activations were observed in those trials and **all 48 original
pane/process identities were preserved**. Timings include remote browser,
screenshots, assessor/tool latency and initial menu discovery; they are not a
performance threshold or a human-study statistic. The initial incorrect Ctrl+P
assumption is retained; subsequent trials used the visible View → Go to Terminal
route. Independent final review checked the frames, all 56 recorded file hashes
and UTC/elapsed timing agreement within ±2 ms. This documentation update also
found all 56 hashes matching and six timing differences below 0.5 ms.

The assessor had read the criteria; actual human participants number **0**, the
uncoached-human-trial flag is false and owner signature is null. These are the
completed, explicitly owner-directed computer-use checks, not invented human
answers or a signature. Publication remains unauthorized by these receipts.

The **original strict catalogue remains unchanged at 156 Pass / 16 Not run**.
C-01, C-02, C-03, C-04, 008/SC-005, B4, D8 and 008/SC-002 remain Not run on each
backend in that retained catalogue; its original uncoached-human/agent criteria
have not been falsely promoted by the separate computer-use assessment. Those
historical statuses do not make the completed core UI observation pending again.
The owner's core-only monitoring deferral requests no agent setup. Scope record:
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/owner-agent-monitoring-deferral-2026-12-07.json`.

Root recorded removal and verified absence of both scenario containers and their
private networks. Preserved cleanup receipts:
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/human-preview-7efbc4d-3/result.json` and
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/usage-preview-7efbc4d-1/result.json`.
The unrelated owner preview with CID prefix `ec18f` was retained. No live cleanup
or container query was performed for this documentation update.

## Fresh read-only public inventory

GET-only GitHub API reads completed **2026-12-07 15:38:15 UTC**. Full evidence:
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/core-closeout-github-complete-20261207T153815Z.json`, SHA-256
`497e0abec99d01f0e196d1ec6071a8ed8bb3e9b68101a4b0743c247d8d815eb6`.
The initial GET snapshot is retained at
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/core-closeout-github-20261207T153736Z.json`.

| Public item | Fresh observation / change from saved inventory |
| --- | --- |
| Open PRs | **45**, identical numbers and all 45 full head SHAs; zero added/removed/changed heads compared with `core-prs-5adae68-2026-12-07.json`. |
| Open issues | **0**; PRs excluded from the issue count. BL-D23 is a documentation backlog addition, not a newly filed issue. |
| Remote main | Unchanged `7afdd9745e10dc152cf2d77f07c33cbe4b8f68be`. |
| Remote stable | Unchanged **tag** `refs/tags/stable` → `b6ab9d17711b4870f40b42bfc5917b231e114e01`. An initial `heads/stable` query returned 404; the successful tag query is retained rather than pretending a stable branch exists. |
| Published v1.2.0 | Annotated tag object `201fc84df743b49ee52313bfb115a5cdc441bfb7` resolves to `0c25ee9b20a51b90a9846e04091edb89e7cfd514`. It remains latest, non-draft/non-prerelease, with the same five asset names/sizes. |
| Repository About | Still `Agentic Terminal Manager`; homepage unset; default branch main. Proposed public text has not been posted. |

The read queried public metadata only with `gh api --method GET`; it posted
no comments, created/closed no issue/PR, and changed no release, tag, branch,
About text or asset. Public release links:
[latest observed v1.2.0](https://github.com/eaisdevelopment/aterm/releases/tag/v1.2.0)
and [repository](https://github.com/eaisdevelopment/aterm).

## Backlog and PR disposition preservation

The complete [historical execution/backlog register](1.3.0-execution-and-backlog.md)
retains **all 40 historical IDs**, each with owner and next action/regression:
BL-A1–A4, BL-D1–D22, BL-K1–K2, BL-P1–P5, BL-R1–R6 and BL-X1. Their owners
remain Codex 14 / DeepSeek 13 / Claude 13. No state is changed by this closeout.

| Historical disposition | IDs / retained action |
| --- | --- |
| Parked (11) | A1, A2; D1, D2, D4, D9, D10; K1, K2; P4, P5. Reopen only on the recorded incident/usage/ownership/key-policy evidence; no implementation approval added. |
| Shipped or bounded shipped component (15) | A3, A4; D3, D7, D11, D12, D13, D15, D16, D17, D20, D21, D22; P1, P2. Preserve their named regression evidence. D7 is a Debian pilot, not public distribution; D12 ships viewer wrap while terminal wrap stays parked. |
| Closed (2) | D5 and P3 retain their recorded reasons and reopen conditions; closed is not a new implementation assignment. |
| Evidence needed (2) | D6 font/zoom and D8 project folder need their dated decision evidence, not implementation under this release. |
| Deferred (3) | D14 full Supervisor panel, D18 host resource view, D19 automatic prompts. Independent approved TEL is narrower and does not deliver these panels/prompts. |
| Rejected (6) / superseded (1) | R1–R6 remain rejected; X1 remains superseded by spec 010. Preserve the approved current workflows. |

Only the requested documentation commit
`2928c968e81121ced832e54eb1995f91686e0961` was cherry-picked into this closeout
branch (as `507fcc9c86ae03b3b60aee6b183e405a457ffadb`). It adds **BL-D23** to
[backlog.md](../backlog.md#bl-d23--create-folders-and-empty-files-from-the-files-tree)
and the [follow-up ledger](../backlog-followup-ledger.md). The total is now
**41 distinct backlog items: 40 historical + 1 new**. BL-D23's implementation
owner is unassigned; Codex records scope. It requests folder context-menu
**Add new folder** / **Add new file**, with a zero-byte new file. Draft/schedule
future work, preserving collisions/failures, existing files and sessions.
No release is assigned and it adds no frozen-candidate acceptance requirement.

The complete [45-PR register](1.3.0-pr-reconciliation.md) and prepared proposal
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-pr-closeout-proposal-2026-12-07.json`
retain every owner, exact head, disposition and next action. Fresh reads match
them; owner counts remain **15 Codex / 15 DeepSeek / 15 Claude**:

- **34 integrated/shipped**: preserve the listed regressions and the prepared
  closure text; closure is proposed only, after the owner's decision.
- **Six owner-decision proposals**: #108 D-08(a) extra acceptance, #109 D-08(b)
  platform gates, #111 D-11(f) navigator drag, #129 D-10 selection restore,
  #130 D-11(a) Ended actions, #141 D-11(e) diagnostics. They remain unapproved.
- **Three parked**: #27, #95, #133 retain their exact test/audit scope and
  recorded comparison/documentation next actions.
- **One historical documentation**: #2 retains its archival correction; it
  does not restore an obsolete staffing/merge instruction.
- **One superseded**: #49 retains current coverage and its recorded file-split
  disposition. No old implementation is revived.

## Decisions still pending

The exact source and six public assets are prepared for review, not published.
The canonical asset/checklist/plan updates remain owned by release integration;
this documentation has not changed them. The authorized computer-use core UI
work is complete. Retain the original catalogue statuses and separately recorded
method honestly; do not invent signatures, ask the owner to repeat UI testing,
or request deferred agent credentials.

Publication/A7 is an owner decision after concrete candidate/results review.
Public `.deb` distribution, moving `stable`, PR closures, About text and release
page edits each retain their separate authorization/verification. None has
been performed by the fresh reads, the BL-D23 entry or this closeout document.
