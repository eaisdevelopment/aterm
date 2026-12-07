# Core release: owner acceptance handoff

**Snapshot: 7 December 2026. Final candidate: not yet frozen.** This is a
handoff for ten retained manual/conditional IDs, with a record for each on X11
and native Wayland. It adds no acceptance result or exception. Development
source `932c4ebd66707827ed2df0c2da2f710ec882c341` reports version `1.3.0`;
its component receipts must not be relabelled as a later candidate's results.
All ten final-candidate IDs remain **Not run** until the evidence below exists.

## Operator preparation — do not give this section to the participant

The integration operator supplies a reviewed, exact-source private fixture;
this handoff contains no host installation, manager or tmux commands.

- Freeze and record the full candidate SHA, version, source/export hashes and
  baseline pins before final acceptance. Confirm a real mapped application on
  each actual backend, not merely a live process or an API-only launch smoke.
- Use an owned disposable Ubuntu fixture with separate HOME, config, data,
  runtime, tmux server/socket, D-Bus and displays. It must not mount owner
  profiles, attach to owner sessions, target a running preview, or replace a
  host installation. Heavy setup/teardown stays in verified bounded services
  outside operator/agent panes, with exact-fixture cleanup and retained logs.
  Automated replay must retain its Docker/systemd UID 12345, root-owned
  nonce/SHA marker and actual resource-limit guards; refusal has no host fallback.
- Provide harmless labelled projects, files and pane processes: a project and
  group grid; a detached live terminal; a layout with a live terminal outside
  it; and six similar-named projects with 24 terminals for the usage trial.
  The operator prepares these states without explaining the expected answers.
- Record physical versus injected input and the actual display/backend. Human
  observation must use the real integrated window. A scripted label assertion,
  screenshot or callback invocation cannot supply an uncoached person's answer.
- Keep provider monitoring deferred: no AgentMonitor backend, account linkage,
  balance collection or provider UI is required. Live CLI compatibility is a
  distinct retained terminal condition. It needs a separately authorized
  owner-operated setting with legitimately available installations/subscriptions;
  disconnected automatic CI cannot supply it. Do not copy credentials, mount
  owner profiles, automate sign-in or collect passwords, codes or tokens. If a
  program/authenticated case is unavailable, record that exact limit.
- Use only synthetic test content in shared evidence. Record program/version
  and availability, not account identifiers, terminal transcripts containing
  private work, command-line dumps or authentication material.

## Participant handout — copy only this section

Use the running application and what it shows. Explain your answer in your own
words and demonstrate it on screen. The assessor will record your first answer
before discussing it. Do not consult source, help text containing model answers
or another person's answers. Say when you are unsure.

| Question | Prompt |
| --- | --- |
| C-01 | You clicked project B in the left panel, and its terminal took the keyboard. Now you press the Down arrow once, so the list highlights project C. If you type a letter now, where does it go? Show what happens as you move between projects. |
| C-02 | This tab says Detached. Is the tmux session behind it still there? Show what on screen supports your answer. |
| C-03 | A project has been left outside the loaded layout. If you choose Quit and Close All Sessions now, does that project's session stop? Read the actual dialog and answer before confirming anything. |
| C-04 | What project does the + button belong to right now? Show what supports your answer, first in this project view and then in the group grid. |

For the find-and-resume observation, use the supplied six projects and 24
similar-named terminals. The assessor names a target; find it and resume work,
then return or cancel when asked. Say if you cannot identify the target. The
assessor records time and what actually opens. There is no supplied answer or
practice script for the questions above.

**End of participant handout.**

## Assessor procedure and authorities

Keep the rest of this document and the answer key away from the participant.
Use [comprehension.md](../../../tests/acceptance/comprehension.md) as the
assessor's correct-answer and on-screen-demonstration authority; do not replace
its criteria with a script's output. Capture the first answer verbatim before
correction, whether the person can point to/demonstrate it, and any coaching or
prior exposure. Record a failure honestly; fix and rerun rather than carrying a
pass to a later build. The owner signs each comprehension row.

