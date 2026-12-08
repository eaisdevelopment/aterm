# Remaining delivery after provider monitoring deferral

**1.4.0 follow-up:** The owner-required Supervisor and resource panels are delivered in 1.4.0 under [specification 018](../../../specs/018-supervisor-resources/spec.md). The earlier scope and evidence below remain historical; automatic resource-warning input and project-folder changes remain deferred.

**Subsequent scope correction — 8 December 2026:** [Owner direction](owner-scope-correction-2026-12-08.md) rejects the claimed deferral of BL-D14/BL-D18; both panels remain required and unimplemented. BL-D19 automatic warnings and BL-D8 folder changes are explicitly deferred. This document retains the historical published release scope and evidence; it is not the current authority to defer the panels.

## Owner direction — 7 December 2026

The owner deferred agent balance monitoring. Defer the AgentMonitor transfer
stream, including provider accounts, sign-in, quotas/balances, billing, reports,
forecasts, related alerts, account/process linkage and the browser companion.
F01–F22 and their KT03–KT23 implementation/acceptance work are preserved for a
future, unassigned release. Existing code, branches, artifacts, authority and
test results remain recorded; deferral does not mean delivered or rejected.
KT01–KT02 remain completed historical preparation. KT24's original full-parity
gate is retained with that deferred stream; the active candidate uses the
separate checks below. Provider sign-in is no longer an active dependency.

ATerm's own application telemetry for Supervisor (TEL-01–TEL-03) stays active.
It requires no provider account, AgentMonitor backend or balance collection.
The full Supervisor panel, host resource UI and automatic prompts retain their
separate deferrals. This amendment supersedes the provider-first sequence in
the original 1.3 plan; it does not authorize publication or assign the deferred
provider stream a new release number.

## Core release delivery checkpoint — 7 December 2026

