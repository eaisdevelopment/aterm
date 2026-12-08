# Core 1.3.0 closeout

**1.4.0 follow-up:** The owner-required Supervisor and resource panels are delivered in 1.4.0 under [specification 018](../../../specs/018-supervisor-resources/spec.md). The earlier scope and evidence below remain historical; automatic resource-warning input and project-folder changes remain deferred.

**Subsequent scope correction — 8 December 2026:** [Owner direction](owner-scope-correction-2026-12-08.md) rejects the claimed deferral of BL-D14/BL-D18; both panels remain required and unimplemented. BL-D19 automatic warnings and BL-D8 folder changes are explicitly deferred. This document retains the historical published release scope and evidence; it is not the current authority to defer the panels.

Updated **7 December 2026**. The owner approved publication of the prepared
core release and its six assets, About description and 1.2 installation text.
Source PR [#180](https://github.com/eaisdevelopment/aterm/pull/180) merged as
`4cdd8c51aaca563e5028bb17addb4580c95ac91c` after all required checks passed.
The annotated `v1.3.0` tag points to the exact source below. The release was published at **2026-12-07T16:38:17Z** and its public
readback is recorded below, independently of this documentation-only change.

Provider/agent monitoring remains separate and deferred; no account, sign-in,
credentials or authenticated-agent test setup is a dependency of this release.
Independent read-only local application telemetry for Supervisor is included;
the full Supervisor panel, host resource UI and automatic prompts remain deferred.

## Exact source and evidence provenance

- Product source: `25e49e1ddbd3dba304d7df7c7c689a2bb0cf46db`, version `1.3.0`,
  configuration schema 4. Main's merge has the same tree,
  `03b329448c36d5ecddd975b530ac8c7cca3c292a`. This documentation is not a new
  product source revision and does not move the release tag.
- Annotated tag object: `5b3b99be3938849c6e60660ddea0ad6b37a8040e`.
- Source archive SHA-256:
  `4558f7d140d6b5628eaae4c7ce8c0867357df63d8e7a73aa6d759c97d856a1b5`.
- Complete local asset set:
  `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/release-assets-25e49e1/`.
  It includes the source, acceptance JSON/report/checklist, selected evidence
  and checksums. The public release has the same six filenames.

Hosted launch CI correctly refused an inherited default telemetry runtime at
previous candidate `7efbc4da7c89c6645c6f8db635a7ade2e3b80ebf`. The final source
changes only `tests/acceptance/session_smoke.py` and
`tests/acceptance/schema_compatibility.py` to allocate private owned runtime
directories. Application, launcher, packaging, installer, scripts and workflow
blobs are identical. The guard was preserved. Old evidence was not relabelled.

| Evidence | Result and execution boundary |
| --- | --- |
| Fresh hosted CI [47862992292](https://github.com/eaisdevelopment/aterm/actions/runs/47862992292) | All three jobs succeeded on the candidate-equivalent merge tree; 1,540 tests per X11/native Wayland backend, no skips; mapped/reconnect, nine schema cases/backend and lint reached. |
| Fresh exact-archive installed campaign | Sixteen mapped phases across X11/native Wayland and pinned 1.2.0/1.0.0: baseline, upgrade, GUI restart and rollback; unchanged pane/process births and zero foreground input. Four reached durable installer fault/retry checks, actual Unix authorization/lifecycle/freshness/offline/reconnect/restart-gap and bounded runner cleanup passed. |
| Fresh supplementary overhead | Two 20-second idle/48-session windows. These do not replace or masquerade as the original 300-second observations. |
| Inherited execution at 7ef | Seventy integrated jobs, ten owner-directed functional computer-use checks, detailed spec 016/native/process comparisons, restored mutations and two actual 300-second overhead measurements. Actual execution SHAs remain 7ef; inheritance applies only through independently verified identical runtime trees. |
| Source export review | All 495 tracked blobs and file modes plus exact version/SHA marker match final source; no provider components or bundles. |
| Retained catalogue | **156 Pass / 16 Not run / 0 Fail / 0 stale**, 172 row/display pairs. Inherited Pass rows explicitly carry execution SHA 7ef; unperformed rows carry null. The original strict gate still exits 1. Owner-approved functional scope and original strict-catalogue readiness are recorded separately. |

Fresh local receipts are
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/installed-25e49e1-1-summary.json`
and `publication-ci-pr180-25e49e1/evidence-summary.json` beneath the same root.
Runtime equivalence is `candidate-25e49e1-runtime-equivalence.json`.
The original `release-assets-7efbc4d/` pack and all raw logs/screenshots remain
preserved. A GUI restart attaches a new VTE client to the unchanged live pane;
live desktop installation and telemetry service restart preserve its client.
No claim says a GUI client survives GUI destruction.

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
answers or a signature. These test receipts themselves are not publication authorization; the owner
subsequently approved the concrete release publication separately.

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

## Publication and final public verification

[ATerm 1.3.0](https://github.com/eaisdevelopment/aterm/releases/tag/v1.3.0)
was published at **2026-12-07T16:38:17Z**, release ID `472593272`, and is the
latest non-draft/non-prerelease release. Readback at **2026-12-07T16:38:47.966641+00:00** verified:

- The annotated tag resolves to exact source 25e49; no published tag was rewritten.
- All six asset names, sizes and SHA-256 digests match the frozen local set.
  Each asset was downloaded **without authentication**, and the five-entry
  `SHA256SUMS` check passed. Source archive SHA-256 is recorded above.
- The public notes exactly match the reviewed public text. The authorized About
  description is live. The appended version-pinned 1.2 installation text matches
  exactly; all five prior 1.2 asset IDs, names, sizes and digests remain unchanged.
- The `stable` tag remains `b6ab9d17711b4870f40b42bfc5917b231e114e01`.
  There is no public `.deb` asset and no unrelated PR was closed.

The [tag workflow](https://github.com/eaisdevelopment/aterm/actions/runs/47865696049)
passed all six jobs at exact source 25e49: package, seven caught mutations,
X11/native Wayland suites, mapped launch/schema/lint and draft staging. Both
backends passed 1,540 tests with zero skips. Its independently downloaded
workflow archive and initial draft source asset match the published source hash.
The initial one-entry checksum was replaced with the prepared five-entry
checksum only after the workflow finished successfully.

Exact final readback:
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/publication-verification.json`.
Tag receipts are `publication-tag-v1.3.0/evidence-summary.json` beneath the same
root. The published acceptance assets are intentionally the frozen
**prepublication QA snapshot**: their A7-pending fields retain that stage rather
than claiming future actions. This subsequent readback and the current
[delivery plan](non-provider-delivery.md) record completed publication/A7.
Their 156/16 catalogue results and execution provenance did not change.

The initial read-only 45-PR inventory was captured at 15:38:15 UTC. Final fresh
inventory and public readbacks are preserved under the asset root above as
`publication-final-pr-inventory.json`, `publication-source-integration.json`,
`publication-about-and-v1.2-readback.json` and the final publication receipt.
Source integration PR180 is separate from the 45 historical backlog PRs.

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

Two new owner requests bring the register to **42 distinct items: 40 historical
+ BL-D23 + BL-D24**. Their scope is saved in [backlog.md](../backlog.md) and the
[follow-up ledger](../backlog-followup-ledger.md):

- **BL-D23:** folder right-click **Add new folder** / **Add new file**, creating a
  child directory or zero-byte file without overwriting existing paths.
- **BL-D24:** **Copy** a file/folder in one project, switch projects, then **Paste**
  into another project's clicked folder. Preserve the source and pending copy;
  specify recursive folders, conflicts, symlinks and partial failure handling.

Both are backlog-only, future unassigned work. Codex records their scope; no
implementation, release assignment or acceptance requirement was added to 1.3.0.
Canonical recording commits are `2928c968e81121ced832e54eb1995f91686e0961` and
`0ab166707e36ede24324a84c294fd1d7c56c99c3`. The documentation-only closeout
carries their entries without changing runtime bytes.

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

## Preserved decisions and evidence limits

The owner approved this core source publication, six assets, About text and the
version-pinned 1.2 installation addition. Public `.deb` distribution, moving the
`stable` tag and closing unrelated backlog PRs remain separate decisions. None
is authorized by the core publication or this closeout. Full agent/provider
monitoring remains deferred for separate delivery; preserve its existing code,
branches, authorization and evidence. BL-D6/BL-D8 remain evidence-gated.

Original human-study and authenticated-agent catalogue conditions remain Not
run by those methods. Actual owner-directed computer-use functional checks are
complete; do not invent a signature, empirical agent result or fully green
strict catalogue, or ask the owner to repeat the UI checks.
