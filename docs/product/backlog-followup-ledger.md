# Backlog follow-up ledger

**Current delivery — 9 December 2026:** The owner's active goal supersedes
implementation deferrals for D6/D7 and D23–D32. Codex owns the unpublished 1.5.0
candidate and its separate approved readability task. [Exact pin, evidence,
remaining gates](plan/workspace-readability-candidate-review.md). Implementation,
verification, publication and stable movement are distinct states.

**Scope correction — 8 December 2026:** [Owner direction](plan/owner-scope-correction-2026-12-08.md) requires BL-D14 Supervisor and BL-D18 resource panels in the remaining delivery. Neither shipped in 1.3.2. BL-D19 warnings and BL-D8 folder changes are explicitly deferred to future releases. Earlier release-scope statements below are historical and do not override this direction.

The [execution plan](plan/backlog-followup-plan.md) assigns all 29 entries reviewed after ATerm 1.1.0. The [release ledger](delivery-ledger.md) records the eight entries shipped in 1.1.0. This ledger records integration and publication separately. Each open row is unscheduled until a release is assigned.

The first batch was verified on exact `main` revision `071cd23fc7e1107c0ff093503a75607a36ce3108`. X11 passed 156 checks and native Wayland passed 222 across navigator input, viewer navigation and wrap, save and reload, terminal routing, named layouts, and restart with the same live panes. Both private process scopes were empty afterward. The schema compatibility replay passed eight cases per display on `562942787dc43355da911e61f6288efb7f8ba4cb`, which has the identical repository tree. An earlier Wayland append check timed out. The isolated comparison against published 1.1.0 and the exact merged replay passed.

The owner-approved follow-up replay ran on merged app revision `7caa14f9a4ec5920d377a22a9f22454b8229e392`. The overview, terminal history and startup recovery passed 111 X11 and 120 native Wayland checks. Eight schema cases passed per display, covering versions 1 through 4, same-pane upgrade or reload, and rollback where applicable. Both private scopes were empty. The same application sources carry forward into `cd25f9c4d2a936e4affd255e574f8c9bd20ca3e6`, which adds the verified Debian pilot.

The owner assigned the completed feature work to ATerm 1.2.0 on 5 December 2026 and deferred Supervisor and the read-only resource monitor to a later release. AgentMonitor retains its proposed 1.3 scope. The Debian pilot source ships in 1.2.0. Publishing a Debian asset requires its own approval.

