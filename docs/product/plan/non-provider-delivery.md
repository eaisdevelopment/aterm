# Remaining delivery after provider monitoring deferral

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

## Active work and distribution

Codex owns integration and release QA. Give each implementation surface one
writer in a separate worktree and use an independent reviewer. If an external
agent is unavailable, retain Codex ownership rather than waiting for it.

| Work | Lead / reviewer | Established evidence | Remaining action and completion criterion |
| --- | --- | --- | --- |
| CORE-TEL · Independent application telemetry candidate | Codex / independent telemetry reviewer | Contract, collector, private app registration, Unix consumer and standalone installer implemented; real X11/Wayland component lifecycle, restart gap, authorization and zero-input checks passed. Separate 300-second idle and 48-session measurements passed. | Extract TEL-only changes onto fresh main. Exclude provider menus, clients, runtime, credentials and bundles. Review minimal app hooks and install a candidate that works with no provider component present. |
| REL-BACKSTAFF · Prevent test workloads sharing agent/pane fate | Codex / runtime reviewer; DeepSeek incident report retained | Historical global OOM and containing pane-scope teardown established. A disposable bounded scope proved workload isolation. | Audit current runners; add or enforce a reusable bounded test runner outside operator/agent panes and safe incident-evidence tools. Verify scope placement and limits with disposable probes. Exact allocating test and BACKSTAFF terminal linkage remain unknown; no host OOM reproduction or live-pane changes. Product diagnostics UI and recovery actions retain their own decisions. |
| REL-QA · Freeze and verify the remaining application candidate | Codex / independent display and lifecycle reviewer | Published 1.2.0 baseline and component proofs retained. Whole-application candidate not frozen or accepted. | Freeze one SHA and artifact set; run applicable 1.2 regressions and TEL acceptance on X11 and native Wayland, telemetry absent/offline/restart, same-pane application upgrade/restart/rollback to pinned 1.2.0, installer safety and checksums. Record every active row's actual result. |
| DOC-12 / release documentation | Codex / documentation reviewer | Versioned 1.2 install/upgrade/rollback documentation shipped. Concrete GitHub installation addition prepared. | Verify commands against the candidate, update installation/upgrade/rollback and telemetry instructions and release description. Public GitHub text has not been updated by the prepared draft. Prepare reviewable public changes before publication. |
| BACKLOG / PR closeout | Codex / independent inventory reviewer | Forty backlog records and 45 PR dispositions recorded. Fresh 7 December read confirms all 45 PR heads unchanged and remote main still `7afdd9745e10dc152cf2d77f07c33cbe4b8f68be`. | Distinguish shipped/duplicate/deferred/evidence-needed rows, retain owners and next actions, and prepare authorized closeout. Do not treat a recorded disposition as a closed remote PR. |
| BL-D6 font/zoom and BL-D8 project folder | UI lead / Codex | Evidence-needed gates remain. | Prepare the specific readability/layout and running-shell/view/config consequences needed for a decision. Do not silently promote either proposal to approved implementation. |

## Active candidate acceptance

These checks supplement the retained 1.2 regression baseline. They do not
change the meaning of the original provider F/G catalogue.

- [ ] A0: Fresh baseline pinned and clean TEL-only source reviewed; no provider dependency or provider UI shipped in this candidate.
- [ ] A1: Normal terminals, editing, layouts and navigation work with telemetry absent, disabled and offline on both displays.
- [ ] A2: Installed service and actual Unix consumer prove app health, attributable CPU/memory, pane/session events, freshness, unauthorized-read rejection and restart recovery; zero terminal input.
- [ ] A3: Installer/upgrade/stop/removal and interrupted recovery preserve user data and exact live pane/process/client identities; resource limits remain effective.
- [ ] A4: Whole-application install/restart and rollback to v1.2.0 preserve the same pane and foreground process on X11 and native Wayland.
- [ ] A5: Bounded test runner and safe diagnostics verified without using owner sessions or reproducing host OOM.
- [ ] A6: Artifact hashes, installation/upgrade/rollback docs, acceptance record, notices, backlog and PR dispositions match the exact candidate.
- [ ] A7: Owner reviews the concrete candidate/results and decides publication. Public `.deb` distribution and moving `stable` remain separate decisions; verify any authorized publication.

All active final-candidate checks above are **Not run** as of this amendment.
Development component passes remain evidence for integration, not a claim that
the whole application is release-ready. The next action is CORE-TEL and
REL-BACKSTAFF, followed by exact-candidate QA and documentation/closeout.

## Preserved references

- [Execution and all backlog assignments](1.3.0-execution-and-backlog.md)
- [Readiness and development evidence](core-release-readiness.md)
- [Exact PR dispositions](1.3.0-pr-reconciliation.md)
- [BACKSTAFF findings and attribution limits](REL-BACKSTAFF-evidence.md)
- [Telemetry contract](../../../specs/017-application-monitoring/supervisor-telemetry.md)
- Deferred provider catalogue and development code: preserved on `codex/kt08-quota-reader` at `e25581336ceaa33251c5b018b63ff00bbc1f76f7`; not included in the active runtime.
