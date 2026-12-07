# Core 1.3.0 closeout — prepared, not published

Snapshot: **7 December 2026, 15:38 UTC**. This is source-independent closeout
documentation after the frozen product candidate; it does not create a new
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

## Authorized computer-use observation and remaining conditions

The owner already authorized computer use; no fresh permission request is
needed to perform those core UI checks. Saved observation:
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/computer-use-7efbc4d-1/computer-use-observations.json`.

That receipt records **eight functional observations**: C-01–C-04 on X11 and
native Wayland, using Puppeteer/noVNC RFB keyboard/pointer input into the actual
installed app. Screenshot hashes and independent visual review are recorded.
The original pane identities remain in
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/computer-use-7efbc4d-1/same-pane-identities-after-ui.json`.
The assessor had read the criteria; `human_uncoached_trial` is false and
`owner_signature` is null. These are actual computer-use functional checks,
not invented uncoached answers or owner sign-off. Corrected focus/hover
preconditions and earlier failed setup observations remain in the receipt.

At this snapshot the six-project/24-similar-terminal usage observation is still
in progress. Screenshots alone are not a completed trial receipt. No usage
result, participant timing, verbatim answer or signature is supplied by this
document. A later result must identify its actual candidate, backend, method,
targets, observations and artifact links.

The strict JSON still carries these eight IDs as Not run on each backend:
C-01, C-02, C-03, C-04, 008/SC-005, B4, D8 and 008/SC-002. The first five
retain their person/owner-observation conditions; the latter three retain the
historical unperformed authenticated-agent-specific entries. The owner's
core-only monitoring deferral means this closeout requests no agent setup.
Those status facts are not silently converted into Pass or a fabricated
signature. The separate scope record is
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/owner-agent-monitoring-deferral-2026-12-07.json`.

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
this documentation has not changed them. Complete or explicitly record the
remaining core observation/status disposition using actual evidence; do not
invent signatures or request deferred agent credentials.

Publication/A7 is an owner decision after concrete candidate/results review.
Public `.deb` distribution, moving `stable`, PR closures, About text and release
page edits each retain their separate authorization/verification. None has
been performed by the fresh reads, the BL-D23 entry or this closeout document.