| ID | Owner | Status | Evidence and reopening gate |
| --- | --- | --- | --- |
| BL-A1 | DeepSeek | Parked | [Backlog](backlog.md#deferred-audit-findings) records established bracketed paste and the PRIMARY selection limitation. Reopen on a dated incident. |
| BL-A2 | DeepSeek | Parked | [MVP single-server contract](../specification/ATerm_MVP_Specification.md) and the [STB-15 delivery row](delivery-ledger.md). Reopen on a demonstrated isolation need that server scopes cannot meet. |
| BL-A3 | Codex | Shipped in 1.2.0. | Published 1.1.0 failed the real-input X11 baseline. DeepSeek repeated it independently at `952cb7b964012819f52cf1be1d23ccf815bf265a`, including loss of the highlighted row. [PR #165](https://github.com/eaisdevelopment/aterm/pull/165) passed 14 X11 and 22 native Wayland checks at `3ce01f3e68e965b4cfdf15c499c63bc8f11fc793` and merged as `6f7d040c95ef41c9c66676ef6145da176e076e39`. |
| BL-D1 | DeepSeek | Parked | [D-04(a) and (c)](delivery-ledger.md#owner-decisions) defer Bell badges, jump and desktop alerts. The [BEL trial](../../tests/acceptance/rsh02-bel.md) did not establish a useful agent signal. Reopen on daily-use evidence that distinguishes wanted alerts from routine terminal bells. |
| BL-D2 | Codex | Parked | [RSH-03 disposition](delivery-ledger.md) requires at least five working days of dated terminal returns. Compare proposed in-memory recency with durable pins only after the usage record is available. |
| BL-D3 | Claude | Shipped in 1.2.0. | [PR #167](https://github.com/eaisdevelopment/aterm/pull/167) merged as `4d58e4d5b4fd3f5c7681f27e5b992acdc08e747d`. Verified read-only and unsaved search, visible matches after rapid navigation, line and column, input focus and Ctrl+F/G passthrough with a focused terminal on both displays. |
| BL-D4 | Claude | Parked | [D-13(b)](delivery-ledger.md#owner-decisions) parked COMP-01 for 1.0. Reopen after Open Project Folder has a decision and usage evidence. Assess OSC 8 links and inferred paths separately. |
| BL-D5 | DeepSeek | Closed 30 November 2026 | The [RSH-01 replay](../../tests/acceptance/rsh01-probes.md) verified clipboard-image paste to Claude Code 2.1.333 on X11 and native Wayland. Reopen on a reproducible failure with the agent and version recorded. |
| BL-D6 | Codex | Implemented in unpublished candidate; owner reading trial open | WM-10 interface-only zoom/default/reset, native scaling/containment and terminal/viewer invariants. [Current evidence](plan/workspace-readability-candidate-review.md). The active goal supersedes the earlier implementation evidence gate. |
| BL-D7 | Codex | Candidate package tested; public distribution decision open | Pilot source shipped in 1.2.0. Current exact-pinned source/Debian artifacts pass disposable lifecycle and GUI/coexistence checks on both displays. [Hashes and boundary](plan/workspace-readability-candidate-review.md). No public 1.5.0 asset or host install is claimed. |
| BL-D8 | Claude | Owner deferred to future releases, 8 December 2026 | [Folder-change assessment](plan/backlog-followup-decisions.md#bl-d8--change-a-project-folder). Clarify whether the operator moved the files or is switching to another checkout before proposing how to handle open views. The current removal action refuses projects with terminal tabs. |
| BL-D9 | DeepSeek | Parked | [STB-15](delivery-ledger.md) contains the existing server scope. Reopen with a process-attribution benefit and measured startup cost for per-session scopes. Exercise Quit, Detach and verified Close. |
| BL-D10 | Codex | Parked | [D-05 and D8](delivery-ledger.md#owner-decisions) establish keyboard routing. Reopen on a dated missed action and an actual chord collision check. F2, F6 and the shortcut window have their own gate in the [backlog](backlog.md#deferred-named-by-the-owner). |
| BL-D11 | Codex | Shipped in 1.2.0. | [PR #174](https://github.com/eaisdevelopment/aterm/pull/174) and the [overview replay](../../tests/acceptance/all_terminals_live.py). The exact PR head passed 23 X11 and 29 native Wayland checks over 24 rows, real keyboard and pointer jumps, retained ownership, state changes, exact pane identity and zero overview input to the foreground program. |
| BL-D12 | Claude | Viewer shipped in 1.2.0. Terminal unscheduled. | [PR #168](https://github.com/eaisdevelopment/aterm/pull/168) merged as `071cd23fc7e1107c0ff093503a75607a36ce3108`. Verified opt-in viewer reflow, logical gutter lines, clipboard and saved bytes, append, reload and the default after reopening. Reopen terminal wrapping with a dated live-terminal or history case and a design preserving pane geometry, input and history under the [terminal contract](../../specs/001-aterm-mvp/contracts/terminal-interaction.md). |
| BL-P1 | DeepSeek | Shipped in 1.2.0. | [PR #175](https://github.com/eaisdevelopment/aterm/pull/175) and the [history replay](../../tests/acceptance/history_find_live.py). The exact PR head passed 67 X11 and 68 native Wayland checks covering literal and detached-output search, match navigation, return to live, clipboard selection, stale pane protection and zero foreground input from Find. |
| BL-P2 | DeepSeek | Shipped in 1.2.0. | [PR #173](https://github.com/eaisdevelopment/aterm/pull/173) and the [startup recovery replay](../../tests/acceptance/config_recovery_live.py). The exact PR head passed 21 X11 and 23 native Wayland checks, including a stale-copy retry, original-byte preservation, same-pane recovery and outside-layout ownership. |
| BL-P3 | Codex | Closed 4 December 2026. | The [decision packet](plan/backlog-followup-decisions.md#bl-p3--collapsible-files-in-the-grid) records owner closure of the Files-only proposal, which adds zero grid pixels. A full-sidebar collapse has its own product scope. |
| BL-P4 | Codex | Parked | [D-05](delivery-ledger.md#owner-decisions) and the [grid contract](../../specs/005-terminal-grid/spec.md) apply. Reopen on a documented movement problem with a chord and GTK/PTY destinations verified on both backends. |
| BL-P5 | Codex | Parked | The [backlog](backlog.md#deferred-proposed-by-the-plan) requires dated repeated use of a stable subset. Specify missing, renamed and outside-layout panes if the evidence warrants persistence. |
| BL-K1 | DeepSeek | Parked | [D-06(b)](delivery-ledger.md#owner-decisions) keeps Ctrl+B. Reopen with dated prefix interference after shipping history and GUI Detach, along with an inventory of prefix actions that would lose their route. |
| BL-K2 | DeepSeek | Parked | [SEC-13](delivery-ledger.md) records the VTE OSC 52 result. Reopen with a safe copy route, drag selection and Ctrl+C proven on both backends. |
| BL-R1 | Claude | Rejected | [Constitution I](../../.specify/memory/constitution.md) and the [owner's backlog disposition](backlog.md#rejected-refused-categories) keep terminal launch agent-neutral. |
| BL-R2 | Codex | Rejected | [Owner disposition](backlog.md#rejected-refused-categories). Open an existing worktree directory as a normal ATerm project. |
| BL-R3 | Codex | Rejected | [Owner disposition](backlog.md#rejected-refused-categories) keeps agent hooks outside the current product scope. The resource-monitor prompt has its own pending decision. |
| BL-R4 | Codex | Rejected | [D-04(d)](delivery-ledger.md#owner-decisions) permits opted-in observations under [spec 015](../../specs/015-agent-activity-dashboard/spec.md). The operator interprets that evidence. |
| BL-R5 | Claude | Rejected | [Owner disposition](backlog.md#rejected-refused-categories) retains the viewer's conflict choices in [spec 003](../../specs/003-file-editing/spec.md). |
| BL-R6 | DeepSeek | Rejected | [D-03](delivery-ledger.md#owner-decisions) chooses **Save Current Layout and Load** as the durable return path. |
| BL-X1 | Codex | Superseded | [Spec 010](../../specs/010-terminal-ownership/spec.md) and [D-07](delivery-ledger.md#owner-decisions) replace the visible hierarchy while retaining owned live sessions outside the layout. |

## Supervisor and resource panels — 1.4.0

The owner required both visible panels on 8 December 2026 and authorized release after reviewing the implemented/tested candidate.

| ID | Owner | Status | Evidence and next action |
| --- | --- | --- | --- |
| BL-D14 | Codex | Delivered in 1.4.0 | Persistent Supervisor terminal in the normal right sidebar; [specification and acceptance](../../specs/018-supervisor-resources/spec.md). |
| BL-D18 | Codex | Delivered in 1.4.0 | Host/process resources, explicit attribution limits and project indicators; same specification. |
| BL-D19 | Unassigned | Owner deferred to future releases | Automatic resource-warning input is excluded. |

## New owner requests after the reviewed release inventory

The historical 40-item release reconciliation remains unchanged. The following
ten new requests bring the recorded backlog to 50 distinct items. These are
backlog requests, not claims of delivered features in the published release.

| ID | Owner | Status | Evidence and next action |
| --- | --- | --- | --- |
| BL-D23 | Codex | Implemented in unpublished 1.5.0 candidate; release gates open | WM-02; installed file-operation checks on both displays. [Exact candidate and remaining gates](plan/workspace-readability-candidate-review.md). |
| BL-D24 | Codex | Implemented in unpublished 1.5.0 candidate; release gates open | WM-03; installed cross-project copy checks on both displays. [Exact candidate and remaining gates](plan/workspace-readability-candidate-review.md). |
| BL-D25 | Codex | Implemented in unpublished 1.5.0 candidate; release gates open | WM-04; installed monitoring/status checks on both displays. [Exact candidate and remaining gates](plan/workspace-readability-candidate-review.md). |
| BL-D26 | Codex | Implemented in unpublished 1.5.0 candidate; release gates open | WM-05; installed numeric sorting checks on both displays. [Exact candidate and remaining gates](plan/workspace-readability-candidate-review.md). |
| BL-D27 | Codex | Implemented in unpublished 1.5.0 candidate; release gates open | WM-06; installed explicit alphabetical/manual mode checks. [Exact candidate and remaining gates](plan/workspace-readability-candidate-review.md). |
| BL-D28 | Codex | Implemented in unpublished 1.5.0 candidate; release gates open | WM-06; installed native drag/menu and persistence checks. [Exact candidate and remaining gates](plan/workspace-readability-candidate-review.md). |
| BL-D29 | Codex | Implemented in unpublished 1.5.0 candidate; release gates open | WM-01; installed dedicated-server management checks. [Exact candidate and remaining gates](plan/workspace-readability-candidate-review.md). |
| BL-D30 | Codex | Implemented in unpublished 1.5.0 candidate; release gates open | WM-07; installed recovery/fresh-start/history checks. [Exact candidate and remaining gates](plan/workspace-readability-candidate-review.md). |
| BL-D31 | Codex | Implemented in unpublished 1.5.0 candidate; release gates open | WM-08; installed native chosen-path session-file checks. [Exact candidate and remaining gates](plan/workspace-readability-candidate-review.md). |
| BL-D32 | Codex | Implemented in unpublished 1.5.0 candidate; release gates open | WM-09; installed named-event and diagnostics checks. [Exact candidate and remaining gates](plan/workspace-readability-candidate-review.md). |

### Existing BL-D17: owner-requested recheck, 8 December 2026

Tab reordering remains delivered. The current installed historical workflow
rechecks native terminal/file drags, active tab, restart and named-layout order
on X11/native Wayland with the original panes preserved through rollback.
[Methods and limits](plan/workspace-readability-candidate-review.md). [Follow-up scope and current source references](backlog.md#bl-d17-follow-up--recheck-tab-dragging-inside-a-project).

### Standalone approved interface readability

Codex implements the approved revision-2 design under specification 020 separately
from the workspace features: blue headings, teal labels, semibold values,
selection/focus/backdrop handling and **+ in [project]**. Installed native checks
are recorded in the candidate review. The owner's structured reading trial and
independent/release approval remain open. No VTE, terminal ANSI/font or viewer
content styling is included in this task.
