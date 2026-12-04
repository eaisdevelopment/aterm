# ATerm backlog follow-up plan

This plan accounts for the 29 entries reviewed after 1.1.0. It proposes three independent implementation PRs in the first batch. Every other entry has a named owner, a deliverable, and a decision path. The backlog ledger will show which entries have shipped, which remain open with an explicit disposition, and the evidence for each decision.

The published comparison build is [ATerm 1.1.0](https://github.com/eaisdevelopment/aterm/releases/tag/v1.1.0) at `a8ecac3825bb209022d6933287a23c14d3b9b82e`. Start engineering from current `origin/main` after checking for relevant open PRs. The Supervisor and resource monitor have their proposed 1.2 plan, and the AgentMonitor transfer has its proposed 1.3 plan. The eight shipped 1.1.0 items are in the delivery ledger. Any remaining 1.1.0 rollback checkpoint action has its own owner decision. [Delivery ledger closeout](https://github.com/eaisdevelopment/aterm/pull/164)

## First batch proposed for authorization in the goal

| PR | Owner | Implementation and independent review |
| --- | --- | --- |
| BL-A3 navigator type-ahead | Codex | Write navigator code and its focused tests. DeepSeek runs the unchanged baseline and reviews focus and targeting. |
| BL-D3 viewer search and go-to-line | Claude | Own the viewer interaction, viewer command bindings and focused tests. Codex reviews shared wiring and drives the integrated checks. |
| BL-D12 viewer line wrap | Claude | Send a separate PR based on the viewer-search PR if both touch the same widgets. DeepSeek verifies text, save and reload invariants. |
| First-batch isolation and parallel research | DeepSeek | Own terminal history, packaging and recovery probes. Supply repeatable acceptance commands and inspect process cleanup. Codex owns integration. |

**BL-A3.** On released 1.0.0 and 1.1.0, the initial isolated X11 probe selected *Billing API* and typed `wor`. GTK failed to select *Workbench*. Independent replay on published 1.1.0 showed that the highlighted row could clear. Substituting the project-name column in memory made the same prefix select *Workbench*. Verify typed prefixes, case differences, duplicate names across groups, and group rows with similar names. A prefix selects the intended project, keyboard focus stays in the navigator, and Enter or pointer activation retains the established handoff behavior. Run a real key-input regression on both X11 and native Wayland. The existing focus unit test simulates row selection, so it cannot prove the search itself. [Integrated fix and acceptance](https://github.com/eaisdevelopment/aterm/pull/165)

**BL-D3.** Add find next and previous, go-to-line and a line/column readout within the open viewer buffer. The proposed controls are viewer-only Ctrl+F for find and Ctrl+G for go-to-line, subject to the existing key routing review. Verify editable and read-only files, unsaved edits, non-ASCII text, invalid or out-of-range line numbers, named layout transitions, and keyboard focus when changing tabs or dismissing the search. The find and navigation operations leave the buffer contents intact. Verify terminal input with a raw-input recorder when the terminal has focus.

**BL-D12.** Add a viewer-local soft-wrap toggle with wrapping off by default and a tab-lifetime setting for this batch. Verify a narrow and wide window, logical line numbers across display wraps, selection and copy, Save, automatic reload and appended log output. Compare saved bytes and newline boundaries with wrapping on and off. Verify redraw and search navigation on a long file within the current limits. Record an explicit decision for terminal wrapping in the ledger because the original request spans an unspecified surface.

Codex drafts or updates the appropriate specifications before integration. If one implementation uncovers a material behavior decision outside this batch, present it in the owner review while the remaining PRs advance.

## Assignment for all 21 deferred or parked entries

**Build** identifies work proposed for authorization by setting the goal. **Decide** requires a scoped choice supported by a prototype or evidence. **Hold** requires checking the recorded gate and recording what would change the disposition.

| Item | Owner | Starting action | Evidence or decision to deliver |
| --- | --- | --- | --- |
| BL-A3 · Navigator type-ahead | Codex | Build | Actual prefix selection and focus results on both displays. |
| BL-D3 · Viewer find and go-to-line | Claude | Build | Open-buffer search, navigation and shortcut isolation on both displays. |
| BL-D12 · Line wrapping | Claude | Build viewer scope | Byte-preserving viewer wrap, gutter and reload evidence. Decide the terminal surface separately. |
| BL-D1 · Bell notifications | DeepSeek | Hold | Reconcile the later Bell deferral with the older backlog wording. Specify a daily-use trial and assess signal usefulness and false alerts. |
| BL-D2 · Switcher recency and pins | Codex | Hold | Check for the five-working-day return-pattern evidence. Draft the distinction between in-memory recency and durable pins once the usage warrants it. |
| BL-D4 · Clickable links and paths | Claude | Hold | Track the Open Project Folder decision. Assess explicit OSC 8 links independently from inferred paths, including project-relative resolution and safe confirmation. |
| BL-D6 · Font size or zoom | Claude | Decide | Identify the readability problem and affected surface. Prototype text sizing and check layout at the requested size before proposing a setting. |
| BL-D7 · Debian package | DeepSeek | Decide | Exercise a local package on disposable Ubuntu with install, upgrade, uninstall, rollback, desktop registration, user config and live-pane preservation. Compare with the shipped pinned installer. Bring the distribution decision to the owner. |
| BL-D8 · Change a project folder | Claude | Decide | Map impact on the Files pane, relative paths, saved layouts, open file tabs and future terminals. Define behavior for shells already running and for an unavailable new path. |
| BL-D9 · Per-session scopes | DeepSeek | Hold | Measure process attribution and startup cost against the current server-level scope. Prove preservation of Quit, Detach and verified Close semantics in a private server. |
| BL-D10 · Further shortcuts | Codex | Hold | Record the missed action and requested chord. Check collisions with shell and TUI input under the current D-05 policy. |
| BL-D11 · All-project terminal view | Codex | Decide | Compare an overview that jumps to existing tabs with a tiled live view. Define visible-layout and outside-layout boundaries, a realistic fixture size, focus, and pane identity. |
| BL-P1 · Terminal history find | DeepSeek | Decide | Probe search within the existing history path. Verify pane targeting, silence at the foreground PTY during search, and a reliable return to live output. |
| BL-P2 · Guided backup restore | DeepSeek | Decide | Exercise validation and preview on fixture profiles. Define how to keep the current bytes and reconnect original panes before proposing a restore UI. |
| BL-P3 · Collapse Files in a grid | Codex | Decide | Demonstrate the space gain and define visibility on leaving and re-entering a grid. Decide alongside the BL-D11 view contract. |
| BL-P4 · Keyboard navigation across grid cells | Codex | Hold | Record the actual navigation need. Check the focused-widget and foreground PTY destinations for any proposed chord. |
| BL-P5 · Pinned grid sets | Codex | Hold | Look for repeated use of the same subset. Define behavior for renamed, detached, missing, and outside-layout terminals. |
| BL-A1 · Paste hardening | DeepSeek | Hold | Preserve the incident-based gate. On a reproduction, distinguish regular clipboard paste, bracketed-paste behavior and PRIMARY selection. |
| BL-A2 · Per-project tmux servers | DeepSeek | Hold | Document the demonstrated isolation need and its relation to BL-D9. Bring any multi-socket and ownership-migration decision to the owner. |
| BL-K1 · Remove the Ctrl+B prefix | DeepSeek | Hold | Collect dated prefix interference and inventory the prefix actions that still need a route. |
| BL-K2 · tmux mouse and clipboard bridge | DeepSeek | Hold | Use the SEC-13 baseline. Verify a copy route, drag selection and Ctrl+C on both displays before changing mouse policy. |

## Assignment for the eight existing dispositions

| Item | Owner | Disposition to verify and reconcile |
| --- | --- | --- |
| BL-D5 · Image paste to agents | DeepSeek | Closed by the historical Claude Code image probe on X11 and native Wayland. Keep the tested agent and version attached to the claim. A fresh reproducible failure would reopen it. |
| BL-R1 · Agent launch presets | Claude | Rejected under the ordinary-shell and agent-neutral scope. |
| BL-R2 · Git worktree management | Codex | Rejected. The user guide can describe opening a worktree directory as a project. |
| BL-R3 · Agent-specific hooks and alerts | Codex | Rejected under current product scope. Keep the separately tracked resource-prompt proposal linked to its own decision. |
| BL-R4 · Inferred agent status | Codex | Rejected for automated inference. Record the approved spec 015 exception for opted-in observations that the operator interprets. |
| BL-R5 · In-viewer conflict diffs | Claude | Rejected under the recorded viewer scope. Record the existing conflict choices. |
| BL-R6 · Rolling backup before layout load | DeepSeek | Rejected under D-03. Record **Save Current Layout and Load** as the chosen workflow. |
| BL-X1 · One catalog as the layout model | Codex | Superseded by spec 010. Explain visible layout replacement and retained outside-layout ownership. |

## Execution and review

1. **Kickoff.** Start Claude on the viewer batch, DeepSeek on baseline and compatibility investigations, and Codex on BL-A3 and integration in parallel. Each works in a separate worktree. Claude owns viewer files. Codex owns navigator, shared app wiring, specifications, backlog record and acceptance orchestration. DeepSeek owns research probes and packaging trials. Reassign a shared file explicitly before another agent edits it.
2. **First checkpoint.** Each workstream posts a branch or artifact with full SHA, current evidence, next task and any blocker. Aim for a first runnable proof and reviewable changes within the first working day. Re-estimate at the checkpoint using remaining work, test runtime and external wait separately.
3. **Integration.** Land the BL-A3 and viewer PRs as each is verified. Run independent DeepSeek probes during UI and CI work. The next decision packet should cover BL-P1, BL-D7, BL-D11 and BL-P3 with measured tradeoffs, then any other row where the gate has changed. Record an individual decision for each affected row in one owner review. Continue previously authorized work during that review. Backlog changes by the owner and unrelated local edits stay in their original checkout.
4. **Timeout handling.** If a bridge reply times out, inspect the agent's actual branch, PR and live task. Recover usable work from the durable artifact. Reassign stalled, unclaimed work in another worktree and record the new owner. Preserve dirty worktrees and avoid overlapping writers.
5. **Verification.** Codex runs both real display backends on the exact integrated revision. Use private displays, D-Bus, XDG configuration and tmux scopes. Verify the test scope is empty afterward. Preserve live panes, config compatibility and existing keyboard, clipboard, Save/Discard/Cancel and named-layout behavior. A new package or release also needs same-pane rollback evidence and the normal publication approval. The stable rollback checkpoint has its own approval.

## Release sequencing

- Keep the BL-A3 repair eligible for a 1.1 patch if the owner needs it before the next minor release. The viewer controls introduce new behavior and are candidates for the next minor release.
- Preserve the proposed 1.2 scope for the Supervisor panel and read-only resource monitor. Verify viewer changes independently so their integration and acceptance can finish while the 1.2 product scope is decided. Merge the two scopes into a release candidate only after the owner approves the release assignment.
- Keep the AgentMonitor transfer in the proposed 1.3 scope. BL-D19 still depends on the read-only monitor and has its own approval. Pending decisions in the [decision packet](backlog-followup-decisions.md) carry no release assignment.

## Completion

- The first batch and any later implementation explicitly authorized during this goal are merged and verified, or have a specific owner-approved disposition.
- The repository backlog accounts for all 29 entries with IDs, evidence, owner, and a precise status. Existing decisions retain their source. Open work records the gate and proposed release or its unscheduled status. Reconcile the missing BL-D11 and BL-D12 entries on `main`. BL-D18 and BL-D19 belong with the separate resource-monitor plan.
- Follow-up release candidates have a defined scope and sequence with 1.2 and 1.3. Any release authorized during this goal has exact-revision acceptance and the normal release approvals. Implementation status and release status are recorded separately.
