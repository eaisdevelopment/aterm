# ATerm delivery ledger

H1 is active. The Activity Dashboard and Slave driver were integrated first.
The owner approved moving `stable` to 0.2.2. Both tags resolve to `cbaef45`.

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
| DOC-02 | Correct stale history evidence and the team-plan D1 CHANGELOG text | STB-08 | Verify scope and completion against the roadmap. |
| RSH-01 | Real-app probes: wheel over agents and Ctrl+Shift+V delivery | — | Probe recorded. [Evidence](../../tests/acceptance/rsh01-probes.md) |
| QLT-50 | Four comprehension rows, release-blocking from 0.2.1 (D-08) | STB-05, STB-14, UX-50 | Verify scope and completion against the roadmap. |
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
| QLT-52 | One needs_display marker replacing the duplicated _display_available copies (0.2.2 or continuous, never a gate) | QLT-01 | Open in [#27](https://github.com/eaisdevelopment/aterm/pull/27). The roadmap permits continued work after 0.2.2. |
| REL-08 | 0.2.2 follow-up patch gate | REL-01, STB-11, QLT-03, STB-06, ARC-50, SEC-11, STB-17, STB-04, DOC-01, QLT-53, PRF-07 | Published [v0.2.2](https://github.com/eaisdevelopment/aterm/releases/tag/v0.2.2). Owner approved the stable checkpoint. |
| SEC-13 | This VTE does not act on OSC 52: turn the probe behind team-plan D1's mouse-off into a test before mouse mode or a tmux-buffer bridge is reconsidered | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| QLT-53 | When the host cannot watch open files, the viewer says so and the reload tests skip with the real cause | QLT-01 | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |
| PRF-07 | Measure open, first keystroke, reload and save at 1, 10 and 50 MiB, before and after the size cap | — | Shipped. [0.2.2 changelog](../../CHANGELOG.md#022--2026-12-02) |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H0.1 | 0.2.1 audit reproductions | Audit against the full criterion in the roadmap. |
| H0.2 | Bulk-close targeting and admission | Audit against the full criterion in the roadmap. |
| H0.3 | Creation timeout recovery | Audit against the full criterion in the roadmap. |
| H0.4 | Quit and SIGKILL survival | Released 0.2.2 acceptance records normal close, SIGKILL and same-pane restart. [#59](https://github.com/eaisdevelopment/aterm/pull/59) |
| H0.5 | Fresh-server options | Audit against the full criterion in the roadmap. |
| H0.6 | Rollback and documentation | Audit against the full criterion in the roadmap. |
| H0.7 | CI and mapped-window smoke | 0.2.2 tag CI passed. [Run](https://github.com/eaisdevelopment/aterm/actions/runs/46890939463) |
| H0.8 | Named and comprehension rows | Audit against the full criterion in the roadmap. |
| H0.9 | Release notes, tag and stable | v0.2.1 was published. The owner later chose v0.2.2 as the stable checkpoint. |
| H0.10 | History documentation | Audit against the full criterion in the roadmap. |
| H0.11 | RSH-01 and spec 009 priority | Probe recorded. [Evidence](../../tests/acceptance/rsh01-probes.md) |
| H0.12 | 0.2.2 gate and full acceptance | Release published and stable approved. Use the candidate evidence in [#59](https://github.com/eaisdevelopment/aterm/pull/59) for the row-by-row audit. |

## H1 · Find and resume (0.3.0)

| Task | Deliverable | Depends on | Evidence or next action |
| --- | --- | --- | --- |
| FEAT-015 | Agent activity dashboard (spec 015) | — | Integrated in [#62](https://github.com/eaisdevelopment/aterm/pull/62) at `7597a69`. Release pending. |
| ARC-01 | Config schema residual: migration chain with backup, unknown-field rule and rollback test | QLT-01, ARC-51 | The v3 migration chain and rollback checks landed in [#63](https://github.com/eaisdevelopment/aterm/pull/63) at `72d578c`. The follow-up guards rewrites of config and saved layouts with unknown fields and names a validated backup in startup errors. |
| STB-12 | Save safety residual: File Info lines, ownership check and unwritable-directory message | — | Merged at `563e914`. All 50 focused viewer and save-safety tests passed. [#65](https://github.com/eaisdevelopment/aterm/pull/65) |
| ARC-05 | Persistence hygiene residual: write-target resolver, umask, tightening the config dir, dead code | — | The owner approved the write-target rules recorded below. |
| QLT-04 | Smoke test residual: seeded attach, SIGKILL with the same pane PID, and relaunch-reattach; broader live suite | QLT-02 | Merged at `6131242`. SIGKILL and reattachment passed on X11, native Wayland and [CI](https://github.com/eaisdevelopment/aterm/actions/runs/46925628303). [#64](https://github.com/eaisdevelopment/aterm/pull/64) |
| QLT-05 | Fatal criticals, deterministic waits and shared fixtures (pyflakes linter done) | QLT-01 | Merged at `00d9010`. Both CI jobs passed, with GTK criticals fatal in the suite. Isolated X11 and native Wayland dashboard and restart checks also passed. [#69](https://github.com/eaisdevelopment/aterm/pull/69) |
| QLT-06 | Per-row pinned evidence fields and a generated verification report | — | Release verifier and CI in [#67](https://github.com/eaisdevelopment/aterm/pull/67). |
| QLT-51 | Measurement track at 12, 24 and 48 sessions, baseline vs candidate | QLT-01 | Verify scope and completion against the roadmap. |
| PRF-01 | Keystroke cost independent of file size, against the snapshot undo | STB-11, STB-06 | Merged at `cd4e0d4`. The focused viewer suite passed and the 20,000- and 200,000-line measurements record the coalesced edit behavior. [Measurements](../../tests/acceptance/prf01-results.md), [#70](https://github.com/eaisdevelopment/aterm/pull/70) |
| PRF-02 | Linear, batched file-tree fill with a row cap | — | Verify scope and completion against the roadmap. |
| PRF-03 | Grid reflow only on shape change, with a visible focus ring and label on the active tile | — | Verify scope and completion against the roadmap. |
| UX-12 | Terminal state on tab labels, navigator rows and the window title (attention tier 1) | ARC-02 | Merged at `701996b`. State labels and dashboard checks passed on X11 and native Wayland. The owner comprehension row remains a release-candidate check. [#80](https://github.com/eaisdevelopment/aterm/pull/80) |
| UX-13 | Project identity: refuse duplicate paths and disambiguate same-name projects | — | Merged at `879747d`. Duplicate path handling and name disambiguation passed targeted X11 and native Wayland checks. [#78](https://github.com/eaisdevelopment/aterm/pull/78) |
| ARC-02 | Id-keyed StateStore with in-place rollback and TerminalState events | ARC-50, ARC-01, QLT-02 | Merged at `e8d16b3`. Rollback, lifecycle and identity checks passed. Isolated dashboard tests and restart passed on X11 and native Wayland. [#72](https://github.com/eaisdevelopment/aterm/pull/72) |
| ARC-04 | Display-free SessionService | ARC-02, STB-06, STB-07 | Merged at `1edd872`. The branch passed 57 focused checks and SIGKILL with the same pane and PID on X11 and native Wayland. [#76](https://github.com/eaisdevelopment/aterm/pull/76) |
| FEAT-01 | Chord policy with its named exception, the D8 real-keyboard row and F10 cleared inside a VTE (D-05) | — | Merged at `e1ec460`. F10 reached focused VTE and stayed a GTK menu key elsewhere on X11 and native Wayland. D8 remains in the release-candidate checks. [#79](https://github.com/eaisdevelopment/aterm/pull/79) |
| FEAT-02 | Cross-project switcher 'Go to Terminal...' on Ctrl+Shift+P (D-05) | FEAT-01, ARC-02, UX-13 | Spec 008 is proposed for D-05(1), with implementation pending the owner decision. [#77](https://github.com/eaisdevelopment/aterm/pull/77) |
| FEAT-03 | Spec 009 history route: Shift+PgUp first, then the wheel (D-06) | RSH-01, STB-08, QLT-02, FEAT-01, SEC-13 | [Spec 009](../../specs/009-tmux-history/spec.md) and the keyboard route merged in [#81](https://github.com/eaisdevelopment/aterm/pull/81) and [#82](https://github.com/eaisdevelopment/aterm/pull/82). The wheel route merged at `1c26522` after 55 focused tests plus 50 X11 and 64 native Wayland checks, including Vim, htop, clipboard and the activity clock. [#83](https://github.com/eaisdevelopment/aterm/pull/83) |
| QLT-09 | Acceptance table amendments beyond the comprehension rows: daily-loop rows and an Orca row (D-08) | QLT-50, QLT-06 | Verify scope and completion against the roadmap. |
| RSH-02 | BEL check (code-free) before the attention decision (D-04) | — | Recorded agent versions and settings, BEL counts from a replayed terminal workload, tmux flags across attach and native Wayland urgency. Claude's opt-in completion was unverified at the usage limit. The owner decided D-04(a) and (b) on 2026-12-02. [Evidence](../../tests/acceptance/rsh02-bel.md) |
| DOC-50 | Draft spec 010 'Terminal ownership and recovery' for the owner (D-07) | ARC-01 | [Spec 010](../../specs/010-terminal-ownership/spec.md), plan and tasks cover the FR-4 amendment, schema bump and same-pane acceptance. Spec Kit analysis mapped 13 requirements and acceptance criteria to nine tasks. The owner approved D-07(b) on 2026-12-02. [#75](https://github.com/eaisdevelopment/aterm/pull/75) |
| UX-11 | Clipboard contract changes: Ctrl+Shift+C copies; stale-selection clearing only if approved (D-12) | RSH-01, FEAT-01 | Verify scope and completion against the roadmap. |
| REL-03 | 0.3.0 release gate | REL-01, REL-08, ARC-01, STB-12, ARC-05, QLT-04, QLT-05, QLT-06, ARC-02, ARC-04, UX-12, PRF-01, DOC-50, RSH-02 | Verify scope and completion against the roadmap. |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H1.1 | Remaining Phase C/D work | Audit against the full criterion in the roadmap. |
| H1.2 | D-07(a) and move-only extraction | D-07(a) is recorded. StateStore and SessionService merged with rollback and same-pane evidence. [#72](https://github.com/eaisdevelopment/aterm/pull/72), [#76](https://github.com/eaisdevelopment/aterm/pull/76) |
| H1.3 | Consistent terminal state | State indicators merged with X11 and native Wayland evidence. Re-run the release-candidate comprehension row. [#80](https://github.com/eaisdevelopment/aterm/pull/80) |
| H1.4 | Approved terminal switcher and D8 | D8 policy and F10 merged. Terminal switcher implementation awaits D-05(1). [#77](https://github.com/eaisdevelopment/aterm/pull/77), [#79](https://github.com/eaisdevelopment/aterm/pull/79) |
| H1.5 | Spec 009 history route | Both routes merged with X11 and native Wayland evidence. Verify both again on the release candidate. [#82](https://github.com/eaisdevelopment/aterm/pull/82), [#83](https://github.com/eaisdevelopment/aterm/pull/83) |
| H1.6 | Spec 010 proposal | DOC-50 and Spec Kit coverage verified. The owner approved D-07(b) for 0.4.0 on 2026-12-02. [Spec 010 merged](https://github.com/eaisdevelopment/aterm/pull/75) at `2e36e20`. |
| H1.7 | BEL check and D-04 decision | BEL research recorded. The owner deferred Bell and approved persistent manual marks. [Evidence](../../tests/acceptance/rsh02-bel.md) |
| H1.8 | 0.3.0 release gates and measurements | Audit against the full criterion in the roadmap. |

## H2 · Improve the monitoring workspace (0.4.0)

| Task | Deliverable | Depends on | Evidence or next action |
| --- | --- | --- | --- |
| FEAT-09 | Spec 010: outside-layout records and the recovery surface (D-07) | DOC-50, ARC-01, ARC-04, STB-07, STB-10 | Verify scope and completion against the roadmap. |
| FEAT-08 | Spec 007 attention list with jump-to-next, sources chosen by D-04 after the BEL check | UX-12, FEAT-01, RSH-02 | D-04(b) approves the manual Marked source and jump-to-next in 0.4.0. A mark stays until explicitly cleared. Record this scope in spec 007 before implementation. |
| FEAT-07 | Spec 007 Bell source: bell badges labeled 'Bell' (D-04) | FEAT-08, RSH-02 | Owner-deferred on 2026-12-02 under D-04(a), including the Bell source for jump-to-next. Reopen after a daily-use trial shows a benefit. |
| RSH-04 | Attention operator trial | FEAT-08 | Verify scope and completion against the roadmap. |
| RSH-03 | Switcher return-pattern trial | FEAT-02 | Verify scope and completion against the roadmap. |
| FEAT-10 | Ended-terminal cleanup, explicit 'New terminal here' and an honest reconnect summary (D-11) | STB-07, UX-12 | Verify scope and completion against the roadmap. |
| FEAT-04 | Restore the last selected project and tab only, no cwd (D-10) | ARC-02 | Verify scope and completion against the roadmap. |
| FEAT-16 | Grid maximise and restore per tile (D-11) | PRF-03 | Verify scope and completion against the roadmap. |
| FEAT-21 | On-demand 'Copy diagnostics' summary, no log (D-11) | ARC-04 | Verify scope and completion against the roadmap. |
| FEAT-50 | 'Open project folder' through the default handler (D-11) | — | Verify scope and completion against the roadmap. |
| FEAT-05 | Terminal-tab menu with Rename, Copy session name, Detach and Close (D-11) | UX-14 | Verify scope and completion against the roadmap. |
| UX-14 | HIG and keyboard pass on existing chrome | — | Verify scope and completion against the roadmap. |
| UX-51 | Empty state with Add Project and plain recovery guidance | ARC-01 | Verify scope and completion against the roadmap. |
| UX-16 | Accessibility: contextual names, state in accessible descriptions, announcements | UX-12 | Verify scope and completion against the roadmap. |
| STB-13 | Viewer edge cases, plus the STB-03 residual on show_all | STB-06 | Verify scope and completion against the roadmap. |
| STB-15 | Start the tmux server in its own systemd user scope | STB-08 | Shipped in v0.2.2. [#58](https://github.com/eaisdevelopment/aterm/pull/58) |
| STB-16 | Record the server socket in window.json and warn on a TMUX_TMPDIR mismatch (D-14) | STB-07 | Verify scope and completion against the roadmap. |
| PRF-05 | Lazy attach for projects not yet shown, only if measurements justify it | ARC-04, QLT-51 | Verify scope and completion against the roadmap. |
| QLT-07 | Headless Wayland CI job and a real-VTE clipboard test | QLT-01 | Verify scope and completion against the roadmap. |
| REL-05 | Written release checklist and a tag-driven release workflow | QLT-04, QLT-06 | Verify scope and completion against the roadmap. |
| REL-04 | 0.4.0 release gate | REL-03, QLT-07, REL-05, STB-13, STB-15, UX-14, UX-16, UX-51 | Verify scope and completion against the roadmap. |
| UX-52 | Reorder groups and projects by dragging, and make the menu items that already do it discoverable | ARC-02 | Verify scope and completion against the roadmap. |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H2.1 | D-07(b) ownership and recovery | Audit against the full criterion in the roadmap. |
| H2.2 | Approved attention sources and D8 | Audit against the full criterion in the roadmap. |
| H2.3 | Attention trial | Audit against the full criterion in the roadmap. |
| H2.4 | Keyboard and accessibility checks | Audit against the full criterion in the roadmap. |
| H2.5 | Required Weston CI | Audit against the full criterion in the roadmap. |
| H2.6 | 0.4.0 release gates | Audit against the full criterion in the roadmap. |

## H3 · Discovery-driven work and contract freeze (0.5 to 1.0)

| Task | Deliverable | Depends on | Evidence or next action |
| --- | --- | --- | --- |
| ARC-06 | Finish the controller split: viewer and layout controllers | ARC-04 | Verify scope and completion against the roadmap. |
| PRF-06 | Line numbers drawn in the view's left border window | PRF-01 | Verify scope and completion against the roadmap. |
| PRF-04 | Growing files: append fast path, fair debounce, size threshold | STB-06 | Verify scope and completion against the roadmap. |
| UX-15 | File tree keeps expansion, selection and scroll across refresh and project switches | PRF-02 | Verify scope and completion against the roadmap. |
| QLT-08 | Nightly soak and fault injection in isolation (informs, never gates) | QLT-02, QLT-04 | Verify scope and completion against the roadmap. |
| REL-02 | Pinned daily-driver install and a true version string | QLT-03 | Verify scope and completion against the roadmap. |
| RSH-05 | Operator interviews on editor handoff and return patterns | RSH-03 | Verify scope and completion against the roadmap. |
| REL-07 | 1.0: contract freeze, upgrade and rollback tests, user guide, support policy | ARC-06, REL-04, REL-05 | Verify scope and completion against the roadmap. |

| Exit criterion | Requirement | Evidence or next action |
| --- | --- | --- |
| H3.1 | Contract freeze and rollback fixtures | Audit against the full criterion in the roadmap. |
| H3.2 | Controller split | Audit against the full criterion in the roadmap. |
| H3.3 | Discovery decisions | Audit against the full criterion in the roadmap. |
| H3.4 | 1.0 re-audit, release gates and sign-off | Audit against the full criterion in the roadmap. |

## Owner decisions

| Decision | Recorded state or next action |
| --- | --- |
| D-01 | (a), (b) and (c) decided 2026-11-30 (owner answers first_release and rollback). (d) is pending: the sign-off that moves stable, and the confirmation of the version mapping, are recorded when the 0.2.1 gate passes. Owner separately approved the 0.2.2 stable checkpoint on 2026-12-02. |
| D-02 | Decided 2026-11-30; ships copy-only in 0.2.1 (UX-50). |
| D-03 | Decided 2026-11-30; ships in 0.2.1 (STB-10). Two sub-questions (unknown-liveness presentation; gate scoring of Load Without Saving) open for the owner before the 0.2.1 release run. |
| D-04 | Owner decision, 2026-12-02. (a) Defer Bell badges and BEL-based jump-to-next until a daily-use trial shows they help. (b) Approve manual Marked flags and jump-to-next for 0.4.0. Viewing leaves the mark in place until the operator clears it. (c) Desktop alerts remain deferred until the Bell source ships. (d) The owner approved opt-in text-recency and Enter timing under spec 015 on 2026-12-02. [BEL evidence](../../tests/acceptance/rsh02-bel.md) |
| D-05 | (2) decided 2026-11-30; (1) when spec 008 is ready (December 2026 session, or between sessions). |
| D-06 | (a) Approved 2026-11-30. [Spec 009](../../specs/009-tmux-history/spec.md) covers the H1 keyboard and wheel routes after the RSH-01 result. [Constitution II](../../.specify/memory/constitution.md#ii-tmux-owns-terminal-lifetime-the-gui-only-attaches) uses the next minor version, 2.4.0. [MVP §5.3](../specification/ATerm_MVP_Specification.md#53-interactive-behaviour) covers bounded tmux history. (b) Ctrl+B remains the prefix under the existing parked decision. |
| D-07 | (a) The owner approved keeping outside-layout records on 2026-11-30. (b) The owner approved spec 010 for 0.4.0 on 2026-12-02, including the recovery surface under constitution principle I, the spec 002 FR-4 amendment, the schema version bump and the limit of 256 outside-layout records. [Spec 010](../../specs/010-terminal-ownership/spec.md) |
| D-08 | Comprehension rows decided 2026-11-30. Table F versus G and the remaining rows are recorded with QLT-50 and QLT-09. Line (b): proposed; confirm at the 0.2.1 sign-off. |
| D-09 | (a), (b) and (c) decided 2026-11-30; (d) open. |
| D-10 | When spec 011 is ready: the March 2027 backstop, or between sessions. |
| D-11 | Each line when its spec is ready: the March 2027 backstop, or between sessions. |
| D-12 | December 2026 session, after RSH-01 |
| D-13 | (a) decided 2026-11-30. (b) proposed; for confirmation at the 0.2.1 sign-off or the December 2026 session. |
| D-14 | (a1), (a2) and (c) before the 0.2.2 tag; (b) by the March 2027 backstop |
| ARC-05 | Owner approval on 2026-12-02. Config and saved layout writes replace the named file entry. The viewer follows the target of a link the operator explicitly opens or chooses for Save As. This supersedes the roadmap's shared symlink resolver for persistence. |

## Follow-on workflow work

After the ATerm 1.0 delivery goal, integrate [JevMCP](https://github.com/eaisdevelopment/jevmcp) into the PDLC and SDLC runbooks. Set project scope and adopt it in task review, spec drift, code audit and CI triage.