The owner approved publication of the concrete core candidate and its six
assets. Source PR [#180](https://github.com/eaisdevelopment/aterm/pull/180)
merged with all required checks; annotated `v1.3.0` targets exact source
`25e49e1ddbd3dba304d7df7c7c689a2bb0cf46db`. Main's integration merge is
`4cdd8c51aaca563e5028bb17addb4580c95ac91c`, with the identical tree.
The release was published at **2026-12-07T16:38:17Z**; all six public assets
were anonymously downloaded and verified. About and 1.2 text match, the previous
five 1.2 assets are preserved, and stable is unchanged. Documentation-only
closeout does not change the tag. Exact readback is `publication-verification.json`
under the evidence root below.

Source archive SHA-256:
`4558f7d140d6b5628eaae4c7ce8c0867357df63d8e7a73aa6d759c97d856a1b5`.
Exact assets, raw receipts, authorization and verification records are under
`/media/dev/14tb/Nextcloud/Code/worktrees/aterm-runtime-payload-artifacts/core-release-2026-12-07/`;
final assets use `release-assets-25e49e1/`.
[Closeout and provenance](core-release-1.3.0-closeout.md) distinguishes direct
execution from unchanged-runtime inheritance.

Final source differs from `7efbc4da7c89c6645c6f8db635a7ade2e3b80ebf` only in
two CI acceptance helpers that now allocate private telemetry runtimes. Guard,
application, launcher, installer, packaging, scripts and workflow blobs are
identical. Old logs/screenshots retain their actual source SHAs.

| Work | Owner and independent review | Result and retained boundary |
| --- | --- | --- |
| CORE-TEL / TEL-01–TEL-03 | Codex / telemetry reviewers | TEL-only source and actual owned Unix service/consumer passed health, events, verified process attribution, freshness/stale/offline/reconnect, restart gap and foreign-UID rejection. No provider code, bundle, credential or terminal input. |
| REL-BACKSTAFF | Codex / runtime reviewer; DeepSeek incident evidence preserved | Actual finite resource runner proved isolated success/failure/deadline cleanup and parent preservation; safe incident tools retain attribution uncertainty. No host OOM reproduction or live-session changes. Product diagnostics/recovery UI remains separately gated. |
| REL-QA | Codex / independent source, display, lifecycle and UI reviewers | Fresh hosted final-source CI: 1,540 tests per X11/native Wayland backend, no skips, actual mapped/reconnect/schema/lint. Fresh exact archive: 16 mapped installed/upgrade/restart/rollback phases across 1.2.0/1.0.0 baselines, four reached fault/retries, same panes/processes, zero input. |
| Wider integrated evidence | Codex / independent receipt review | Actual 7ef execution supplies 70 replay jobs, detailed spec 016 native/process proof, ten owner-directed functional computer-use checks and two 300-second telemetry measurements. Final runtime is byte-identical; inheritance is explicit, not a new execution claim. Fresh final-archive smoke windows are 20 seconds only. |
| Documentation / public release | Codex / source and document reviewers | Commands, source marker/modes, checksums, upgrade/rollback, optional service, notices and six assets verified. Owner-authorized release published and public assets/notes/About/1.2 text verified. Frozen QA assets retain their prepublication A7 snapshot; current A7 completion is recorded here. No new approval or UI-test handback is requested. |
| Backlog / PR reconciliation | Codex / independent inventory reviewer | All 40 historical backlog IDs and 45 historical PR heads/dispositions retain owners and next actions. New BL-D23/24 make 42 backlog items, future unassigned; neither implemented in this release. Source PR180 and the documentation closeout PR are tracked separately. Unrelated PRs remain open. |
| BL-D6 / BL-D8 | UI evidence lead / Codex | Decision evidence packet integrated; dated readability/project-folder usability evidence remains required before implementation. Evidence-needed status is preserved. |

## Active acceptance and honest catalogue limits

These are the owner-approved non-provider delivery checks. Original provider
parity and human/agent study catalogues retain their own conditions.

- [x] A0 — Pass: fresh baseline, final source/export identity and TEL-only scope reviewed.
- [x] A1 — Pass: normal terminals, editing, layouts and navigation with TEL absent/disabled/offline; both displays and completed owner-directed functional UI checks.
- [x] A2 — Pass: installed service/actual Unix consumer, app health, attributable resources/events, freshness/restart/unauthorized-read rejection and zero terminal input.
- [x] A3 — Pass: installer/upgrade/stop/removal and four reached interrupted fault/retry checks preserve user data and pane/process/client identity; finite service bounds.
- [x] A4 — Pass: actual whole-app install/upgrade/restart/rollback to pinned 1.2.0 on X11/native Wayland, same pane/foreground process. GUI restart attaches a new client; it does not preserve a destroyed GUI client.
- [x] A5 — Pass: separate bounded test runner and safe diagnostics; no owner pane or host OOM probe.
- [x] A6 — Pass: source/hash/docs/notices/acceptance plus all historical backlog and PR dispositions reconciled; new requests remain future work.
- [x] A7 — Pass: owner-authorized publication completed and verified at 2026-12-07T16:38:47.966641+00:00. Protected source integration, annotated tag target, six anonymous public downloads/checksums, About and 1.2 text match. `.deb`, stable movement and unrelated PR closure remain separate decisions.

The original 172 row/display catalogue remains **156 Pass / 16 Not run / 0 Fail /
0 stale**, and its unmodified strict gate exits 1. Ten original human-study
pairs and six authenticated-agent pairs were not performed by those methods.
Separate owner-directed computer use completed **10 functional Pass / 0 Fail**;
there is no pending request for an owner/tester to repeat those checks. No
human participant, owner signature, empirical agent compatibility result or
fully green strict catalogue is invented. The owner approved this disclosed
core release scope. No deferred provider sign-in/setup is required.

## Preserved references

- [Release closeout and evidence methods](core-release-1.3.0-closeout.md)
- [Execution and all 40 historical backlog assignments](1.3.0-execution-and-backlog.md)
- [All 45 historical PR dispositions](1.3.0-pr-reconciliation.md)
- [Current backlog, including BL-D23/24](../backlog.md)
- [Follow-up ledger](../backlog-followup-ledger.md)
- [BL-D6/BL-D8 evidence packet](core-ui-evidence-gates.md)
- [BACKSTAFF findings and attribution limits](REL-BACKSTAFF-evidence.md)
- [Telemetry contract](../../../specs/017-application-monitoring/supervisor-telemetry.md)
- [Published release instructions](../../releases/v1.3.0.md)

Deferred provider code and evidence remain on their original branches, including
`codex/kt08-quota-reader`; they are not shipped by this core release. The full
Supervisor panel, host resource UI, prompts, public Debian distribution and
stable movement remain separately deferred or decision-gated.