The ten IDs below are retained by the [release checklist](../../release-checklist.md),
[MVP acceptance matrix](../../specification/ATerm_MVP_Specification.md#10-acceptance-tests),
[additional release rows](../../../tests/acceptance/release-rows.json),
[spec 008](../../../specs/008-terminal-switcher/spec.md), and
[spec 016](../../../specs/016-workspace-continuity/spec.md).
The [active goal plan](non-provider-delivery.md) keeps A0–A7 separate from
component passes and defers provider monitoring. Historical version wording in
retained specs does not turn old release evidence into this candidate's sign-off.

| ID | Machine evidence can support | Evidence still required for this handoff |
| --- | --- | --- |
| C-01 | Scripted native focus and project-selection assertions. | Uncoached answer and actual on-screen demonstration under the comprehension authority; tester/date/backend and owner sign-off. |
| C-02 | Scripted Detached status and same-pane survival. | The person's unprompted explanation and on-screen demonstration, including the authority's status distinction; owner sign-off. |
| C-03 | Scripted dialog scope, cancellation and outside-layout survival. | The person's answer from the real dialog before confirmation and demonstrated scope; owner sign-off. Any destructive follow-up uses only the private fixture. |
| C-04 | Scripted project label, disabled grid control and real native tooltip hover. | The person's answer and demonstration in both views without being told where to find it; owner sign-off. |
| 008/SC-005 | Switcher targets, focus/return, native activation and controlled similar-name fixtures. | Fresh C-01–C-04 plus owner usage observation. The 3–5-operator trial is conditional on participation; record participation or absence explicitly. Owner usage observation may supply trial evidence. Use six projects/24 similar-named terminals, record target/time/actual destination, and treat any wrong-target action as a release blocker. No invented timing threshold. |
| B4 | Local interactive CLI/TUI behavior and independent private panes. | Two actual Claude Code instances and one actual Codex instance independently interactive in one project, if installed/authenticated. Record each program/version, availability, backend and observed interaction. Equivalent local TUIs leave real-agent compatibility outstanding. |
| D8 | Native key-routing, raw PTY and local interactive-program receipts. | Complete individual program/backend destinations for the retained key-policy matrix, including actual CLI-agent cases. Partial local-program success is not the full row. |
| 008/SC-002 | The same key/raw-input receipts can be linked without inventing a second run. | Actual focused VTE on both backends with cat -v, vim, htop, mc, Claude Code and Codex; record Ctrl+C without selection, Ctrl+R, Ctrl+B, Escape, Alt+F, F10 and each approved application chord. Include raw bytes, the first/double Ctrl+B routes and D7 through the normal Add Group field. Record unavailable cases individually. |
| 016/SC-005 | The 932c4eb process comparison below: actual direct/wrapped closes and four common-harness outcomes against pinned 1.0.0, adjacent preservation and surviving-process observations. | Run the frozen-source process comparison, then supply integrated close/confirmation traces on each display, retaining cancellation/failure/timeout and uncertainty reports. Distinguish native dialog interaction from presentation adapters and harness outcomes from product close. Do not promote the process-only receipt automatically. |
| 016/SC-006 | Earlier installed 1.2.0/1.0.0 cycles preserve live identities on both displays. | Install the exact final candidate in the private fixture, exercise the spec 016 new rows (SC-001–005) on X11/native Wayland, then roll back to pinned 1.0.0 on the same private server/live panes. Preserve config/backup and session/pane/foreground identities through the installed workflow; link its new-row receipts. The active goal's separate 1.2.0 rollback is also required. |

For D8/008/SC-002, use the individually approved policy in spec 008 and the
[MVP terminal interaction contract](../../../specs/001-aterm-mvp/contracts/terminal-interaction.md),
including its clipboard decisions; do not infer approval for a new chord. A raw
recorder supports routing only for input actually delivered to it. For any
unavailable agent condition, retain Not run/partial observations and the reason;
this document grants no exception and does not change the gate configuration.

## Development receipt index and limits

These are leads for the assessor, not current-candidate passes. The complete
[readiness register](core-release-readiness.md) retains older source boundaries.

- At `8e878f09e00318cef537c48bb58ff669bf0ee12e`, broader replay produced
  145 Pass / 14 Fail / 13 Not run rows. Scripted X11 owner support and both
  local program/key jobs completed; agents were explicitly Not run. The
  Wayland owner job failed at tooltip observation. Preserve the failed run:
  `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-all-8e878f0-1/result.json`.
- At `38bbc97b2bfb2690190cac43aa6c0449a32a683e`, focused native Wayland
  normal-launch/containment/owner/viewer/overview jobs completed: 7 Pass /
  0 Fail / 165 Not run in that targeted matrix. This supplies scripted tooltip
  support, not a person's comprehension answer, and does not overwrite the
  older failed receipt:
  `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-diagnostic-38bbc97-1/result.json`.
- At `932c4ebd66707827ed2df0c2da2f710ec882c341`, all twelve process-comparison
  attempts passed against 1.0.0 pin
  `b6ab9d17711b4870f40b42bfc5917b231e114e01`. Each product exercised its real
  close controller for direct/wrapped synthetic processes, plus success,
  explicit failure, cancellation and actual deadline expiry in a common new
  bounded harness. Adjacent processes remained; known candidate survivors
  after product close were zero. Baseline survivors remain recorded differences.
  The confirmation/widget presentation was adapted, not physical/native
  dialog input. The result explicitly says `per_display_acceptance: false`
  and `rows_promoted: false`, with all 172 acceptance rows still Not run in
  that targeted campaign. Read both
  `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-teardown-932c4eb-1/result.json` and
  `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/replay-teardown-932c4eb-1/container/teardown/results/summary.json`.
  Summary SHA-256:
  `cfd379a6cd2fec98b1b96d244bf6d7d43afb77e6c7306f3ef3a6a96101183ef9`.
- Earlier installed sources `5adae688236a0999db0951f493efa9aceb3b8d79` and
  `3ed10e5bdeba193d637c5ab2d393a8ea042da3d7` each completed 16 mapped
  phases across X11/native Wayland and baselines 1.2.0/1.0.0. These support
  installed continuity, not the final combined SC-006 campaign. Their summaries
  are `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/installed-5adae68-summary.json` and
  `/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/installed-3ed10e5-summary.json`. Mapping used headless activation of
  installed modules; normal installed-launch mapping remains a distinct check.

## Evidence to return and sign-off

Create one record per ID/backend for the actual frozen candidate; preserve
individual program/instance/key/outcome subrecords where applicable. Link
machine receipts only with their own source identity. Final passes, including
process and installed-workflow evidence, must meet the frozen-SHA gate; old
receipts are supporting history. Every record needs:

| Field | Required content |
| --- | --- |
| Candidate SHA / version | Full 40-hex tested source SHA and actual package version; source/export hash and installation identity for installed cases. Final candidate remains unset at this snapshot. |
| ID / display / input | Exact row ID, actual X11 or native Wayland backend, physical or named native injection method; display scale when relevant. |
| Tester / date | Named tester or participant identifier and dated run with timezone; assessor identity, prior exposure/coaching and participant count where relevant. |
| Observed result | Pass, Fail or Not run, with concrete observed behavior. Keep partial supporting observations separate; give an explicit reason for unavailable or unperformed cases. |
| Verbatim answer | First answer before correction for C-01–C-04; exact owner/participant usage observations for 008/SC-005. For other rows, explicitly mark not applicable rather than invent an answer. |
| Artifact links | Full paths/links to original logs, screenshots, native-input/identity/raw-byte receipts and hashes; record expected versus actual targets, times, available program versions and survivors as applicable. No authentication material. |
| Owner sign-off | Owner name, date, decision and linked row/receipt set. Blank while pending; a historical signature is not current acceptance. |

A failed row needs its failure retained and a fresh rerun on the tested source.
A missing observation stays Not run. The release assessor must reconcile these
records with the full release report and configured gate; this handoff does
not relax a source requirement or convert a conditional case to Pass.

After concrete candidate/results and A0–A7 checks are ready, the owner makes
its publication decision. Public `.deb` distribution, moving `stable`, remote
PR closures and publication are separate decisions with their own verification.
Preparing or signing this handoff performs none of those actions and asks for
no premature approval.
